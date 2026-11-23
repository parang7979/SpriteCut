"""Find a boot's sole and keep the contact point planted as the boot rolls."""
from math import ceil

import numpy as np


def forefoot_weight(x, joint):
    return np.clip((x - joint["pivot"][0]) / joint["blend_px"] + .5, 0, 1)


def bend_sole(points, joint, radians):
    """Blend the same two rest-space bone transforms as the forefoot skin."""
    pivot = np.asarray(joint["pivot"])
    c, s = np.cos(radians), np.sin(radians)
    bent = (points-pivot) @ [[c,s],[-s,c]] + pivot
    return points + forefoot_weight(points[:,0], joint)[:,None]*(bent-points)


def forefoot_angle(joint, pose):
    """Cancel positive sole pitch progressively; heel strike keeps the rigid shoe."""
    axis = pose[:2, :2] @ (joint["toe"] - joint["heel"])
    pitch = np.arctan2(axis[1], axis[0])
    return -joint["follow"] * pitch if pitch > 1e-10 else 0.0


def bend_planted_sole(points, joint, radians):
    """Bend at the ball while retaining the gait's material toe, heel and ankle."""
    if not radians:
        return points
    ball = joint["pivot"]
    toe = joint["toe"]
    bent = bend_sole(points, joint, radians)
    # Hold the toe in place. The compensating translation blends into the
    # midsole and fades out at the cuff so the leg IK keeps the same ankle.
    toe_shift = bend_sole(toe[None, :], joint, radians)[0] - toe
    restore = np.clip((points[:, 0] - ball[0]) / joint["blend_px"] + 1, 0, 1)
    ankle_y = joint["ankle"][1]
    depth = np.clip((points[:, 1] - ankle_y) / (min(ball[1], toe[1]) - ankle_y), 0, 1)
    return points + depth[:, None] * (bent - points - restore[:, None] * toe_shift)


def forefoot_mesh(bounds, joint):
    """Sample both sole surfaces on the registered pixel grid and hinge boundaries."""
    l, t, r, b = bounds
    ball = joint["pivot"]
    band = ball[0] + joint["blend_px"] * np.array([-1, -.5, 0, .5])
    xs = np.unique(np.clip(np.r_[l:r+1, band, joint["heel"][0], joint["toe"][0]], l, r))
    ys = np.unique(np.clip(np.r_[t:b+1, joint["ankle"][1], ball[1], joint["toe"][1]], t, b))
    xy = np.stack(np.meshgrid(xs, ys), axis=-1).reshape(-1, 2)
    first = np.arange(len(xy)).reshape(len(ys), len(xs))[:-1, :-1].ravel()
    below = first + len(xs)
    faces = np.column_stack((first, first+1, below+1, first, below+1, below)).reshape(-1, 3)
    return xy, faces


def sole_outline(layer, ankle, first_row, *, min_alpha=None):
    """Sample the sole relative to the ankle, optionally at a fixed opacity cutoff."""
    if not 0 <= first_row < layer.height:
        raise ValueError("The sole search must start inside the layer")
    alpha = np.asarray(layer.getchannel("A"))[first_row:]
    if min_alpha is not None:
        if type(min_alpha) is not int or not 1 <= min_alpha <= 255:
            raise ValueError("sole alpha threshold must be an integer in [1,255]")
        alpha = alpha >= min_alpha
    # Legacy rigs use the lowest maximum-opacity sample in each column.
    xs = np.flatnonzero(alpha.any(axis=0))
    if not xs.size:
        raise ValueError("No visible sole in the selected rows")
    bottom = layer.height - np.argmax(alpha[::-1, xs], axis=0)
    return np.column_stack((xs+.5, bottom))-ankle


def contact_offset(outline, angle, posed_outline):
    """Return the ankle offset for a roll in radians; y increases downwards.

    posed_outline(angle) returns the same material points in the same order,
    relative to the rotating ankle, including any bend at the ball of the foot.
    """
    previous = outline
    shift = np.zeros(2)
    steps = max(1, ceil(abs(angle)/.006))
    for step in range(1, steps+1):
        current = posed_outline(step*angle/steps)
        contact = np.argmax((previous[:,1]+current[:,1])*.5)
        shift += previous[contact]-current[contact]
        previous = current
    shift[1] = outline[:,1].max()-previous[:,1].max()
    return shift


def rolling_slip(samples, stride):
    """Peak stance slip in px, following the load-bearing sole material across each step."""
    peaks, residual = {}, {}
    for i in range(2 * len(samples)):
        previous, current = samples[i % len(samples)], samples[(i+1) % len(samples)]
        residual = {name: value for name, value in residual.items() if name in previous and name in current}
        for name in previous.keys() & current.keys():
            a, b = previous[name], current[name]
            support = np.argmax(a[:,1] + b[:,1])
            dx = b[support,0] - a[support,0] + stride/len(samples)
            dy = b[:,1].max() - a[:,1].max()
            residual[name] = residual.get(name, np.zeros(2)) + [dx, dy]
            peaks[name] = max(peaks.get(name, 0), float(np.linalg.norm(residual[name])))
    return peaks
