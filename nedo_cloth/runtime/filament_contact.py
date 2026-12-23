"""Continuous 3D edge contacts for independent filament particles.

One BVH leaf encloses a short *section* (two adjacent cross sections, all
lanes). Bounds use actual deformed particle paths. The grouping only reduces
tree storage: all lane combinations within and across leaves are eligible.
"""
from functools import lru_cache
import math

import torch
import warp as wp

from nedo.warp_utils import KernelLauncher, warp_stream


@wp.func
def _gap_time(start: float, end: float):
    if end > 0.0:
        return 2.0
    return wp.max(start, 0.0) / wp.max(start - end, 1.e-15)


@wp.func
def _normal(delta: wp.vec3, u: wp.vec3, v: wp.vec3, before: wp.vec3):
    # Non-zero even if the input starts with identical collinear segments.
    if wp.length(delta) > 1.e-9:
        return wp.normalize(delta)
    if wp.length(before) > 1.e-9:
        return wp.normalize(before)
    n = wp.cross(u, v)
    if wp.length(n) > 1.e-14:
        return wp.normalize(n)
    t = wp.normalize(u + v)
    if wp.length(t) < 0.5:
        t = wp.normalize(u - v)
    if wp.length(t) < 0.5:
        return wp.vec3(0., 0., 1.)
    axis = wp.vec3(1., 0., 0.)
    if wp.abs(t[0]) > 0.75:
        axis = wp.vec3(0., 1., 0.)
    return wp.normalize(wp.cross(t, axis))


@wp.func
def _support(p: wp.vec3, q: wp.vec3, b: wp.vec3, n: wp.vec3):
    return wp.min(wp.dot(p, n), wp.dot(q, n)) - wp.max(0.0, wp.dot(b, n))


@wp.func
def _collision(p0: wp.vec3, q0: wp.vec3, a0: wp.vec3, b0: wp.vec3,
               p: wp.vec3, q: wp.vec3, a: wp.vec3, b: wp.vec3,
               radius: float, sweep: bool, defer: bool):
    # Return normal * penetration (metres), the two barycentric coordinates
    # and an indicator for a crossing that an end-only test would miss.
    nearest = wp.closest_point_edge_edge(p-a, q-a, wp.vec3(0.), b-a, 1.e-18)
    s = nearest[0]
    t = nearest[1]
    gap = nearest[2] - radius
    if not sweep and gap >= 0.:
        return wp.vec3(0.), wp.vec2(s, t), int(0), gap
    d = wp.lerp(p-a, q-a, s) - t*(b-a)
    prior = wp.lerp(p0-a0, q0-a0, s) - t*(b0-a0)
    n = _normal(d, q-p, b-a, prior)
    push = wp.max(-gap, 0.0)
    fast = int(0)
    # A plane that separates both pairs of endpoint intervals at both
    # times separates their entire linear sweep, including rotating rods.
    if sweep:
        start = _support(p0-a0, q0-a0, b0-a0, n)
        if start <= 0.0 or (gap > 0.0 and start < radius):
            # Every material-point displacement lies in the convex
            # hull of four relative endpoint displacements. A pair
            # already in contact with too little motion to switch sides
            # needs only its static impulse, even at a tiny residual gap.
            dp = p-p0
            dq = q-q0
            da = a-a0
            db = b-b0
            speed2 = wp.max(wp.max(wp.length_sq(dp-da), wp.length_sq(dp-db)),
                            wp.max(wp.length_sq(dq-da), wp.length_sq(dq-db)))
            clear = gap if gap > 0.0 else nearest[2]
            if speed2 <= clear*clear:
                return n * push, wp.vec2(s, t), fast, gap
            if defer:
                # Send only pairs which require conservative advancement
                # to the slower kernel. Neighbouring CUDA lanes need not
                # wait through the whole root search.
                return wp.vec3(0.), wp.vec2(s, t), int(-1), gap
            # Use relative coordinates. A large translation of the whole
            # garment must not degrade small filament gap estimates.
            time = float(0.0)
            tolerance = wp.max(2.e-8, radius * 1.e-4)
            threshold = radius
            for step in range(32):
                low = wp.lerp(p0-a0, p-a, time)
                h = wp.lerp(q0-a0, q-a, time)
                v = wp.lerp(b0-a0, b-a, time)
                pair = wp.closest_point_edge_edge(low, h, wp.vec3(0.), v, 1.e-18)
                delta = wp.lerp(low, h, pair[0]) - pair[1] * v
                if pair[2] < 1.e-9:
                    # Coincident cut tips have no preferred incoming side.
                    # If already separating, leave them free to open.
                    if time > 0.0:
                        fast = 1
                        s = pair[0]
                        t = pair[1]
                    break
                axis = delta / pair[2]
                if threshold > 0.0 and (pair[2] <= radius + tolerance or step == 31):
                    new_gap = wp.lerp(p-a, q-a, pair[0]) - pair[1]*(b-a)
                    depth = radius - wp.dot(new_gap, axis)
                    if depth > push:
                        push = depth
                        n = axis
                        s = pair[0]
                        t = pair[1]
                        fast = int(wp.dot(new_gap, axis) <= 0.0)
                    if fast != 0 or start > 0.0:
                        break
                    # During a tight turn the first touching points can
                    # separate while a different part of the two edges
                    # passes through. Continue to the axes, unless a
                    # separating plane certifies the rest of the sweep.
                    threshold = 0.0
                if threshold == 0.0 and (pair[2] <= 0.005*radius or step == 31
                                         or _support(low, h, v, axis) <= 0.0):
                    # At a vanishing gap rounding can flip the normal.
                    # Never advance along a plane which no longer
                    # separates the current endpoints.
                    fast = 1
                    s = pair[0]
                    t = pair[1]
                    break
                # Each endpoint gap varies linearly. Their minimum time
                # to zero is conservative for any changing closest pair.
                f = wp.min(_gap_time(wp.dot(low, axis)-threshold, wp.dot(p-a, axis)-threshold),
                           _gap_time(wp.dot(h, axis)-threshold, wp.dot(q-a, axis)-threshold))
                f = wp.min(f, wp.min(_gap_time(wp.dot(low-v, axis)-threshold, wp.dot(p-b, axis)-threshold),
                                     _gap_time(wp.dot(h-v, axis)-threshold, wp.dot(q-b, axis)-threshold)))
                if f > 1.0:
                    break
                time += (1.0-time)*wp.max(f, 1.e-7)
    if fast > 0:
        # A point impulse can pivot the far tip through the other rod.
        # Keep their full projected intervals ordered. If the contact
        # axis turned too far, use the last known separating direction.
        if _support(p0-a0, q0-a0, b0-a0, n) <= 0.0:
            old = wp.closest_point_edge_edge(p0-a0, q0-a0, wp.vec3(0.), b0-a0, 1.e-18)
            off = wp.lerp(p0-a0, q0-a0, old[0]) - old[1]*(b0-a0)
            if wp.length(off) > 1.e-9:
                n = wp.normalize(off)
        push = wp.max(0.0, radius - _support(p-a, q-a, b-a, n))
    return n * push, wp.vec2(s, t), fast, gap


