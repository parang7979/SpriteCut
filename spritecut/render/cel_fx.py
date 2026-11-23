"""Bake layered instances of a hand-drawn RGBA cel strip as a one-shot."""
import argparse
import json
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from ..io import load_json
from .bake import bake


def integer(value, minimum):
    if type(value) is not int or value < minimum:
        raise ValueError(f"Expected an integer >= {minimum}, got {value!r}")
    return value


def point(value):
    if len(value) != 2 or not all(type(n) in (int, float) and isfinite(n) for n in value):
        raise ValueError("Expected a finite [x, y] point")
    return value


def render(path, output):
    data = load_json(path)
    if data["version"] != 1:
        raise ValueError("Expected cel-fx version 1")
    ms = integer(data["frame_ms"], 1)
    holds = [integer(n, 1) for n in data["holds"]]
    src = (path.parent / data["strip"]).resolve()
    with Image.open(src) as image:
        if image.mode != "RGBA" or not holds or image.width % len(holds):
            raise ValueError("Supply a horizontal RGBA strip with one equal cell per hold")
        w, h = image.width // len(holds), image.height
    px, py = point(data["source_pivot"])
    pivot = point(data["pivot"])
    cell = [integer(n, 1) for n in point(data["cell"])]
    sequence = [i for i, hold in enumerate(holds) for _ in range(hold)]
    corners = [(0, 0), (w, 0), (0, h), (w, h)]
    instances = data["instances"]
    if not instances:
        raise ValueError("Supply at least one instance in back-to-front order")
    last = max(integer(item["delay"], 0) for item in instances) + len(sequence)
    frames = [{"ms": ms, "vertices": []} for _ in range(last + 1)]
    uv, triangles = [], []
    for item in instances:
        x0, y0 = point(item["start"])
        x1, y1 = point(item["end"])
        scale = item["scale"]
        if type(scale) not in (int, float) or not isfinite(scale) or scale <= 0:
            raise ValueError("Instance scale must be positive and finite")
        sign = -1 if item.get("mirror_x", False) else 1
        for cel in range(len(holds)):
            base = len(uv)
            uv.extend([[cel * w + x, y] for x, y in corners])
            triangles.extend([[base, base+1, base+2], [base+1, base+3, base+2]])
            for i, frame in enumerate(frames):
                age = i - item["delay"]
                if not 0 <= age < len(sequence) or sequence[age] != cel:
                    frame["vertices"].extend([[0, 0]] * 4)
                    continue
                travel = 1 - (1 - age / max(1, len(sequence) - 1)) ** 2
                cx = pivot[0] + x0 + (x1 - x0) * travel
                cy = pivot[1] + y0 + (y1 - y0) * travel
                frame["vertices"].extend([[cx + (x-px)*scale*sign, cy + (y-py)*scale] for x, y in corners])
    recipe = {"version": 1, "cell": cell, "pivot": pivot, "uv": uv, "triangles": triangles,
              "materials": {"color": str(src)},
              "clips": {data["clip"]: {"loop": False, "frames": frames}}}
    with TemporaryDirectory() as tmp:
        compiled = Path(tmp) / "recipe.json"
        compiled.write_text(json.dumps(recipe), encoding="utf-8")
        return bake(compiled, output)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut cel-fx", description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        print(render(args.recipe, args.output))
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
