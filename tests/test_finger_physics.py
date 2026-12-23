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
        assert sim.digits.report() == dict(capsules=2, digits=2, contact_ids=[17])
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