@wp.func
def _friction(normal_push: wp.vec3, motion: wp.vec3, mu: float):
    if mu == 0.0:
        return normal_push
    # Position-level Coulomb impulses. Stick while the impulse can stop
    # the complete relative tangential displacement, then slide.
    n = wp.normalize(normal_push)
    tangent = motion - n * wp.dot(motion, n)
    limit = mu * wp.length(normal_push)
    length = wp.length(tangent)
    if length > limit:
        tangent *= 0.8 * limit / wp.max(length, 1.e-16)
    return normal_push - tangent


# Integer sums give the same projection for every BVH visitation order.
# Resolution of the weighted numerator is 2^-58 m^2. Bound the influence
# of gross impacts in the average, not their separation distance.
_WEIGHT = wp.constant(1099511627776.0)
_WEIGHTED = wp.constant(288230376151711744.0)


@wp.func
def _accum(result: wp.array[wp.vec4l], idx: int, scale: float, delta: wp.vec3):
    if wp.abs(scale) > 0.0:
        d = scale * delta
        weight = wp.min(wp.length(d), .01)
        numerator = d * (weight * _WEIGHTED)
        wp.atomic_add(result, idx, wp.vec4l(wp.int64(numerator[0]), wp.int64(numerator[1]),
                                           wp.int64(numerator[2]), wp.int64(weight*_WEIGHT)))


@wp.kernel(enable_backward=False)
def _bounds(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], links: wp.array[wp.vec2i],
            n: int, r: float, lo: wp.array[wp.vec3], hi: wp.array[wp.vec3],
            all_pairs: bool, dirty: wp.array[int], changed: wp.array[int],
            motion: wp.array2d[wp.vec3], swept: bool, profiles: wp.array[wp.vec4], margin: float, state: wp.array[int]):
    i = wp.tid()
    if profiles.shape[0] > 0:
        r = 1.08*profiles[i][0]+margin*.5
    u = links[i*n][0]
    v = links[i*n][1]
    lower = x[u]
    upper = lower
    low0 = prev[u]
    high0 = low0
    moved = int(all_pairs or state[2] != 0)
    for j in range(n):
        u = links[i*n+j][0]
        v = links[i*n+j][1]
        moved = wp.max(moved, wp.max(dirty[u], dirty[v]))
        a = wp.min(x[u], x[v])
        b = wp.max(x[u], x[v])
        lower = wp.min(lower, a)
        upper = wp.max(upper, b)
        if swept:
            low0 = wp.min(low0, wp.min(prev[u], prev[v]))
            high0 = wp.max(high0, wp.max(prev[u], prev[v]))
    changed[i] = moved
    if swept:
        motion[0, i] = low0 - wp.vec3(r)
        motion[1, i] = high0 + wp.vec3(r)
        motion[2, i] = lower - wp.vec3(r)
        motion[3, i] = upper + wp.vec3(r)
        lower = wp.min(lower, low0)
        upper = wp.max(upper, high0)
    lo[i] = lower - wp.vec3(r)
    hi[i] = upper + wp.vec3(r)


# Reserve adjacent queue slots once for all currently emitting lanes.
# The queue order is deliberately irrelevant to the integer projections.
@wp.func_native(r"""
#if defined(__CUDA_ARCH__)
    unsigned mask = __activemask();
    int leader = __ffs(mask) - 1;
    int lane = threadIdx.x & 31;
    int base = 0;
    if (lane == leader)
        base = atomicAdd(count.data + index, __popc(mask));
    return __shfl_sync(mask, base, leader) + __popc(mask & ((1u << lane)-1u));
#else
    return wp::atomic_add(count, index, 1);
#endif
""")
def _slot(count: wp.array[wp.int32], index: wp.int32) -> wp.int32: ...


@wp.kernel(enable_backward=False)
def _sections(lo: wp.array[wp.vec3], hi: wp.array[wp.vec3], tree: wp.uint64,
              pairs: wp.array[wp.vec2i], count: wp.array[int], changed: wp.array[int],
              motion: wp.array2d[wp.vec3], swept: bool):
    e = wp.tid()
    if changed[e] == 0:
        return
    query = wp.bvh_query_aabb(tree, lo[e], hi[e])
    f = int(0)
    while wp.bvh_query_next(query, f):
        if f >= e or changed[f] == 0:
            if swept:
                # Reject a whole pair of co-moving sections when a common
                # coordinate axis separates them throughout the sweep.
                positive = wp.min(motion[0, e]-motion[1, f], motion[2, e]-motion[3, f])
                negative = wp.min(motion[0, f]-motion[1, e], motion[2, f]-motion[3, e])
                gap = wp.max(positive, negative)
                if wp.max(gap[0], wp.max(gap[1], gap[2])) > 0.0:
                    continue
            slot = _slot(count, 5)
            if slot >= pairs.shape[0]:
                wp.atomic_max(count, 6, 1)
                break
            pairs[slot] = wp.vec2i(wp.min(e, f), wp.max(e, f))


