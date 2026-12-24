# SPDX-License-Identifier: GPL-3.0-or-later
"""Local, overdamped loop mechanics for a finger entering a stocking run.

The reduced weft model keeps two compliant yarn legs per needle. Adjacent
needles share a sinker and the crown at each stitch interlocks with the
next course. The pad is mounted on a yielding spring. Both sides receive
the same contact force, including the shear limited by sliding friction.
Distances in metres, forces in N. Coefficients are illustrative material
parameters for animation. No Blender dependency.
"""

from dataclasses import dataclass

import numpy as np


# N/m. Overdamped relaxation takes one diagonal step per substep. A node
# sees two 33 N/m tensile springs, a weaker bend contribution, and a
# cross-course lock. The preconditioner bounds the combined stiffness.
_NODE = 174.0
_INTERLOCK = 50.0
_HANDLE = 950.0
_PAD = 310.0
_SHEAR = 45.0
_FRICTION = 0.42
_RELEASE_WORK = 0.00215  # J per loop at nominal strength
_RELEASE_TIME = 0.055  # s at twice the threshold


@dataclass
class HookResult:
    """World-unit values in the chart basis. The edge consists of the
    first surviving crown in each column. Positions for released crowns
    are placeholders at rest and must be excluded using the broken mask.
    """

    tip: np.ndarray
    force: np.ndarray
    rest: np.ndarray
    positions: np.ndarray
    broken: np.ndarray


def _grid(width, height):
    u = np.linspace(-0.5, 0.5, 33)
    y = (
        height
        * np.sqrt(np.maximum(0, 1 - 4 * u * u))
        * (1 - 0.065 * u + 0.016 * np.sin(15 * u))
    )
    p = np.zeros((17, len(u), 3))
    p[..., 0] = u
    p[..., 1] = y + np.arange(len(p))[:, None] / 30
    return p * width


def _length(x):
    return np.sqrt(np.einsum("...i,...i->...", x, x))


class _Loops:
    def __init__(self, rest, width):
        self.rest = rest
        self.base = np.empty((len(rest), rest.shape[1] + 1, 3))
        self.base[:, 1:-1] = 0.5 * (rest[:, :-1] + rest[:, 1:])
        self.base[:, 0] = 2 * rest[:, 0] - self.base[:, 1]
        self.base[:, -1] = 2 * rest[:, -1] - self.base[:, -2]
        self.base[..., 1] -= width / 38
        self.base[..., 2] -= width / 200
        self.legs = [rest - side for side in (self.base[:, :-1], self.base[:, 1:])]
        self.lengths = [_length(v) for v in self.legs]
        self.interlock = rest[:-1] - (self.base[1:, :-1] + self.base[1:, 1:]) * 0.5
        self.tip = rest.copy()
        self.sink = self.base.copy()
        self.broken = np.zeros(rest.shape[:2], bool)
        self.damage = np.zeros_like(self.broken, float)
        self.active = np.ones_like(self.broken, float)
        i, j = np.indices(self.broken.shape)
        self.strength = (
            1
            + 0.062 * np.sin(i * 5.377 + j * 18.49)
            + 0.039 * np.sin(i * 8.79 + j * 3.72)
        )
        self.cols = np.arange(rest.shape[1])
        self.loads = np.zeros_like(self.damage)

    def relax(self):
        # The surrounding, still fitted knit acts as a weak elastic bed.
        f = (self.rest - self.tip) * 0.75
        g = (self.base - self.sink) * 0.75
        for side, reaction, orig, length in zip(
            (self.sink[:, :-1], self.sink[:, 1:]),
            (g[:, :-1], g[:, 1:]),
            self.legs,
            self.lengths,
        ):
            rel = self.tip - side
            strain = 1 - length / np.maximum(1e-12, _length(rel))
            # Slack legs buckle. A weaker angular spring keeps the rest bend.
            pull = (
                rel * (33 * np.maximum(strain, 0))[..., None] + 4 * (rel - orig)
            ) * self.active[..., None]
            f -= pull
            reaction += pull

        # Each crown transfers its load equally into the two upper legs.
        gap = (
            self.tip[:-1]
            - 0.5 * (self.sink[1:, :-1] + self.sink[1:, 1:])
            - self.interlock
        )
        contact = gap * (_INTERLOCK * self.active[:-1, :, None])
        f[:-1] -= contact
        g[1:, :-1] += 0.5 * contact
        g[1:, 1:] += 0.5 * contact
        self.loads[:-1] = _length(contact)
        self.sink[:-1, 1:-1] += g[:-1, 1:-1] / _NODE
        self.tip[:-1, 1:-1] += f[:-1, 1:-1] / _NODE

    def release(self, pressure, strength, dt):
        # A loaded wale unzips only from an exposed stitch. The edge carries
        # its local crown tension and the load distributed by the finger in
        # that column. Close the damage integral immediately upon unloading.
        edge = self.broken.sum(axis=0)
        ids = (edge, self.cols)
        # Estimate peel work from current normal traction and lift, plus
        # the elastic energy F²/(2k) in the exposed crown interlock.
        # Averaging the two adjacent legs shares stress across sinker arcs.
        work = (pressure * np.maximum(self.tip[..., 2], 0)).sum(axis=0)
        work = 0.5 * work + 0.25 * (np.roll(work, 1) + np.roll(work, -1))
        energy = work + self.loads[ids] ** 2 / (2 * _INTERLOCK)
        failure = energy / (strength * _RELEASE_WORK * self.strength[ids])
        self.damage[ids] += dt * np.maximum(failure - 1, 0) ** 0.9 / _RELEASE_TIME
        dropped = (self.damage[ids] >= 1) & (edge < len(self.rest) - 2)
        dropped[[0, -1]] = False
        ids = (edge[dropped], self.cols[dropped])
        self.broken[ids] = True
        self.active[ids] = 0
        self.tip[ids] = self.rest[ids]


