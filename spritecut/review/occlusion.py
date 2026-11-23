"""Inspect what a pivot rotation reveals behind one directional part."""
import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from .drawing import font
from ..prepare.parts import check_point
from ..prepare.repairs import compose_repaired, draw_channels
from ..io import load_cell, load_json


def review_sheet(rest, pose, candidates, path):
    overlay = pose.copy()
    tint = Image.new("RGBA", pose.size, (255, 161, 73))
    tint.putalpha(Image.fromarray(candidates.astype(np.uint8)*190))
    overlay.alpha_composite(tint)
    scale = max(1, min(6, 220//max(rest.size)))
    tile_w, tile_h = rest.width*scale, rest.height*scale
    panel_w = max(tile_w+12, 110)
    panel = Image.new("RGB", (panel_w*3, tile_h+40), "#192731")
    draw = ImageDraw.Draw(panel)
    for i, (im, title) in enumerate(((rest, "Rest"), (pose, "Posed"), (overlay, "Candidates"))):
        tile = Image.new("RGBA", im.size, "#405462")
        tile.alpha_composite(im)
        panel.paste(tile.resize((tile_w, tile_h), Image.Resampling.NEAREST),
                    (i*panel_w+(panel_w-tile_w)//2, 32))
        draw.text((i*panel_w+panel_w//2, 7), title, font=font(15), fill="white", anchor="mt")
    panel.save(path)


def inspect_exposure(index_path, direction, part, output, angle, underpaint=None):
    index_path, output = Path(index_path), Path(output)
    index = load_json(index_path)
    if index["version"] != 1 or direction not in index["views"]:
        raise ValueError("expected a version 1 parts index containing the selected direction")
    if not math.isfinite(angle):
        raise ValueError("angle must be finite")
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    view = index["views"][direction]
    parts = view["parts"]
    if part not in parts or "file" not in parts[part]:
        raise ValueError(f"{direction}/{part}: select a visible, partial or reconstructed part")
    size = tuple(index["cell"])
    pivot = parts[part]["pivot"]
    check_point(pivot, f"{direction}/{part}/pivot", size)

    def layer(file):
        return Image.fromarray(load_cell(index_path.parent/file, size))

    blank = Image.new("RGBA", size)
    base = layer(view["remainder"])
    names = sorted((n for n in parts if "file" in parts[n]), key=lambda n: parts[n]["order"])
    stack = []
    for name in names:
        record = parts[name]
        observed = layer(record.get("observed_file", record["file"]))
        repair = layer(record["underpaint_file"]) if "underpaint_file" in record else None
        stack.append((record["order"], observed, repair, record.get("paint_order", record["order"])))
    i = names.index(part)
    order, observed, repair, depth = stack[i]
    rest = compose_repaired(base, stack)

    def contribution(channels):
        # Fraction of the visible pixel contributed by this part's channels.
        amount = np.zeros((size[1], size[0]), dtype=float)
        for owner, _, channel in channels:
            alpha = np.asarray(channel.getchannel("A")).astype(float) / 255
            amount *= 1 - alpha
            if owner == i:
                amount += alpha
        return amount

    rest_coverage = contribution(draw_channels(stack, size))

    def rotate(im):
        return im.rotate(-angle, resample=Image.Resampling.NEAREST, center=tuple(pivot))

    stack[i] = (order, rotate(observed), rotate(repair) if repair is not None else None, depth)
    pose_unpainted = compose_repaired(base, stack)
    posed_channels = draw_channels(stack, size)
    candidates = rest_coverage > contribution(posed_channels) + 1e-12
    below = base.copy()
    for owner, is_observed, channel in posed_channels:
        if owner == i and is_observed:
            break
        if owner != i:
            below.alpha_composite(channel)
    provided = np.zeros((size[1], size[0]), dtype=bool)
    pose = pose_unpainted
    if underpaint is not None:
        paint = load_cell(Path(underpaint), size)
        patch = Image.fromarray(np.where(candidates[:, :, None], paint, 0))
        holdout = index.get("compositor") == "observed_holdout_v1"
        stack.insert(i, (order, blank, patch) if holdout else (order, patch, None))
        patch = next(channel for owner, is_observed, channel in draw_channels(stack, size)
                     if owner == i and is_observed != holdout)
        below.alpha_composite(patch)
        provided = np.asarray(patch.getchannel("A")) > 0
        pose = compose_repaired(base, stack)
    underlay_alpha = np.asarray(below.getchannel("A"))
    unpainted = candidates & (underlay_alpha == 0)
    partial = candidates & (underlay_alpha > 0) & (underlay_alpha < 255)
    summary = {"version": 1, "direction": direction, "part": part, "visibility": parts[part]["visibility"],
               "cell": size, "pivot": pivot, "angle_deg_clockwise": angle,
               "candidate_pixels": int(candidates.sum()), "provided_paint_pixels": int(provided.sum()),
               "unpainted_pixels": int(unpainted.sum()), "partial_underlay_pixels": int(partial.sum()),
               "opaque_underlay_pixels": int((candidates & (underlay_alpha == 255)).sum())}
    if "compositor" in index:
        summary.update(compositor=index["compositor"], reconstruction=parts[part]["reconstruction"], paint_order=depth)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        bundle = Path(tmp)/"exposure"
        bundle.mkdir()
        pose.save(bundle/"pose.png")
        pose_unpainted.save(bundle/"pose-unpainted.png")
        Image.fromarray(candidates.astype(np.uint8)*255).save(bundle/"candidate-mask.png")
        Image.fromarray(unpainted.astype(np.uint8)*255).save(bundle/"unpainted-mask.png")
        review_sheet(rest, pose, candidates, bundle/"exposure-review.png")
        (bundle/"exposure.json").write_text(json.dumps(summary, indent=2)+"\n", encoding="utf-8")
        bundle.rename(output)
    return output/"exposure.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut parts-exposure", description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("direction")
    parser.add_argument("part")
    parser.add_argument("output", type=Path)
    parser.add_argument("--angle", type=float, required=True, help="clockwise screen rotation in degrees")
    parser.add_argument("--underpaint", type=Path, help="optional registered RGBA artwork behind the moving part")
    args = parser.parse_args(argv)
    try:
        print(inspect_exposure(args.index, args.direction, args.part, args.output, args.angle, args.underpaint))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
