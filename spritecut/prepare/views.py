"""Register, compare and pixelate directional source art on one ground pivot."""

import argparse
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageOps
from scipy import ndimage


DIRECTIONS = ("front", "front_right", "right", "back_right", "back")
LEVELS = ("crown", "chin", "shoulder", "hip")


def integers(value, length, label):
    if not isinstance(value, (list, tuple)) or len(value) != length or any(type(n) is not int for n in value):
        raise ValueError(f"{label} requires {length} integer coordinates")
    return tuple(value)


@dataclass
class View:
    name: str
    image: Image.Image
    bounds: tuple
    anchor: tuple
    levels: dict
    units: float
    record: dict

    def placement(self, scale):
        """Round edges relative to the ground pivot, consistently on both sheets."""
        x, y = self.anchor
        l, t, r, b = self.bounds
        factor = self.units * scale
        return (round((l-x)*factor), round((t-y)*factor),
                round((r-x)*factor), round((b-y)*factor))

    def measurements(self):
        values = {key: (self.anchor[1]-y)*self.units for key, y in self.levels.items()}
        values["bottom_from_ground"] = (self.bounds[3]-self.anchor[1])*self.units
        return values


def read_view(entry, root, output):
    name = entry["direction"]
    path = (root / entry["image"]).resolve()
    with Image.open(path) as source:
        crop = integers(entry.get("crop", (0, 0, *source.size)), 4, "crop")
        l, t, r, b = crop
        if not (0 <= l < r <= source.width and 0 <= t < b <= source.height):
            raise ValueError("crop must lie inside the source")
        image = source.crop(crop).convert("RGBA")
        source_size = source.size
    alpha = image.getchannel("A")
    if alpha.getextrema()[0] == 255:
        # Remove only near-white connected to the border. Keep detached equipment.
        white = np.asarray(image)[:, :, :3].min(axis=2) > 240
        border = white.copy()
        border[1:-1, 1:-1] = False
        if not border.any():
            raise ValueError("expected transparent art or a white background")
        alpha = Image.fromarray((~ndimage.binary_propagation(border, mask=white)).astype("uint8") * 255)
    floor = entry.get("alpha_floor", 1)
    if type(floor) is not int or not 1 <= floor <= 255:
        raise ValueError("alpha_floor must be 1..255")
    if floor > 1:
        alpha = alpha.point([0 if a < floor else a for a in range(256)])
    image.putalpha(alpha)
    bounds = alpha.getbbox()
    if bounds is None:
        raise ValueError("empty character crop")
    anchor = integers(entry["ground"], 2, "ground")
    if not (0 <= anchor[0] <= image.width and 0 < anchor[1] <= image.height):
        raise ValueError("ground must lie in crop coordinates")
    levels = entry["levels"]
    if not isinstance(levels, dict) or "crown" not in levels or levels.keys() - set(LEVELS):
        raise ValueError("levels requires crown; optional chin, shoulder, hip")
    for y in levels.values():
        if type(y) is not int or not 0 <= y < anchor[1]:
            raise ValueError("landmark y must be inside the crop and above ground")
    units = entry.get("source_scale", 1)
    if type(units) not in (int, float) or not math.isfinite(units) or units <= 0:
        raise ValueError("source_scale must be positive and finite")
    if entry["origin"] not in ("supplied", "generated"):
        raise ValueError("origin must be supplied or generated")
    try:
        source_path = Path(os.path.relpath(path, output)).as_posix()
    except ValueError:  # Windows paths on separate drives.
        source_path = path.as_posix()
    record = {**entry, "image": source_path, "source_size": source_size, "crop": crop,
              "alpha_bounds": bounds, "source_scale": units}
    return View(name, image.crop(bounds), bounds, anchor, levels, units, record)


def tile(view, size, pivot, scale, sampling):
    l, t, r, b = view.placement(scale)
    if r <= l or b <= t:
        raise ValueError(f"{view.name}: requested scale erases the view")
    image = Image.new("RGBA", size)
    image.paste(view.image.resize((r-l, b-t), sampling), (pivot[0]+l, pivot[1]+t))
    return image


