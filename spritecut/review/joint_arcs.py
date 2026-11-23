"""Compare two walks on identical pivot-registered art and rest-space landmarks."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from .drawing import font
from ..render.bake import bake
from ..animation.rig import compile_rig
from ..io import load_json


BEFORE, AFTER = "#ffa873", "#58e4db"
BG, TEXT = "#17222d", "#e5edf1"
NEAREST = Image.Resampling.NEAREST


def overlay(source, before, after, title, output, loop):
    """Same origin and magnification for both curves, with the rest art behind each pair."""
    names = list(before)
    columns = min(2, len(names))
    rows = (len(names) + columns-1)//columns
    w, h = 330, 148
    image = Image.new("RGB", (columns*w, 90 + rows*h), BG)
    draw = ImageDraw.Draw(image)
    draw.text((16, 10), title, font=font(22), fill=TEXT)
    draw.text((16, 44), "Before", font=font(15), fill=BEFORE)
    draw.text((83, 44), "After", font=font(15), fill=AFTER)
    draw.text((143, 44), "Ring = frame 1    /    X = horizontal travel (px)", font=font(14), fill=TEXT)
    metrics = {}
    for i, name in enumerate(names):
        paths = [np.asarray(data[name]) for data in (before, after)]
        points = np.concatenate(paths)
        mid = (points.min(axis=0)+points.max(axis=0))/2
        x, y = (i%columns)*w, 84+(i//columns)*h
        width, height = w-20, h-40
        zoom = max(1, min(12, int(min(width/(np.ptp(points[:,0])+2), height/(np.ptp(points[:,1])+2)))))
        origin = np.floor(mid - np.array([width, height])/(2*zoom)).astype(int)
        tile = source.crop((*origin, *(origin+np.ceil([width/zoom,height/zoom]).astype(int))))
        back = Image.new("RGB", tile.size, "#263645")
        back.paste(tile, mask=tile.getchannel("A").point(lambda a: round(a*.27)))
        box = (x+10, y+29)
        image.paste(back.resize((back.width*zoom, back.height*zoom), NEAREST).crop((0,0,width,height)), box)
        spans = []
        for path, color in zip(paths, (BEFORE, AFTER)):
            spans.append(float(np.ptp(path[:,0])))
            coords = [tuple(v) for v in ((path-origin)*zoom + box)]
            draw.line(coords+coords[:int(loop)], fill=color, width=2)
            for px, py in coords:
                draw.ellipse((px-1,py-1,px+1,py+1), fill=color)
            px, py = coords[0]
            draw.ellipse((px-4,py-4,px+4,py+4), outline=color, width=2)
        draw.text((x+10,y+3), name.replace("_"," ").title(), font=font(15), fill=TEXT)
        draw.text((x+w-164,y+4), f"X   {spans[0]:.1f}  to  {spans[1]:.1f} px", font=font(14), fill=TEXT)
        metrics[name] = {"before_x_range_px": spans[0], "after_x_range_px": spans[1],
                         "before_min_x": float(paths[0][:,0].min()), "after_min_x": float(paths[1][:,0].min())}
    image.save(output)
    return metrics


def side_by_side(manifests, name, title, output):
    animations = []
    for file, label in zip(manifests, ("Before", "After")):
        data = load_json(file)
        clip = data["clips"][name]
        w, h = data["cell"]
        ground = data["pivot"][1]
        duration = sum(f["ms"] for f in clip["frames"])
        elapsed = 0
        frames = []
        with Image.open(file.parent/clip["maps"]["color"]) as sheet:
            for frame in clip["frames"]:
                cell = Image.new("RGB", (w+12, h+6), "#31404d")
                draw = ImageDraw.Draw(cell)
                draw.rectangle((0,ground,cell.width,cell.height), fill="#52606a")
                stride = clip["cycle_advance_px"]
                for x in np.arange(-stride, cell.width+stride, stride):
                    mark = round(x - elapsed*stride/duration)
                    draw.line((mark,ground,mark,ground+2), fill="#cdd2b6")
                x, y = frame["x"], frame["y"]
                tile = sheet.crop((x,y,x+w,y+h))
                cell.paste(tile, (6,0), tile)
                cell = cell.resize((cell.width*3, cell.height*3), NEAREST)
                ImageDraw.Draw(cell).text((9,5), label, fill=TEXT, font=font(15))
                frames.append(cell)
                elapsed += frame["ms"]
        animations.append(frames)
    result = []
    for left, right in zip(*animations):
        canvas = Image.new("RGB", (left.width*2+2,left.height+32), BG)
        ImageDraw.Draw(canvas).text((10,6), title, font=font(16), fill=TEXT)
        canvas.paste(left, (0,32))
        canvas.paste(right, (left.width+2,32))
        result.append(canvas)
    result[0].save(output, save_all=True, append_images=result[1:], duration=[f["ms"] for f in clip["frames"]],
                   loop=0, disposal=2)


def compare(views, rig, motion, output, clip="walk", title=None):
    views, rig, motion, output = map(Path, (views, rig, motion, output))
    settings = load_json(motion)
    if not settings.get("tracks") or clip not in settings.get("clips", {}):
        raise ValueError("comparison requires landmarks and motion settings for the requested clip")
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        bundle = Path(tmp)/"comparison"
        manifests, reports = [], []
        for label, changes in (("before", {}), ("after", settings["clips"])):
            recipe = compile_rig(views, rig, bundle/label/"compiled", motion=changes, tracks=settings["tracks"],
                                 part_turns=settings.get("part_turns") if label == "after" else None)
            manifests.append(bake(recipe, bundle/label/"baked"))
            reports.append(load_json(recipe.parent/"gait-review.json")[clip])
        before, after = reports
        direction = before["direction"]
        title = title or f"{clip.title()}  /  {direction}"
        entry = next(v for v in load_json(views)["views"] if v["direction"] == direction)
        with Image.open(views.parent/entry["file"]) as art:
            metrics = overlay(art.convert("RGBA"), before["tracks"], after["tracks"], title,
                              bundle/"arcs.png", load_json(manifests[0])["clips"][clip]["loop"])
        (bundle/"metrics.json").write_text(json.dumps(metrics, indent=2)+"\n", encoding="utf-8")
        side_by_side(manifests, clip, title, bundle/"walk.gif")
        bundle.rename(output)
    return output/"arcs.png"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut arcs", description=__doc__)
    for name in ("views", "rig", "motion", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--clip", default="walk")
    parser.add_argument("--title")
    args = parser.parse_args(argv)
    try:
        print(compare(**vars(args)))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