@wp.func
def _apply(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], links: wp.array[wp.vec2i],
           inv: wp.array[float], n: int, left: int, right: int,
           delta: wp.vec3, uv: wp.vec2, mu: float, barrier: bool, pushes: wp.array[wp.vec4l]):
    e = links[left]
    f = links[right]
    u = e[0]
    v = e[1]
    c = f[0]
    d = f[1]
    t = uv[0]
    s = uv[1]
    w0 = inv[e[0]] * (1.0-t)
    w1 = inv[e[1]] * t
    w2 = inv[f[0]] * (1.0-s)
    w3 = inv[f[1]] * s
    denom = (1.0-t)*w0 + t*w1 + (1.0-s)*w2 + s*w3
    if denom > 1.e-16:
        relative = wp.lerp(x[u]-prev[u], x[v]-prev[v], t) - wp.lerp(x[c]-prev[c], x[d]-prev[d], s)
        if barrier:
            # Split the gap by inverse total mass. Only project endpoints
            # on the wrong side, leaving the rest of a rotating rod free.
            ma = inv[e[0]]*inv[e[1]] / wp.max(1.e-16, inv[e[0]]+inv[e[1]])
            mb = inv[f[0]]*inv[f[1]] / wp.max(1.e-16, inv[f[0]]+inv[f[1]])
            if ma + mb > 1.e-16:
                nrm = wp.normalize(delta)
                da = wp.dot(x[u] - x[v], nrm)
                db = wp.dot(x[c] - x[d], nrm)
                depth = wp.length(delta)
                left_depth = depth*ma/(ma+mb)
                right_depth = depth*mb/(ma+mb)
                shift = _friction(delta, relative, mu) / depth
                _accum(pushes, u, wp.max(0., left_depth-wp.max(da, 0.)), shift)
                _accum(pushes, v, wp.max(0., left_depth+wp.min(da, 0.)), shift)
                _accum(pushes, c, -wp.max(0., right_depth+wp.min(db, 0.)), shift)
                _accum(pushes, d, -wp.max(0., right_depth-wp.max(db, 0.)), shift)
                return
        # Limit leverage on the free end of an almost pinned contact.
        scale = wp.max(denom, 0.04 * wp.max(wp.max(w0, w1), wp.max(w2, w3)))
        impulse = _friction(delta, relative, mu) / scale
        _accum(pushes, u, w0, impulse)
        _accum(pushes, v, w1, impulse)
        _accum(pushes, c, -w2, impulse)
        _accum(pushes, d, -w3, impulse)


@wp.func
def _pair(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], links: wp.array[wp.vec2i],
            owners: wp.array[int], inv: wp.array[float], e: int, f: int, lane: int, j: int, store: bool,
            n: int, diameter: float, mu: float, profiles: wp.array[wp.vec4], margin: float, sweep: bool, collect: bool,
            count: wp.array[int], active: wp.array[wp.vec2i], planes: wp.array[wp.vec3],
            coords: wp.array[wp.vec2], pushes: wp.array[wp.vec4l], defer: bool, delayed: wp.array[wp.vec2i]):
    if e == f and j <= lane:
        return int(0)
    h = links[e*n+lane]
    k = links[f*n+j]
    # Only an actual shared particle is exempt. At a partially severed
    # ring this can be true for one lane and false for its neighbour.
    if h[0] == k[0] or h[0] == k[1] or h[1] == k[0] or h[1] == k[1]:
        return int(0)
    u = h[0]
    v = h[1]
    c = k[0]
    d = k[1]
    if profiles.shape[0] > 0:
        pe = profiles[e]
        pf = profiles[f]
        diameter *= pe[0]+pf[0]
        mu *= wp.sqrt(pe[1]*pf[1])
    p = x[u]
    q = x[v]
    a = x[c]
    b = x[d]
    p0 = prev[u]
    q0 = prev[v]
    a0 = prev[c]
    b0 = prev[d]
    # Relative bounds cull common translations without excluding any
    # relative linear endpoint motion, even on a fast moving hand.
    low = wp.min(p, q)-wp.max(a, b)
    high = wp.max(p, q)-wp.min(a, b)
    if sweep:
        low = wp.min(low, wp.min(p0, q0)-wp.max(a0, b0))
        high = wp.max(high, wp.max(p0, q0)-wp.min(a0, b0))
    gap = wp.max(low, -high)
    if wp.max(gap[0], wp.max(gap[1], gap[2])) > diameter+margin:
        return int(0)
    delta, uv, crossed, distance = _collision(p0, q0, a0, b0, p, q, a, b, diameter, sweep, defer)
    if crossed < 0:
        slot = _slot(count, 11)
        if slot >= delayed.shape[0]:
            wp.atomic_max(count, 6, 1)
        else:
            delayed[slot] = wp.vec2i(e*n+lane, f*n+j)
        return int(0)
    hit = wp.dot(delta, delta) >= 1.e-18
    if not hit and (margin <= 0.0 or distance > margin):
        return int(1)
    if not sweep and mu == 0.0 and wp.length(delta) > 0.023*diameter:
        wp.atomic_max(count, 7, 1)
    if collect:
        if profiles.shape[0] > 0 and profiles[e][2] != profiles[f][2]:
            _slot(count, 10)
        if owners[e] == owners[f]:
            _slot(count, 1)
        else:
            _slot(count, 2)
        if crossed > 0:
            _slot(count, 3)
    left = e*n+lane
    right = f*n+j
    if store:
        slot = _slot(count, 0)
        if slot >= active.shape[0]:
            wp.atomic_max(count, 6, 1)
            return int(0)
        else:
            active[slot] = wp.vec2i(left, right)
            planes[slot] = wp.normalize(delta) * float(crossed)
            coords[slot] = uv
    else:
        wp.atomic_max(count, 0, 1)
    # In clearance passes the 5.5% target padding exceeds both this
    # dead band and the 2.3% re-query threshold. Avoid reactivating
    # whole neighbourhoods for tiny motions of already separated edges.
    if hit and (margin <= 0.0 or wp.length(delta) > .006*diameter):
        _apply(x, prev, links, inv, n, left, right, delta, uv, mu, crossed > 0, pushes)
    return int(1)


