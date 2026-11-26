"""Build static isometric tiles, props and a composition proof from authored artwork."""

import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageOps

from ..io import load_json


def integers(value, count, field):
    if not isinstance(value, list) or len(value) != count or any(type(item) is not int for item in value):
        raise ValueError(f"{field}: expected {count} integers")
    return tuple(value)


def dimensions(value, field):
    size = integers(value, 2, field)
    if min(size) < 1:
        raise ValueError(f"{field}: dimensions must be positive")
    return size


def diamond_mask(size):
    """Use half-open diagonal edges so adjoining diamonds cover each pixel once."""
    width, height = size
    if width % 2 or height % 2:
        raise ValueError("tileCell: diamond dimensions must be even")
    area = width * height
    mask = Image.new("L", size)
    pixels = mask.load()
    for y in range(height):
        dy = (2 * y + 1 - height) * width
        for x in range(width):
            dx = (2 * x + 1 - width) * height
            if -area <= dx + dy < area and -area <= dx - dy < area:
                pixels[x, y] = 255
    return mask


def crop(root, sources, entry):
    name = entry["image"]
    path = Path(name)
    if path.is_absolute() or path.anchor:
        raise ValueError(f"{name}: image path must be relative to the recipe")
    if name not in sources:
        with Image.open(root / path) as image:
            sources[name] = image.convert("RGBA")
    image = sources[name]
    if "rect" not in entry:
        return image.copy()
    x, y, w, h = integers(entry["rect"], 4, "rect")
    if min(x, y) < 0 or min(w, h) < 1 or x + w > image.width or y + h > image.height:
        raise ValueError(f"{name}: crop {entry['rect']} is outside the image {image.size}")
    return image.crop((x, y, x + w, y + h))


def pack(entries, size, root, sources, mask=None):
    width, height = size
    if not entries:
        raise ValueError("An atlas requires at least one cell")
    sheet = Image.new("RGBA", (len(entries) * width, height))
    index = {}
    strict = {}
    for column, entry in enumerate(entries):
        name = entry.get("id")
        try:
            if not isinstance(name, str) or not name or name in index:
                raise ValueError("missing or duplicate ID")
            artwork = crop(root, sources, entry)
            if artwork.size != size:
                raise ValueError(f"expected cell {size}, found {artwork.size}")
            item = {"rect": [column * width, 0, width, height]}
            if mask is not None:
                mode = entry.get("validation", "diamond")
                if mode not in ("diamond", "legacy"):
                    raise ValueError(f"unknown tile validation {mode!r}")
                if mode == "diamond":
                    alpha = artwork.getchannel("A")
                    outside = holes = 0
                    edge = []
                    for y in range(height):
                        for x in range(width):
                            inside = mask.getpixel((x, y))
                            opaque = alpha.getpixel((x, y))
                            outside += bool(opaque and not inside)
                            holes += bool(inside and not opaque)
                            if inside and any(
                                not (0 <= a < width and 0 <= b < height) or not mask.getpixel((a, b))
                                for a, b in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                            ):
                                edge.append(artwork.getpixel((x, y)))
                    if outside or holes:
                        raise ValueError(f"diamond mask has {outside} outside alpha pixels and {holes} interior holes")
                    strict[name] = edge
            else:
                x, y = integers(entry["pivot"], 2, "pivot")
                if not (0 <= x < width and 0 <= y < height):
                    raise ValueError(f"pivot {(x, y)} is outside the cell {size}")
                offset = integers(entry.get("offset", [0, 0]), 2, "offset")
                scale = entry.get("scale", 1)
                if type(scale) not in (int, float) or not math.isfinite(scale) or scale <= 0:
                    raise ValueError("scale must be a positive finite number")
                item.update(pivot=[x, y], offset=list(offset), scale=scale)
            sheet.paste(artwork, (column * width, 0))
            index[name] = item
        except (KeyError, OSError, TypeError, ValueError) as error:
            raise ValueError(f"{entry.get('image', '<no image>')} cell {column} ({name!r}): {error}") from error
    return sheet, index, strict


def validate_terrain(terrain, tiles, props, strict):
    if not terrain:
        raise ValueError("terrain: at least one terrain group is required")
    for name, group in terrain.items():
        for kind, index in (("tiles", tiles), ("props", props)):
            ids = group.get(kind, [])
            if not isinstance(ids, list) or (kind == "tiles" and not ids):
                raise ValueError(f"{name}.{kind}: expected a list of {kind} IDs")
            if any(not isinstance(item, str) or item not in index for item in ids):
                raise ValueError(f"{name}.{kind}: unknown ID in {ids}")
            if len(set(ids)) != len(ids):
                raise ValueError(f"{name}.{kind}: repeated IDs in {ids}")
        edges = [strict[tile] for tile in group["tiles"] if tile in strict]
        if edges and any(edge != edges[0] for edge in edges[1:]):
            raise ValueError(f"{name}.tiles: diamond variants must share their boundary pixels")


