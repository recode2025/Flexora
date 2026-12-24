"""Sample evaluated Blender meshes on the main thread, one frame at a time."""
import hashlib
import json
from dataclasses import asdict
import numpy as np

from .runtime.settings import PROTOCOL
from .runtime.mesh import diamond_graph

from .i18n import tr


def _array(collection, prop, shape, dtype=np.int32):
    result = np.empty(shape, dtype)
    if result.size:
        collection.foreach_get(prop, result.ravel())
    return result


def uv_storage(layer):
    """Prefer the attribute API. Older builds expose loop data directly."""
    return (layer.uv, "vector") if hasattr(layer, "uv") else (layer.data, "uv")


def _world(obj, unit, selection=None):
    mesh = obj.data
    local = _array(mesh.vertices, "co", (len(mesh.vertices), 3), np.float32)
    if selection is not None:
        local = local[selection]
        if selection.ndim == 2:
            # A diamond knot follows both endpoints of the animated source edge.
            local = local.mean(axis=1)
    mat = np.asarray(obj.matrix_world, dtype=np.float64)
    p = (local @ mat[:3, :3].T + mat[:3, 3]) * unit
    if not np.isfinite(p).all():
        raise ValueError(tr("Invalid coordinates on {obj_name}").format(obj_name=obj.name))
    # Blender Z-up -> NeDO Y-up. This is a rotation, so winding is preserved.
    return np.column_stack((p[:, 0], p[:, 2], -p[:, 1])).astype(np.float32)


def _fingerprint(mesh, net=False):
    """Compare polygon loops, not re-tessellated diagonals of deforming quads."""
    if net:
        cells = _array(mesh.edges, "vertices", (len(mesh.edges), 2))
    else:
        cells = _array(mesh.loops, "vertex_index", (len(mesh.loops),))
    digest = hashlib.blake2s(cells, digest_size=16)
    if not net:
        digest.update(_array(mesh.polygons, "loop_total", (len(mesh.polygons),)))
    return len(mesh.vertices), digest.digest()


def _weights(obj, name):
    values = np.zeros(len(obj.data.vertices), np.float32)
    if name:
        group = obj.vertex_groups.get(name)
        if group is None:
            raise ValueError(tr("Vertex group {name} was not found").format(name=name))
        for vertex in obj.data.vertices:
            for g in vertex.groups:
                if g.group == group.index:
                    values[vertex.index] = g.weight
                    break
        if not values.any():
            raise ValueError(tr("Vertex group {name} has no usable weights").format(name=name))
    return values


_Y_UP = np.array(((1, 0, 0), (0, 0, 1), (0, -1, 0)), dtype=np.float64)


def _hand_pose(obj, unit):
    """Keep rotation and squeeze in the same basis as the sampled cloth."""
    world = np.asarray(obj.matrix_world, dtype=np.float64)
    pose = np.empty((3, 4), np.float32)
    pose[:, :3] = _Y_UP @ world[:3, :3] @ _Y_UP.T
    pose[:, 3] = (_Y_UP @ world[:3, 3]) * unit
    if not np.isfinite(pose).all() or abs(np.linalg.det(pose[:, :3])) < 1e-10:
        raise ValueError(tr("Invalid transform on grip {obj_name}. Check its scale").format(obj_name=obj.name))
    return pose


def grip_weights(obj, groups, pin, parents=None):
    values = np.column_stack([_weights(obj, name) for name in groups])
    held = values > 0
    if held.all(axis=1).any():
        raise ValueError(tr("The two grip regions overlap. Leave space between them"))
    if held[pin].any():
        raise ValueError(tr("Remove vertices shared by the grip and pin groups"))
    if parents is not None:
        values = values[parents].mean(axis=1)
        if (values > 0).all(axis=1).any():
            raise ValueError(tr("The diamond mesh grip regions overlap. Leave space between them"))
    return values


def _animated(obj):
    return bool(obj.animation_data or obj.parent or obj.constraints or obj.modifiers or
                obj.data.animation_data or (obj.data.shape_keys and obj.data.shape_keys.animation_data))


