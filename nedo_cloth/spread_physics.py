# SPDX-License-Identifier: GPL-3.0-or-later
"""Two compliant grips loading parallel chains of interlocked stitches.

The input is the *unloaded* displacement of two grips, in chart metres.
We condense the elastic legs of each wale to a spring at its first locked
loop and solve all the grip reactions together. The next stitch takes over
only after the exposed crown slips. These are illustrative animation
coefficients, not measurements of a particular yarn or human hand.
"""

from dataclasses import dataclass

import numpy as np

# Nine possible paths on the existing cut mesh. Only their starting
# positions and available material are prescribed, never their final depth.
from .arch import COLUMNS

_LEG = 145.0  # N/m, stiffness of the two legs together
_LOCK = 10.0  # N/m, local restraint from the interlocking crown
_HANDLE = 185.0  # N/m at each of the two compliant contacts
_SLIP_TIME = 0.016  # s at twice the work threshold
_SUBSTEPS = 480  # Hz


@dataclass
class SpreadResult:
    tips: np.ndarray  # actual grip displacement in chart metres
    force: np.ndarray  # fabric on each grip, N
    broken: np.ndarray  # monotone (frame, column, row) mask
    progress: np.ndarray  # fraction of available courses actually released
    loads: np.ndarray  # force across the exposed lock of each column, N
    rows: np.ndarray  # available stitch count per column


def _transmission(offset):
    # Virtual work: a displacement projected onto a yarn path maps its
    # tension back through the transpose of the very same projection.
    x = np.array([offset] + [column[0] for column in COLUMNS])
    up = np.array([-1] + [1 if column[1] < 0 else -1 for column in COLUMNS])
    side = np.array([-1.0, 1.0])
    weights = 1.0 + 1.60 * x[:, None] * side
    axes = np.empty((len(x), 2, 3))
    # The neighbouring, still fitted fabric anchors both sides of a wale.
    axes[:, :, 0] = weights * side
    axes[:, :, 1] = -0.36 * up[:, None] * weights
    axes[:, :, 2] = 0.13 * weights
    return (axes * 0.22).reshape(len(x), 6)


def _chains(rows):
    # Condense from the fixed far end. Intact crowns act in parallel with
    # the next pair of elastic legs. Released rows transmit tension along
    # the two rails but no longer lock them together.
    k = np.zeros((len(rows), rows.max() + 1))
    for j in range(rows.max() - 1, -1, -1):
        following = k[:, j + 1]
        k[:, j] = np.where(j < rows, _LOCK + _LEG * following / (_LEG + following), 0.0)
    path = np.arange(1, k.shape[1] + 1) / _LEG
    ratio = 1.0 / (1.0 + path * k)
    return k * ratio, ratio


def solve(
    targets,
    width,
    *,
    fps=24,
    strength=1.0,
    engaged=None,
    opened=None,
    offset=-0.265,
    length=1.425,
):
    """Bake from two (left, right) grips. X right, Y up, Z out of cloth.

    Set engaged to a per-frame coupling in [0, 1] for a grip that can
    withdraw. Release changes the remaining compliance before the next
    substep. Loop slip is irreversible even after both contacts open.
    """
    targets = np.asarray(targets, dtype=float)
    if (
        targets.ndim != 3
        or targets.shape[1:] != (2, 3)
        or not len(targets)
        or not np.isfinite(targets).all()
    ):
        raise ValueError("Expected finite grip displacements shaped (frames, 2, 3)")
    if (
        not np.isfinite([width, fps, strength, offset, length]).all()
        or min(width, fps, strength) <= 0
        or not -0.45 <= offset <= 0.45
        or not 0.1 <= length <= 3
    ):
        raise ValueError("Invalid size, frame rate or material settings")
    n = len(targets)
    contact = np.ones(n) if engaged is None else np.asarray(engaged, dtype=float)
    if contact.shape != (n,) or not np.all((0 <= contact) & (contact <= 1)):
        raise ValueError("Specify one grip engagement in [0, 1] per frame")
    # With a pre-baked proxy the first broken cross-thread supplies the
    # free loop. Grip forces exist before that, but laddering cannot start.
    seed = np.ones(n, bool) if opened is None else np.asarray(opened, bool)
    if seed.shape != (n,):
        raise ValueError("Specify one opening state per frame")
    extent = np.array([length] + [abs(v[1]) for v in COLUMNS])
    rows = np.maximum(1, np.rint(32 * extent).astype(int))
    stiffness, transfer = _chains(rows)
    axes = _transmission(offset)
    col, row = np.indices(stiffness.shape)
    # Alternating interlock resistance and a small, deterministic yarn
    # variation. The previously opened central ladder has a frayed edge.
    irregular = (
        1
        + 0.11 * np.sin(3.42 * row + 5.83 * col)
        + 0.09 * np.cos(2.18 * row + 2.49 * col)
    )
    # Fixed stitch-to-stitch variation in locking work, in material space.
    twist = 1 + 0.39 * np.cos(col * 2.46 + 0.3)
    slip = width * np.where(col == 0, 0.026, 0.073 * twist) * irregular
    energy = 0.5 * _LOCK * slip**2 * strength
    front = np.zeros(len(rows), dtype=int)
    damage = np.zeros(len(rows))
    tracks = np.empty((n, len(rows)), dtype=int)
    tips = np.empty_like(targets)
    force = np.empty_like(targets)
    loads = np.zeros_like(tracks, dtype=float)
    idx = np.arange(len(rows))
    steps = max(1, int(np.ceil(_SUBSTEPS / fps)))
    dt = 1.0 / (fps * steps)
    arm = np.eye(6) * _HANDLE
    previous = targets[0].ravel()
    grip = contact[0]
    for frame, (target, coupling) in enumerate(zip(targets.reshape(n, 6), contact)):
        for step in range(1, steps + 2):
            u = min(step, steps) / steps
            position = previous + u * (target - previous)
            bond = grip + u * (coupling - grip)
            # Only loads across the mouth can start a run. Translating a
            # closed pair or pushing the tips together cannot tear the knit.
            if position[3] <= position[0] or bond <= 0:
                current = position
                tension = np.zeros(len(rows))
                continue
            k = stiffness[idx, front] * bond
            # Unilateral linear springs. Solve their active set together;
            # every released stitch therefore changes BOTH rod deflections.
            current = position
            for _ in range(12):
                taut = axes @ current > 0
                matrix = axes.T @ ((k * taut)[:, None] * axes)
                current = np.linalg.solve(arm + matrix, _HANDLE * position)
                gap = axes @ current
                if np.array_equal(taut, gap > 0):
                    break
            stretch = np.maximum(0, gap) * transfer[idx, front] * bond
            tension = np.where(front < rows, _LOCK * stretch, 0)
            # A final force-only solve reports the post-slip equilibrium.
            if step > steps or not seed[frame]:
                continue
            work = 0.5 * tension**2 / _LOCK
            excess = np.maximum(0, work / energy[idx, front] - 1)
            damage += dt * excess / _SLIP_TIME
            release = (damage >= 1) & (front < rows)
            front += release
            damage[release] = 0
        tips[frame] = current.reshape(2, 3)
        force[frame] = _HANDLE * (tips[frame] - targets[frame])
        loads[frame] = tension
        tracks[frame] = front
        previous, grip = target, coupling
    broken = np.arange(rows.max()) < tracks[:, :, None]
    return SpreadResult(tips, force, broken, tracks / rows, loads, rows)
