"""Check 3D filament PC2 files with an independent, ungrouped GPU BVH.

Run with the external worker Python. This is an offline whole-frame audit,
including every finite segment interior. Before a fracture, map future tip
IDs back to the original shared particle. The optional CCD audit uses roots
of the scalar triple product rather than the solver's advancement method.
"""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import sys

import numpy as np
import torch
import warp as wp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nedo.warp_utils import warp_stream  # noqa: E402
from nedo_cloth.runtime.cache import pc2_header  # noqa: E402


@wp.func
def _distance(p: wp.vec3d, q: wp.vec3d, a: wp.vec3d, b: wp.vec3d):
    u = q-p
    v = b-a
    r = p-a
    uu = wp.dot(u, u)
    vv = wp.dot(v, v)
    uv = wp.dot(u, v)
    du = wp.dot(u, r)
    dv = wp.dot(v, r)
    zero = wp.float64(0.)
    one = wp.float64(1.)
    eps = wp.float64(1.e-32)
    # Interior stationary point, or clamp one coordinate, then minimize
    # over the other. Degenerate edges reduce to point-edge distances.
    det = wp.dot(wp.cross(u, v), wp.cross(u, v))
    s = wp.clamp((uv*dv-vv*du)/wp.max(det, eps), zero, one)
    t = wp.clamp((dv+uv*s)/wp.max(vv, eps), zero, one)
    s = wp.clamp((uv*t-du)/wp.max(uu, eps), zero, one)
    return wp.length(r+u*s-v*t)


@wp.kernel(enable_backward=False)
def _boxes(x: wp.array[wp.vec3], edges: wp.array[wp.vec2i], r: float,
           lo: wp.array[wp.vec3], hi: wp.array[wp.vec3]):
    i = wp.tid()
    a = x[edges[i][0]]
    b = x[edges[i][1]]
    lo[i] = wp.min(a, b)-wp.vec3(r)
    hi[i] = wp.max(a, b)+wp.vec3(r)


@wp.kernel(enable_backward=False)
def _audit(x: wp.array[wp.vec3], edges: wp.array[wp.vec2i], diameter: float,
           tree: wp.uint64, lo: wp.array[wp.vec3], hi: wp.array[wp.vec3],
           counts: wp.array[int], maximum: wp.array[float]):
    i = wp.tid()
    u = edges[i][0]
    v = edges[i][1]
    p = wp.vec3d(x[u])
    q = wp.vec3d(x[v])
    query = wp.bvh_query_aabb(tree, lo[i], hi[i])
    j = int(0)
    while wp.bvh_query_next(query, j):
        if j <= i:
            continue
        c = edges[j][0]
        d = edges[j][1]
        if c == u or c == v or d == u or d == v:
            continue
        gap = _distance(p, q, wp.vec3d(x[c]), wp.vec3d(x[d]))
        if gap < wp.float64(diameter):
            depth = 1. - wp.float32(gap/wp.float64(diameter))
            wp.atomic_max(maximum, i, depth)
            wp.atomic_max(maximum, j, depth)
            wp.atomic_add(counts, 0, 1)
            if depth > .01:
                wp.atomic_add(counts, 1, 1)
            if depth > .05:
                wp.atomic_add(counts, 2, 1)
            if depth > .25:
                wp.atomic_add(counts, 3, 1)


@wp.kernel(enable_backward=False)
def _between(x: wp.array[wp.vec3], edges: wp.array[wp.vec2i],
             y: wp.array[wp.vec3], other: wp.array[wp.vec2i], diameter: float,
             tree: wp.uint64, lo: wp.array[wp.vec3], hi: wp.array[wp.vec3],
             counts: wp.array[int], maximum: wp.array[float]):
    i = wp.tid()
    p = wp.vec3d(x[edges[i][0]])
    q = wp.vec3d(x[edges[i][1]])
    query = wp.bvh_query_aabb(tree, lo[i], hi[i])
    j = int(0)
    while wp.bvh_query_next(query, j):
        gap = _distance(p, q, wp.vec3d(y[other[j][0]]), wp.vec3d(y[other[j][1]]))
        if gap < wp.float64(diameter*1.15):
            wp.atomic_add(counts, 0, 1)
        if gap < wp.float64(diameter):
            wp.atomic_max(maximum, 0, diameter-wp.float32(gap))
            wp.atomic_add(counts, 1, 1)


