# SPDX-License-Identifier: GPL-3.0-or-later
"""Cut an editable arch and its dropped columns in a fitted garment snapshot."""

from contextlib import ExitStack

import bmesh
import bpy
from mathutils import Quaternion, Vector, geometry
from mathutils.bvhtree import BVHTree
import numpy as np

from . import arch, playback, rim_lift
from .capture import uv_storage

from .i18n import tr


class _Surface:
    """A single connected, front-facing chart, measured in opening widths."""

    def __init__(self, bm, cursor, width, roll, length, height):
        for layers, name in ((bm.verts.layers.float, "flexora_tear_patch"), (bm.verts.layers.int, "flexora_contour")):
            if not layers.get(name):
                layers.new(name)
        bm.normal_update()
        bm.faces.ensure_lookup_table()
        point, normal, face, _ = BVHTree.FromBMesh(bm).find_nearest(cursor)
        if face is None:
            raise ValueError(tr("Place the 3D cursor on a garment mesh with faces"))
        self.anchor = point
        self.normal = normal.normalized()
        up = Vector((0, 1, 0)) if abs(self.normal.z) > 0.98 else Vector((0, 0, 1))
        self.along = Quaternion(self.normal, roll) @ (up - up.dot(self.normal) * self.normal).normalized()
        self.right = self.along.cross(self.normal)
        self.width = width

        # Do not cut straight through a folded layer or the far side of a leg.
        queue = [bm.faces[face]]
        selected, seen = [], set()
        lower, upper = -length - 0.37, height + 1.31
        while queue:
            item = queue.pop()
            if item in seen:
                continue
            seen.add(item)
            if item.normal.dot(self.normal) < 0.2:
                continue
            x, y = zip(*(self.xy(v.co) for v in item.verts))
            if min(x) > 0.89 or max(x) < -0.89 or min(y) > upper or max(y) < lower:
                continue
            selected.append(item)
            for edge in item.edges:
                queue.extend(f for f in edge.link_faces if f not in seen)
        if not selected:
            raise ValueError(tr("No usable fabric found near the tear"))
        changed = bmesh.ops.triangulate(bm, faces=selected)["faces"]
        self.faces = list(dict.fromkeys(f for f in selected + changed if f.is_valid))
        if any(f.normal.dot(self.normal) <= 0. for f in self.faces):
            raise ValueError(tr("The surface folds over itself here. Reduce the width or move the 3D cursor"))
        self.verts = list(dict.fromkeys(v for f in self.faces for v in f.verts))
        keys = {v: i for i, v in enumerate(self.verts)}
        self.faces2 = [tuple(keys[v] for v in f.verts) for f in self.faces]
        self.coords = [self.xy(v.co) for v in self.verts]
        self.tree = BVHTree.FromPolygons([v.co for v in self.verts], self.faces2, all_triangles=True)

    def xy(self, point):
        p = (point - self.anchor) / self.width
        return Vector((p.dot(self.right), p.dot(self.along)))

    def sample(self, x, y, *, optional=False):
        origin = self.anchor + self.width * (self.right * float(x) + self.along * float(y) + 2 * self.normal)
        pos, _, index, _ = self.tree.ray_cast(origin, -self.normal, 4 * self.width)
        if index is None:
            if optional:
                return None
            raise ValueError(tr("The tear extends beyond the fabric. Reduce the width or run length, or move the 3D cursor"))
        return pos, self.faces[index]

    def cut(self, bm, holes):
        # Overlay the pattern and original triangles in the same chart. The
        # returned face owners keep both sides of a UV seam independent.
        coords, faces = self.coords.copy(), self.faces2.copy()
        for poly in holes:
            # CDT treats clockwise winding as the complement of the face.
            x, y = poly.T
            if (x @ np.roll(y, -1) - y @ np.roll(x, -1)) < 0:
                poly = poly[::-1]
            start = len(coords)
            for x, y in poly:
                self.sample(x, y)
                coords.append(Vector((x, y)))
            faces.append(tuple(range(start, len(coords))))
        # Keep enough material samples for interactive lifting of a coarse
        # garment, even when the input is a single quad.
        for j in range(33):
            for i in range(-30, 31):
                x, y = (i + 0.5 * (j % 2)) / 40, j / 40
                if self.sample(x, y, optional=True):
                    coords.append(Vector((x, y)))
        mapped, _, triangles, origins, _, owners = geometry.delaunay_2d_cdt(
            coords, [], faces, 0, 1e-6
        )
        vertices = {i: self.verts[v] for i, ids in enumerate(origins) for v in ids if v < len(self.verts)}
        keep = set()
        mask = bm.verts.layers.float["flexora_tear_patch"]
        # Blender 4.0/4.1 expose this interpolation method as a single-
        # argument function, while still parsing its inputs as a tuple.
        packed_args = bpy.app.version[:2] in ((4, 0), (4, 1))
        for tri, tags in zip(triangles, owners):
            if not tags or max(tags) >= len(self.faces):
                continue
            if len(tags) != 1:
                raise ValueError(tr("Overlapping surfaces. Reduce the width or move the 3D cursor"))
            source = self.faces[tags[0]]
            corners = []
            for i in tri:
                if i not in vertices:
                    x, y = mapped[i]
                    pos, _ = self.sample(x, y)
                    vert = vertices[i] = bm.verts.new(pos)
                    vert.copy_from_face_interp(source)
                vertices[i][mask] = 1.
                corners.append(vertices[i])
            if set(corners) == set(source.verts):
                keep.add(source)
                continue
            face = bm.faces.new(corners, source)
            face.smooth = source.smooth
            face.material_index = source.material_index
            for loop in face.loops:
                if packed_args:
                    loop.copy_from_face_interp((source, False))
                else:
                    loop.copy_from_face_interp(source, False)
        bmesh.ops.delete(bm, geom=[item for item in self.faces if item not in keep], context="FACES")
        # Only the boundary vertices are shared by the removed triangles
        # and the remaining surface. Keep intersections introduced by CDT.
        contour = bm.verts.layers.int["flexora_contour"]
        for tri, tags in zip(triangles, owners):
            if tags and max(tags) >= len(self.faces):
                mark = max(tags) - len(self.faces) + 1
                for v in tri:
                    if v in vertices and vertices[v].is_valid:
                        vertices[v][contour] = max(mark, vertices[v][contour])
        if not any(v[contour] == 1 for v in bm.verts):
            raise ValueError(tr("Cannot locate the full rim. Try a flatter part of the garment"))
        bm.normal_update()