def compose(rows, terrain, tops, tiles, props_sheet, props, size):
    """Draw a contact sheet from a rectangular grid of terrain group IDs."""
    width, height = size
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], list) or not rows[0]:
        raise ValueError("preview: expected a nonempty rectangular terrain grid")
    columns = len(rows[0])
    if any(not isinstance(row, list) or len(row) != columns for row in rows):
        raise ValueError("preview: expected a nonempty rectangular terrain grid")
    half_w, half_h = width // 2, height // 2
    margin = max(
        [width, height]
        + [math.ceil(max(prop["rect"][2:]) * prop["scale"]) + max(map(abs, prop["offset"]))
           for prop in props.values()]
    )
    canvas = Image.new("RGBA", ((columns + len(rows)) * half_w + 2 * margin,
                                (columns + len(rows)) * half_h + 2 * margin), "#222733")
    marks = []
    decorations = []
    for y, row in enumerate(rows):
        for x, key in enumerate(row):
            if key not in terrain:
                raise ValueError(f"preview[{y}][{x}]: unknown terrain ID {key!r}")
            group = terrain[key]
            cx, cy = margin + (x - y + len(rows)) * half_w, margin + (x + y + 1) * half_h
            variant = x + y * columns
            cell = group["tiles"][variant % len(group["tiles"])]
            canvas.alpha_composite(tops.crop(rect_box(tiles[cell]["rect"])), (cx - half_w, cy - half_h))
            if choices := group.get("props"):
                prop = props[choices[variant % len(choices)]]
                decorations.append((cy + prop["offset"][1], cx + prop["offset"][0], prop))
    for y, x, prop in sorted(decorations, key=lambda item: item[0]):
        sprite = props_sheet.crop(rect_box(prop["rect"]))
        scale = prop["scale"]
        if scale != 1:
            sprite = sprite.resize(tuple(max(1, round(v * scale)) for v in sprite.size), Image.Resampling.NEAREST)
        px, py = (round(p * scale) for p in prop["pivot"])
        canvas.alpha_composite(sprite, (x - px, y - py))
        marks.append((x, y))
    marked = canvas.copy()
    pen = ImageDraw.Draw(marked)
    for x, y in marks:
        pen.line((x - 3, y, x + 3, y), fill="#ffff8f")
        pen.line((x, y - 3, x, y + 3), fill="#ffff8f")
    return canvas, marked


def rect_box(rect):
    x, y, width, height = rect
    return x, y, x + width, y + height


def build(recipe_path, output=None):
    recipe = load_json(recipe_path)
    if type(recipe["version"]) is not int or recipe["version"] != 1:
        raise ValueError("expected terrain recipe version 1")
    region = recipe["region"]
    if not isinstance(region, str) or not region:
        raise ValueError("region: expected a nonempty ID")

    size = dimensions(recipe["tileCell"], "tileCell")
    prop_size = dimensions(recipe["propCell"], "propCell")
    mask = diamond_mask(size)
    sources = {}
    root = recipe_path.parent
    backdrop = crop(root, sources, recipe["backdrop"])
    if "size" in recipe["backdrop"]:
        size_out = dimensions(recipe["backdrop"]["size"], "backdrop.size")
        backdrop = ImageOps.fit(backdrop, size_out, method=Image.Resampling.LANCZOS)
    tops, tile_index, strict = pack(recipe["tiles"], size, root, sources, mask)
    props, prop_index, _ = pack(recipe["props"], prop_size, root, sources)
    terrain = recipe["terrain"]
    validate_terrain(terrain, tile_index, prop_index, strict)
    images = {"backdrop.png": backdrop, "tops.png": tops, "props.png": props}
    if "preview" in recipe:
        preview, anchors = compose(recipe["preview"], terrain, tops, tile_index, props, prop_index, size)
        images.update({"preview.png": preview, "preview-anchors.png": anchors})

    manifest = {
        "version": 1, "region": region, "tileCell": list(size), "propCell": list(prop_size),
        "backdrop": "backdrop.png", "tileAtlas": "tops.png", "propAtlas": "props.png",
        "tiles": tile_index, "props": prop_index, "terrain": terrain,
    }
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as stage_dir:
            stage = Path(stage_dir)
            for name, image in images.items():
                image.save(stage / name)
            (stage / "terrain.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            output.mkdir(exist_ok=True)
            for name in [*images, "terrain.json"]:
                (stage / name).replace(output / name)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut terrain", description=__doc__)
    parser.add_argument("action", choices=("build", "check"))
    parser.add_argument("recipe", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args(argv)
    if (args.action == "build") != (args.output is not None):
        parser.error("build requires an output directory and check takes only a recipe")
    try:
        manifest = build(args.recipe, args.output)
    except (KeyError, IndexError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"{args.recipe}: {error}\n")
    print(f"{manifest['region']}: {len(manifest['tiles'])} tiles, {len(manifest['props'])} props")