@lru_cache(maxsize=16)
def _detector(lanes, continuous):
    """Specialize divisions by the plies per leaf and remove the long
    CCD loop from static contact kernels, keeping every lane eligible."""
    @wp.kernel(enable_backward=False, module="unique")
    def _detect(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], links: wp.array[wp.vec2i],
                owners: wp.array[int], inv: wp.array[float], pairs: wp.array[wp.vec2i], stride: int,
                diameter: float, mu: float, profiles: wp.array[wp.vec4], margin: float, collect: bool,
                count: wp.array[int], active: wp.array[wp.vec2i], planes: wp.array[wp.vec3],
                coords: wp.array[wp.vec2], pushes: wp.array[wp.vec4l], delayed: wp.array[wp.vec2i]):
        # GPU-driven work size. A brief queue spike must not permanently
        # force a full-capacity launch on subsequent quiet substeps.
        n = wp.static(lanes)
        sweep = wp.static(continuous)
        size = count[5]
        if size > pairs.shape[0]:
            return
        tested = int(0)
        for i in range(wp.tid(), size*n*n, stride):
            group = pairs[i // (n*n)]
            tested += _pair(x, prev, links, owners, inv, group[0], group[1], (i//n)%n, i%n, True, n,
                  diameter, mu, profiles, margin, sweep, collect, count, active, planes, coords, pushes, sweep, delayed)
        if collect and tested > 0:
            wp.atomic_add(count, 4, tested)

    return _detect


@wp.kernel(enable_backward=False)
def _advancement(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], links: wp.array[wp.vec2i],
                 owners: wp.array[int], inv: wp.array[float], stride: int, n: int,
                 diameter: float, mu: float, profiles: wp.array[wp.vec4], collect: bool,
                 count: wp.array[int], active: wp.array[wp.vec2i], planes: wp.array[wp.vec3],
                 coords: wp.array[wp.vec2], pushes: wp.array[wp.vec4l], delayed: wp.array[wp.vec2i]):
    size = count[11]
    if size > delayed.shape[0]:
        return
    tested = int(0)
    for i in range(wp.tid(), size, stride):
        ids = delayed[i]
        tested += _pair(x, prev, links, owners, inv, ids[0]//n, ids[1]//n, ids[0]%n, ids[1]%n,
                        True, n, diameter, mu, profiles, 0., True, collect,
                        count, active, planes, coords, pushes, False, delayed)
    if collect and tested > 0:
        wp.atomic_add(count, 4, tested)


@wp.kernel(enable_backward=False)
def _stream(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], links: wp.array[wp.vec2i],
            owners: wp.array[int], inv: wp.array[float], lo: wp.array[wp.vec3], hi: wp.array[wp.vec3],
            tree: wp.uint64, changed: wp.array[int],
            n: int, diameter: float, mu: float, profiles: wp.array[wp.vec4], margin: float, sweep: bool, collect: bool,
            count: wp.array[int], active: wp.array[wp.vec2i], planes: wp.array[wp.vec3],
            coords: wp.array[wp.vec2], pushes: wp.array[wp.vec4l]):
    tested = int(0)
    # Dense folds may need quadratic work, never quadratic storage.
    # Stream all neighbours directly into the Jacobi accumulators.
    i = wp.tid()
    e = i//n
    if changed[e] == 0:
        return
    query = wp.bvh_query_aabb(tree, lo[e], hi[e])
    f = int(0)
    while wp.bvh_query_next(query, f):
        if f < e and changed[f] != 0:
            continue
        for j in range(n):
            tested += _pair(x, prev, links, owners, inv, e, f, i%n, j, False, n,
                  diameter, mu, profiles, margin, sweep, collect, count, active, planes, coords, pushes, False, active)
    if collect and tested > 0:
        wp.atomic_add(count, 4, tested)


