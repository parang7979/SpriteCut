"""Solve leg poses from registered joints and boot placement."""
import math

import numpy as np
from scipy.spatial.transform import Rotation

from .locomotion import leg_geometry
from .rig_gait import leg_angles


def solve_sole_targets(parts, roles, frame, pose, turns):
    """Place each targeted sole in cell space, preserving other authored joints."""
    angles = dict(frame.get("angles", {}))
    pelvis = roles["pelvis"]
    parent = pose[pelvis]
    parent_deg = math.degrees(math.atan2(parent[1, 0], parent[0, 0]))
    for side, spec in frame["sole_targets"].items():
        if not isinstance(spec, dict) or "offset_px" not in spec or spec.keys() - {"offset_px", "angle_deg"}:
            raise ValueError(f"{side}: sole target requires offset_px and optional angle_deg")
        offset = spec["offset_px"]
        degrees = spec.get("angle_deg", 0)
        if (not isinstance(offset, list) or len(offset) != 2
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in [*offset, degrees])):
            raise ValueError(f"{side}: expected finite sole offset [x,y] and angle")
        names, hip, knee, ankle, heel, toe = leg_geometry(parts, roles, side)
        if any(n in angles or n in frame.get("translations", {}) for n in names):
            raise ValueError(f"{side}: sole target already controls thigh, shin and boot transforms")
        ancestor = names[-1]
        while ancestor is not None:
            if any(turns.get(ancestor, ())):
                raise ValueError(f"{side}: planar sole target inherits a depth rotation on {ancestor}")
            ancestor = parts[ancestor].get("parent")

        center = (heel + toe) / 2
        rad = math.radians(degrees)
        c, s = math.cos(rad), math.sin(rad)
        target = center + offset + np.array([[c, -s], [s, c]]) @ (ankle - center)
        local = parent[:2, :2].T @ (target - parent[:2, 2])
        # At the rest ankle preserve even a slightly back-bent authored knee.
        if np.allclose(local, ankle, rtol=0, atol=1e-10):
            thigh = shin = neutral = 0.
        else:
            thigh, shin, neutral = leg_angles(hip, knee, ankle, local)
        angles.update(zip(names, (thigh, shin, neutral + degrees - parent_deg)))
    return angles


def _link_rotation(rest, posed, yaw_deg):
    yaw = Rotation.from_euler("y", yaw_deg, degrees=True)
    initial = yaw.apply(rest) / np.linalg.norm(rest)
    target = posed / np.linalg.norm(posed)
    axis = np.cross(initial, target)
    sine = np.linalg.norm(axis)
    cosine = np.dot(initial, target)
    if sine < 1e-10:
        if cosine > 0:
            return yaw
        # At a half turn choose an axis perpendicular to the link.
        axis = np.cross(initial, np.eye(3)[np.argmin(np.abs(initial))])
        return Rotation.from_rotvec(np.pi * axis / np.linalg.norm(axis)) * yaw
    return Rotation.from_rotvec(axis / sine * np.arctan2(sine, cosine)) * yaw


def planted_leg_angles(rest_joints, hip, ankle, knee_direction, parent_rotation,
                       segment_yaw_deg=(0., 0.)):
    """Return local (planar, pitch, yaw) degrees for thigh, shin and boot.

    rest_joints are the registered hip, knee and ankle XYZ points in pixels.
    hip and ankle are their posed world positions. knee_direction points to
    the desired side of the hip–ankle line in world space. parent_rotation
    is the posed 3x3 world rotation of the thigh's parent. The two yaw hints
    set the twist of the thigh and shin. The boot keeps its rest orientation.
    """
    rest = np.asarray(rest_joints, dtype=float)
    hip, ankle, knee_direction = np.asarray([hip, ankle, knee_direction], dtype=float)
    if (rest.shape != (3, 3) or hip.shape != (3,)
            or not np.isfinite([*rest, hip, ankle, knee_direction]).all()):
        raise ValueError("expected finite XYZ leg joints and knee direction")
    upper, lower = np.diff(rest, axis=0)
    a, b = np.linalg.norm(upper), np.linalg.norm(lower)
    reach = ankle - hip
    distance = np.linalg.norm(reach)
    if (min(a, b, distance) < 1e-8 or distance < abs(a-b) - 1e-8
            or distance > a+b + 1e-8):
        raise ValueError("planted ankle is outside the two-link leg's reach")
    direction = reach / distance
    along = (a*a - b*b + distance*distance) / (2*distance)
    height = np.sqrt(max(0., a*a - along*along))
    knee = hip + along * direction
    if height > 1e-7:
        pole = knee_direction - direction * np.dot(direction, knee_direction)
        length = np.linalg.norm(pole)
        if length < 1e-10:
            raise ValueError("knee direction must point away from the hip–ankle line")
        knee += height * pole / length

    thigh_yaw, shin_yaw = segment_yaw_deg
    thigh = _link_rotation(upper, knee - hip, thigh_yaw)
    shin = _link_rotation(lower, ankle - knee, shin_yaw)
    parent = Rotation.from_matrix(parent_rotation)
    angles = []
    for orientation in (thigh, shin, Rotation.identity()):
        planar, yaw, negative_pitch = (parent.inv() * orientation).as_euler("ZYX", degrees=True)
        angles.append((float(planar), float(-negative_pitch), float(yaw)))
        parent = orientation
    return angles
