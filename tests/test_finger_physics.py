"""Finger capture and contact without Blender. Set NEDO_TEST_GPU=1 to exercise CUDA."""
from dataclasses import replace
import gc
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from nedo_cloth.finger_capture import FingerCapture
from nedo_cloth.runtime.mesh import Mesh
from nedo_cloth.runtime.settings import Settings
from tests.fixtures import surface_sample


def _sweep():
    # Hold for one frame, then cross the cloth by more than a full diameter
    # in a single substep. The second finger stays outside the side hem.
    samples = np.zeros((3, 2, 3, 3), np.float32)
    samples[:, 1, :2, 0] = .25
    samples[:, :, :2, 1] = [-.03, .03]
    samples[:, :, :2, 2] = np.array([.015, .015, -.015])[:, None, None]
    samples[:, :, 2, 0] = .01
    samples[:, :, 2, 1] = [17, 605]
    return samples


def _scene(fabric, graph=False, pinned=False):
    cfg = Settings.preset(fabric, frames=3, graph=graph, gravity=0, tearing=False,
                          substeps=1, iterations=6)
    mesh = surface_sample(cfg)
    mesh.pin.fill(False)
    if pinned:
        # Place the constraint *in* the swept volume, not at a remote corner.
        mesh.pin[np.argmin(np.linalg.norm(mesh.rest[:, :2], axis=1))] = True
    mesh.pins = mesh.rest[None, mesh.pin]
    mesh.fingers = _sweep()
    cfg = replace(cfg, finger_collision=True)
    mesh.prepare(cfg)
    return mesh, cfg


def test_empty_samples_in_world_metres_without_blender():
    class Rod(dict):
        type = "EMPTY"
        empty_display_size = 1.5

        def evaluated_get(self, frame):
            self.matrix_world = np.diag([.5, 1., 2., 1.])
            self.matrix_world[:3, 3] = (self.x, 1.5 if frame == 2 else -1.5, 0.)
            return self

    near = Rod(nedo_radius=1., nedo_finger_id=17)
    near.name, near.x = "A", 0.
    far = Rod(nedo_radius=1., nedo_finger_id=605)
    far.name, far.x = "B", 25.
    collection = SimpleNamespace(all_objects=[far, near])
    cloth = SimpleNamespace(nedo_cloth=SimpleNamespace(finger_collection=collection))
    capture = FingerCapture(cloth, .01)
    assert capture.count == 2
    samples = np.stack([capture.sample(i) for i in range(3)])
    assert samples.dtype == np.float32
    np.testing.assert_allclose(samples, _sweep(), atol=1e-8)


@pytest.mark.parametrize("fabric", ["STOCKING", "FISHNET"])
def test_finger_stream_roundtrip_without_grip_or_pins(fabric, tmp_path):
    mesh, cfg = _scene(fabric)
    keys = ("rest", "faces", "edges", "pin", "weak", "uv", "axis", "body_faces")
    np.savez(tmp_path / "mesh.npz", **{key: getattr(mesh, key) for key in keys})
    for key in ("body", "pins", "fingers"):
        np.save(tmp_path / (key + ".npy"), getattr(mesh, key))
    loaded = Mesh.load(tmp_path, cfg)
    assert not loaded.pin.any() and loaded.pins.shape == (1, 0, 3)
    assert loaded.grip is None and loaded.hands is None
    assert not loaded.fingers.flags.writeable
    np.testing.assert_array_equal(loaded.fingers, mesh.fingers)
    ignored = Mesh.load(tmp_path, replace(cfg, finger_collision=False))
    assert ignored.fingers is None


def test_invalid_finger_streams():
    mesh, cfg = _scene("STOCKING")
    a = mesh.fingers
    for data in (None, a[:-1], a[:, :0], a[:, :, :2], a.astype(np.float64)):
        with pytest.raises(ValueError, match="finger"):
            replace(mesh, fingers=data).prepare(cfg)
    for index, value in (((0, 0, 1, 2), np.nan), ((1, 1, 2, 0), np.inf),
                         ((0, 0, 2, 0), 0), ((1, 1, 2, 0), -.01),
                         ((2, 0, 2, 1), 18), ((slice(None), 0, 2, 1), -1),
                         ((slice(None), 0, 2, 1), .5), ((slice(None), 0, 2, 1), 2**24)):
        data = a.copy()
        data[index] = value
        with pytest.raises(ValueError, match="finger"):
            replace(mesh, fingers=data).prepare(cfg)
    for option in (dict(finger_margin=-.001), dict(finger_friction=-.1), dict(finger_friction=2.1)):
        with pytest.raises(ValueError, match="finger"):
            replace(cfg, **option)


