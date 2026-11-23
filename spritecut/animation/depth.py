"""Orthographic projection of articulated cutout pixels with authored relief."""
import math

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates


def load_depth(settings, root, size, parts, count):
    if not isinstance(settings, dict) or settings.keys() - {"frames", "surfaces"}:
        raise ValueError("depth_motion expects frames and optional surfaces")
    frames = settings.get("frames")
    if not isinstance(frames, list) or len(frames) != count:
        raise ValueError("depth_motion.frames must match the motion frame count")
    for turns in frames:
        if not isinstance(turns, dict) or turns.keys() - parts.keys():
            raise ValueError("depth rotation must name registered parts")
        for angles in turns.values():
            if (not isinstance(angles, list) or len(angles) != 2
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in angles)):
                raise ValueError("depth rotation expects finite [pitch, yaw] degrees")
    surfaces = settings.get("surfaces", {})
    if not isinstance(surfaces, dict) or surfaces.keys() - parts.keys():
        raise ValueError("depth surfaces must name registered parts")
    maps = {}
    for name, spec in surfaces.items():
        if not isinstance(spec, dict) or set(spec) != {"map", "range_px"}:
            raise ValueError("depth surface expects map and range_px")
        scale = spec["range_px"]
        if type(scale) not in (int, float) or not math.isfinite(scale) or scale <= 0:
            raise ValueError("depth surface range_px must be positive")
        with Image.open(root/spec["map"]) as image:
            if image.size != size or image.mode != "L":
                raise ValueError("depth surface must be an 8-bit grayscale registered cell")
            heights = np.asarray(image, dtype=float) * (scale / 255)
        maps[name] = heights - sample_height(heights, [parts[name]["pivot"]])[0]
    return frames, maps


def sample_height(surface, xy):
    if surface is None:
        return np.zeros(len(xy))
    return map_coordinates(surface, (np.asarray(xy).T - .5)[::-1], order=1, mode="nearest")


def surface_mesh(bounds):
    left, top, right, bottom = bounds
    y, x = np.mgrid[top:bottom+1, left:right+1]
    grid = np.arange(x.size).reshape(x.shape)
    a, b, c, d = grid[:-1,:-1], grid[:-1,1:], grid[1:,1:], grid[1:,:-1]
    return np.column_stack((x.ravel(), y.ravel())), np.stack((a,b,c,a,c,d), axis=-1).reshape(-1,3)


def spatial_pose(parts, planar, turns, maps):
    """Compose local pitch/yaw before the existing screen-plane transform."""
    def lift(matrix):
        result = np.eye(4)
        result[:2,:2] = matrix[:2,:2]
        result[:2,3] = matrix[:2,2]
        return result

    world = {None: lift(planar[None])}
    def resolve(name):
        if name not in world:
            part = parts[name]
            parent = part.get("parent")
            local = lift(np.linalg.solve(planar[parent], planar[name]))
            pitch, yaw = np.radians(turns.get(name, [0,0]))
            cp, sp, cy, sy = np.cos(pitch), np.sin(pitch), np.cos(yaw), np.sin(yaw)
            rotate = np.eye(4)
            rotate[:3,:3] = [[cy,-sy*sp,sy*cp], [0,cp,sp], [-sy,-cy*sp,cy*cp]]
            pivot = np.array([*part["pivot"], 0.])
            rotate[:3,3] = pivot - rotate[:3,:3] @ pivot
            local[2,3] = sample_height(maps.get(parent), [part["pivot"]])[0]
            world[name] = resolve(parent) @ local @ rotate
        return world[name]
    for name in parts:
        resolve(name)
    return world


def transform_pixels(xy, z, matrix):
    return xy @ matrix[:3,:2].T + z[:,None]*matrix[:3,2] + matrix[:3,3]
