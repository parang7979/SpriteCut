"""Transfer tracked landmarks or projected Blender bones to a registered character."""
import argparse
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .character import validate_motion
from .arm_surfaces import arm_surfaces
from .reference_frames import read_frames
from .rig import pose_transforms
from ..io import load_json


def xy(value):
    p = np.asarray(value, dtype=float)
    if p.shape != (2,) or not np.isfinite(p).all():
        raise ValueError("expected a finite [x, y] point")
    return p


def pixels(image):
    background = Image.new("RGBA", image.size, (127, 127, 127, 255))
    background.alpha_composite(image)
    return np.asarray(background.convert("RGB"), dtype=np.float32)


def follow(previous, current, point, radius, search):
    x, y = np.rint(point).astype(int)
    h, w = current.shape[:2]
    # Use identical extents at the edge, without adding a false border feature.
    left, right = min(radius, x), min(radius, w-1-x)
    top, bottom = min(radius, y), min(radius, h-1-y)
    template = previous[y-top:y+bottom+1, x-left:x+right+1]
    best = (math.inf, math.inf)
    shift = (0, 0)
    for dy in range(max(-search, top-y), min(search, h-1-y-bottom)+1):
        for dx in range(max(-search, left-x), min(search, w-1-x-right)+1):
            patch = current[y+dy-top:y+dy+bottom+1, x+dx-left:x+dx+right+1]
            error = float(np.mean(np.abs(patch-template)))
            rank = (error, dx*dx+dy*dy)
            if rank < best:
                best, shift = rank, (dx, dy)
    ambiguous = template.std(axis=(0, 1)).max() < 3 or best[0] > 35
    return (point + shift).tolist(), bool(ambiguous)


def track_frames(frames, source):
    keys = source["keypoints"]
    if not isinstance(keys.get("0"), dict) or not keys["0"]:
        raise ValueError("source.keypoints needs named landmarks at frame 0")
    names = keys["0"].keys()
    radius, search = source.get("patch_radius", 3), source.get("search_radius", 6)
    if any(type(n) is not int or n < 1 for n in (radius, search)):
        raise ValueError("tracking radii must be positive integers")
    samples = []
    previous = None
    for i, (image, ms) in enumerate(frames):
        current = pixels(image)
        if previous is not None and current.shape != previous.shape:
            raise ValueError("tracking requires frames with a common registered size")
        manual = keys.get(str(i), {})
        if manual.keys() - names:
            raise ValueError(f"frame {i} adds unknown landmarks")
        points, review = {}, []
        for name in names:
            if name in manual:
                point = xy(manual[name])
                if not (0 <= point[0] <= image.width-1 and 0 <= point[1] <= image.height-1):
                    raise ValueError(f"frame {i}: {name} outside image")
                points[name] = point.tolist()
            else:
                points[name], uncertain = follow(previous, current, xy(samples[-1]["points"][name]), radius, search)
                if uncertain:
                    review.append(name)
        samples.append({"ms": ms, "points": points, "manual": list(manual), "review": review})
        previous = current
    if set(keys) - {str(i) for i in range(len(samples))}:
        raise ValueError("keypoint correction refers to a missing frame")
    return samples


def heading(a, b):
    dx, dy = xy(b) - xy(a)
    if math.hypot(dx, dy) < 1e-6:
        raise ValueError("projected segment has zero length")
    return math.degrees(math.atan2(dy, dx))


def signed(angle):
    return (angle + 180) % 360 - 180


def make_motion(parts, spec, samples):
    pose_transforms(parts, {})  # Validate the same parent graph used by animate.
    links = spec["segments"]
    root = spec.get("root")
    if not samples or not (links or root):
        raise ValueError("expected sampled motion and mapped segments or a root")
    rest = {}
    parents = {}
    for part, link in links.items():
        tip = link["tip"]
        end = parts[tip]["pivot"] if isinstance(tip, str) else tip
        rest[part] = heading(parts[part]["pivot"], end)
        parent = parts[part].get("parent")
        while parent is not None and parent not in links:
            parent = parts[parent].get("parent")
        parents[part] = parent
    if root and (root["part"] not in parts or parts[root["part"]].get("parent")):
        raise ValueError("root translation must map to a registered root part")
    poses = []
    for i, sample in enumerate(samples):
        points = sample["points"]
        rotations = {None: 0.0}
        for part, link in links.items():
            a, b = link["points"]
            try:
                rotations[part] = heading(points[a], points[b]) - rest[part] + link.get("offset_deg", 0)
                if not math.isfinite(rotations[part]):
                    raise ValueError("invalid offset_deg")
            except (ValueError, KeyError) as error:
                raise ValueError(f"frame {i}, segment {part}: {error}") from error
        pose = {"ms": sample["ms"], "contacts": [],
                "angles": {p: round(signed(rotations[p]-rotations[parents[p]]), 5) for p in links}}
        if root:
            name = root["point"]
            delta = xy(points[name]) - xy(samples[0]["points"][name])
            pose["translations"] = {root["part"]: (delta * xy(root["scale"])).round(5).tolist()}
        poses.append(pose)
    motion = {"version": 1, "clip": spec["clip"], "loop": spec.get("loop", False), "poses": poses}
    validate_motion(motion)
    return motion


def retarget(character_path, spec_path, output, *, ffmpeg="ffmpeg", ffprobe="ffprobe", blender="blender"):
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    spec, character = load_json(spec_path), load_json(character_path)
    source = spec["source"]
    path = (spec_path.parent / source["file"]).resolve()
    index = load_json(character_path.parent / character["parts"])
    view = index["views"][character["direction"]]["parts"]
    parts = {p["id"]: {**p, **view[p["id"]]} for p in index["parts"] if "pivot" in view[p["id"]]}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        bundle = Path(temp)/"result"
        bundle.mkdir()
        if path.suffix.lower() == ".blend":
            worker = Path(__file__).with_name("blender_landmarks.py")
            sample_path = Path(temp).resolve()/"projection.json"
            subprocess.run([blender, "--background", "--factory-startup", "--disable-autoexec", str(path),
                            "--python-exit-code", "1", "--python", str(worker), "--",
                            str(spec_path.resolve()), str(sample_path)], check=True)
            samples = load_json(sample_path)
            if "arm_surfaces" in source:
                for sample, surfaces in zip(samples, arm_surfaces(samples, source["arm_surfaces"])):
                    sample["arm_surfaces"] = surfaces
                    del sample["_surface_input"]
        else:
            if "arm_surfaces" in source:
                raise ValueError("source.arm_surfaces requires Blender world landmarks")
            samples = track_frames(read_frames(path, source, ffmpeg, ffprobe), source)
        motion = make_motion(parts, spec, samples)
        for filename, data in (("motion.json", motion), ("landmarks.json", samples)):
            (bundle/filename).write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")
        bundle.rename(output)
    return output/"motion.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut retarget", description=__doc__)
    for name in ("character", "spec", "output"):
        parser.add_argument(name, type=Path)
    for name in ("ffmpeg", "ffprobe", "blender"):
        parser.add_argument("--"+name, default=name)
    args = parser.parse_args(argv)
    try:
        print(retarget(args.character, args.spec, args.output, ffmpeg=args.ffmpeg,
                       ffprobe=args.ffprobe, blender=args.blender))
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