def review_panel(views, ref, size, pivot, scale):
    """Top row shows art and landmarks; bottom row overlays each view on the reference."""
    w, h = size
    panel = Image.new("RGB", (w*len(views), (h+22)*2), "#262a31")
    draw = ImageDraw.Draw(panel)
    ref_image = tile(ref, size, pivot, scale, Image.Resampling.LANCZOS)
    for i, view in enumerate(views):
        x = i*w
        image = tile(view, size, pivot, scale, Image.Resampling.LANCZOS)
        panel.paste(image, (x, 20), image)
        draw.text((x+4, 3), view.name, fill="white")
        for level, value in view.levels.items():
            y = 20+pivot[1]+round((value-view.anchor[1])*view.units*scale)
            color = "#ffbd66" if level == "crown" else "#a2b8d2"
            draw.line((x, y, x+9, y), fill=color)
            draw.line((x+w-10, y, x+w-1, y), fill=color)
        row = h+42
        for layer, dark, light in ((ref_image, "#7e2748", "#ff9cba"), (image, "#116275", "#98f2fc")):
            tinted = ImageOps.colorize(layer.convert("L"), dark, light)
            mask = layer.getchannel("A").point(lambda a: round(a*0.65))
            panel.paste(tinted, (x, row), mask)
        draw.text((x+4, row-17), f"{ref.name} + {view.name}", fill="white")
        for offset in (20, row):
            ground = offset+pivot[1]
            draw.line((x, ground, x+w-1, ground), fill="#e3bd68")
            draw.line((x+pivot[0], ground-3, x+pivot[0], ground+3), fill="white")
    return panel


