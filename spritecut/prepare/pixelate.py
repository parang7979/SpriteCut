"""Fit one character pose into a transparent sprite cell without palette reduction.

Dependencies: Pillow, numpy, scipy.
  python -m spritecut pixelate source_pose.png reference.png
  python -m spritecut pixelate 508.png reference.png --crop 260 4 484 424

Crop coordinates are left, top, right, bottom; right and bottom are exclusive.
Transparent inputs use their existing alpha. For opaque art, crop one pose on
a white background: the mask keeps the largest connected foreground component.
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def extract_pose(image):
    pose = image.convert("RGBA")
    alpha = pose.getchannel("A")
    if alpha.getextrema()[0] == 255:
        rgb = np.asarray(pose)[:, :, :3]
        near_white = rgb.min(axis=2) > 240
        labels, _ = ndimage.label(near_white)
        areas = np.bincount(labels.ravel())
        # Small white highlights stay attached to the character.
        background = near_white & (areas[labels] > 100)
        foreground, count = ndimage.label(~background)
        if not count:
            raise ValueError("No character found in the selected region.")
        areas = np.bincount(foreground.ravel())
        areas[0] = 0
        mask = foreground == areas.argmax()
        alpha = Image.fromarray(mask.astype(np.uint8) * 255)
        pose.putalpha(alpha)
    bounds = alpha.getbbox()
    if bounds is None:
        raise ValueError("The selected region is fully transparent.")
    return pose.crop(bounds)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="Output PNG path")
    parser.add_argument("--crop", type=int, nargs=4, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    parser.add_argument("--size", type=int, default=64, help="Square cell size in pixels (default 64)")
    parser.add_argument("--height", type=int, default=56, help="Maximum pose height in pixels (default 56)")
    args = parser.parse_args(argv)
    if not 1 <= args.height <= args.size:
        parser.error("Pose height must be positive and fit inside the cell.")
    if args.source.resolve() == args.output.resolve():
        parser.error("Choose an output path different from the source.")
    with Image.open(args.source) as image:
        if args.crop:
            left, top, right, bottom = args.crop
            if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
                parser.error("Crop must lie inside the source image.")
            image = image.crop(args.crop)
        try:
            pose = extract_pose(image)
        except ValueError as error:
            parser.error(str(error))

    scale = min(args.height / pose.height, args.size / pose.width)
    width = max(1, round(pose.width * scale))
    height = max(1, round(pose.height * scale))
    sprite = pose.resize((width, height), Image.Resampling.LANCZOS)
    cell = Image.new("RGBA", (args.size, args.size))
    cell.alpha_composite(sprite, ((args.size - width) // 2, (args.size - height) // 2))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cell.save(args.output, format="PNG")


if __name__ == "__main__":
    main()