def _threads(chart, bm, yarn, diameters, cloth, slot, rollback):
    """Lay narrow, independently sized tubes on the uncut surface."""
    samples = [chart.sample(x, y) for x, y in yarn.reshape(-1, 2)]
    center = np.array([co[:] for co, _ in samples]).reshape(yarn.shape[:-1] + (3,))
    tangent = np.gradient(center, axis=1)
    side = np.cross(tangent, np.asarray(chart.normal))
    side /= np.maximum(1.e-15, np.linalg.norm(side, axis=-1, keepdims=True))
    out = np.cross(side, tangent)
    out /= np.maximum(1.e-15, np.linalg.norm(out, axis=-1, keepdims=True))
    sides = 6
    a = np.arange(sides) * (2 * np.pi / sides)
    tube = side[:, :, None] * np.cos(a)[:, None] + out[:, :, None] * np.sin(a)[:, None]
    radius = (0.5 * diameters * chart.width)[:, None, None, None]
    vertices = (center[:, :, None] + (tube + 0.8 * out[:, :, None]) * radius).reshape(-1, 3)
    indices = np.arange(len(vertices)).reshape(len(yarn), -1, sides)
    next_ring = np.roll(indices, -1, axis=2)
    faces = np.stack((indices[:, :-1], indices[:, 1:], next_ring[:, 1:], next_ring[:, :-1]), axis=-1)
    obj = playback._make_mesh(tr("Flexora · Ladder and Cross Threads"), vertices, np.empty((0, 2), "i"), faces.reshape(-1, 4), rollback)
    mesh = obj.data
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
    if slot < len(cloth.materials) and cloth.materials[slot]:
        mesh.materials.append(cloth.materials[slot])
    # Store the same material coordinates on either side of each thread.
    # Sample per source triangle to avoid interpolating across a UV seam.
    if cloth.uv_layers or cloth.color_attributes:
        basis = tuple(map(Vector, np.eye(3)))
        weights = np.array([geometry.barycentric_transform(pos, *(v.co for v in f.verts), *basis)[:]
                            for pos, f in samples])
        for key in bm.loops.layers.uv.keys():
            layer = bm.loops.layers.uv[key]
            uv = np.array([[loop[layer].uv[:] for loop in f.loops] for _, f in samples])
            mapped = np.einsum("ij,ijk->ik", weights, uv)
            target = mesh.uv_layers.new(name=key)
            storage, field = uv_storage(target)
            storage.foreach_set(field, mapped[faces.ravel() // sides].astype("f").ravel())
            target.active_render = cloth.uv_layers[key].active_render
        if cloth.uv_layers:
            mesh.uv_layers.active_index = cloth.uv_layers.active_index
        for attr in cloth.color_attributes:
            per_point = attr.domain == "POINT"
            layers = bm.verts.layers if per_point else bm.loops.layers
            byte = attr.data_type == "BYTE_COLOR"
            slot = (layers.color if byte else layers.float_color)[attr.name]
            colors = np.array([[item[slot][:] for item in (f.verts if per_point else f.loops)] for _, f in samples])
            mapped = np.einsum("ij,ijk->ik", weights, colors)
            colors = np.repeat(mapped, sides, axis=0) if per_point else mapped[faces.ravel() // sides]
            dest = mesh.color_attributes.new(attr.name, attr.data_type, attr.domain)
            dest.data.foreach_set("color_srgb" if byte else "color", colors.astype("f").ravel())
    obj["nedo_rungs"] = True
    return obj


def create(context, source):
    """Snapshot the evaluated cloth. Keep the source, rig and cache untouched."""
    scene = context.scene
    options = source.nedo_cloth
    finger = options.arch_finger
    if finger and (finger == source or finger.name not in context.view_layer.objects):
        raise ValueError(tr("Choose a separate fingertip target in the current view layer"))
    unit = 0.001 / scene.unit_settings.scale_length
    width = unit * options.arch_width_mm
    holes, paths, sizes = arch.pattern(
        options.arch_height, options.arch_offset, options.arch_length, max(3, options.rung_fibers)
    )
    with ExitStack() as rollback:
        graph = context.evaluated_depsgraph_get()
        evaluated = source.evaluated_get(graph)
        mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=graph)
        rollback.callback(bpy.data.meshes.remove, mesh)
        if not mesh.polygons:
            raise ValueError(tr("Select a garment mesh with faces before creating a tear"))
        mesh.transform(evaluated.matrix_world)
        if evaluated.matrix_world.to_3x3().determinant() < 0:
            mesh.flip_normals()
        obj = bpy.data.objects.new(source.name + tr(" · Arch Tear"), mesh)
        rollback.callback(bpy.data.objects.remove, obj, do_unlink=True)
        for index, slot in enumerate(evaluated.material_slots):
            if slot.link == "OBJECT":
                mesh.materials[index] = slot.material.original if slot.material else None
        with ExitStack() as temporary:
            bm = bmesh.new()
            temporary.callback(bm.free)
            bm.from_mesh(mesh)
            chart = _Surface(bm, scene.cursor.location, width, options.arch_roll,
                             options.arch_length, options.arch_height)
            point, touched = chart.sample(-0.29, 0.81 * options.arch_height)
            if not finger:
                finger = bpy.data.objects.new(tr("Flexora · Fingertip"), None)
                rollback.callback(bpy.data.objects.remove, finger, do_unlink=True)
                finger.empty_display_type = "SPHERE"
                finger.empty_display_size = 0.11 * width
                finger.show_in_front = True
                finger.location = point
                finger.parent = obj
                finger["nedo_rungs"] = True
                scene.collection.objects.link(finger)
            child = _threads(chart, bm, paths, sizes, mesh, touched.material_index, rollback)
            child["flexora_plies"] = max(3, options.rung_fibers)
            child.parent = obj
            chart.cut(bm, holes)
            bm.to_mesh(mesh)
        mesh.update()
        for target in (obj, child):
            scene.collection.objects.link(target)
            mod = rim_lift.attach(target, finger, chart.anchor, chart.normal, chart.along, width,
                                  radius=options.arch_radius_mm * unit, reach=options.arch_reach_mm * unit)
            rollback.callback(bpy.data.node_groups.remove, mod.node_group, do_unlink=True)
        obj["flexora_arch"] = True
        obj["flexora_finger"] = finger
        obj["flexora_anchor"] = tuple(chart.anchor)
        obj["flexora_normal"] = tuple(chart.normal)
        obj["flexora_along"] = tuple(chart.along)
        obj["flexora_width"] = float(width)
        obj["flexora_height"] = float(options.arch_height)
        obj["flexora_length"] = float(options.arch_length)
        obj["flexora_offset"] = float(options.arch_offset)
        obj["nedo_source"] = source
        obj["nedo_previous_hidden"] = source.hide_get()
        obj["nedo_previous_render"] = source.hide_render
        rollback.callback(setattr, options, "last_take", options.last_take)
        options.last_take = obj.name
        playback._activate(context, [obj], obj, True, rollback)
    return obj


class NEDO_OT_arch_tear(bpy.types.Operator):
    bl_idname = "nedo_cloth.arch_tear"
    bl_label = "Create Arch Tear"
    bl_description = "Cut an arch and a run on a copy at the 3D cursor. Move the fingertip to lift the rim"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        from . import operators
        obj = context.active_object
        return bool(operators.active_job is None and obj and obj.type == "MESH" and obj.mode == "OBJECT"
                    and not obj.get("nedo_source") and not obj.get("nedo_rungs"))

    def execute(self, context):
        try:
            create(context, context.active_object)
        except Exception as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, tr("Tear created. Move the fingertip to lift the rim"))
        return {"FINISHED"}


CLASSES = (NEDO_OT_arch_tear,)
