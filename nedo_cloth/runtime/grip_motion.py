"""Editable two-hand pull for the hand-tear operator. No solver dependencies."""
import math
import numpy as np


def weights(rest):
    """Elliptical finger pads on the example, in metres, Y up."""
    delta = rest[:, None, :2] - np.array([[[-.052, 0.], [.052, 0.]]])
    distance = np.linalg.norm(delta / [.014, .017], axis=2)
    w = np.clip((1. - distance) * 2.2, 0., 1.)
    for col in range(2):
        w[np.argmin(distance[:, col]), col] = 1.
    return w.astype(np.float32)


def net_weakness(x, z):
    """A worn vertical band between the grips, with a soft transition."""
    worn = np.exp(-((x / .016)**2 + (z / .118)**2))
    return np.where(worn > .015, worn, 0.).astype(np.float32)


def smooth(t):
    t = max(0., min(1., t))
    return t * t * (3. - 2. * t)


def pressure(frame, start, close, release, end):
    if frame < start or (release and frame >= end):
        return 0.
    if release and frame > release:
        return 1. - smooth((frame - release) / (end - release))
    return smooth((frame - start) / (close - start)) if frame < close else 1.


def pose(frame, start, close, release, end, side, fabric):
    """Blender (translation in m, XYZ Euler, scale) in a local Z-up frame.

    Lift the pinch off the surface before opposing the grips. A small lead of
    the dominant hand and a wrist roll put the cloth in mixed tension/shear.
    Only controller motion is authored. No damage or split timing is keyed.
    """
    s = side
    duration = max(1, release - close) if release else 20
    t = (frame - close) / duration
    pinch = smooth((frame - start) / max(1, close - start))
    gather = smooth((t + .13) / .30)
    preload = smooth(t / .32)
    lead = .036 if side < 0 else 0.
    yank = smooth((t - .30 - lead) / .235)
    recoil = smooth((t - .535 - lead) / .19)
    tug = smooth((t - .73) / .205)
    let_go = smooth((frame - release) / max(1, end - release)) if release else 0.
    away = smooth((frame - end + 1) / 10.) if release else 0.
    travel = {"FISHNET": .067, "STOCKING": .059, "WOVEN": .045}[fabric]
    reach = travel * (.113 * preload + .94 * yank - .157 * recoil + .165 * tug)
    dx = s * (reach * (1 + .055 * s) - .002 * gather + .070 * away)
    dy = -.003 * pinch - .016 * gather - (.026 + .009*s) * yank + .009 * recoil
    dy -= .006 * let_go + .064 * away
    dz = .002 * pinch - .003 * gather + s * (.004 * preload + .014 * yank - .005 * recoil)
    dz -= (.028 - s * .016) * away
    roll = s * (.05 * gather + .095 * yank - .063 * recoil)
    twist = (.08 * gather + .075 * yank - .08 * let_go)
    # Slight convergence of the pads gathers fabric at the fingertips.
    scale = 1. - .19 * (pinch - let_go)
    return (dx, dy, dz), (s*twist, -.09*yank, roll), (scale, 1., math.sqrt(max(.5, scale)))
