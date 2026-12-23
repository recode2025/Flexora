"""Local, releasable fingertip constraints for both NeDO topologies.

The grip is a compliant, friction-limited positional projection, not a
permanent Dirichlet pin. NeDO still integrates velocity and collisions. When
the pads open there is no position reset or velocity override. The controller
targets share the existing per-substep transfer used by the CUDA graph.
"""
from dataclasses import replace

import numpy as np
import torch
import warp as wp

from nedo import Solver
from nedo.warp_utils import warp_stream
from .grip_motion import pressure
from .yarns import NetSolver


@wp.kernel(enable_backward=False)
def _pinch(x: wp.array[wp.vec3], ids: wp.array[int], packed: wp.array[wp.vec3], first: int):
    i = wp.tid()
    params = packed[first + ids.shape[0] + i]
    if params[0] <= 0.0:
        return
    idx = ids[i]
    dx = packed[first + i] - x[idx]
    gain = wp.min(params[0], params[1] / wp.max(1.0e-9, wp.length(dx)))
    x[idx] = x[idx] + gain * dx


class _Contact:
    """The extra control rows never enter the native pinned-vertex mask."""

    def _fixed(self, control):
        return replace(control, pin_targets=control.pin_targets[:len(self.pin_indices)])

    def _project(self, x, control, prev=None, apply=True):
        with wp.ScopedStream(warp_stream(x.device), sync_enter=False, sync_exit=False):
            if len(self.fingers) and apply:
                self._launcher.launch(_pinch, len(self.fingers), [
                    (x, wp.vec3), self.fingers, (control.pin_targets, wp.vec3), len(self.pin_indices)
                ])
            if self.digits is not None:
                self.digits.project(self, x, control.pin_targets, prev, apply)

    def predict(self, state, control, **kwargs):
        inertia, guess = super().predict(state, self._fixed(control), **kwargs)
        # Do not alter the inertial reference, including zero-gravity DAT.
        if guess is inertia and self.dat is None:
            guess = guess.clone()
        self._project(guess, control, state.positions, guess is not inertia)
        return inertia, guess

    def constrain(self, positions, control):
        proposal = super().constrain(positions, self._fixed(control))
        self._project(proposal, control)
        return proposal


class GripSurfaceSolver(_Contact, Solver):
    pass


class GripNetSolver(_Contact, NetSolver):
    def predict(self, state, control, *, inertial_out=None, target_out=None):
        # Seed the accelerated strand sweeps with the pad motion. Otherwise
        # a fast pull loads only the first links at the fingers before the
        # tension wave has a chance to travel through the diamond network.
        inertia, guess = Solver.predict(self, state, self._fixed(control),
                                       inertial_out=inertial_out, target_out=target_out)
        if guess is inertia:
            if self.dat is not None:
                self._project(guess, control, state.positions, False)
                return inertia, guess
            guess = guess.clone()
        self._project(guess, control, state.positions)
        pinned = self.model.pinned
        if len(self.fingers):
            pinned = pinned.clone()
            start = len(self.pin_indices) + len(self.fingers)
            pinned[self.fingers] = control.pin_targets[start:start + len(self.fingers), 2] > 0.
        self.energy.warm_start(guess, pinned)
        return inertia, guess


class Grasp:
    """Carry sliding contact in hand-local space, only for the painted pads."""

    def __init__(self, mesh, cfg, device):
        self.cfg = cfg
        self.hands = mesh.hands
        self.ids, self.side = np.nonzero(mesh.grip)
        self.ids_gpu = torch.as_tensor(self.ids, device=device, dtype=torch.int32)
        self.weight = mesh.grip[self.ids, self.side].copy()
        self.local = None
        self.slide = np.zeros(len(self.ids), np.float32)
        self.lost = np.zeros(len(self.ids), bool)
        self.alpha = (np.arange(1, cfg.substeps + 1, dtype=np.float32) / cfg.substeps)[:, None, None]
        self.packet = np.zeros((cfg.substeps, 2 * len(self.ids), 3), np.float32)
        self.device = device
        self.idle = torch.zeros(self.packet.shape, device=device, dtype=torch.float32)
        self.active = False
        self.peak_error = 0.

    def pose(self, index):
        hand = self.hands[index]
        return (np.matmul(hand[:, :, :3][self.side], self.local[..., None])[..., 0]
                + hand[:, :, 3][self.side])

    def controls(self, index, positions):
        cfg = self.cfg
        frame = cfg.start + index
        self.active = frame > cfg.grip_start and (not cfg.grip_release or frame <= cfg.grip_end)
        if not self.active:
            return self.idle
        if self.local is None:
            # Bind on contact to the deformed garment, not to the rest pose.
            h = self.hands[index - 1]
            inv = np.linalg.inv(h[:, :, :3])
            initial = positions[self.ids_gpu].cpu().numpy()
            delta = initial - h[:, :, 3][self.side]
            self.local = (inv[self.side] @ delta[..., None])[..., 0]
        n = len(self.ids)
        a, b = self.pose(index - 1), self.pose(index)
        self.packet[:, :n] = a + self.alpha * (b - a)
        pressure_samples = [pressure(frame - 1 + (s + 1) / cfg.substeps, cfg.grip_start,
                                     cfg.grip_close, cfg.grip_release, cfg.grip_end)
                            for s in range(cfg.substeps)]
        load = np.asarray(pressure_samples, np.float32)[:, None] * self.weight
        load *= cfg.grip_strength
        # Per-iteration correction budget scales with substep duration
        # and is distributed over the solver iterations.
        self.packet[:, n:, 0] = load / (load + .4)
        self.packet[:, n:, 1] = load * (cfg.grip_friction * 4.5 * cfg.dt / cfg.iterations)
        if cfg.yarn:
            # Only seed a held knot, never a freely slipping one.
            self.packet[:, n:, 2] = (load * cfg.grip_friction > .4 * .8 / 3.)
        return torch.as_tensor(self.packet, device=self.device)

    def feedback(self, index, x):
        if not self.active:
            return
        # Return mapping. Relieve excess stretch of the tangential grip
        # spring by sliding the anchor, retaining that offset on the next
        # stroke. A knot that escapes the fingertip cannot be pulled back.
        cfg = self.cfg
        frame = cfg.start + index
        p = pressure(frame, cfg.grip_start, cfg.grip_close, cfg.grip_release, cfg.grip_end)
        if p <= 0:
            return
        err = x[self.ids] - self.packet[-1, :len(self.ids)]
        dist = np.linalg.norm(err, axis=1)
        self.peak_error = max(self.peak_error, float(np.max(dist, where=~self.lost, initial=0)))
        limit = .0028 * p * cfg.grip_strength * cfg.grip_friction * self.weight
        slip = np.maximum(dist - limit, 0.) * ~self.lost
        if slip.any():
            delta = err * (slip / np.maximum(dist, 1e-9))[:, None]
            inv = np.linalg.inv(self.hands[index, :, :, :3])
            self.local += (inv[self.side] @ delta[..., None])[..., 0]
            self.slide += slip
            self.lost |= self.slide > (.005 + .013 * self.weight)
            self.weight[self.lost] = 0

    def report(self):
        return dict(vertices=len(self.ids), slipped_out=int(self.lost.sum()),
                    mean_slide_mm=float(self.slide.mean() * 1000.),
                    peak_error_mm=self.peak_error * 1000.)
