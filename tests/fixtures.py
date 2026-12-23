from dataclasses import replace
import numpy as np

from nedo_cloth.runtime.mesh import Mesh
from nedo_cloth.runtime.swatches import swatch
from nedo_cloth.runtime.grip_motion import weights, pose, net_weakness


def grip_sample(cfg, nx=48, ny=64):
    mesh = surface_sample(replace(cfg, grip=False, refine=0, stitch=False, microfibers=False,
                                  fiber_breaks=False, fiber_collision=False), nx, ny)
    mesh.pin = mesh.rest[:, 1] >= .19999
    mesh.pins = mesh.rest[None, mesh.pin]
    mesh.grip = weights(mesh.rest)
    if cfg.net:
        mesh.weak = net_weakness(mesh.rest[:, 0], mesh.rest[:, 1])
    mesh.hands = np.empty((cfg.frames, 2, 3, 4), np.float32)
    rotate = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    for col, side in enumerate((-1, 1)):
        base = np.average(mesh.rest, axis=0, weights=mesh.grip[:, col])
        for f in range(cfg.frames):
            delta, angles, scale = pose(f + cfg.start, cfg.grip_start, cfg.grip_close,
                                        cfg.grip_release, cfg.grip_end, side, cfg.fabric)
            a, b, c = np.cos(angles)
            u, v, w = np.sin(angles)
            xyz = (np.array([[c, -w, 0], [w, c, 0], [0, 0, 1]]) @
                   np.array([[b, 0, v], [0, 1, 0], [-v, 0, b]]) @
                   np.array([[1, 0, 0], [0, a, -u], [0, u, a]]))
            mesh.hands[f, col, :, :3] = rotate @ (xyz * scale) @ rotate.T
            mesh.hands[f, col, :, 3] = base + rotate @ delta
    mesh.prepare(cfg)
    return mesh


def surface_sample(cfg, nx=24, ny=32, body=False):
    zup, edges, quads, uv, pin, weak, end = swatch(cfg.fabric, nx, ny)
    faces = quads[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3)
    rest = zup[:, [0, 2, 1]].copy()
    rest[:, 2] *= -1
    final = end[:, [0, 2, 1]].copy()
    final[:, 2] *= -1
    t = np.linspace(0, 1, cfg.frames, dtype=np.float32)
    t = np.minimum(1.0, t / 0.75)
    alpha = (t * t * (3 - 2 * t))[:, None, None]
    samples = rest[pin] + alpha * (final[pin] - rest[pin])
    body_faces = np.empty((0, 3), np.int32)
    collider = np.empty((1, 0, 3), np.float32)
    if body:
        body_faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int32)
        collider = np.array([[[-.4, -.4, -.04], [.4, -.4, -.04],
                              [.4, .4, -.04], [-.4, .4, -.04]]], np.float32)
    mesh = Mesh(rest, faces, edges, pin, weak, uv[faces], np.array([0, 1, 0], np.float32),
                samples.astype(np.float32), body_faces, collider, quads=quads, quad_uv=uv[quads])
    mesh.prepare(cfg)
    return mesh