def check_group(directory):
    """Build one independent tree per cached garment. No endpoint
    exclusions apply across objects, even at future coincident tips.
    """
    wp.init()
    manifest = read(directory/"job.json")
    items = []
    clock = None
    if len(manifest["objects"]) < 2:
        raise ValueError("Joint audit requires at least two objects")
    for i in range(len(manifest["objects"])):
        folder = directory/f"object_{i:04d}"
        cfg = read(folder/"job.json")["settings"]
        frames = cfg["frames"]
        stamp = cfg["start"], frames, cfg["fps"], cfg["unit"]
        if clock is not None and clock != stamp:
            raise ValueError("Mismatched time or unit across garments")
        clock = stamp
        if not (folder/"fibers.pc2").is_file():
            raise ValueError(f"Joint audit requires exported filament geometry on every object: {folder}")
        with np.load(folder/"topology.npz", allow_pickle=False) as data:
            edges = torch.as_tensor(data["fiber_edges"], device="cuda")
            radius = float(data["fiber_radius"])*cfg["unit"]
            size = len(data["fiber_vertices"])
        if edges.min() < 0 or edges.max() >= size:
            raise ValueError("Invalid garment endpoint")
        x = torch.empty((size, 3), device="cuda")
        lo = x.new_empty((len(edges), 3))
        hi = torch.empty_like(lo)
        pos = np.memmap(folder/"fibers.pc2", dtype="<f4", mode="c", offset=32, shape=(frames, size, 3))
        items.append((pos, cfg["unit"], x, [wp.from_torch(x, wp.vec3), wp.from_torch(edges, wp.vec2i)],
                      radius, [wp.from_torch(lo, wp.vec3), wp.from_torch(hi, wp.vec3)]))
    counts = torch.zeros(2, dtype=torch.int32, device="cuda")
    maximum = torch.zeros(1, dtype=torch.float32, device="cuda")
    stats = [wp.from_torch(counts), wp.from_torch(maximum)]
    samples = []
    trees = {}
    with wp.ScopedStream(warp_stream(x.device), sync_enter=False, sync_exit=False):
        for frame in range(frames):
            for i, (data, unit, points, args, radius, boxes) in enumerate(items):
                points.copy_(torch.from_numpy(data[frame])).mul_(unit)
                wp.launch(_boxes, len(args[1]), inputs=[*args, 1.15*radius + 1.e-6, *boxes], device="cuda")
                if i:
                    if i not in trees:
                        trees[i] = wp.Bvh(*boxes, constructor="lbvh")
                    else:
                        trees[i].refit()
                    for j, (_, _, _, left, r, bounds) in enumerate(items[:i]):
                        counts.zero_()
                        maximum.zero_()
                        wp.launch(_between, len(left[1]), inputs=[
                            *left, *args, radius+r, trees[i].id, *bounds, *stats], device="cuda")
                        near, overlaps = counts.tolist()
                        samples.append(dict(frame=cfg["start"]+frame, objects=[j, i], within_15pct=near,
                                            overlaps=overlaps, max_mm=maximum.item()*1000))
    return dict(objects=manifest["objects"], frames=frames, samples=samples,
                overlaps=sum(s["overlaps"] for s in samples), max_mm=max(s["max_mm"] for s in samples),
                within_15pct=sum(s["within_15pct"] for s in samples))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def trace_plies(points, events, copies, base, lanes, start, unit):
    """Find a real staggered break, ordered by first failure then bond ID.

    Prefer an example where a single ply goes first and all others follow
    on the next cached frame. Measure the ends from the published PC2.
    """
    if len(copies) != len(events) or events.shape != (len(copies), 4):
        raise ValueError("Expected one pair of tips per failure")
    if not len(events):
        return None
    frame, step, bond, lane = events.T
    if (frame.min() < start or frame.max() >= start+len(points) or step.min() < 1
            or bond.min() < 0 or lane.min() < 0 or lane.max() >= lanes or (np.diff(frame) < 0).any()
            or ((np.diff(frame) == 0) & (np.diff(step) < 0)).any()
            or copies.min() < 0 or copies.max() >= base or not np.array_equal(copies % lanes, lane)
            or len(np.unique(events[:, 2:], axis=0)) != len(events)):
        raise ValueError("Invalid ply ID, tip, or failure time")
    # A material cross-section retains the original ring for every lane.
    order = np.lexsort((lane, bond))
    bonds, pos, count = np.unique(bond[order], return_index=True, return_counts=True)
    ring = copies[order]//lanes
    if ((np.diff(bond[order]) == 0) & (np.diff(ring) != 0)).any():
        raise ValueError("Disjoint material origins for plies at one break")
    full = count == lanes
    if not np.any(full):
        return None
    rows = order[pos[full, None] + np.arange(lanes)]
    times = frame[rows]
    onset, final = times.min(1), times.max(1)
    valid = (onset > start) & (final > onset)
    if not valid.any():
        return None
    first_count = (times == onset[:, None]).sum(1)
    pick = np.lexsort((bonds[full], onset, final-onset, first_count, ~valid))[0]
    ids = rows[pick]
    frames = np.array([onset[pick]-1, onset[pick], final[pick]], dtype=np.int32)
    left = points[frames[:, None]-start, copies[ids]].astype(np.float64)
    right = points[frames[:, None]-start, base+ids].astype(np.float64)
    gaps = np.linalg.norm(left-right, axis=2) * (unit*1000.)
    if (gaps[frames[:, None] < frame[ids]] != 0.).any():
        raise ValueError("A ply opened before its failure")
    return dict(bond=int(bonds[full][pick]), frames=frames.tolist(),
                break_frames=frame[ids].tolist(), gaps_mm=gaps.round(6).tolist())


