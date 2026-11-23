"""Extract registered directional part layers from reviewed masks."""
import argparse
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from ..io import load_cell, load_json
from ..review.part_masks import write_parts_review
from .views import DIRECTIONS


def part_ids(records):
    if not isinstance(records, list):
        raise ValueError("expected parts to be a list of anatomical IDs and parents")
    parents = {}
    reserved = {"source", "remainder", "reconstructed", "con", "prn", "aux", "nul"}
    for part in records:
        name = part["id"]
        if (not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", name)
                or name in parents or name in reserved or re.fullmatch(r"(com|lpt)[1-9]", name)):
            raise ValueError(f"invalid, reserved or duplicate part id: {name}")
        parents[name] = part.get("parent")
    if not parents:
        raise ValueError("expected at least one part")
    for name in parents:
        chain = set()
        node = name
        while node is not None:
            if node in chain or node not in parents:
                raise ValueError(f"{name}: cyclic or unknown parent {node}")
            chain.add(node)
            node = parents[node]
    return list(parents)


def check_point(point, label, size):
    if (not isinstance(point, list) or len(point) != 2
            or any(type(v) not in (int, float) or not math.isfinite(v)
                   or not 0 <= v <= limit for v, limit in zip(point, size))):
        raise ValueError(f"{label}: expected finite cell coordinates [x,y]")


def extract_view(source, name, parts, names, root, folder):
    size = source.size
    if not isinstance(parts, dict) or parts.keys() != set(names):
        raise ValueError(f"{name}: declare each part, including hidden or unreviewed parts")
    pixels = np.asarray(source)
    foreground = pixels[:, :, 3] > 0
    if not foreground.any():
        raise ValueError(f"{name}: source has no visible pixels")
    claimed = np.zeros(foreground.shape, dtype=bool)
    records = {}
    folder.mkdir()
    for index, key in enumerate(names):
        spec = parts[key]
        if not isinstance(spec, dict):
            raise ValueError(f"{name}/{key}: expected a part record")
        visibility = spec.get("visibility", "visible")
        if visibility in ("hidden", "unreviewed"):
            if "mask" in spec:
                raise ValueError(f"{name}/{key}: {visibility} part cannot have a mask")
            records[key] = {"visibility": visibility}
            continue
        if visibility not in ("visible", "partial"):
            raise ValueError(f"{name}/{key}: unknown visibility {visibility}")
        mask = load_cell(root/spec["mask"], size, mask=True)
        if np.any(claimed & mask):
            raise ValueError(f"{name}/{key}: masks overlap")
        claimed |= mask
        selected = mask & foreground
        if not selected.any():
            raise ValueError(f"{name}/{key}: mask contains no visible pixels")
        check_point(spec["pivot"], f"{name}/{key}/pivot", size)
        landmarks = spec.get("landmarks", {})
        if not isinstance(landmarks, dict):
            raise ValueError(f"{name}/{key}: expected named landmarks")
        for label, point in landmarks.items():
            check_point(point, f"{name}/{key}/{label}", size)
        order = spec.get("order", index)
        if type(order) is not int:
            raise ValueError(f"{name}/{key}: order must be an integer")
        layer = Image.fromarray(np.where(selected[:, :, None], pixels, 0))
        layer.save(folder/f"{key}.png")
        records[key] = {"visibility": visibility, "file": f"{name}/{key}.png",
                        "pivot": spec["pivot"], "landmarks": landmarks, "order": order,
                        "pixels": int(selected.sum()), "bounds": layer.getchannel("A").getbbox()}

    # Keep even the RGB of fully transparent source pixels in the remainder.
    remainder = Image.fromarray(np.where((claimed & foreground)[:, :, None], 0, pixels))
    remainder.save(folder/"remainder.png")
    reconstructed = remainder.copy()
    layers = [p for p in records.values() if "file" in p]
    for part in sorted(layers, key=lambda p: p["order"]):
        with Image.open(folder.parent/part["file"]) as layer:
            reconstructed.alpha_composite(layer)
    difference = np.any(np.asarray(reconstructed) != pixels, axis=2)
    if difference.any():
        raise ValueError(f"{name}: reconstruction differs at {difference.sum()} pixels")
    reconstructed.save(folder/"reconstructed.png")
    return {"parts": records, "remainder": f"{name}/remainder.png",
            "reconstructed": f"{name}/reconstructed.png", "difference_pixels": int(difference.sum()),
            "foreground_pixels": int(foreground.sum()), "remainder_pixels": int((foreground & ~claimed).sum())}


