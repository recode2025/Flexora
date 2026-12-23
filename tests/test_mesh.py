"""Input rejection and conforming fracture-zone refinement."""
from dataclasses import replace

import numpy as np
import pytest

from nedo_cloth.runtime.fracture import Surface
from nedo_cloth.runtime.mesh import diamond_graph
from nedo_cloth.runtime.settings import Settings
from tests.fixtures import surface_sample
from tests.test_fracture import edge_set, seam


@pytest.mark.parametrize("level", [1, 2])
@pytest.mark.parametrize("local", [False, True])
def test_refinement_preserves_shape_winding_uv_seams_and_animation(level, local):
    cfg = Settings.preset("STOCKING")
    coarse = surface_sample(cfg, 12, 16)
    if not local:
        coarse.weak.fill(0)
    # Deliberately discontinuous UVs on shared vertices.
    coarse.uv[1::2] += 2.
    fine = replace(coarse)
    fine.prepare(replace(cfg, refine=level))
    assert len(fine.faces) > len(coarse.faces)
    if local:
        assert len(fine.faces) < len(coarse.faces) * 4**level
    else:
        assert len(fine.faces) == len(coarse.faces) * 4**level
    assert fine.faces.min() >= 0 and fine.faces.max() == len(fine.rest)-1
    tri = fine.source_tri
    np.testing.assert_allclose(fine.bary.sum(-1), 1.0)
    np.testing.assert_allclose(fine.uv, fine.bary @ coarse.uv[tri], atol=4e-7)
    np.testing.assert_allclose(fine.rest[fine.faces], fine.bary @ coarse.rest[coarse.faces][tri], atol=1e-7)
    np.testing.assert_allclose(fine.pins[0], fine.rest[fine.pin], atol=1e-7)
    assert fine.pins.shape == (cfg.frames, int(fine.pin.sum()), 3)

    def normals(m):
        a, b, c = m.rest[m.faces].transpose(1, 0, 2)
        return np.cross(b-a, c-a)

    prev, new = normals(coarse), normals(fine)
    assert (np.einsum("ij,ij->i", prev[tri], new) > 0).all()
    np.testing.assert_allclose(np.linalg.norm(prev, axis=1).sum(),
                               np.linalg.norm(new, axis=1).sum(), rtol=1e-6)
    edges, counts = edge_set(fine.faces)
    assert counts.max() == 2
    # A simply connected rectangle has Euler characteristic 1. Every boundary
    # half-edge must be on the outer frame, never along the transition band.
    assert len(fine.rest) - len(edges) + len(fine.faces) == 1
    boundary = fine.rest[edges[counts == 1]]
    assert np.all((np.isclose(abs(boundary[:, :, 0]), .15) |
                   np.isclose(abs(boundary[:, :, 1]), .20)))
    top = Surface(fine, cfg)
    assert top.strain(top.rest).max() < 3e-6


@pytest.mark.parametrize("name,value", [
    ("frames", 1), ("unit", 0), ("checks", 0), ("substeps", 0), ("fps", np.nan),
    ("seed", -1), ("limit", 0), ("refine", 3), ("iterations", 0), ("tear_ratio", 1),
    ("propagation", 1), ("ladders", 1.1), ("ladder_span", 0), ("fabric", "unknown")])
def test_reject_invalid_settings(name, value):
    with pytest.raises(ValueError):
        Settings(**{name: value})


def test_invalid_topology_and_motion_rejected_before_solve():
    cfg = Settings()
    sample = seam(cfg)

    def fail(message, **overrides):
        with pytest.raises(ValueError, match=message):
            replace(sample, **overrides).prepare(cfg)

    fail("pinned", pin=np.ones(4, bool))
    fail("Non-finite", weak=np.full(4, np.nan))
    fail("UVs", uv=np.zeros((4, 2)))
    fail("missing vertices", faces=np.array([[0, 1, 4]]))
    fail("Duplicate vertices", faces=np.array([[0, 0, 1]]))
    fail("Duplicate cloth", faces=np.array([[0, 1, 2], [0, 2, 1]]))
    fail("Zero-area", rest=sample.rest * 0)
    fail("unused", faces=sample.faces[:1], uv=sample.uv[:1])
    fail("Non-finite pin", pin=np.array([1, 0, 0, 0]), pins=np.full((1, 1, 3), np.nan, np.float32))
    fail("Invalid pin", pins=np.empty((6, 0, 3), np.float32))
    fail("Non-finite collider", body=np.full((1, 3, 3), np.inf, np.float32),
         body_faces=np.array([[0, 1, 2]]))
    bad = replace(sample, faces=np.array([[0, 1, 2], [1, 0, 3], [0, 1, 3]]))
    with pytest.raises(ValueError, match="Non-manifold"):
        Surface(bad, cfg)


def test_net_rejects_duplicate_or_zero_length_and_ignores_face_diagonals():
    cfg = Settings.preset("FISHNET")
    sample = surface_sample(cfg, 8, 10)
    with pytest.raises(ValueError, match="Duplicate fishnet"):
        replace(sample, edges=np.vstack([sample.edges, sample.edges[0, ::-1]])).prepare(cfg)
    damaged = sample.rest.copy()
    a, b = sample.edges[0]
    damaged[a] = damaged[b]
    with pytest.raises(ValueError, match="Zero-length"):
        replace(sample, rest=damaged).prepare(cfg)
    quad = replace(seam(Settings()), edges=np.array([[0, 2], [2, 1], [1, 3], [3, 0]]))
    quad.prepare(cfg)
    assert len(quad.edges) == 4 and not len(quad.faces)


def test_diamond_graph_has_one_knot_per_shared_edge():
    quads = np.array([[0, 1, 4, 3], [1, 2, 5, 4]], np.int32)
    parents, yarns = diamond_graph(quads.ravel(), np.array([4, 4], np.int32))
    assert parents.shape == (7, 2) and yarns.shape == (8, 2)
    assert len(np.unique(np.sort(yarns, axis=1), axis=0)) == 8
    shared = np.flatnonzero((parents == [1, 4]).all(axis=1))
    assert len(shared) == 1
    degree = np.bincount(yarns.ravel())
    assert degree[shared[0]] == 4 and (degree == 2).sum() == 6
    with pytest.raises(ValueError, match="流形"):
        diamond_graph(np.tile(quads[0], 3), np.array([4, 4, 4]))
    with pytest.raises(ValueError, match="带面"):
        diamond_graph(np.array([]), np.array([]))