def check(folder):
    wp.init()
    cfg = read(folder/"job.json")["settings"]
    result = read(folder/"result.json")
    with np.load(folder/"topology.npz", allow_pickle=False) as data:
        edges = data["fiber_edges"]
        separate = "fiber_particle_base" in data
        base = int(data["fiber_particle_base" if separate else "fiber_base"])
        events = data["fiber_births"] if separate else None
        copies = data["fiber_copies"]
        r = float(data["fiber_radius"])
    lanes = cfg["fiber_count"]
    stride = 1 if separate else lanes
    size = (base+len(copies))*stride
    if size != result["fiber_collision"]["particles"] or len(edges) != result["fiber_collision"]["segments"]:
        raise ValueError("Unexpected cache dimensions")
    frames = result["frames"]
    start = result["start"]
    path = folder/"fibers.pc2"
    with path.open("rb") as stream:
        if stream.read(32) != pc2_header(size, frames) or path.stat().st_size != 32+size*12*frames:
            raise ValueError("Invalid PC2 size or header")
    points = np.memmap(path, dtype="<f4", mode="c", offset=32, shape=(frames, size, 3))
    born = np.zeros(frames, np.int32)
    trace = None
    if separate:
        if (np.diff(events[:, 0]) < 0).any() or len(events) != result["fiber_collision"]["broken_plies"]:
            raise ValueError("Invalid ply event order or count")
        trace = trace_plies(points, events, copies, base, lanes, start, cfg["unit"])
        np.add.at(born, events[:, 0]-start, 1)
    else:
        for event in result["events"]:
            born[event["frame"]-start] += event["new_vertices"]//2
    if born.sum() != len(copies):
        raise ValueError("Unexpected split count")
    # Use world metres. Add a conservative broad-phase pad for float32
    # box rounding, but compare the actual unpadded radius in float64.
    r *= cfg["unit"]
    x = torch.empty((size, 3), device="cuda", dtype=torch.float32)
    lo = x.new_empty((len(edges), 3))
    hi = torch.empty_like(lo)
    live = torch.empty_like(torch.from_numpy(edges), device=x.device)
    maximum = x.new_zeros(len(edges))
    counts = live.new_zeros(4)
    report = []
    tree = None
    all_ids = np.arange(size, dtype=np.int32).reshape(-1, stride)
    with wp.ScopedStream(warp_stream(x.device), sync_enter=False, sync_exit=False):
        args = [wp.from_torch(x, wp.vec3), wp.from_torch(live, wp.vec2i)]
        boxes = [wp.from_torch(lo, wp.vec3), wp.from_torch(hi, wp.vec3)]
        stats = [wp.from_torch(counts), wp.from_torch(maximum)]
        for i, n in enumerate(born.cumsum()):
            if not np.isfinite(points[i]).all():
                raise ValueError(f"Invalid sample at frame {start+i}")
            if not i or born[i]:
                ids = all_ids.copy()
                ids[base+n:] = all_ids[copies[n:]]
                live.copy_(torch.from_numpy(ids.ravel()[edges]))
            if not np.array_equal(points[i, (base+n)*stride:], points[i, all_ids[copies[n:]].ravel()]):
                raise ValueError(f"Open future tear at frame {start+i}")
            x.copy_(torch.from_numpy(points[i])).mul_(cfg["unit"])
            counts.zero_()
            maximum.zero_()
            wp.launch(_boxes, len(edges), inputs=[*args, r + 1.e-6, *boxes], device="cuda")
            if tree is None:
                tree = wp.Bvh(*boxes, constructor="lbvh")
            else:
                tree.refit()
            wp.launch(_audit, len(edges), inputs=[*args, 2.*r, tree.id, *boxes, *stats], device="cuda")
            k, small, medium, severe = counts.tolist()
            depth = maximum.cpu().numpy()
            report.append(dict(frame=start+i, pairs=k, over_1pct=small, over_5pct=medium, over_25pct=severe,
                               affected_segments=int(np.count_nonzero(depth)),
                               max_mm=float(depth.max())*2000*r,
                               max_fraction=float(depth.max()),
                               mean_fraction=float(depth.mean(dtype=np.float64))))
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return dict(fabric=cfg["fabric"], take=folder.name, sha256=digest, lanes=lanes, ply_trace=trace,
                radius_mm=1000*r, segments=len(edges), frames=frames,
                mean_fraction=float(np.mean([f["mean_fraction"] for f in report])),
                max_mm=max(f["max_mm"] for f in report), max_fraction=max(f["max_fraction"] for f in report),
                segment_frames_overlapping=sum(f["affected_segments"] for f in report),
                pairs_over_1pct=sum(f["over_1pct"] for f in report),
                pairs_over_5pct=sum(f["over_5pct"] for f in report),
                pairs_over_25pct=sum(f["over_25pct"] for f in report), samples=report)


