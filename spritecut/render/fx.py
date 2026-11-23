"""Render a PixelFX one-shot and review it over a timed SpriteCut clip."""
import argparse
from bisect import bisect_right
from itertools import accumulate
import json
from math import isfinite
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def ends(frames, key):
    durations = [frame[key] for frame in frames]
    if not durations or any(type(ms) is not int or ms <= 0 for ms in durations):
        raise ValueError("Frame durations must be positive integer milliseconds")
    return list(accumulate(durations))


def tiles(image_path, records):
    with Image.open(image_path) as image:
        sheet = image.convert("RGBA")
    result = []
    for frame in records:
        x, y, w, h = (frame[k] for k in ("x", "y", "w", "h"))
        if min(x, y) < 0 or min(w, h) <= 0 or x+w > sheet.width or y+h > sheet.height:
            raise ValueError("Frame outside source sheet")
        result.append(sheet.crop((x, y, x+w, y+h)))
    return result


def point(value):
    if len(value) != 2 or not all(isfinite(v) for v in value):
        raise ValueError("Expected a finite [x, y] position")
    return tuple(round(v) for v in value)


def compose(recipe, root, output):
    manifest = (root / recipe["clips"]).resolve()
    actor = read(manifest)["clips"][recipe["clip"]]
    body = tiles(manifest.parent / actor["maps"]["color"], actor["frames"])
    body_ends = ends(actor["frames"], "ms")
    cue = recipe["cueFrame"]
    if type(cue) is not int or not 0 <= cue < len(body):
        raise ValueError("cueFrame must index an actor frame, starting at zero")
    anchor = recipe["anchor"]
    if "points" in anchor:
        positions = list(map(point, anchor["points"]))
        if len(positions) != len(body):
            raise ValueError("Supply one anchor point per actor frame")
    else:
        positions = [point(anchor["point"])] * len(body)
    mode = anchor["mode"]
    if mode not in ("release", "follow"):
        raise ValueError("anchor.mode must be release or follow")
    if mode == "release":
        positions = [positions[cue]] * len(body)

    atlas = read(output / "effect.json")
    effect = tiles(output / atlas["meta"]["image"], [f["frame"] for f in atlas["frames"]])
    px, py = point(atlas["meta"]["pixelfx"]["pivot"])
    fx_ends = ends(atlas["frames"], "duration")
    start = body_ends[cue-1] if cue else 0
    ticks = sorted({0, start, *body_ends, *(start+t for t in fx_ends)})
    left = min(0, min(x-px for x, y in positions[cue:]))
    top = min(0, min(y-py for x, y in positions[cue:]))
    width = max(body[0].width, max(x-px+effect[0].width for x, y in positions[cue:])) - left
    height = max(body[0].height, max(y-py+effect[0].height for x, y in positions[cue:])) - top
    preview, durations = [], []
    for time, next_time in zip(ticks, ticks[1:]):
        index = min(bisect_right(body_ends, time), len(body)-1)
        frame = Image.new("RGBA", (width, height), recipe.get("background", "#363433"))
        frame.alpha_composite(body[index], (-left, -top))
        fi = bisect_right(fx_ends, time-start)
        if time >= start and fi < len(effect):
            x, y = positions[index]
            frame.alpha_composite(effect[fi], (x-px-left, y-py-top))
        preview.append(frame.convert("RGB"))
        durations.append(next_time-time)
    preview[0].save(output / "preview.webp", save_all=True, append_images=preview[1:],
                    duration=durations, loop=0, lossless=True)
    return start


def render(recipe_path, output, pixelfx_root):
    recipe_path = recipe_path.resolve()
    recipe = read(recipe_path)
    if recipe.get("version") != 1:
        raise ValueError("Expected FX recipe version 1")
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    if not pixelfx_root or not (Path(pixelfx_root) / "tools/lib/fxlib.mjs").is_file():
        raise ValueError("Set PIXELFX_ROOT or pass --pixelfx-root for the PixelFX checkout")
    output.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PIXELFX_ROOT": str(Path(pixelfx_root).resolve())}
    with TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp) / "render"
        work.mkdir()
        subprocess.run(["node", str(Path(__file__).with_name("pixelfx.mjs")), str(recipe_path),
                        str(work)], env=env, check=True)
        start = compose(recipe, recipe_path.parent, work)
        work.rename(output)
    return start


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut fx", description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pixelfx-root", default=os.environ.get("PIXELFX_ROOT"))
    args = parser.parse_args(argv)
    try:
        start = render(args.recipe, args.output, args.pixelfx_root)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"{args.output}: effect starts at {start} ms")