@pytest.fixture(scope="module")
def network():
    os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
    from nedo_cloth.runtime.engine import load_network
    return load_network(Path(__file__).resolve().parents[1])


@pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Set NEDO_TEST_GPU=1 to use CUDA")
@pytest.mark.parametrize("fabric", ["STOCKING", "FISHNET"])
@pytest.mark.parametrize("graph", [False, True])
@pytest.mark.parametrize("pinned", [False, True])
def test_fast_contact_without_grip(network, fabric, graph, pinned):
    from nedo_cloth.runtime.engine import Simulation
    mesh, cfg = _scene(fabric, graph, pinned)
    # The initially rippled stockinette can relax without gravity. Compare
    # to the same solve with collision disabled rather than its rest pose.
    baseline = Simulation(replace(mesh, fingers=None), replace(cfg, finger_collision=False), network)
    reference_idle, reference_final = baseline.frame(1), baseline.frame(2)
    del baseline
    sim = Simulation(mesh, cfg, network)
    try:
        assert sim.grasp is None and not cfg.grip
        assert sim.solver.has_pins == pinned
        # The first solve warms up the CUDA graph with a non-contact packet.
        # Replay must consume the changed endpoints on the next step.
        idle = sim.frame(1)
        assert sim.digits.report()["contact_ids"] == []
        np.testing.assert_allclose(idle, reference_idle, atol=2e-5)
        x = sim.frame(2)
        assert np.isfinite(x).all()
        assert sim.digits.report() == dict(capsules=2, digits=2, swept_edges=cfg.yarn, contact_ids=[17])
        core = ((np.abs(mesh.rest[:, 0]) < 1e-6) & (np.abs(mesh.rest[:, 1]) < .026)
                & ~mesh.pin)
        # Both end poses are clear of the undeformed sheet. A discrete-only
        # overlap check would leave the centre nodes at ~0 instead of -25 mm.
        assert core.any() and np.max(x[core, 2] - reference_final[core, 2]) < -.015
        assert np.min(x[core, 2]) < -.023
        if pinned:
            np.testing.assert_allclose(x[mesh.pin], mesh.rest[mesh.pin], atol=1e-7)
    finally:
        del sim
        gc.collect()


def _sparse(graph, swept, moving_cloth, tear=False):
    # A coarse 140 x 40 mm quad made entirely of physical yarns. Both long
    # links cross the finger shaft while all knots miss it by at least 35 mm.
    cfg = Settings.preset("FISHNET", frames=3, graph=graph, gravity=0, damping=0,
                          tearing=tear, tear_ratio=10., substeps=1, iterations=6,
                          finger_collision=True, swept_contact=swept)
    z = -.04 if moving_cloth else 0.
    x = np.array([[-.07, -.02, z], [.07, -.02, z], [-.07, .02, z], [.07, .02, z]], np.float32)
    edges = np.array([[0, 1], [2, 3], [0, 2], [1, 3]], np.int32)
    empty = np.empty((1, 0, 3), np.float32)
    packet = _sweep()
    packet[:, :, :2, 2] = 0. if moving_cloth else np.array([.04, .04, -.04])[:, None, None]
    if tear:
        packet[:, 0, :2, 0] = .035
    mesh = Mesh(x, np.empty((0, 3), np.int32), edges, np.zeros(4, bool), np.zeros(4, np.float32),
                np.empty((0, 3, 2), np.float32), np.array([0, 1, 0], np.float32),
                empty, np.empty((0, 3), np.int32), empty, fingers=packet)
    mesh.prepare(cfg)
    return mesh, cfg


@pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Set NEDO_TEST_GPU=1 to use CUDA")
@pytest.mark.parametrize("graph", [False, True])
@pytest.mark.parametrize("moving_cloth", [False, True])
def test_midstrand_sweep_in_both_reference_frames(network, graph, moving_cloth):
    from nedo_cloth.runtime.engine import Simulation
    for swept in (False, True):
        mesh, cfg = _sparse(graph, swept, moving_cloth)
        sim = Simulation(mesh, cfg, network)
        try:
            if moving_cloth:
                # 80 mm of relative travel vs. a 20 mm diameter, no hand motion.
                sim.state.velocity[:, 2] = .08 / cfg.dt
                x = sim.frame(1)
            else:
                sim.frame(1)
                assert sim.digits.report()["contact_ids"] == []
                x = sim.frame(2)
            assert sim.digits.report()["contact_ids"] == ([17] if swept else [])
            depth = x[:, 2].mean() - (0. if moving_cloth else -.04)
            if swept:
                assert depth <= -.01
            else:
                assert depth > .035
        finally:
            del sim
            gc.collect()


@pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Set NEDO_TEST_GPU=1 to use CUDA")
def test_new_yarn_edges_are_collidable_on_captured_graph(network):
    from nedo_cloth.runtime.engine import Simulation
    mesh, cfg = _sparse(True, True, False, tear=True)
    sim = Simulation(mesh, cfg, network)
    try:
        sim.frame(1)
        pointer = sim.digits.edges.data_ptr()
        top = sim.topology
        assert top._snap(np.array([0, 1])) == (2, True)
        sim._transfer(top.births)
        assert sim.digits.edges.data_ptr() == pointer
        np.testing.assert_array_equal(sim.digits.edges[:len(top.edges)].cpu(), top.edges)
        # Only the new right halves reach x = +35 mm. The left pieces must
        # not be dragged by the stale pre-split link.
        x = sim.frame(2)
        assert sim.digits.report()["contact_ids"] == [17]
        assert np.max(x[top.edges[-2:], 2].mean(axis=1)) < -.02
        assert np.min(x[top.edges[:2], 2]) > -.005
    finally:
        del sim
        gc.collect()


@pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Set NEDO_TEST_GPU=1 to use CUDA")
@pytest.mark.parametrize("offset", [0., .0015])
def test_rotating_tip_ccd_remains_active_with_edge_sweep_off(network, offset):
    from nedo_cloth.runtime.engine import Simulation
    mesh, cfg = _sparse(True, False, False)
    cfg = replace(cfg, finger_margin=.0001, radius=.0003)
    # Put the only near finger in a partial final broad-phase group. Both
    # end poses are clear of knot 0. The tip crosses it as the shaft rotates
    # by ~82 degrees; the far end travels much faster than the near end.
    mesh.fingers = np.repeat(mesh.fingers[:, 1:], 10, axis=1)
    tip = mesh.fingers[:, -1]
    origin = mesh.rest[0] + (0., 0., offset)
    tip[:, 2] = (.0006, 345, 0.)
    tip[0, :2] = origin + np.array([[-.011, 0., 0.], [-.090, 0., 0.]])
    tip[1:, :2] = origin + np.array([[.0011, 0., 0.], [-.010, .080, 0.]])
    mesh.prepare(cfg)
    sim = Simulation(mesh, cfg, network)
    try:
        x = sim.frame(1)
        report = sim.digits.report()
        assert not report["swept_edges"]
        if offset:
            assert not report["contact_ids"]
            np.testing.assert_allclose(x, mesh.rest, atol=1.e-6)
        else:
            assert report["contact_ids"] == [345]
            assert x[0, 0] - mesh.rest[0, 0] > .0019
    finally:
        del sim
        gc.collect()


@pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Set NEDO_TEST_GPU=1 to use CUDA")
def test_opposing_pads_stay_collidable_after_solver_moves_point(network):
    import torch
    import warp as wp
    from nedo.warp_utils import KernelLauncher, warp_stream
    from nedo_cloth.runtime.fingers import Fingers
    device = next(network.parameters()).device
    # Two adjacent capsules share each fingertip. At prediction both closest
    # segments belong to the lower finger. The yarn solver then moves the knot
    # into the other finger, before any new broad-phase search is performed.
    samples = np.zeros((2, 4, 3, 3), np.float32)
    samples[:, :, :2, 2] = np.array([-.011, -.011, .011, .011])[:, None]
    samples[:, 0::2, 0, 0] = -.025
    samples[:, 1::2, 1, 0] = .025
    samples[:, :, 2, 0] = .010
    samples[:, :, 2, 1] = [5, 5, 6, 6]
    cfg = Settings.preset("STOCKING", frames=2, substeps=1, finger_collision=True)
    digits = Fingers(SimpleNamespace(fingers=samples, rest=[0]), cfg, device)
    digits.reserve(1)
    solver = SimpleNamespace(_launcher=KernelLauncher(), pin_indices=[], fingers=[],
                             model=SimpleNamespace(pinned=torch.zeros(1, device=device, dtype=torch.bool)))
    packet = digits.controls(1)[0]
    x = torch.tensor([[0., 0., -.0005]], device=device)
    with wp.ScopedStream(warp_stream(device), sync_enter=False, sync_exit=False):
        digits.project(solver, x, packet, x.clone(), False)
        x[0, 2] = .002
        digits.project(solver, x, packet, None, True)
    assert digits.report()["contact_ids"] == [6]
    assert x[0, 2].item() == pytest.approx(.001 - cfg.finger_margin, abs=1.e-7)