def intersections(x0, x1):
    """A crossing requires coplanarity. Volume under linear motion is cubic."""
    times = np.array([0., 1./3, 2./3, 1.])
    vertices = x0[..., None] + (x1 - x0)[..., None]*times
    volume = np.linalg.det((vertices[:, 1:]-vertices[:, :1]).transpose(0, 3, 1, 2))
    coefficients = np.linalg.solve(np.vander(times), volume.T).T
    total = 0
    for i, coeff in enumerate(coefficients):
        for t in np.roots(coeff):
            if abs(t.imag) < 1.e-8 and 0. <= t.real <= 1.:
                a, b, c, d = x0[i] + t.real*(x1[i]-x0[i])
                u, v = np.linalg.lstsq(np.stack((b-a, c-d), 1), c-a, rcond=None)[0]
                if 0 <= u <= 1 and 0 <= v <= 1:
                    total += 1
                    break
    return total


def _separation(x):
    """Independent double-precision distance for generating clear endpoints."""
    a, b, c, d = x.transpose(1, 0, 2)

    def dot(s, t):
        return np.sum(s*t, axis=1)

    def projected(p, u, v):
        t = np.clip(dot(p-u, v-u)/dot(v-u, v-u), 0., 1.)
        return np.linalg.norm(p-u-(v-u)*t[:, None], axis=1)

    axis = np.cross(b-a, d-c)
    det = np.maximum(dot(axis, axis), 1.e-35)
    s = dot(np.cross(c-a, d-c), axis)/det
    t = dot(np.cross(c-a, b-a), axis)/det
    interior = (s >= 0.) & (s <= 1.) & (t >= 0.) & (t <= 1.)
    return np.minimum.reduce((projected(a, c, d), projected(b, c, d), projected(c, a, b), projected(d, a, b),
                              np.where(interior, abs(dot(c-a, axis))/np.sqrt(det), np.inf)))


