"""Attach authored hidden paint to registered parts and preserve the observed rest artwork."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from ..io import load_json, read_cell
from .parts import check_point, part_ids
from ..review.repairs import write_repair_comparison
from ..review.part_masks import write_parts_review
from .views import DIRECTIONS


def ordered_channels(layers, size):
    """Return registered (owner index, observed flag, RGBA) channels back to front."""
    events = []
    for i, layer in enumerate(layers):
        order, observed, paint = layer[:3]
        depth = order if len(layer) == 3 else layer[3]
        if len(layer) not in (3, 4) or type(order) is not int or type(depth) is not int or depth > order:
            raise ValueError("expected integer paint_order at or behind the part order")
        if observed.mode != "RGBA" or observed.size != size:
            raise ValueError("observed layers must be registered RGBA cells")
        events.append(((order, 1, i, 1), i, True, observed))
        if paint is not None:
            if paint.mode != "RGBA" or paint.size != size:
                raise ValueError("underpaint must be a registered RGBA cell")
            events.append(((depth, int(depth == order), i, 0), i, False, paint))
    return [(owner, observed, image) for _, owner, observed, image in sorted(events, key=lambda e: e[0])]


def draw_channels(layers, size, *, verify_names=None):
    """Apply higher observed coverage to underpaint in the current pose."""
    higher = np.zeros((size[1], size[0]), dtype=bool)
    front_to_back = []
    for owner, observed, image in reversed(ordered_channels(layers, size)):
        ink = np.asarray(image.getchannel("A")) > 0
        if observed:
            higher |= ink
        else:
            if verify_names is not None:
                own = np.asarray(layers[owner][1].getchannel("A")) > 0
                require_clear(ink & own, f"{verify_names[owner]}: repair overlaps original pixels")
                require_clear(ink & ~higher, f"{verify_names[owner]}: repair has no higher original occluder")
            image = Image.fromarray(np.where(higher[:, :, None], 0, np.asarray(image)))
        front_to_back.append((owner, observed, image))
    return list(reversed(front_to_back))


def compose_repaired(remainder, layers):
    """Composite (order, observed RGBA, optional paint RGBA[, paint_order]) in current pose coordinates."""
    if remainder.mode != "RGBA":
        raise ValueError("remainder must be RGBA")
    result = remainder.copy()
    for _, _, channel in draw_channels(layers, remainder.size):
        result.alpha_composite(channel)
    return result


def difference(a, b):
    return int(np.any(np.asarray(a) != np.asarray(b), axis=2).sum())


def require_clear(mask, reason):
    if mask.any():
        y, x = np.argwhere(mask)[0]
        raise ValueError(f"{reason} at ({x}, {y}); {int(mask.sum())} pixel(s)")


def repair_view(direction, view, specs, source, art_root, bundle, size):
    allowed = view["parts"]
    if not isinstance(specs, dict) or specs.keys() - allowed.keys():
        raise ValueError(f"{direction}: unknown repair part or invalid repair mapping")
    rest = read_cell(source / view["reconstructed"], size)
    remainder = read_cell(source / view["remainder"], size)
    originals, repairs, records = {}, {}, {}
    for name, prior in allowed.items():
        record = prior.copy()
        spec = specs.get(name)
        visibility = record.get("source_visibility", record["visibility"])
        record["source_visibility"] = visibility
        records[name] = record
        if visibility == "unreviewed" and name in specs:
            raise ValueError(f"{direction}/{name}: review the part before repairing it")
        if "file" not in prior and name not in specs:
            continue
        if visibility == "hidden" and "file" not in prior:
            if not isinstance(spec, dict) or not {"image", "pivot", "order"} <= spec.keys():
                raise ValueError(f"{direction}/{name}: hidden estimate needs image, pivot and order")
        if name in specs:
            record.pop("paint_order", None)
        if isinstance(spec, dict):
            geometry = {"pivot", "order", "landmarks"} if visibility == "hidden" else set()
            if "image" not in spec or spec.keys() - geometry - {"image", "paint_order"}:
                raise ValueError(f"{direction}/{name}: unexpected repair fields or missing image")
            record.update({k: v for k, v in spec.items() if k != "image"})
            record.setdefault("landmarks", {})
            spec = spec["image"]
        if "file" not in prior:
            observed = Image.new("RGBA", size)
        else:
            observed = read_cell(source / prior.get("observed_file", prior["file"]), size)
        check_point(record["pivot"], f"{direction}/{name}/pivot", size)
        if type(record["order"]) is not int or not isinstance(record.get("landmarks", {}), dict):
            raise ValueError(f"{direction}/{name}: expected integer order and named landmarks")
        for label, point in record.get("landmarks", {}).items():
            check_point(point, f"{direction}/{name}/{label}", size)
        originals[name] = observed
        if name in specs:
            if not isinstance(spec, str) or not spec or Path(spec).is_absolute():
                raise ValueError(f"{direction}/{name}: expected a relative PNG path")
            repairs[name] = read_cell(art_root / spec, size)
        elif prior.get("underpaint_file"):
            repairs[name] = read_cell(source / prior["underpaint_file"], size)
    ordered = sorted(originals, key=lambda n: records[n]["order"])
    observed_rest = compose_repaired(remainder, [(records[n]["order"], originals[n], None) for n in ordered])
    if difference(rest, observed_rest):
        raise ValueError(f"{direction}: observed source layers do not reproduce their registered rest image")

    stacked = [(records[n]["order"], originals[n], repairs.get(n), records[n].get("paint_order", records[n]["order"]))
               for n in ordered]
    draw_channels(stacked, size, verify_names=[f"{direction}/{n}" for n in ordered])
    folder = bundle / direction
    folder.mkdir()
    for name in ordered:
        record = records[name]
        original = originals[name]
        own = np.asarray(original.getchannel("A")) > 0
        count = 0
        completed = original
        if name in repairs:
            paint = repairs[name]
            added = np.asarray(paint.getchannel("A")) > 0
            count = int(added.sum())
            if not count and record["source_visibility"] == "hidden":
                raise ValueError(f"{direction}/{name}: hidden estimate contains no painted pixels")
            if count:
                record.setdefault("paint_order", record["order"])
                completed = Image.alpha_composite(paint, original)
                for channel, image in (("observed", original), ("underpaint", paint)):
                    dest = folder / channel / f"{name}.png"
                    dest.parent.mkdir(exist_ok=True)
                    image.save(dest)
                    record[f"{channel}_file"] = dest.relative_to(bundle).as_posix()
        record["file"] = f"{direction}/{name}.png"
        if not count:
            record["observed_file"] = record["file"]
            record.pop("underpaint_file", None)
            record.pop("paint_order", None)
        record["source_pixels"] = int(own.sum())
        record["repair_pixels"] = count
        record["pixels"] = record["source_pixels"] + count
        record["bounds"] = completed.getchannel("A").getbbox()
        record["reconstruction"] = ("inferred" if record["source_visibility"] == "hidden"
                                    else "completed" if count else "observed")
        completed.save(bundle / record["file"])

    rebuilt = compose_repaired(remainder, stacked)
    changed = difference(rest, rebuilt)
    if changed:
        raise ValueError(f"{direction}: holdout reconstruction changed {changed} registered pixels")
    ordinary = remainder.copy()
    for name in ordered:
        with Image.open(bundle / records[name]["file"]) as layer:
            ordinary.alpha_composite(layer)
    remainder.save(folder / "remainder.png")
    rebuilt.save(folder / "reconstructed.png")
    counts = {n: records[n]["repair_pixels"] for n in ordered if records[n]["repair_pixels"]}
    report = {"added_pixels_by_part": counts, "added_pixels": sum(counts.values()),
              "paint_orders": {n: records[n]["paint_order"] for n in counts},
              "holdout_difference_pixels": changed, "ordinary_blend_difference_pixels": difference(rest, ordinary)}
    return {**view, "parts": records, "remainder": f"{direction}/remainder.png",
            "reconstructed": f"{direction}/reconstructed.png", "difference_pixels": changed, "repair_report": report}


def repair_parts(index_path, repairs_path, output):
    index_path, repairs_path, output = map(Path, (index_path, repairs_path, output))
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    index, recipe = load_json(index_path), load_json(repairs_path)
    names = set(part_ids(index["parts"]))
    if (index.get("version") != 1 or recipe.get("version") != 1 or not index["views"]
            or index["views"].keys() - set(DIRECTIONS) or not isinstance(recipe.get("views"), dict)
            or recipe["views"].keys() - index["views"].keys()):
        raise ValueError("expected a version 1 repair manifest using directions in the input index")
    size = tuple(index["cell"])
    if len(size) != 2 or any(type(v) is not int or v <= 0 for v in size):
        raise ValueError("expected a positive integer cell size")
    if "pivot" in index:
        check_point(index["pivot"], "ground pivot", size)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        bundle.mkdir()
        views = {}
        for direction, view in index["views"].items():
            if view["parts"].keys() != names:
                raise ValueError(f"{direction}: incomplete part declarations")
            views[direction] = repair_view(direction, view, recipe["views"].get(direction, {}),
                                           index_path.parent, repairs_path.parent, bundle, size)
        updated = {**index, "views": views, "compositor": "observed_holdout_v1"}
        (bundle / "index.json").write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        write_parts_review(bundle, updated)
        write_repair_comparison(index_path.parent, index, bundle, updated)
        bundle.rename(output)
    return output / "index.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut parts-repair", description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("repairs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        print(repair_parts(args.index, args.repairs, args.output))
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"{error}\n")
