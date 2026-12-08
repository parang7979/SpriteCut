"""Generate normal, emissive and metallic maps for a regular PNG sprite grid.

Install dependencies: python -m pip install Pillow numpy scipy
Run from the project root:
  python -m spritecut maps idle.png --frame-size 64 64 --preview
  python -m spritecut maps walk.png --frame-size 48 64 --emit-color FF9933 --tolerance 16

Frames are processed left to right, then top to bottom. Map pixels stay in
their original atlas positions. The normal map uses positive Y toward the top.
"""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter

if __package__:
    from .surfaces import add_normal_detail, read_coverage, reflection_preview, reflect_surfaces
else:
    from surfaces import add_normal_detail, read_coverage, reflection_preview, reflect_surfaces


def rgb_color(value):
    try:
        if len(value.removeprefix("#")) == 6:
            return ImageColor.getrgb("#" + value.removeprefix("#"))
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected a six-digit RGB color such as FF9933")


def normal_map(frame, strength):
    alpha = frame[:, :, 3]
    inside = alpha > 0
    r, g, b = frame[:, :, :3].astype(float).transpose(2, 0, 1)

    # An empty border gives even a fully opaque cell its own silhouette.
    depth = 2.5 * np.tanh(distance_transform_edt(np.pad(inside, 1)) / 3.8)
    luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
    depth[1:-1, 1:-1] += luminance * inside
    dy, dx = np.gradient(gaussian_filter(depth, 0.85, mode="constant"))
    normals = np.stack((-strength * dx, strength * dy, np.ones_like(dx)), axis=2)
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    result = np.full_like(frame, (128, 128, 255, 0))
    result[inside, :3] = np.rint((normals[1:-1, 1:-1][inside] + 1) * 127.5)
    result[:, :, 3] = alpha
    return result


def color_matches(frame, colors, tolerance):
    rgb = frame[:, :, :3].astype(int)
    matches = np.zeros(frame.shape[:2], dtype=bool)
    for color in colors:
        matches |= np.all(np.abs(rgb - color) <= tolerance, axis=2)
    return matches


