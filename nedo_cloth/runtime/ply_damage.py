"""Tensile failure of individual load-bearing plies of a NeDO yarn."""
import numpy as np
import torch
import warp as wp

from nedo.warp_utils import KernelLauncher, warp_stream


@wp.kernel(enable_backward=False)
def _sample(x: wp.array[wp.vec3], edges: wp.array[wp.vec2i], spans: wp.array[wp.vec2i],
            owner: wp.array[int], n: int, reference: wp.array[float], arm: wp.array2d[float],
            broken: wp.array[int], strength: wp.array2d[float], tip: wp.array[float],
            fatigue: wp.array2d[float], exposure: float, out: wp.array2d[float]):
    e = wp.tid()
    first = spans[e][0]
    half = spans[e][1]
    rank = float(0.)
    peak = float(0.)
    bits = int(0)
    if owner[first+half] == e:
        # Compare each lane with its own relaxed arc. Sliding and local
        # deflection have separate tensile measurements. Neither can
        # cancel tension on a different lane or on the opposite arm.
        for lane in range(n):
            if broken[e] & (1 << lane) != 0:
                continue
            length = float(0.)
            for s in range(first, first+2*half):
                edge = edges[s*n+lane]
                length += wp.length(x[edge[1]]-x[edge[0]])
            ext = wp.max(arm[lane, e], length/wp.max(1.e-10, reference[e*n+lane])-1.0)
            peak = wp.max(peak, ext)
            stress = ext / (strength[e, lane] * tip[e])
            load = wp.clamp((stress-.72)/.28, 0., 1.)
            damage = wp.min(1., fatigue[e, lane] + exposure*load*load)
            fatigue[e, lane] = damage
            if stress >= 1. or damage >= 1.:
                bits = bits | (1 << lane)
                rank = wp.max(rank, stress+.12*damage)
    out[0, e] = rank
    out[1, e] = float(bits)
    out[2, e] = peak


@wp.kernel(enable_backward=False)
def _soften(batch: wp.array[wp.vec2i], count: int, broken: wp.array[int],
            base: wp.array[float], ratio: wp.array[float], stiffness: wp.array[float]):
    i = wp.tid()
    e = batch[i][0]
    old = broken[e]
    new = old | batch[i][1]
    if new == (1 << count)-1:
        # The original spring becomes two free tails. All lanes still
        # contribute to the stiffness of their own half after bisection.
        new = 0
    before = int(count)
    after = int(count)
    for j in range(count):
        before -= (old >> j) & 1
        after -= (new >> j) & 1
    broken[e] = new
    ratio[e] *= float(after)/float(before)
    stiffness[e] = base[e] * ratio[e]


class PlyDamage:
    """Integrate each lane on the GPU and rank only eligible bonds on the host.

    The tear budget counts affected yarn segments, regardless of how many
    staggered lane failures occur at the same material cross-section.
    """

    def __init__(self, spatial):
        self.spatial = f = spatial
        self.top = top = f.top
        self.bundle = f.bundle
        self.launcher = KernelLauncher()
        count = len(top.bonds)
        self.all_bits = (1 << f.n)-1
        self.claimed = np.full(top.loops, -1, np.int32) if top.cfg.stitch else None
        # An independent stream keeps the original material strengths
        # and prospective cut locations invariant under setting changes.
        rng = np.random.default_rng([top.cfg.seed, 0x504C59])
        spread = top.cfg.fiber_variation
        scales = rng.uniform(-spread, spread, (count, f.n)).astype(np.float32)
        self.strength = torch.as_tensor(top.threshold[:, None]*(1.+scales), device=f.device)
        self.tip = torch.as_tensor(top.tip_scale, device=f.device)
        self.fatigue = torch.zeros_like(self.strength)
        self.out = self.tip.new_empty((3, count))
        self.host = torch.empty((3, count), device='cpu', pin_memory=True)

    def sample(self, seconds):
        f, top, bundle = self.spatial, self.top, self.bundle
        with wp.ScopedStream(warp_stream(f.device), sync_enter=False, sync_exit=False):
            self.launcher.launch(_sample, len(top.bonds), [
                (f.x, wp.vec3), (f.endpoints, wp.vec2i), (f.spans, wp.vec2i), f.owner,
                f.n, f.reference, bundle.lane_strain, bundle.frayed, self.strength,
                self.tip, self.fatigue, seconds/top.cfg.fatigue if top.cfg.fatigue else 0., self.out])
        return self.host.copy_(self.out).numpy()

    def advance(self, x, seconds, budget, frame, substep):
        f, top, bundle = self.spatial, self.top, self.bundle
        priority, masks, peak = self.sample(seconds)
        if not np.isfinite(peak).all():
            raise FloatingPointError(f"Unstable filament strain at frame {frame}")
        valid = ~(top.blocked | top.broken)
        top.peak = max(top.peak, float(np.max(peak, where=valid, initial=0.)))
        ids = np.flatnonzero(valid & (masks > 0))
        if self.claimed is not None and len(ids):
            owned = self.claimed[top.cells[ids]]
            ids = ids[(owned == -1) | (owned == ids)]
        if len(ids) > budget > 0:
            pivot = np.partition(priority[ids], -budget)[-budget]
            if self.claimed is None:
                ids = ids[priority[ids] >= pivot]
        ids = ids[np.lexsort((ids, -priority[ids]))]
        if self.claimed is not None and len(ids):
            keep = np.unique(top.cells[ids], return_index=True)[1]
            ids = ids[np.sort(keep)]
        ids = ids[:budget]
        if len(ids):
            if self.claimed is not None:
                self.claimed[top.cells[ids]] = ids
            changes = np.column_stack((ids, masks[ids])).astype(np.int32)
            f.release(changes, frame, substep)
            batch = torch.as_tensor(changes, device=f.device)
            with wp.ScopedStream(warp_stream(f.device), sync_enter=False, sync_exit=False):
                self.launcher.launch(_soften, len(ids), [
                    (batch, wp.vec2i), f.n, bundle.frayed, bundle.base, bundle.ratio, bundle.energy.k])
        complete = np.asarray([e for e in ids if f.masks[e] == self.all_bits], np.int32)
        if self.claimed is not None:
            cuts, changed = top.advance_selected(x, frame, complete)
        else:
            cuts, changed = top._snap(complete)
        if cuts:
            self.tip.copy_(torch.from_numpy(top.tip_scale))
        return cuts, changed, len(ids)
