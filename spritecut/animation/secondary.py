"""Periodic, owner-local deformation driven by registered grayscale influence masks."""
from dataclasses import dataclass
from pathlib import Path
import math

import numpy as np
from PIL import Image

from ..io import load_json, read_cell


@dataclass
class Influence:
    weights: np.ndarray
    lag: float
    gain: np.ndarray
    limit: float
    chain: np.ndarray | None


@dataclass
class Owner:
    coverage: np.ndarray
    influences: list


def corner_weights(weights, coverage):
    """Average cells incident to each vertex. A pinned ink cell fixes all four of its corners."""
    h, w = coverage.shape
    totals = np.zeros((h+1, w+1))
    counts = np.zeros_like(totals)
    pinned = np.zeros_like(totals, dtype=bool)
    for y, x in ((0,0), (0,1), (1,0), (1,1)):
        area = np.s_[y:y+h, x:x+w]
        totals[area] += weights
        counts[area] += coverage
        pinned[area] |= coverage & (weights == 0)
    return np.where(pinned, 0, totals / np.maximum(1, counts) / 255)


def build_secondary(character_root, character, direction, parts, motion_config):
    """Resolve the selected layers for one registered direction. Timing uses cycle fractions."""
    settings = motion_config.get("secondary", [])
    if not isinstance(settings, list):
        raise ValueError("secondary must be a list")
    if not settings:
        return {}
    root = Path(character_root)
    if not character.get("influences"):
        raise ValueError("secondary requires a character influence index")
    path = root / character["influences"]
    index = load_json(path)
    if index.get("version") != 1 or direction not in index.get("views", {}):
        raise ValueError("expected a v1 influence index for the requested direction")
    size = tuple(index["cell"])
    sources = index["views"][direction]["weights"]
    parts_root = (root / character["parts"]).parent
    plan, used = {}, set()
    for config in settings:
        required = {"layer", "lag_phase", "gain", "max_px"}
        if not isinstance(config, dict) or not required <= config.keys() or config.keys() - required - {"chain"}:
            raise ValueError("secondary expects layer, lag_phase, gain and max_px")
        layer = config["layer"]
        if not isinstance(layer, str) or layer in used or layer not in sources or layer not in index["layers"]:
            raise ValueError(f"duplicate or unknown secondary layer: {layer}")
        used.add(layer)
        owner = index["layers"][layer]["owner"]
        if owner not in parts or "file" not in parts[owner]:
            raise ValueError(f"{layer}: expected a prepared owner part")
        lag, limit, gain = config["lag_phase"], config["max_px"], config["gain"]
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (lag, limit)) or not 0 <= lag < 1 or limit < 0:
            raise ValueError(f"{layer}: lag_phase must be in [0, 1) and max_px must be nonnegative")
        if not isinstance(gain, list) or len(gain) != 2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in gain):
            raise ValueError(f"{layer}: gain must be a finite [x, y] vector")
        chain = None
        if "chain" in config:
            marks = config["chain"]
            landmarks = parts[owner].get("landmarks", {})
            if not isinstance(marks, list) or len(marks) != 3 or any(not isinstance(m,str) or m not in landmarks for m in marks):
                raise ValueError(f"{layer}: chain needs three owner landmark names, root to tip")
            chain = np.array([landmarks[m] for m in marks], dtype=float)
            if (chain.shape != (3, 2) or not np.isfinite(chain).all()
                    or min(np.linalg.norm(chain[1]-chain[0]), np.linalg.norm(chain[2]-chain[1]),
                           np.linalg.norm(chain[2]-chain[0])) < 1e-6):
                raise ValueError(f"{layer}: expected three distinct finite chain landmarks")
        if owner not in plan:
            image = read_cell(parts_root / parts[owner]["file"], size)
            plan[owner] = Owner(np.asarray(image.getchannel("A")) > 0, [])
        target = plan[owner]
        with Image.open(path.parent / sources[layer]) as image:
            if image.mode != "L" or image.size != size:
                raise ValueError(f"{layer}: expected an 8-bit registered grayscale cell")
            weights = np.array(image)
        if weights[~target.coverage].any():
            raise ValueError(f"{layer}: weights extend outside owner {owner}")
        if weights.any() and lag and limit and any(gain):
            target.influences.append(Influence(corner_weights(weights, target.coverage), lag, np.array(gain), limit, chain))
    return {name: target for name, target in plan.items() if target.influences}