def rotation_pair(first, second):
    states = (first["visibility"], second["visibility"])
    common = sorted(first.get("landmarks", {}).keys() & second.get("landmarks", {}).keys())
    if "unreviewed" in states:
        status = "unreviewed"
    elif "hidden" in states:
        status = "hidden"
    elif "partial" in states:
        status = "partial"
    else:
        distinct_pair = any(all(record["landmarks"][a] != record["landmarks"][b] for record in (first, second))
                            for i, a in enumerate(common) for b in common[i+1:])
        status = "ready" if distinct_pair else "needs_landmarks"
    return {"status": status, "common_landmarks": common}


def split_parts(manifest, output, prepared_views=None):
    manifest, output = Path(manifest), Path(output)
    data = load_json(manifest)
    if (data["version"] != 1 or not isinstance(data["views"], dict) or not data["views"]
            or data["views"].keys() - set(DIRECTIONS)):
        raise ValueError("expected a version 1 parts manifest with canonical direction names")
    names = part_ids(data["parts"])
    paths = {}
    size = None
    pivot = data.get("pivot")
    if prepared_views is not None:
        prepared_views = Path(prepared_views)
        prepared = load_json(prepared_views)
        if prepared["version"] != 1:
            raise ValueError("expected version 1 prepared views")
        for entry in prepared["views"]:
            direction = entry["direction"]
            if direction in paths or direction not in DIRECTIONS:
                raise ValueError(f"duplicate or unknown prepared direction: {direction}")
            paths[direction] = prepared_views.parent/entry["file"]
        missing = data["views"].keys() - paths.keys()
        if missing:
            raise ValueError(f"missing prepared directions: {sorted(missing)}")
        size = tuple(prepared["cell"])
        if pivot is not None and prepared.get("pivot", pivot) != pivot:
            raise ValueError("manifest and prepared views have different ground pivots")
        pivot = prepared.get("pivot", pivot)
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        bundle = Path(tmp)/"bundle"
        bundle.mkdir()
        views = {}
        for name in DIRECTIONS:
            if name not in data["views"]:
                continue
            view = data["views"][name]
            if prepared_views is None and "image" not in view:
                raise ValueError(f"{name}: missing image; provide image or registered --views")
            image = paths[name] if prepared_views is not None else manifest.parent/view["image"]
            with Image.open(image) as im:
                if size is not None and im.size != size:
                    raise ValueError(f"{name}: expected registered cell size {size}, got {im.size}")
                size = im.size
                views[name] = extract_view(im.convert("RGBA"), name, view["parts"], names, manifest.parent, bundle/name)
        pairs = [{"from": a, "to": b, "parts": {k: rotation_pair(views[a]["parts"][k], views[b]["parts"][k])
                                                  for k in names}}
                 for a, b in zip(DIRECTIONS, DIRECTIONS[1:]) if a in views and b in views]
        index = {"version": 1, "cell": size, "parts": data["parts"], "views": views, "rotation_pairs": pairs}
        if pivot is not None:
            check_point(pivot, "ground pivot", size)
            index["pivot"] = pivot
        (bundle/"index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
        write_parts_review(bundle, index)
        bundle.rename(output)
    return output/"index.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut parts", description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--views", type=Path, help="prepared views.json supplying registered source cells")
    args = parser.parse_args(argv)
    try:
        print(split_parts(args.manifest, args.output, args.views))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