@wp.func
def _relax_one(i: int, x: wp.array[wp.vec3], prev: wp.array[wp.vec3], links: wp.array[wp.vec2i],
           inv: wp.array[float], n: int, diameter: float, mu: float, profiles: wp.array[wp.vec4],
           packet: wp.array[wp.vec3], yarn: float,
           active: wp.array[wp.vec2i], planes: wp.array[wp.vec3],
           coords: wp.array[wp.vec2], pushes: wp.array[wp.vec4l], final: bool):
    left = active[i][0]
    right = active[i][1]
    e = links[left]
    u = e[0]
    v = e[1]
    if right < 0:
        # A negative second index names a prescribed finger capsule.
        # Its stationary constraint is solved alongside the other plies.
        if profiles.shape[0] > 0:
            pe = profiles[left//n]
            diameter *= 2.0*pe[0]
            yarn = pe[3]
        row = -1-right
        origin = packet[row]
        first = x[u]-origin
        last = x[v]-origin
        axis = packet[row+1]-origin
        contact = wp.closest_point_edge_edge(first, last, wp.vec3(0.), axis, 1.e-18)
        gap = packet[row+2][0]-yarn+diameter*.5-contact[2]
        if gap > .003*diameter:
            t = contact[0]
            difference = wp.lerp(first, last, t)-axis*contact[1]
            normal = _normal(difference, last-first, axis, wp.vec3(0.))
            w0 = inv[e[0]]*(1.0-t)
            w1 = inv[e[1]]*t
            correction = normal*(gap/wp.max(1.e-16, w0*(1.0-t)+w1*t))
            _accum(pushes, u, w0, correction)
            _accum(pushes, v, w1, correction)
        return
    if profiles.shape[0] > 0:
        pe = profiles[left//n]
        pf = profiles[right//n]
        diameter *= pe[0]+pf[0]
        mu *= wp.sqrt(pe[1]*pf[1])
    f = links[right]
    c = f[0]
    d = f[1]
    p = x[u] - x[c]
    q = x[v] - x[c]
    b = x[d] - x[c]
    # Preserve incoming orientation for fast crossings. Other constraints
    # may slide and change their closest material coordinates freely.
    if final:
        near = wp.closest_point_edge_edge(p, q, wp.vec3(0.), b, 1.e-18)
        if near[2] < .994*diameter:
            uv0 = wp.vec2(near[0], near[1])
            offset0 = wp.lerp(p, q, uv0[0]) - uv0[1]*b
            normal0 = _normal(offset0, q-p, b, wp.vec3(0.))
            _apply(x, prev, links, inv, n, left, right, normal0*(diameter-near[2]), uv0, 0., False, pushes)
        return
    plane = planes[i]
    uv = coords[i]
    delta = wp.vec3(0.)
    if wp.dot(plane, plane) > 0.0:
        depth = diameter - _support(p, q, b, plane)
        delta = plane * wp.max(0., depth)
    if wp.dot(delta, delta) < 1.e-18:
        near = wp.closest_point_edge_edge(p, q, wp.vec3(0.), b, 1.e-18)
        if near[2] >= diameter:
            return
        uv = wp.vec2(near[0], near[1])
        offset = wp.lerp(p, q, uv[0]) - uv[1]*b
        delta = _normal(offset, q-p, b, plane) * (diameter - near[2])
    _apply(x, prev, links, inv, n, left, right, delta, uv, mu, wp.dot(plane, plane) > 0.0, pushes)


@wp.kernel(enable_backward=False)
def _relax(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], links: wp.array[wp.vec2i],
           inv: wp.array[float], n: int, diameter: float, mu: float, profiles: wp.array[wp.vec4],
           packet: wp.array[wp.vec3], yarn: float, count: wp.array[int],
           active: wp.array[wp.vec2i], planes: wp.array[wp.vec3],
           coords: wp.array[wp.vec2], pushes: wp.array[wp.vec4l], final: bool, stride: int):
    if count[6] != 0 or (final and count[7] == 0):
        return
    for i in range(wp.tid(), count[0], stride):
        _relax_one(i, x, prev, links, inv, n, diameter, mu, profiles, packet, yarn,
                   active, planes, coords, pushes, final)


@wp.func
def _box(lo: wp.vec3, hi: wp.vec3, packet: wp.array[wp.vec3], row: int):
    gap = wp.max(lo-packet[row+1], packet[row]-hi)
    return wp.max(gap[0], wp.max(gap[1], gap[2])) <= 0.0


@wp.kernel(enable_backward=False)
def _capsules(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], links: wp.array[wp.vec2i],
              inv: wp.array[float], n: int, r: float, packet: wp.array[wp.vec3], size: int,
              yarn: float, friction: float, sweep: bool, changed: wp.array[int],
              margin: float, first_edge: int, packet_start: int, active: wp.array[wp.vec2i],
              count: wp.array[int], pushes: wp.array[wp.vec4l]):
    # Independent filaments can escape the centreline capsule, e.g. on
    # the outside of a tight bend. Test them against the same animated
    # finger proxies with the smaller *filament* radius.
    i = first_edge+wp.tid()
    e = i // n
    if changed[e] == 0:
        return
    left = links[i][0]
    right = links[i][1]
    u = left
    v = right
    p = x[u]
    q = x[v]
    p0 = p
    q0 = q
    if sweep:
        p0 = prev[u]
        q0 = prev[v]
    lo = wp.min(wp.min(p, q), wp.min(p0, q0)) - wp.vec3(r)
    hi = wp.max(wp.max(p, q), wp.max(p0, q0)) + wp.vec3(r)
    for g in range((size+7)//8):
        if not _box(lo, hi, packet, size*7 + 2*g):
            continue
        for k in range(8*g, wp.min(size, 8*(g+1))):
            if not _box(lo, hi, packet, size*5 + 2*k):
                continue
            row = 5*k
            a = packet[row]
            b = packet[row+1]
            a0 = a
            b0 = b
            radius = packet[row+2][0]
            if sweep:
                a0 = packet[row+3]
                b0 = packet[row+4]
                radius = wp.max(radius, packet[row+2][2])
            delta, uv, crossed, distance = _collision(p0, q0, a0, b0, p, q, a, b, radius-yarn+r, sweep, False)
            if margin > 0.0 and distance <= margin:
                slot = _slot(count, 0)
                if slot < active.shape[0]:
                    active[slot] = wp.vec2i(i, -1-packet_start-row)
                else:
                    wp.atomic_max(count, 6, 1)
                    continue
            depth = wp.length(delta)
            if depth < 1.e-9 or (margin > 0. and depth < .006*r):
                continue
            wp.atomic_add(count, 8, 1)
            if depth > 0.03*r:
                wp.atomic_max(count, 7, 1)
            t = uv[0]
            rel = wp.lerp(p-p0, q-q0, t) - wp.lerp(a-a0, b-b0, uv[1])
            impulse = _friction(delta, rel, friction)
            if crossed > 0:
                da = wp.dot(p-q, delta) / depth
                _accum(pushes, u, wp.max(0., depth-wp.max(da, 0.))/depth, impulse)
                _accum(pushes, v, wp.max(0., depth+wp.min(da, 0.))/depth, impulse)
            else:
                w0 = inv[left]*(1.0-t)
                w1 = inv[right]*t
                corr = impulse / wp.max(1.e-16, w0*(1.0-t) + w1*t)
                _accum(pushes, u, w0, corr)
                _accum(pushes, v, w1, corr)


@wp.kernel(enable_backward=False)
def _worklist(links: wp.array[wp.vec2i], active: wp.array[wp.vec2i],
              count: wp.array[int], dirty: wp.array[int], indices: wp.array[int],
              final: bool, stride: int):
    # Include neighbours inside the margin even if their first impulse
    # was zero. Bit 1 is temporary, bit 0 records actual displacement.
    if count[6] != 0 or (final and count[7] == 0) or (not final and count[0] > indices.shape[0]//4):
        return
    for i in range(wp.tid(), count[0], stride):
        for j in range(2):
            k = active[i][j]
            if k < 0:
                break
            h = links[k]
            for a in range(2):
                v = h[a]
                if wp.atomic_or(dirty, v, 2) < 2:
                    indices[_slot(count, 9)] = v


@wp.func
def _apply_step(i: int, x: wp.array[wp.vec3], delta: wp.array[wp.vec4l],
                dirty: wp.array[int], velocity: wp.array[wp.vec3], first: bool, final: bool,
                radius: float, radii: wp.array[float]):
    d = delta[i]
    if d[3] > wp.int64(0):
        step = wp.vec3(float(d[0]), float(d[1]), float(d[2])) * ((_WEIGHT/_WEIGHTED) / float(d[3]))
        dirty[i] = 1
        if final:
            # Accelerate persistent corrections but restart at a
            # reversal. Bound any single relaxation by half a radius.
            if not first and wp.dot(step, velocity[i]) > 0.0:
                step = 1.12*step + .94*velocity[i]
            if radii.shape[0] > 0:
                radius = radii[i]
            step *= wp.min(1.0, .48*radius/wp.max(1.e-9, wp.length(step)))
            velocity[i] = step
        x[i] += step
        delta[i] = wp.vec4l()
    elif final:
        velocity[i] = wp.vec3(0.)


@wp.kernel(enable_backward=False)
def _project(x: wp.array[wp.vec3], delta: wp.array[wp.vec4l], count: wp.array[int],
             dirty: wp.array[int], velocity: wp.array[wp.vec3], final: bool, radius: float,
             radii: wp.array[float]):
    i = wp.tid()
    if count[6] != 0 or (final and count[7] == 0):
        delta[i] = wp.vec4l()
        return
    dirty[i] = 0
    _apply_step(i, x, delta, dirty, velocity, True, final, radius, radii)


@wp.kernel(enable_backward=False)
def _reproject(x: wp.array[wp.vec3], delta: wp.array[wp.vec4l], count: wp.array[int],
               dirty: wp.array[int], velocity: wp.array[wp.vec3], final: bool, radius: float,
               radii: wp.array[float], indices: wp.array[int], stride: int):
    if count[6] != 0 or (final and count[7] == 0):
        return
    if not final and count[0] > indices.shape[0]//4:
        for i in range(wp.tid(), indices.shape[0], stride):
            _apply_step(i, x, delta, dirty, velocity, False, final, radius, radii)
    else:
        for j in range(wp.tid(), count[9], stride):
            i = indices[j]
            dirty[i] = dirty[i] & 1
            _apply_step(i, x, delta, dirty, velocity, False, final, radius, radii)


@wp.kernel(enable_backward=False)
def _clear(counts: wp.array[int]):
    counts[wp.tid()] = 0


# A stubborn, localized knot may still have an active correction after
# the ordinary frame budget. Only grant extra passes to compact queues.
_SMALL_KNOT = wp.constant(16384)


@wp.kernel(enable_backward=False)
def _finish_pass(counts: wp.array[int], state: wp.array[int], totals: wp.array[wp.int64],
                 iterations: int, first: bool, sweep: bool, collect: bool, streamed: bool, reserve: int):
    # A direct pass can touch particles outside the retained worklist.
    # Require fresh bounds for the next query, including graph replays.
    state[2] = int(streamed)
    if collect:
        for i in range(4):
            totals[i] += wp.int64(counts[i+1])
        totals[4] += wp.int64(counts[8])
        totals[8] += wp.int64(counts[10])
    if not sweep:
        totals[5] += wp.int64(1)
    remaining = iterations-1 if first else state[1]-1
    active = (counts[0] != 0 or counts[8] != 0) and (sweep or counts[7] != 0)
    if first:
        state[3] = reserve
    if not sweep and active and remaining == 0:
        if not streamed and state[3] > 0 and counts[0]+counts[8] <= _SMALL_KNOT:
            remaining = state[3]
            state[3] = 0
            totals[9] += wp.int64(1)
        else:
            totals[6] += wp.int64(1)
    state[1] = remaining
    state[0] = wp.int32(active and remaining > 0)


@wp.kernel(enable_backward=False)
def _overflow_begin(counts: wp.array[int], totals: wp.array[wp.int64]):
    i = wp.tid()
    if i == 0:
        totals[7] += wp.int64(1)
    counts[i] = 0


class FilamentContacts:
    """GPU-resident query with no fixed neighbour list or candidate limit."""

    def __init__(self, x, links, owners, inverse_mass, count, radius, friction, *,
                 graph=False, fingers=None, yarn_radius=0., endpoints=None, mobility=None,
                 profiles=None, finger_ranges=None, radii=None):
        if not len(links) or count <= 0 or not math.isfinite(radius) or radius <= 0:
            raise ValueError("Invalid filament collision mesh")
        self.device = x.device
        self.count = int(count)
        self.links = links
        self.owners = owners
        # Optional per-section (filament radius, friction, object, yarn
        # radius). A single material uses constants in the common path.
        self.profiles = profiles if profiles is not None else x.new_empty((0, 4))
        self.cross_objects = 0
        # Each contact edge is addressed by section * count + lane.
        # Store its real endpoint IDs so a single cut can redirect just
        # one lane without touching the BVH or any neighbouring strand.
        if endpoints is None:
            lanes = torch.arange(count, device=x.device, dtype=torch.int32)
            endpoints = (links[:, None, :]*count + lanes[None, :, None]).reshape(-1, 2)
        self.endpoints = endpoints
        self.inv = inverse_mass.repeat_interleave(count) if mobility is None else mobility
        if len(self.inv) != len(x) or len(endpoints) != len(links)*count:
            raise ValueError("Unexpected filament topology")
        self.radius = float(radius)
        self.radii = radii if radii is not None else x.new_empty(0)
        self.friction = float(friction)
        self.launcher = KernelLauncher()
        self.detectors = [_detector(self.count, continuous) for continuous in (False, True)]
        for kernel in self.detectors:
            kernel.module.load(wp.device_from_torch(self.device))
        self.use_graph = graph and x.is_cuda
        self.graphs = {}
        self.lo = x.new_empty((len(links), 3))
        self.hi = torch.empty_like(self.lo)
        self.motion = x.new_empty((4, len(links), 3))
        self.pushes = x.new_zeros((len(x), 4), dtype=torch.int64)
        self.dirty = links.new_zeros(len(x))
        self.velocity = torch.empty_like(x)
        self.changed = links.new_empty(len(links))
        self.streamed = 0
        self.can_reuse = False
        self.polish_sweeps = 0
        self.exhausted = 0
        self.extended = 0
        self.clearance_reserve = 0
        # Store at most O(sections + particles) contacts. If either
        # compact queue fills, double it up to this linear-space budget,
        # then use direct traversal with no per-segment pair cap.
        self.group_limit = min(max(64, 16*len(links)), (2**31-1)//self.count**2)
        self.hit_limit = max(64, 6*len(links)*self.count)
        self.groups = links.new_empty((min(self.group_limit, max(64, 8*len(links))), 2))
        # Active pairs, same/cross-owner contacts, CCD barriers, tests,
        # section pairs, overflow, needs more clearance, finger hits.
        # Worklist size, cross-object contacts, deferred CCD pairs.
        self.counts = links.new_zeros(12)
        self.indices = links.new_empty(len(x))
        self.yarn_radius = float(yarn_radius)
        self.fingers = fingers
        self.finger_hits = 0
        ranges = finger_ranges or []
        if fingers is not None:
            ranges = [(0, len(endpoints), fingers, self.radius, self.yarn_radius)]
        self.finger_ranges = []
        packets = []
        offset = 0
        for begin, size, digits, r, yarn in ranges:
            packet = digits.controls(0)[0]
            self.finger_ranges.append((begin, size, digits, r, yarn, offset, len(packet)))
            packets.append(packet)
            offset += len(packet)
        self.packet = torch.cat(packets) if packets else self.lo
        # Wide, tightly folded bundles generate brief bursts of contacts.
        # Reserve within the existing 6x retry limit on small meshes only.
        # Cap the extra space at 9.25 MiB of active pairs, normals and UVs.
        # Large hosiery still scales at 1.25x and never pads to lane pairs.
        edges = len(self.endpoints)
        reserve = min(6*edges, 576*1024) if self.count >= 6 else min(edges*5//2, 262144)
        self._scratch(max(64, edges*5//4, reserve))
        self.loop = links.new_zeros(4)
        self.totals = torch.zeros(10, dtype=torch.int64, device=x.device)
        self.stats = torch.zeros(4, dtype=torch.int64, device=x.device)
        with wp.ScopedStream(warp_stream(x.device), sync_enter=False, sync_exit=False):
            self._bounds(x, x)
            self.tree = wp.Bvh(wp.from_torch(self.lo, wp.vec3), wp.from_torch(self.hi, wp.vec3),
                               constructor="lbvh" if x.is_cuda else "sah")
            if self.use_graph:
                self.stream = wp.Stream(wp.device_from_torch(x.device))

    def _bounds(self, x, previous, first=True, margin=0.):
        self.launcher.launch(_bounds, len(self.links), [
            (x, wp.vec3), (previous, wp.vec3), (self.endpoints, wp.vec2i),
            self.count, self.radius*1.08 + margin*.5, (self.lo, wp.vec3), (self.hi, wp.vec3),
            first, self.dirty, self.changed, (self.motion, wp.vec3), x is not previous,
            (self.profiles, wp.vec4), margin, self.loop])

    def _scratch(self, capacity):
        self.active = self.links.new_empty((capacity, 2))
        # Fast-moving fishnets have many more sweeps than contacts.
        # Give the narrow queue extra headroom on small meshes, without
        # growing the three much larger projection buffers with it.
        pending = max(capacity, min(6*len(self.endpoints), 524288))
        self.delayed = self.links.new_empty((pending, 2))
        self.planes = self.lo.new_empty((capacity, 3))
        self.coords = self.lo.new_empty((capacity, 2))

    def _pass(self, x, previous, first, sweep, collect, streaming, reuse):
        # The static phase keeps a narrow band around moved contacts so
        # a separating pair cannot repeatedly push into its neighbour.
        margin = self.radius*.35 if not (first or sweep or streaming) else 0.
        self._bounds(x, previous if sweep and first else x, first and not reuse, margin)
        self.tree.refit()
        bounds = [(self.lo, wp.vec3), (self.hi, wp.vec3), wp.uint64(self.tree.id)]
        base = [(x, wp.vec3), (previous, wp.vec3), (self.endpoints, wp.vec2i)]
        factor = 1.08 if sweep else 1.055
        diameter = factor if len(self.profiles) else (2.*factor)*self.radius
        friction = 1. if len(self.profiles) else self.friction
        args = [self.count, diameter, friction if sweep else 0., (self.profiles, wp.vec4)]
        active = [self.counts, (self.active, wp.vec2i), (self.planes, wp.vec3),
                  (self.coords, wp.vec2), (self.pushes, wp.vec4l)]
        start = [*base, self.owners, self.inv]
        tail = [*args, margin, first and sweep, collect, *active]
        if streaming:
            self.launcher.launch(_stream, len(self.links)*self.count, [*start, *bounds, self.changed, *tail])
        else:
            self.launcher.launch(_sections, len(self.links), [
                *bounds, (self.groups, wp.vec2i), self.counts, self.changed,
                (self.motion, wp.vec3), first and sweep and x is not previous])
            threads = min(len(self.groups)*self.count**2, 262144)
            self.launcher.launch(self.detectors[first and sweep], threads, [
                *start, (self.groups, wp.vec2i), threads, *args[1:], margin, collect, *active,
                (self.delayed, wp.vec2i)])
            if first and sweep:
                threads = min(len(self.delayed), 65536)
                self.launcher.launch(_advancement, threads, [
                    *start, threads, *args, collect, *active, (self.delayed, wp.vec2i)])
        for begin, size, digits, radius, yarn, offset, length in self.finger_ranges:
            packet = self.packet[offset:offset+length]
            self.launcher.launch(_capsules, size, [
                *base, self.inv, self.count, factor*radius, (packet, wp.vec3),
                digits.count, yarn, digits.friction, first and sweep, self.changed, margin,
                begin, offset, (self.active, wp.vec2i), self.counts, (self.pushes, wp.vec4l)])
        out = [(x, wp.vec3), (self.pushes, wp.vec4l), self.counts, self.dirty, (self.velocity, wp.vec3)]
        self.launcher.launch(_project, len(x), [*out, not sweep, self.radius, self.radii])
        if not streaming:
            capsule = [(self.packet, wp.vec3), self.yarn_radius]
            # Preserve incoming side and surface friction while the
            # swept plane is still known. After limiting strain, refresh
            # the neighbours rather than over-solving old planes.
            repeats = (2 if first and not reuse else 1) if sweep else (24 if margin else 4)
            # The real queue size lives on the GPU. Grid-stride loops
            # avoid launching millions of idle threads on a quiet fold.
            threads = min(len(self.active), 65536)
            self.launcher.launch(_worklist, threads, [
                (self.endpoints, wp.vec2i), (self.active, wp.vec2i), self.counts, self.dirty,
                self.indices, not sweep, threads])
            for _ in range(repeats):
                self.launcher.launch(_relax, threads, [
                    *base, self.inv, *args, *capsule, *active, not sweep, threads])
                self.launcher.launch(_reproject, threads, [
                    *out, not sweep, self.radius, self.radii, self.indices, threads])

    def _record(self, x, previous, iterations, sweep, collect, reuse):
        # The projection is transactional. If either queue filled the
        # uncommitted impulses were cleared in _project. Traverse all
        # neighbours directly *on the device* in this exceptional case.
        overflow = wp.from_torch(self.counts[6:7])
        pending = wp.from_torch(self.loop[:1])

        def record_pass(first):
            observing = collect and first

            def fallback():
                self.launcher.launch(_overflow_begin, len(self.counts), [self.counts, self.totals])
                self._pass(x, previous, first, sweep, observing, True, False)
                # As in the eager path, refresh the moving contacts
                # instead of retaining an arbitrarily large list.
                self.launcher.launch(_finish_pass, 1, [
                    self.counts, self.loop, self.totals, iterations, first, sweep, observing, True,
                    self.clearance_reserve])
                for _ in range(4):
                    self.launcher.launch(_clear, len(self.counts), [self.counts])
                    self._pass(x, previous, False, sweep, False, True, False)

            def commit():
                self.launcher.launch(_finish_pass, 1, [
                    self.counts, self.loop, self.totals, iterations, first, sweep, observing, False,
                    self.clearance_reserve])

            self.launcher.launch(_clear, len(self.counts), [self.counts])
            self._pass(x, previous, first, sweep, observing, False, reuse and first)
            wp.capture_if(overflow, fallback, commit, stream=self.stream)

        record_pass(True)
        if iterations > 1 or (not sweep and self.clearance_reserve):
            wp.capture_while(pending, lambda: record_pass(False), stream=self.stream)

    def _resident(self, x, previous, iterations, sweep, collect, reuse):
        key = x.data_ptr(), previous.data_ptr(), iterations, sweep, collect, reuse, self.clearance_reserve
        if key not in self.graphs:
            with (wp.ScopedStream(self.stream, sync_enter=False, sync_exit=False),
                  wp.ScopedCapture(stream=self.stream, force_module_load=False) as captured):
                self._record(x, previous, iterations, sweep, collect, reuse)
            self.graphs[key] = captured.graph
        wp.capture_launch(self.graphs[key], stream=warp_stream(self.device))

    def _launch(self, x, previous, args):
        self.counts.zero_()
        self._pass(x, previous, *args)
        return self.counts.tolist()

    def solve(self, x, previous, particles, iterations, *, sweep=True, collect=True, reuse=False):
        if x.shape != previous.shape or len(x) != len(self.pushes) or particles > len(x):
            raise ValueError("Invalid filament position buffer")
        with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
            reuse = reuse and self.can_reuse
            self.can_reuse = True
            if self.use_graph and iterations:
                self._resident(x, previous, iterations, sweep, collect, reuse)
                return
            extra = self.clearance_reserve if not sweep and iterations else 0
            for step in range(iterations + extra):
                first = step == 0
                streaming = False
                while True:
                    result = self._launch(x, previous, (first, sweep, collect and first, streaming, reuse and first))
                    hits, _, _, _, _, groups, overflow, penetrating, digits, _, other, delayed = result
                    if not overflow:
                        break
                    # An overflowing pass is transactional. _project clears
                    # every provisional impulse and leaves positions and
                    # activity flags untouched. Retry before advancing time.
                    if groups > self.group_limit or max(hits, delayed) > self.hit_limit:
                        streaming = True
                        continue
                    self.graphs.clear()
                    if groups > len(self.groups):
                        size = min(self.group_limit, max(groups, 2*len(self.groups)))
                        self.groups = self.links.new_empty((size, 2))
                    if hits > len(self.active):
                        self._scratch(min(self.hit_limit, hits + hits//4))
                    if delayed > len(self.delayed):
                        size = min(self.hit_limit, delayed + delayed//4)
                        self.delayed = self.links.new_empty((size, 2))
                if collect and first:
                    self.stats.add_(self.counts[1:5])
                    self.finger_hits += digits
                    self.cross_objects += other
                if not sweep:
                    self.polish_sweeps += 1
                if not (hits or digits) or (not sweep and not penetrating):
                    break
                if step+1 == iterations and extra:
                    if streaming or hits+digits > _SMALL_KNOT:
                        self.exhausted += 1
                        break
                    self.extended += 1
                if streaming:
                    # Streaming re-projects a changing subset. Re-test the
                    # entire swept path after the strain limiter.
                    self.can_reuse = False
                    self.streamed += 1
                    for _ in range(4):
                        again = self._launch(x, previous, (False, sweep, False, True, False))
                        if not (again[0] or again[8]) or (not sweep and not again[7]):
                            break
            else:
                if not sweep:
                    self.exhausted += 1

    def report(self):
        if self.use_graph:
            (local, cross, fast, checks, self.finger_hits, self.polish_sweeps,
             self.exhausted, self.streamed, self.cross_objects, self.extended) = self.totals.tolist()
        else:
            local, cross, fast, checks = self.stats.tolist()
        return dict(same_segment=local, cross_segment=cross, swept=fast,
                    cross_object_contacts=self.cross_objects,
                    pairs_tested=checks, contacts=local+cross, finger_contacts=self.finger_hits,
                    streamed_passes=self.streamed, clearance_sweeps=self.polish_sweeps,
                    clearance_extensions=self.extended, clearance_budget_hits=self.exhausted)