def geometry_for(owner, bounds, plan):
    """Mesh weighted pixels at native resolution; collapse rigid runs into rectangles."""
    if owner not in plan:
        return None
    target = plan[owner]
    l, t, r, b = bounds
    corner = np.maximum.reduce([s.weights[t:b+1, l:r+1] for s in target.influences]) > 0
    flexible = corner[:-1,:-1] | corner[1:,:-1] | corner[1:,1:] | corner[:-1,1:]
    ink = target.coverage[t:b, l:r]
    if not np.any(flexible & ink):
        return None
    # All vertices along a boundary shared by a rigid run and a flexible
    # pixel are pinned. Merging such runs leaves the textured edge identical.
    rectangles = []
    active = {}
    for y, row in enumerate(ink & ~flexible, start=t):
        edges = np.flatnonzero(np.diff(row.astype(int), prepend=0, append=0)).reshape(-1,2) + l
        runs = {tuple(run) for run in edges}
        for (x0,x1), y0 in active.items():
            if (x0,x1) not in runs:
                rectangles.append((x0,y0,x1,y))
        active = {run:active.get(run,y) for run in runs}
    rectangles.extend((x0,y0,x1,b) for (x0,x1),y0 in active.items())
    for y, x in np.argwhere(flexible & ink):
        rectangles.append((l+x, t+y, l+x+1, t+y+1))
    ids, faces = {}, []
    for x0, y0, x1, y1 in rectangles:
        corners = ((x0,y0),(x1,y0),(x1,y1),(x0,y1))
        a,b,c,d = (ids.setdefault(p, len(ids)) for p in corners)
        faces.extend(((a,b,c),(a,c,d)))
    return np.array(list(ids), dtype=float), np.array(faces, dtype=int)


def chain_offset(vertices, chain, offset, limit):
    """Distribute a delayed tip target across a root and a softly blended middle joint."""
    root, middle, tip = chain
    axis = tip - root
    target = axis + offset
    angle = math.atan2(axis[0]*target[1] - axis[1]*target[0], np.dot(axis, target))
    outer = tip - middle
    distal = np.clip((vertices-middle) @ outer / np.dot(outer, outer), 0, 1)

    def rotate(points, radians):
        c, s = np.cos(radians), np.sin(radians)
        return np.column_stack((c*points[:,0] - s*points[:,1], s*points[:,0] + c*points[:,1]))

    local = rotate(vertices-middle, distal * angle * .60) + middle
    posed = rotate(local-root, angle*.72) + root
    axial = axis * (np.dot(offset, axis) / np.dot(axis, axis))
    delta = posed - vertices + axial
    magnitude = np.linalg.norm(delta, axis=1, keepdims=True)
    return delta * np.minimum(1, limit / np.maximum(magnitude, 1e-12))


def deform(owner, rest_vertices_xy, plan, phase, driver):
    """Lag relative to the current body driver, then pass the local result to the rigid owner."""
    if owner not in plan:
        return rest_vertices_xy
    vertices = np.asarray(rest_vertices_xy, dtype=float)
    x, y = vertices.astype(int).T
    result = vertices.copy()
    now = driver(phase % 1)
    for influence in plan[owner].influences:
        difference = driver((phase-influence.lag) % 1) - now
        offset = difference * influence.gain
        distance = np.linalg.norm(offset)
        if distance > influence.limit:
            offset *= influence.limit / distance
        if influence.chain is not None:
            offset = chain_offset(vertices, influence.chain, offset, influence.limit)
        result += influence.weights[y,x,None] * offset
    return result