def metallic_map(frame, coverage=None, colors=(), tolerance=0):
    """Return 8-bit scalar metal coverage, clipped to the source silhouette."""
    metal = frame[:, :, 3].copy()
    if coverage is not None:
        metal = ((metal.astype(np.uint16) * coverage + 127) // 255).astype(np.uint8)
    if colors:
        metal[~color_matches(frame, colors, tolerance)] = 0
    return metal


def emissive_map(frame, colors, tolerance, region):
    result = np.zeros_like(frame)
    inside = frame[:, :, 3] > 0
    if colors:
        inside &= color_matches(frame, colors, tolerance)
    if region:
        x, y, w, h = region
        selection = np.zeros_like(inside)
        selection[y:y + h, x:x + w] = True
        inside &= selection
    result[inside] = frame[inside]
    return result


def lighting_preview(cells, size, duration, path, metal_cells=None):
    w, h = size
    scale = max(1, min(3, 256 // max(size)))
    panel_w, panel_h = max(92, w * scale), h * scale
    frames = []
    count = len(cells) * math.ceil(24 / len(cells))
    for i in range(count):
        source, normal, emission = cells[i % len(cells)]
        rgb = source[:, :, :3].astype(float)
        light = np.array([0.93 * math.sin(2 * math.pi * i / count), 0.38, 0.48])
        light /= np.linalg.norm(light)
        direction = normal[:, :, :3].astype(float) / 127.5 - 1
        diffuse = np.maximum(0, direction @ light)
        panels = [("Source", rgb), ("Moving light", rgb * (0.28 + 0.93 * diffuse[:, :, None]))]
        if metal_cells is not None:
            half_vector = light + [0, 0, 1]
            half_vector /= np.linalg.norm(half_vector)
            highlight = np.clip(direction @ half_vector, 0, 1) ** 24
            amount = metal_cells[i % len(cells)] * highlight * 0.65
            panels.append(("Metal highlight", panels[1][1] + amount[:, :, None]))
        if emission is not None:
            coverage = emission[:, :, 3:] / np.maximum(source[:, :, 3:], 1)
            panels.append(("Dark + emission", rgb * 0.18 + emission[:, :, :3] * coverage))
        canvas = Image.new("RGB", (panel_w * len(panels), panel_h + 20), (31, 33, 42))
        draw = ImageDraw.Draw(canvas)
        for j, (label, pixels) in enumerate(panels):
            rgba = np.dstack((pixels.clip(0, 255).astype("uint8"), source[:, :, 3]))
            sprite = Image.fromarray(rgba).resize((w * scale, h * scale), Image.Resampling.NEAREST)
            center = j * panel_w + panel_w // 2
            canvas.paste(sprite, (center - sprite.width // 2, 0), sprite)
            draw.text((center - draw.textlength(label) / 2, panel_h + 3), label, fill="white")
        frames.append(canvas)
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=duration, loop=0, disposal=2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sheet", type=Path, help="input PNG, preferably with a transparent background")
    parser.add_argument("--frame-size", required=True, nargs=2, type=int, metavar=("W", "H"), help="cell size in pixels")
    parser.add_argument("--strength", type=float, default=1.15, help="normal slope multiplier (default: 1.15)")
    parser.add_argument("--emit-color", action="append", type=rgb_color, metavar="RRGGBB", help="emit this source color; repeat for more colors")
    parser.add_argument("--emit-tint", type=rgb_color, metavar="RRGGBB", help="replace the color of selected emitting pixels, retaining coverage")
    parser.add_argument("--metallic-mask", type=Path, help="atlas-sized metal coverage PNG, luminance times alpha")
    parser.add_argument("--metallic-color", action="append", type=rgb_color, metavar="RRGGBB", help="select a metal source color; repeat for more colors")
    parser.add_argument("--tolerance", type=int, default=0, help="maximum difference per RGB channel for emission and metallic color selections (0-255)")
    parser.add_argument("--emit-region", type=int, nargs=4, metavar=("X", "Y", "W", "H"), help="emit pixels in this frame-local rectangle, optionally filtered by color")
    parser.add_argument("--preview", action="store_true", help="also render a moving-light comparison GIF")
    parser.add_argument("--emit-mask", type=Path, help="atlas-sized PNG mask, luminance times alpha")
    parser.add_argument("--normal-base", type=Path, help="atlas-sized +Y-up base normal for large forms")
    parser.add_argument("--reflect-surfaces", type=Path, help="static artwork reflection recipe (JSON)")
    parser.add_argument("--reflect-preview", nargs="?", const="", metavar="ACTOR_PNG",
                        help="render the painted reflection with an optional foot-aligned actor")
    parser.add_argument("--frame-ms", type=int, default=100, help="GIF frame duration in milliseconds (default: 100)")
    parser.add_argument("--output-dir", type=Path, help="output folder (default: input folder)")
    args = parser.parse_args(argv)
    wants_emission = bool(args.emit_color or args.emit_region or args.emit_mask)
    if args.emit_tint and not wants_emission:
        parser.error("--emit-tint requires an emissive selection")
    w, h = args.frame_size
    if min(w, h) < 1:
        parser.error("frame dimensions must be positive")
    if not math.isfinite(args.strength) or args.strength < 0:
        parser.error("--strength must be finite and nonnegative")
    if not 0 <= args.tolerance <= 255 or (args.tolerance and not (args.emit_color or args.metallic_color)):
        parser.error("--tolerance requires a color selection and a value from 0 to 255")
    if args.frame_ms < 10:
        parser.error("GIF frame duration must be at least 10 ms")
    if args.emit_region:
        x, y, rw, rh = args.emit_region
        if min(x, y) < 0 or min(rw, rh) < 1 or x + rw > w or y + rh > h:
            parser.error("--emit-region must fit within one frame")

    try:
        with Image.open(args.sheet, formats=["PNG"]) as image:
            if image.width % w or image.height % h:
                parser.error(f"sheet size {image.size} is not divisible by frame size {(w, h)}")
            source = np.array(image.convert("RGBA"))
    except OSError as exc:
        parser.error(str(exc))

    size = (source.shape[1], source.shape[0])
    reflection = None
    try:
        coverage = read_coverage(args.emit_mask, size) if args.emit_mask else None
        metal_coverage = read_coverage(args.metallic_mask, size) if args.metallic_mask else None
        if args.reflect_surfaces:
            if size != (w, h):
                parser.error("reflection surfaces require a single full-size frame")
            reflection = reflect_surfaces(args.reflect_surfaces, size, source[:, :, 3])
        if args.reflect_preview is not None:
            if reflection is None:
                parser.error("--reflect-preview requires --reflect-surfaces")
            preview = reflection_preview(source, *reflection, args.reflect_preview)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    normals = np.empty_like(source)
    emission = np.empty_like(source) if wants_emission else None
    metal = metallic_map(source, metal_coverage, args.metallic_color, args.tolerance) if args.metallic_mask or args.metallic_color else None
    metal_cells = [] if metal is not None and args.preview else None
    cells = []
    for y in range(0, source.shape[0], h):
        for x in range(0, source.shape[1], w):
            cell = np.s_[y:y+h, x:x+w]
            frame = source[cell]
            normals[cell] = normal_map(frame, args.strength)
            if emission is not None:
                emission[cell] = emissive_map(frame, args.emit_color, args.tolerance, args.emit_region)
                if coverage is not None:
                    patch = emission[cell]
                    patch[:, :, 3] = (patch[:, :, 3].astype(np.uint16) * coverage[cell] + 127) // 255
                    patch[patch[:, :, 3] == 0] = 0
                if args.emit_tint:
                    patch = emission[cell]
                    patch[patch[:, :, 3] > 0, :3] = args.emit_tint
            if args.preview:
                cells.append((frame, normals[cell], None if emission is None else emission[cell]))
                if metal_cells is not None:
                    metal_cells.append(metal[cell])

    if args.normal_base:
        try:
            add_normal_detail(args.normal_base, normals)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    folder = args.output_dir or args.sheet.parent
    folder.mkdir(parents=True, exist_ok=True)
    for suffix, atlas in (("normal", normals), ("emissive", emission), ("metallic", metal)):
        if atlas is not None:
            path = folder / f"{args.sheet.stem}_{suffix}.png"
            Image.fromarray(atlas).save(path)
            print(path)
    if reflection is not None:
        packed, metadata = reflection
        name = f"{args.sheet.stem}_reflection"
        packed.save(folder / f"{name}.png")
        metadata["map"] = f"{name}.png"
        (folder / f"{name}.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        print(folder / f"{name}.json")
        if args.reflect_preview is not None:
            preview.save(folder / f"{name}_preview.png")
    if args.preview:
        path = folder / f"{args.sheet.stem}_lighting.gif"
        lighting_preview(cells, (w, h), args.frame_ms, path, metal_cells)
        print(path)


if __name__ == "__main__":
    main()