def _turning_pairs(rng, cases, close):
    """All four endpoints rotate and translate independently. At the
    crossing both barycentric coordinates are known. Limit the starting
    clearance for close turns where the closest material pair changes.
    """
    size = cases*(48 if close else 3)
    angle = rng.uniform(-1.4, 1.4, size)
    u = np.eye(3)[None, 0]*rng.uniform(.003, .014, (size, 1))
    v = np.stack((np.sin(angle), np.cos(angle), np.zeros_like(angle)), 1)*rng.uniform(.003, .014, (size, 1))
    s, t = rng.uniform(.05, .95, (2, size, 1))
    p = np.stack((-s*u, (1.-s)*u, -t*v, (1.-t)*v), axis=1)
    dp = rng.uniform(-.010, .010, (size, 4, 3))
    tau = rng.uniform(.04, .96, (size, 1, 1))
    a = p+tau*dp
    b = p-(1.-tau)*dp
    start = _separation(a)
    selected = (start > .000405) & (_separation(b) > .00041)
    # A tangency in the generated paths can disappear when the four
    # endpoints are rounded to float32. Require a transverse crossing.
    va = dp[:, 0, 2] + s[:, 0]*(dp[:, 1, 2]-dp[:, 0, 2])
    vb = dp[:, 2, 2] + t[:, 0]*(dp[:, 3, 2]-dp[:, 2, 2])
    selected &= abs(va-vb) > .0008
    if close:
        selected &= start < .000555
    idx = np.flatnonzero(selected)[:cases]
    if len(idx) != cases:
        raise RuntimeError("Too few well-separated turning pairs")
    grid = np.arange(cases)
    centers = (np.stack((grid % 16, grid//16 % 16, grid//256), 1)-7.5)*.055
    return a[idx]+centers[:, None], b[idx]+centers[:, None], rng.uniform(.25, 2., 4*cases)


def sweep(name, cases=4096):
    """Construct disjoint pairs with a known common interior point at t."""
    from nedo_cloth.runtime.filament_contact import FilamentContacts

    def tensor(values, dtype=torch.float32):
        return torch.as_tensor(np.ascontiguousarray(values), dtype=dtype, device="cuda")

    rng = np.random.default_rng(42)
    if name in ("turning", "near_contact"):
        before, after, inv = _turning_pairs(rng, cases, name == "near_contact")
    else:
        centers = np.zeros((cases, 3))
        centers[:, 0] = np.arange(cases) % 64 * .09
        centers[:, 1] = np.arange(cases) // 64 * .09
        lengths = rng.uniform(.005, .015, (cases, 2))
        angles = name in ("oblique", "rotating")
        theta = rng.uniform(.02, 3.12, cases) if angles else np.full(cases, np.pi/2)
        u = np.tile([1., 0., 0.], (cases, 1))*lengths[:, 0, None]
        v = np.stack((np.cos(theta), np.sin(theta), np.zeros_like(theta)), 1)*lengths[:, 1, None]
        st = rng.uniform(.08, .92, (cases, 2)) if name != "normal" else np.full((cases, 2), .5)
        p = np.stack((centers-st[:, :1]*u, centers+(1-st[:, :1])*u,
                      centers-st[:, 1:]*v, centers+(1-st[:, 1:])*v), 1)
        travel = rng.uniform(.01, .04, cases)
        dp = np.zeros_like(p)
        dp[:, :2, 2] = travel[:, None]
        if name != "normal":
            dp[:, :2, :2] = rng.uniform(-.01, .01, (cases, 1, 2))
        if name == "rotating":
            dp[:, :2] += rng.uniform(-.0015, .0015, (cases, 2, 3))
            dp[:, 2:] += rng.uniform(-.0015, .0015, (cases, 2, 3))
        tau = rng.uniform(.2, .8, (cases, 1, 1))
        before = p+tau*dp
        after = p-(1.-tau)*dp
        inv = np.tile([1., 1., 0., 0.], cases)
    x0 = tensor(before.reshape(-1, 3))
    x = tensor(after.reshape(-1, 3))
    edges = tensor(np.arange(cases*4).reshape(-1, 2), torch.int32)
    weights = tensor(inv)
    solver = FilamentContacts(x0, edges, tensor(np.arange(2*cases), torch.int32),
                              weights, 1, .0002, .1, graph=True)
    prev = x0.cpu().numpy().reshape(-1, 4, 3).astype(float)
    free = x.cpu().numpy().reshape(-1, 4, 3).astype(float)
    solver.solve(x, x0, len(x), 3)
    new = x.cpu().numpy().reshape(-1, 4, 3).astype(float)
    return dict(case=name, pairs=cases, uncorrected=intersections(prev, free),
                detected=solver.report()["swept"], remaining=intersections(prev, new),
                overlapping_endpoints=int(np.count_nonzero(_separation(new) < .0004)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sweeps", action="store_true")
    parser.add_argument("--strict", action="store_true", help="Also fail on any overlapping cache segment")
    args = parser.parse_args()
    wp.init()
    results = []
    groups = []
    for path in sorted(args.directory.rglob("job.json")):
        if "objects" in read(path):
            record = check_group(path.parent)
            print({k: v for k, v in record.items() if k != "samples"}, flush=True)
            groups.append(record)
    for file in sorted(args.directory.rglob("fibers.pc2")):
        if read(file.with_name("result.json")).get("fiber_collision"):
            record = check(file.parent)
            print({k: v for k, v in record.items() if k != "samples"}, flush=True)
            results.append(record)
    if not results:
        parser.error("Expected at least one spatial filament cache")
    tests = []
    if args.sweeps:
        for kind in ("normal", "translating", "oblique", "rotating", "turning", "near_contact"):
            tests.append(sweep(kind))
            print(tests[-1], flush=True)
    data = dict(metric="Whole-frame 3D segment distances in float64. Shared endpoints excluded. "
                       "Fractions are relative to diameter. Mean uses maximum depth per segment including zeros.",
                device=torch.cuda.get_device_name(), caches=results, sweeps=tests, groups=groups)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")
    if args.strict and (any(item["segment_frames_overlapping"] for item in results)
                        or any(item["overlaps"] for item in groups)):
        raise SystemExit("Overlapping full-frame filament segments")
    if any(item["uncorrected"] != item["pairs"] or item["detected"] != item["pairs"]
           or item["remaining"] or item["overlapping_endpoints"] for item in tests):
        raise SystemExit("CCD validation failed")


if __name__ == "__main__":
    main()