def build_views(recipe, output, *, prepare=False, only=None):
    recipe, output = Path(recipe), Path(output)
    data = json.loads(recipe.read_text(encoding="utf-8-sig"))
    if data["version"] != 1:
        raise ValueError("unsupported directional input version")
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    if only is not None and only not in DIRECTIONS:
        raise ValueError(f"unknown direction: {only}")
    cell = integers(data["cell"], 2, "cell")
    height = data["height"]
    if min(cell) < 1 or type(height) is not int or not 1 <= height <= cell[1]:
        raise ValueError("invalid cell or target body height")
    pivot = integers(data.get("pivot", [cell[0]//2, (cell[1]+height)//2]), 2, "pivot")
    if not (0 <= pivot[0] <= cell[0] and 0 < pivot[1] <= cell[1]):
        raise ValueError("pivot outside cell")
    by_name = {}
    for entry in data["views"]:
        name = entry["direction"]
        if only is not None and name != only:
            continue
        if name not in DIRECTIONS or name in by_name:
            raise ValueError(f"unknown or duplicate direction: {name}")
        try:
            by_name[name] = read_view(entry, recipe.parent, output)
        except (OSError, KeyError, ValueError, TypeError) as error:
            raise ValueError(f"{name}: {error}") from error
    if only is not None and only not in by_name:
        raise ValueError(f"missing direction: {only}")
    if not by_name:
        raise ValueError("at least one supplied or generated view is required")
    views = [by_name[n] for n in DIRECTIONS if n in by_name]
    missing = [] if only is not None else [n for n in DIRECTIONS if n not in by_name]
    if prepare and missing:
        raise ValueError("missing directions: " + ", ".join(missing))
    ref_name = only or data.get("reference", views[0].name)
    if ref_name not in by_name:
        raise ValueError(f"reference direction is missing: {ref_name}")
    ref = by_name[ref_name]
    scale = height / ref.measurements()["crown"]
    reference_metrics = ref.measurements()
    tolerance = data.get("tolerance_px", 2)
    if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance_px must be finite and nonnegative")
    sampler = data.get("resample", "lanczos")
    filters = {"nearest": Image.Resampling.NEAREST, "lanczos": Image.Resampling.LANCZOS}
    if sampler not in filters:
        raise ValueError("resample must be nearest or lanczos")

    measurements, overflow = {}, []
    for view in views:
        metrics = view.measurements()
        delta = {k: (v-reference_metrics[k])*scale for k, v in metrics.items() if k in reference_metrics}
        l, t, r, b = view.placement(scale)
        excess = [max(0, -pivot[0]-l), max(0, -pivot[1]-t),
                  max(0, pivot[0]+r-cell[0]), max(0, pivot[1]+b-cell[1])]
        if any(excess):
            overflow.append(f"{view.name} overflow (left,top,right,bottom) px: {excess}")
        crop = view.record["crop"]
        boundaries = (0, 0, crop[2]-crop[0], crop[3]-crop[1])
        touching = [side for side, edge, bound in zip(("left", "top", "right", "bottom"), view.bounds, boundaries)
                    if edge == bound]
        measurements[view.name] = {"source": view.record, "registered_heights": metrics, "touches_crop": touching,
            "delta_px": delta, "review_levels": [k for k, v in delta.items() if abs(v) > tolerance],
            "unmeasured": [k for k in LEVELS if k not in delta], "overflow_px": excess}
    if prepare and overflow:
        raise ValueError("\n".join(overflow))

    # Source sheet and inspection images use the union of all registered silhouettes.
    edges = [v.placement(1) for v in views]
    left = min(0, *(e[0] for e in edges))-4
    top = min(0, *(e[1] for e in edges))-4
    right = max(0, *(e[2] for e in edges))+4
    bottom = max(0, *(e[3] for e in edges))+4
    src_size, src_pivot = (right-left, bottom-top), (-left, -top)
    zoom = min(1, 240/src_size[0], 300/src_size[1])
    qa_size = (max(150, math.ceil(src_size[0]*zoom)+8), math.ceil(src_size[1]*zoom)+8)
    qa_pivot = (round(src_pivot[0]*zoom)+(qa_size[0]-round(src_size[0]*zoom))//2,
                round(src_pivot[1]*zoom)+4)
    report = {"version": 1, "reference": ref.name, "missing": missing, "cell": cell,
              "pivot": pivot, "height": height, "scale": scale, "tolerance_px": tolerance,
              "measurements": measurements, "overflow": overflow}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".spritecut-") as temp:
        bundle = Path(temp)/"bundle"
        bundle.mkdir()
        def write_json(name, obj):
            (bundle/name).write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        write_json("review.json", report)
        review_panel(views, ref, qa_size, qa_pivot, zoom).save(bundle/"review.png")
        if prepare:
            original = Image.new("RGBA", (len(views)*src_size[0], src_size[1]))
            pixels = Image.new("RGBA", (len(views)*cell[0], cell[1]))
            records = []
            for i, view in enumerate(views):
                image = tile(view, cell, pivot, scale, filters[sampler])
                if image.getchannel("A").getbbox() is None:
                    raise ValueError(f"{view.name}: no visible pixels at target resolution")
                filename = f"{view.name}.png"
                image.save(bundle/filename)
                pixels.paste(image, (i*cell[0], 0))
                original.paste(tile(view, src_size, src_pivot, 1, Image.Resampling.LANCZOS), (i*src_size[0], 0))
                records.append({**view.record, "file": filename, "rect": [i*cell[0], 0, *cell],
                                "source_rect": [i*src_size[0], 0, *src_size]})
            pixels.save(bundle/"pixels.png")
            pixels.resize((pixels.width*3, pixels.height*3), Image.Resampling.NEAREST).save(bundle/"pixels-3x.png")
            original.save(bundle/"source.png")
            write_json("views.json", {"version": 1, "sheet": "pixels.png", "source_sheet": "source.png",
                "reference": ref.name, "cell": cell, "pivot": pivot, "ground_y": pivot[1],
                "scale": scale, "height": height, "resample": sampler, "source_pivot": src_pivot,
                "source_cell": src_size, "asymmetry": data.get("asymmetry", []), "views": records})
        bundle.rename(output)
    return output/("views.json" if prepare else "review.json")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut views", description=__doc__)
    parser.add_argument("action", choices=("inspect", "prepare"))
    parser.add_argument("recipe", type=Path)
    parser.add_argument("output", type=Path, help="New output directory")
    parser.add_argument("--only", choices=DIRECTIONS, help="Use this direction as the sole input and scale reference")
    args = parser.parse_args(argv)
    try:
        result = build_views(args.recipe, args.output, prepare=args.action == "prepare", only=args.only)
        print(result)
        if args.action == "inspect":
            report = json.loads(result.read_text(encoding="utf-8"))
            print("Missing:", ", ".join(report["missing"]) or "none")
            for message in report["overflow"]:
                print(message)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")
