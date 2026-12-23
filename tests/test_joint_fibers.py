"""World-space contacts between distinct Blender garment simulations."""
from dataclasses import replace
import gc
import json
import os
from pathlib import Path

import numpy as np
import pytest

from nedo_cloth.runtime.settings import Settings
from tests.fixtures import surface_sample

pytestmark = pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Requires CUDA")


@pytest.fixture(scope="module")
def network():
    os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
    from nedo_cloth.runtime.engine import load_network
    return load_network(Path(__file__).resolve().parents[1])


def layer(stitch, count, graph=True):
    return Settings.preset("STOCKING" if stitch else "FISHNET", stitch=stitch, microfibers=True,
                           fiber_collision=True, fiber_geometry=True, fiber_count=count,
                           fiber_breaks=True, fiber_twist=4., graph=graph, frames=6, gravity=0.,
                           radius=.0004 if stitch else .00075, substeps=3, iterations=4, limit=4)


def inputs(tmp_path, a, b):
    samples = []
    for i, cfg in enumerate((a, b)):
        mesh = surface_sample(cfg, 6, 8)
        # Two initially separate sheets are pulled together, undergoing
        # real interior contact, tearing and transfer through the pins.
        shift = 1 if i else -1
        mesh.rest[:, 2] += shift*.0012
        mesh.pins[:, :, 2] += np.linspace(.0012, -.0010, cfg.frames)[:, None]*shift
        folder = tmp_path/str(i)
        folder.mkdir(exist_ok=True)
        samples.append((mesh, cfg, folder))
    return samples


def test_incompatible_time_or_contact_rejected(tmp_path, network):
    from nedo_cloth.runtime.engine import make_scene
    a = layer(True, 3)
    for b in (replace(a, checks=1), replace(a, unit=.01),
              replace(a, fiber_collision=False, fiber_breaks=False)):
        with pytest.raises(ValueError, match="联合"):
            make_scene(inputs(tmp_path, a, b), network)


@pytest.mark.parametrize("graph,n,m", [(False, 3, 4), (True, 4, 4), (True, 2, 6)])
def test_group_bake_crosses_and_replays(tmp_path, network, graph, n, m):
    from nedo_cloth.runtime.engine import run_group
    a, b = layer(True, n, graph), layer(False, m, graph)
    def bake():
        collection = inputs(tmp_path, a, b)
        results = run_group(collection, network, lambda *_: None)
        first, second = [r["fiber_collision"] for r in results]
        assert first["objects"] == second["objects"] == 2
        assert first["radius_mm"] != second["radius_mm"]
        assert first["cross_object_contacts"] == second["cross_object_contacts"] > 0
        assert first["cross_object_contacts"] <= first["cross_segment"]
        payload = []
        for (_, _, folder), record in zip(collection, results):
            detail = record["fiber_collision"]
            with np.load(folder/"topology.npz") as data:
                assert data["fiber_edges"].max() < detail["particles"]
                assert len(data["fiber_vertices"]) == detail["particles"]
            payload.append(((folder/"cloth.pc2").read_bytes(), (folder/"fibers.pc2").read_bytes(),
                            json.dumps(record["events"])))
        gc.collect()
        return payload
    expected = bake()
    assert bake() == expected


def test_three_layers_indirect_contact_with_hidden_middle_cache(tmp_path, network):
    from nedo_cloth.runtime.engine import run_group
    # Different counts force leaf width one. The middle garment is
    # unbreakable and exports only its carrier, but remains a participant.
    layers = [layer(False, 2), replace(layer(True, 3), fiber_breaks=False,
                                        tearing=False, fiber_geometry=False), layer(False, 5)]
    groups = []
    for i, cfg in enumerate(layers):
        mesh = surface_sample(cfg, 6, 8)
        mesh.rest[:, 2] += (i-1)*.0020
        mesh.pins[:, :, 2] += (i-1)*np.linspace(.0020, -.001, cfg.frames)[:, None]
        out = tmp_path / str(i)
        out.mkdir()
        groups.append((mesh, cfg, out))
    data = run_group(groups, network, lambda *_: None)
    for i, report in enumerate(data):
        stats = report["fiber_collision"]
        assert stats["objects"] == 3 and stats["cross_object_contacts"] > 0
        assert stats["cross_object_contacts"] == data[0]["fiber_collision"]["cross_object_contacts"]
        assert (groups[i][2]/"fibers.pc2").exists() == (i != 1)
        assert (groups[i][2]/"cloth.pc2").is_file()
    assert data[1]["cuts"] == data[1]["fiber_collision"]["broken_plies"] == 0


@pytest.mark.parametrize("graph", [False, True])
def test_high_speed_dissimilar_moving_objects_conserve_momentum(graph):
    import torch
    import warp as wp
    from nedo_cloth.runtime.filament_contact import FilamentContacts
    wp.init()
    old = torch.tensor([[-.012, 0, .020], [.012, 0, .020],
                        [0, -.015, 0], [0, .015, 0]], device="cuda")
    links = torch.tensor([[0, 1], [2, 3]], dtype=torch.int32, device="cuda")
    owners = torch.arange(2, dtype=torch.int32, device="cuda")
    # Different radii, friction and 1:4 masses. Only the interiors meet.
    profiles = old.new_tensor([[.00021, .25, 0, .0004], [.00059, .75, 1, .001]])
    solver = FilamentContacts(old, links, owners, old.new_tensor([1, 1, .25, .25]), 1,
                              .00059, 1., graph=graph, profiles=profiles)
    x = old.clone()
    x[:2, 2] = -.012
    x[2:, 2] = .008
    free = x.clone()
    solver.solve(x, old, 4, 3)
    record = solver.report()
    assert record["cross_object_contacts"] == record["swept"] == record["contacts"] == 1
    gap = float(x[:2, 2].min()-x[2:, 2].max())
    assert gap == pytest.approx(1.08*(.00021+.00059), abs=1e-7)
    change = x-free
    assert torch.norm(change[:2].sum(0)+4.*change[2:].sum(0)) < 2.e-7
    # Move the whole scene without changing relative position.
    x.copy_(old+.25)
    free.copy_(x)
    solver.solve(x, old, 4, 3)
    assert torch.equal(x, free) and solver.report()["cross_object_contacts"] == 1