def _triangles(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    tris = mesh.loop_triangles
    verts = _array(tris, "vertices", (len(tris), 3))
    loops = _array(tris, "loops", (len(tris), 3))
    # Mirror transforms flip normals when baked into world-space vertices.
    if obj.matrix_world.to_3x3().determinant() < 0:
        verts = verts[:, ::-1].copy()
        loops = loops[:, ::-1].copy()
    return verts, loops, _array(tris, "polygon_index", (len(tris),))


def _quad_input(obj):
    """Read the untessellated surface and the active UV per corner, preserving seams."""
    mesh = obj.data
    counts = _array(mesh.polygons, "loop_total", (len(mesh.polygons),))
    if not len(counts) or (counts != 4).any():
        raise ValueError(tr("Individual stitches require quads. Clean the mesh and disable triangulation"))
    edges = _array(mesh.loops, "edge_index", (len(mesh.loops),))
    uses = np.bincount(edges, minlength=len(mesh.edges))
    if (uses == 0).any():
        raise ValueError(tr("Remove loose edges before simulating individual stitches"))
    if (uses > 2).any():
        raise ValueError(tr("An edge cannot belong to more than two faces in stitch mode"))
    corners = _array(mesh.loops, "vertex_index", (len(mesh.polygons), 4))
    if not np.bincount(corners.ravel(), minlength=len(mesh.vertices)).all():
        raise ValueError(tr("Remove isolated vertices before simulating individual stitches"))
    uv = mesh.uv_layers.active
    shape = (*corners.shape, 2)
    coords = (_array(*uv_storage(uv), shape, np.float32) if uv else np.zeros(shape, np.float32))
    if obj.matrix_world.to_3x3().determinant() < 0:
        corners, coords = corners[:, ::-1].copy(), coords[:, ::-1].copy()
    return {"quads": corners, "quad_uv": coords}


class Appearance:
    """Detached per-loop data. No evaluated-mesh references survive frame changes."""
    def __init__(self, obj, loops, polys, net):
        # Evaluated IDs can be freed at the next dependency-graph rebuild.
        # Never store a temporary material ID in the result or its node tree.
        self.materials = [slot.material.original if slot.material else None
                          for slot in obj.material_slots]
        self.uv_layers = {}
        self.colors = {}
        self.active_uv = self.render_uv = None
        self.active_color = self.render_color = None
        if net:
            return
        mesh = obj.data
        self.material = _array(mesh.polygons, "material_index", (len(mesh.polygons),))[polys]
        self.smooth = _array(mesh.polygons, "use_smooth", (len(mesh.polygons),), bool)[polys]
        for uv in mesh.uv_layers:
            self.uv_layers[uv.name] = _array(*uv_storage(uv), (len(mesh.loops), 2), np.float32)[loops]
            if uv.active:
                self.active_uv = uv.name
            if uv.active_render:
                self.render_uv = uv.name
        for color in mesh.color_attributes:
            if color.domain not in {"POINT", "CORNER"}:
                continue
            raw = _array(color.data, "color", (len(color.data), 4), np.float32)
            ids = loops if color.domain == "CORNER" else _array(
                mesh.loops, "vertex_index", (len(mesh.loops),))[loops]
            self.colors[color.name] = (color.data_type, raw[ids])
        if mesh.color_attributes.active_color:
            self.active_color = mesh.color_attributes.active_color.name
        index = mesh.color_attributes.render_color_index
        if 0 <= index < len(mesh.color_attributes):
            self.render_color = mesh.color_attributes[index].name

    def apply(self, mesh, source, bary, net):
        for mat in self.materials:
            mesh.materials.append(mat)
        if net:
            return
        mesh.polygons.foreach_set("material_index", np.ascontiguousarray(self.material[source]))
        mesh.polygons.foreach_set("use_smooth", np.ascontiguousarray(self.smooth[source]))
        for name, uvs in self.uv_layers.items():
            uv = mesh.uv_layers.new(name=name, do_init=False)
            storage, field = uv_storage(uv)
            storage.foreach_set(field, (bary @ uvs[source]).ravel())
        if self.active_uv:
            mesh.uv_layers[self.active_uv].active = True
        if self.render_uv:
            mesh.uv_layers[self.render_uv].active_render = True
        for name, (kind, data) in self.colors.items():
            color = mesh.color_attributes.new(name=name, type=kind, domain="CORNER")
            color.data.foreach_set("color", (bary @ data[source]).ravel())
        if self.active_color:
            mesh.color_attributes.active_color = mesh.color_attributes[self.active_color]
        if self.render_color:
            mesh.color_attributes.render_color_index = mesh.color_attributes.find(self.render_color)


class Capture:
    def __init__(self, scene, obj, cfg, folder):
        self.scene = scene
        self.obj = obj
        self.settings = cfg
        self.folder = folder
        self.old_frame = (scene.frame_current, scene.frame_subframe)
        self.index = 0
        self.arrays = {}
        self.appearance = None
        self.targets = {}
        self.closed = False
        self.pins = None
        self.driver = obj.nedo_cloth.pin_driver or obj
        self.collider = obj.nedo_cloth.collider
        self.weak_group, self.pin_group = obj.nedo_cloth.weak_group, obj.nedo_cloth.pin_group
        if cfg.grip:
            self.hands = (obj.nedo_cloth.grip_left, obj.nedo_cloth.grip_right)
            self.groups = (obj.nedo_cloth.grip_left_group, obj.nedo_cloth.grip_right_group)
        self.done = False

    def _stream(self, name, obj, count, net=False):
        path = self.folder / (name + ".npy")
        if not count:
            np.save(path, np.empty((1, 0, 3), np.float32))
            return
        frames = self.settings.frames if _animated(obj) else 1
        self.targets[name] = (obj, net)
        self.arrays[name] = np.lib.format.open_memmap(path, mode="w+", dtype=np.float32,
                                                     shape=(frames, count, 3))

    def _first(self, depsgraph):
        cfg = self.settings
        obj = self.obj.evaluated_get(depsgraph)
        if not len(obj.data.vertices):
            raise ValueError(tr("The garment mesh is empty"))
        rest = _world(obj, cfg.unit)
        extra = _quad_input(obj) if cfg.stitch else {}
        if cfg.net:
            faces = loops = np.empty((0, 3), np.int32)
            polys = np.empty(0, np.int32)
            if cfg.diamond:
                parents, edges = diamond_graph(
                    _array(obj.data.loops, "vertex_index", (len(obj.data.loops),)),
                    _array(obj.data.polygons, "loop_total", (len(obj.data.polygons),)))
            else:
                edges = _array(obj.data.edges, "vertices", (len(obj.data.edges), 2))
            if not len(edges):
                raise ValueError(tr("Fishnet mode requires mesh edges, one per strand segment"))
        else:
            faces, loops, polys = _triangles(obj)
            edges = np.empty((0, 2), np.int32)
            if not len(faces):
                raise ValueError(tr("No faces found. Use Fishnet for an edge-only mesh"))
        self.appearance = look = Appearance(obj, loops, polys, cfg.net)
        pin = _weights(obj, self.pin_group) >= 0.5
        if self.pin_group and not pin.any():
            raise ValueError(tr("The pin group needs a vertex with weight 0.5 or higher"))
        if pin.all():
            raise ValueError(tr("All vertices are pinned. Leave at least one free"))
        direct_edges = cfg.net and not cfg.diamond
        if pin.any() and self.driver != self.obj:
            driver = self.driver.evaluated_get(depsgraph)
            if _fingerprint(driver.data, direct_edges) != _fingerprint(obj.data, direct_edges):
                raise ValueError(tr("The pin target must match the garment vertex count, ordering and topology"))
        weak = _weights(obj, self.weak_group if cfg.tearing else "")
        if cfg.grip:
            extra["grip"] = grip_weights(obj, self.groups, pin, parents if cfg.diamond else None)
        if cfg.diamond:
            rest = rest[parents].mean(axis=1)
            weak = weak[parents].mean(axis=1)
            pin = pin[parents].all(axis=1)
            if self.pin_group and not pin.any():
                raise ValueError(tr("The diamond mesh pin group must include at least one complete edge"))
            self.pins = parents[pin]
        else:
            self.pins = pin
        uv = look.uv_layers.get(look.active_uv)
        if uv is None:
            uv = np.zeros((len(faces), 3, 2), np.float32)
        # UV foldovers and zero-area islands fall back to a rest-space object axis.
        axis = "XYZ".find(cfg.grain)
        basis = np.asarray(obj.matrix_world, np.float64)[:3, axis if axis >= 0 else 2]
        grain = np.array([basis[0], basis[2], -basis[1]], np.float32)
        body_faces, n_body = np.empty((0, 3), np.int32), 0
        if self.collider:
            body = self.collider.evaluated_get(depsgraph)
            body_faces = _triangles(body)[0]
            n_body = len(body.data.vertices)
            if not len(body_faces):
                raise ValueError(tr("The collider needs mesh faces"))
        if cfg.grip:
            self.arrays["hands"] = np.lib.format.open_memmap(
                self.folder / "hands.npy", mode="w+", dtype=np.float32, shape=(cfg.frames, 2, 3, 4))
            for i, hand in enumerate(self.hands):
                if hand is None:
                    self.arrays["hands"][:, i] = np.eye(3, 4, dtype=np.float32)
        if cfg.finger_collision:
            from .finger_capture import FingerCapture
            self.fingers = FingerCapture(self.obj, cfg.unit)
            if not self.fingers.count:
                raise ValueError(tr("Select a finger proxy collection or disable finger collisions"))
            self.arrays["fingers"] = np.lib.format.open_memmap(
                self.folder / "fingers.npy", mode="w+", dtype=np.float32,
                shape=(cfg.frames, self.fingers.count, 3, 3))
        np.savez(self.folder / "mesh.npz", rest=rest, faces=faces, edges=edges, pin=pin,
                 weak=weak, uv=uv, axis=grain, body_faces=body_faces, **extra)
        self._stream("pins", self.driver, int(pin.sum()), direct_edges)
        self._stream("body", self.collider, n_body)
        self.signatures = {key: _fingerprint(item.evaluated_get(depsgraph).data, net)
                           for key, (item, net) in self.targets.items()}

    def advance(self, context):
        """Sample one frame, or finish immediately for static inputs."""
        if context.scene != self.scene:
            raise ValueError(tr("The scene changed during sampling"))
        cfg = self.settings
        frame = cfg.start + self.index
        self.scene.frame_set(frame)
        depsgraph = context.evaluated_depsgraph_get()
        return self.sample(context, depsgraph, frame, restore=True)

    def sample(self, context, depsgraph, frame, *, restore):
        cfg = self.settings
        if self.index == 0:
            self._first(depsgraph)
        for key, (item, net) in self.targets.items():
            if self.index >= len(self.arrays[key]):
                continue
            obj = item.evaluated_get(depsgraph)
            if self.index and _fingerprint(obj.data, net) != self.signatures[key]:
                # In a foreground 3.6 session the first dependency-graph
                # update may still be pending. Confirm a mismatch once, always
                # comparing against frame one and never accepting a new order.
                context.view_layer.update()
                depsgraph = context.evaluated_depsgraph_get()
                obj = item.evaluated_get(depsgraph)
                if _fingerprint(obj.data, net) != self.signatures[key]:
                    raise ValueError(tr("Topology changed on {item_name} at frame {frame}. Cannot track vertices").format(frame=frame, item_name=item.name))
            self.arrays[key][self.index] = _world(obj, cfg.unit, self.pins if key == "pins" else None)
        if cfg.grip:
            for i, hand in enumerate(self.hands):
                if hand is not None:
                    self.arrays["hands"][self.index, i] = _hand_pose(hand.evaluated_get(depsgraph), cfg.unit)
        if cfg.finger_collision:
            sample = self.fingers.sample(depsgraph)
            if sample.shape != self.arrays["fingers"].shape[1:] or not np.isfinite(sample).all():
                raise ValueError(tr("Invalid finger proxy count or coordinates at frame {frame}").format(frame=frame))
            self.arrays["fingers"][self.index] = sample
        self.index += 1
        if self.index >= max((len(a) for a in self.arrays.values()), default=1):
            self.close(restore=restore)
            request = {"protocol": PROTOCOL, "settings": asdict(cfg)}
            (self.folder / "job.json").write_text(json.dumps(request), encoding="utf-8")
            self.done = True
        return self.done

    def close(self, *, restore=True):
        if not self.closed:
            self.closed = True
            try:
                for a in self.arrays.values():
                    a.flush()
                self.arrays.clear()
            finally:
                if restore:
                    frame, sub = self.old_frame
                    self.scene.frame_set(frame, subframe=sub)


class GroupCapture:
    """Read each Blender dependency graph once, including shared rigs."""

    def __init__(self, scene, active, items, folder):
        self.scene, self.obj, self.folder = scene, active, folder
        self.old_frame = scene.frame_current, scene.frame_subframe
        self.index = 0
        self.closed = self.done = False
        self.items = []
        for i, (obj, cfg) in enumerate(items):
            sub = folder / f"object_{i:04d}"
            sub.mkdir()
            self.items.append(Capture(scene, obj, cfg, sub))
        self.settings = self.items[0].settings

    def advance(self, context):
        if context.scene != self.scene:
            raise ValueError(tr("The scene changed during sampling"))
        frame = self.settings.start + self.index
        self.scene.frame_set(frame)
        depsgraph = context.evaluated_depsgraph_get()
        for item in self.items:
            if not item.done:
                item.sample(context, depsgraph, frame, restore=False)
        self.index += 1
        if all(item.done for item in self.items):
            self.close()
            request = {"protocol": PROTOCOL, "objects": [item.obj.name_full for item in self.items]}
            (self.folder / "job.json").write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
            self.done = True
        return self.done

    def close(self):
        if not self.closed:
            self.closed = True
            try:
                for item in self.items:
                    item.close(restore=False)
            finally:
                frame, sub = self.old_frame
                self.scene.frame_set(frame, subframe=sub)
