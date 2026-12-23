"""Render one isolated material section directly from the published PC2."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector
import numpy as np


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def geometry(take, record):
    """Check both halves still lead to the recorded parents and new tips."""
    trace = record["ply_trace"]
    lanes = record["lanes"]
    with np.load(take/"topology.npz", allow_pickle=False) as data:
        base = int(data["fiber_particle_base"])
        size = len(data["fiber_vertices"])
        births, parents = data["fiber_births"], data["fiber_copies"]
        owned = np.flatnonzero(data["fiber_owners"] == trace["bond"])
        if len(owned) < 1 or (np.diff(owned) != 1).any():
            raise ValueError("Missing left half of yarn")
        groups = owned[0]+np.arange(2*len(owned))
        edges = data["fiber_edges"][groups[:, None]*lanes+np.arange(lanes)]
        radius = float(data["fiber_radius"])
    ids = np.flatnonzero(births[:, 2] == trace["bond"])
    ids = ids[np.argsort(births[ids, 3])]
    left, right = np.split(edges, 2)
    if (not np.array_equal(left[-1, :, 1], parents[ids])
            or not np.array_equal(right[0, :, 0], base+ids)
            or not np.array_equal(births[ids, 0], trace["break_frames"])):
        raise ValueError("The chosen tips do not correspond to the audited break")
    paths = [np.vstack((arm[:, :, 0], arm[-1:, :, 1])).T for arm in (left, right)]
    path = take/"fibers.pc2"
    with path.open("rb") as handle:
        digest = sha256()
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    if digest.hexdigest() != record["sha256"]:
        raise ValueError("Recheck this cache before rendering")
    coords = np.memmap(path, dtype="<f4", offset=32, shape=(record["frames"], size, 3), mode="r")
    cfg = read(take/"job.json")["settings"]
    scale = 1000.*cfg["unit"]
    indices = np.asarray(trace["frames"])-cfg["start"]
    samples = coords[indices[:, None, None, None], np.array(paths)].astype(np.float64)*scale
    distance = np.linalg.norm(samples[:, 0, :, -1]-samples[:, 1, :, 0], axis=2)
    if not np.allclose(distance, trace["gaps_mm"], atol=1.e-5, rtol=0.):
        raise ValueError("Reported tip gaps do not match the PC2")
    return samples, scale*radius


def display(frame, arms, trace, radius, filename):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    def add(name, data):
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        return obj

    def material(name, color):
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*color, 1.)
        mat.use_nodes = True
        shader = mat.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = (*color, 1.)
        shader.inputs["Roughness"].default_value = .36
        return mat

    teal = material("Teal", (.008, .155, .163))
    amber = material("First failure", (.94, .225, .015))
    # Keep a rigid camera transform. Do not scale or move individual
    # plies to separate them. Only the crop changes at each frame.
    x = Vector(arms[1, :, -1].mean(0)-arms[0, :, 0].mean(0)).normalized()
    up = Vector((0., 1., .65)).cross(x).normalized()
    look = x.cross(up)
    basis = Matrix((x, up, look))
    points = arms @ np.array(basis).T
    points -= .5*(points.min((0, 1, 2))+points.max((0, 1, 2)))
    extent = np.ptp(points, axis=(0, 1, 2))+2*radius
    width = max(extent[0]*1.16, 3.2*extent[1]*1.24)

    for lane, birth in enumerate(trace["break_frames"]):
        curve = bpy.data.curves.new("Ply", "CURVE")
        curve.dimensions = "3D"
        curve.bevel_depth, curve.bevel_resolution = radius, 5
        curve.use_fill_caps = True
        left, right = points[:, lane]
        paths = (left, right) if birth <= frame else (np.vstack((left, right[1:])),)
        for path in paths:
            spline = curve.splines.new("POLY")
            spline.points.add(len(path)-1)
            for vertex, xyz in zip(spline.points, path):
                vertex.co = (*xyz, 1.)
            spline.use_smooth = True
        curve.materials.append(amber if birth == min(trace["break_frames"]) else teal)
        add(f"Ply {lane+1}", curve)

    bpy.ops.mesh.primitive_plane_add(size=150., location=(0., 0., -.5*extent[2]-1.3))
    bpy.context.object.data.materials.append(material("Warm white", (.75, .747, .714)))
    scene.world = bpy.data.worlds.new("Soft studio")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (.72, .79, .88, 1.)
    bg.inputs["Strength"].default_value = .51
    for loc, power, spread in (((-9., -14., 28.), 15000, 27.), ((13., 11., 15.), 6000, 17.)):
        data = bpy.data.lights.new("Area", "AREA")
        data.shape, data.size, data.energy = "DISK", spread, power
        light = add("Softbox", data)
        light.location = loc
        light.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    camera = bpy.data.cameras.new("Close-up")
    camera.type, camera.ortho_scale = "ORTHO", width
    scene.camera = add("Camera", camera)
    scene.camera.location.z = 60.
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.max_bounces = 4
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -1.
    scene.render.resolution_x, scene.render.resolution_y = 1280, 400
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(filename)
    bpy.ops.render.render(write_still=True)
    print("PLY_VIEW", frame, "width_mm", width, flush=True)


def main():
    if not bpy.app.background:
        raise RuntimeError("Use --background --factory-startup")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    cache, = (row for row in read(args.report)["caches"] if row["fabric"] == "FISHNET")
    group, = (args.folder/"NeDO_Cache").glob("take_*")
    samples, radius = geometry(group/cache["take"], cache)
    trace = cache["ply_trace"]
    output = (args.output or args.folder).resolve()
    output.mkdir(exist_ok=True, parents=True)
    for frame, points, name in zip(trace["frames"], samples, ("intact", "partial", "open")):
        display(frame, points, trace, radius, output/f"Flexora_Ply_{name}.png")


if __name__ == "__main__":
    main()