def _pad(loops, goal, prev_tip, prev_nodes, radius, engage, spring):
    # In one overdamped substep a node sees yarn compliance plus a soft
    # pad in series. Equilibrate the handle against all loaded points before
    # applying pressure, so the commanded motion is never a hard pin.
    pressure = np.zeros_like(loops.damage)
    if engage <= 0 or goal[2] <= 0:
        return goal.copy(), pressure
    q = loops.tip
    delta = q[..., :2] - goal[:2]
    r2 = np.einsum("...i,...i->...", delta, delta) / radius**2
    inside = (r2 < 1) & ~loops.broken
    inside[-1, :] = False
    inside[:, [0, -1]] = False
    idx = np.nonzero(inside)
    if not len(idx[0]):
        return goal.copy(), pressure
    face = np.sqrt(1 - r2[idx])
    clearance = q[idx][:, 2] + radius * (1 - face)
    k = 1 / (1 / _NODE + 1 / (_PAD * engage * face))
    height = goal[2] * engage
    # Newton iteration on a piecewise-linear, monotonically increasing
    # force balance. Only compressed contacts resist the hand.
    for _ in range(10):
        active = clearance < height
        w = k * active
        updated = (spring * goal[2] * engage + w @ clearance) / (spring + w.sum())
        if abs(updated - height) < 1.0e-11:
            break
        height = updated
    normal = k * np.maximum(0, height - clearance)
    pressure[idx] = normal
    # Use the previous position of the local patch for a sticking trial,
    # then project onto a Coulomb disk. A sliding finger can catch the next
    # column instead of dragging the entire stocking with it.
    shear = (
        prev_nodes[idx][:, :2] + (goal[:2] - prev_tip[:2]) - q[idx][:, :2]
    ) * _SHEAR
    shear[normal <= 0] = 0
    shear -= _SHEAR / (spring + _SHEAR * np.count_nonzero(normal)) * shear.sum(axis=0)
    shear *= np.minimum(1, _FRICTION * normal / np.maximum(_length(shear), 1e-12))[
        :, None
    ]
    force = np.column_stack((shear, normal))
    q[idx] += force / _NODE
    return goal - force.sum(axis=0) / spring, pressure


def simulate(
    targets,
    *,
    width=0.036,
    height=0.351,
    radius=0.007,
    strength=1.0,
    stiffness=1.0,
    fps=24.0,
    engage=None,
):
    """Drive a compliant pad with positions relative to the arch chord.

    X follows the chord, Y runs up the knit and positive Z points out.
    Pass the pad surface (not its centre). Engagement ramps its lift
    and pressure stiffness from zero outside the opening to one when
    fully hooked. Strength scales release work. Stiffness scales the
    handle spring constant. Use broken.sum(axis=1) to locate the first
    live row in each column. Force is cloth on fingertip.
    """
    targets = np.asarray(targets, dtype=float)
    if (
        targets.ndim != 2
        or targets.shape[1] != 3
        or not len(targets)
        or not np.isfinite(targets).all()
    ):
        raise ValueError("Expected a finite (frames, 3) pad trajectory")
    controls = np.asarray([width, height, radius, strength, stiffness, fps], float)
    if not np.isfinite(controls).all() or np.min(controls) <= 0 or fps < 1:
        raise ValueError(
            "Expected positive finite knit and pad parameters and fps >= 1"
        )
    engage = np.ones(len(targets)) if engage is None else np.asarray(engage, float)
    if (
        engage.shape != (len(targets),)
        or not np.isfinite(engage).all()
        or np.any((engage < 0) | (engage > 1))
    ):
        raise ValueError("Expected one engagement in [0, 1] per frame")
    model = _Loops(_grid(width, height), width)
    shape = (len(targets),) + model.rest.shape
    positions = np.empty(shape)
    broken = np.empty(shape[:-1], bool)
    tip = np.empty_like(targets)
    spring = _HANDLE * stiffness
    nsub = max(1, int(np.ceil(720 / fps)))
    dt = 1 / (fps * nsub)
    prev = targets[0]
    for frame, target in enumerate(targets):
        start = targets[max(0, frame - 1)]
        start_grip = engage[max(0, frame - 1)]
        for i in range(1, nsub + 1):
            t = i / nsub
            grip = (1 - t) * start_grip + t * engage[frame]
            old = model.tip.copy()
            model.relax()
            prev, pressure = _pad(
                model, start + t * (target - start), prev, old, radius, grip, spring
            )
            model.release(pressure, strength, dt)
        positions[frame] = model.tip
        broken[frame] = model.broken
        tip[frame] = prev
    return HookResult(tip, (tip - targets) * spring, model.rest, positions, broken)
