"""Compare isolated, pivot-registered boots from two baked locomotion revisions."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from .drawing import font
from ..render.bake import load_materials, rasterize
from .playback import read_clip
from ..prepare.repairs import ordered_channels
from ..io import load_json, read_cell


SIDES = ("right", "left")
BG, PAPER, INK, MUTED = "#17232d", "#233441", "#edf5f5", "#afc4cb"
OLD, NEW, REPAINT = "#ffac69", "#55dfd3", "#c1a0eb"


def boot_slots(character_path, tracks, recipe, root):
    """Recover owner IDs for atlas slots, including already baked recipes without an owner table."""
    character = load_json(character_path)
    parts_path = character_path.parent/character["parts"]
    view = load_json(parts_path)["views"][tracks["direction"]]
    size = tuple(recipe["cell"])
    layers, names = [], []
    for name, part in view["parts"].items():
        if "file" in part:
            art = read_cell(parts_path.parent/part.get("observed_file", part["file"]), size)
            repair = read_cell(parts_path.parent/part["underpaint_file"], size) if "underpaint_file" in part else None
            layers.append((part["order"], art, repair, part.get("paint_order", part["order"])))
            names.append(name)
    channels = [(None, read_cell(parts_path.parent/view["remainder"], size))]
    channels.extend((names[i], tile) for i, _, tile in ordered_channels(layers, size))
    channels = [(name, tile) for name, tile in channels if tile.getchannel("A").getbbox()]
    slots = {side: [] for side in SIDES}
    owners = {tracks["landmarks"][side+"_heel"]["part"]: side for side in SIDES}
    if len(owners) != 2:
        raise ValueError("each foot needs a separate registered owner")
    w, h = size
    with Image.open(root/recipe["materials"]["color"]) as atlas:
        if atlas.size != (w*len(channels), h):
            raise ValueError("registered material and compiled atlas slot counts differ")
        for i, (name, tile) in enumerate(channels):
            if atlas.crop((i*w, 0, (i+1)*w, h)).convert("RGBA").tobytes() != tile.tobytes():
                raise ValueError(f"compiled atlas differs from the character material in slot {i}")
            if name in owners:
                slots[owners[name]].append(i)
    if not all(slots.values()):
        raise ValueError("both boots must have registered artwork")
    return slots


def release_window(tracks, side):
    """Locate heel rise, last loaded toe, and first airborne sample, across the loop seam."""
    samples = tracks["frames"]
    owner = tracks["landmarks"][side+"_heel"]["part"]
    contacts = [f["contact_points"].get(owner) for f in samples]
    n = len(samples)
    breaks = [i for i in range(n) if contacts[i] and not contacts[(i+1) % n]]
    if len(breaks) != 1:
        raise ValueError(f"{side}: expected one toe release per cycle")
    release = breaks[0]
    if contacts[release]["mark"] != "toe":
        raise ValueError(f"{side}: final contact sample must use the toe")
    floors = [f["point"][1] for f in contacts if f]
    floor = float(np.mean(floors))
    if np.ptp(floors) > .001:
        raise ValueError(f"{side}: contact samples do not share one ground plane")
    heel = lambda i: samples[i]["points"][side+"_heel"][1]
    rise = release
    while contacts[(rise-1) % n] and floor - heel((rise-1) % n) > .025:
        rise = (rise-1) % n
    airborne = (release+1) % n
    stages = {
        "Heel rise": rise,
        "Roll": (rise+(release-rise) % n//2) % n,
        "Last support": release,
        "First air": airborne,
    }
    # First airborne time can precede the first visibly clear pixel, especially at 40 fps.
    end = airborne
    clearance = lambda i: floor - samples[i]["points"][side+"_toe"][1]
    for skip in range(1,n):
        nxt = (airborne+skip) % n
        if clearance(end) >= 1 or contacts[nxt] or clearance(nxt) < clearance(end):
            break
        end = nxt
    stages["Toe clear"] = end
    return floor, stages, [(rise+i) % n for i in range((end-rise) % n+1)]


@dataclass
class Boots:
    cell: list
    pivot: list
    durations: list
    advance: float
    tracks: dict
    tiles: dict
    windows: dict


def read_boots(version, clip, character_path=None):
    revision = load_json(version/"revision.json")
    compiled = version/"compiled"
    recipe = load_json(compiled/"recipe.json")
    tracks = load_json(compiled/"tracks.json")
    meta, baked, frames, times = read_clip(version/revision["sheets"], clip)
    source = recipe["clips"][clip]
    if (not baked["loop"] or not source.get("loop", True)
            or recipe["cell"] != meta["cell"] or tracks["cell"] != meta["cell"]
            or recipe["pivot"] != meta["pivot"] or tracks["pivot"] != meta["pivot"]
            or [f["ms"] for f in source["frames"]] != times or len(times) != len(tracks["frames"])
            or source["cycle_advance_px"] != baked["cycle_advance_px"]):
        raise ValueError("compiled mesh, tracks and baked clip must describe the same walk")
    if any(set(frame["contacts"]) != set(b["contacts"]) or set(t["contacts"]) != set(b["contacts"])
           for frame, b, t in zip(source["frames"], baked["frames"], tracks["frames"])):
        raise ValueError("compiled and baked contacts differ")
    slots = boot_slots(character_path or version/revision["character"], tracks, recipe, compiled)
    windows = {side: release_window(tracks, side) for side in SIDES}
    uv = np.array(recipe["uv"])
    triangles = np.array(recipe["triangles"])
    # The centroid of a non-degenerate triangle lies strictly within its own texture slot.
    tile_ids = (uv[triangles, 0].mean(axis=1)//meta["cell"][0]).astype(int)
    backing = set(recipe.get("underpaint_triangles", []))
    masks = {}
    for side in SIDES:
        ids = np.flatnonzero(np.isin(tile_ids, slots[side]))
        if not len(ids):
            raise ValueError(f"{side}: boot is missing from the mesh")
        masks[side] = triangles[ids], {i for i, original in enumerate(ids) if original in backing}
    material = load_materials(compiled, recipe["materials"])
    tiles = {side: [] for side in SIDES}
    confirm = {window[1]["Last support"] for window in windows.values()}
    for i, frame in enumerate(source["frames"]):
        maps = (load_materials(compiled, {**recipe["materials"], **frame["materials"]})
                if "materials" in frame else material)
        posed = np.array(frame["vertices"])
        if i in confirm:
            full = rasterize(maps, uv, triangles, posed, meta["cell"], backing)[0]
            if full.tobytes() != frames[i].tobytes():
                raise ValueError(f"compiled pose {i+1} differs from the published color sheet")
        for side, (faces, repairs) in masks.items():
            tiles[side].append(rasterize(maps, uv, faces, posed, meta["cell"], repairs)[0])
    return Boots(meta["cell"], meta["pivot"], times, baked["cycle_advance_px"], tracks, tiles, windows)


def registered_crop(before, after, side, indices):
    bounds = [run.tiles[side][i].getchannel("A").getbbox() for run in (before, after) for i in indices]
    bounds = [b for b in bounds if b]
    if not bounds:
        raise ValueError(f"{side}: boot is transparent throughout both versions")
    left, top, right, bottom = np.array(bounds).T
    floor = after.windows[side][0]
    return (int(left.min())-1, int(top.min())-1, int(right.max())+1,
            max(int(bottom.max())+1, int(np.ceil(floor))+2))


def comparison_ink(first, second):
    """Neutral shared ink, signed alpha coverage and same-coverage paint changes."""
    a, b = np.asarray(first), np.asarray(second)
    a_alpha, b_alpha = a[..., 3], b[..., 3]
    changed = np.any(a != b, axis=2)
    gray = np.rint(55+.53*(b[..., :3] @ np.array([.2126, .7152, .0722]))).astype("uint8")
    out = np.repeat(gray[..., None], 4, axis=2)
    out[..., 3] = b_alpha
    for mask, color in ((a_alpha > b_alpha, OLD), (b_alpha > a_alpha, NEW),
                        (changed & (a_alpha == b_alpha) & (a_alpha > 0), REPAINT)):
        out[mask] = (*bytes.fromhex(color[1:]), 255)
    return Image.fromarray(out)


def paste_foot(image, tile, center, top, crop, zoom, ground):
    l, t, r, b = crop
    size = ((r-l)*zoom, (b-t)*zoom)
    left = int(center - size[0]/2)
    draw = ImageDraw.Draw(image)
    draw.rectangle((left, top, left+size[0]-1, top+size[1]-1), fill=PAPER)
    line = top + round((ground-t)*zoom)
    draw.line((left, line, left+size[0]-1, line), fill="#8da7a7", width=1)
    patch = tile.crop(crop).resize(size, Image.Resampling.NEAREST)
    image.paste(patch, (left, top), patch)


def legend(draw, y):
    for x, color, name in ((12, OLD, "Before coverage"), (172, NEW, "After coverage"),
                           (318, REPAINT, "Changed color"), (464, MUTED, "Shared pixels")):
        draw.rectangle((x,y+3,x+8,y+11), fill=color)
        draw.text((x+14,y), name, font=font(13), fill=INK)


def save_loop(images, durations, destination):
    ext = ".gif" if all(ms % 10 == 0 for ms in durations) else ".png"
    path = destination.with_suffix(ext)
    images[0].save(path, save_all=True, append_images=images[1:], duration=durations, loop=0)
    return path.name


def foot_review(before_version, after_version, output, clip="walk", label="",
                before_character=None, after_character=None):
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    before = read_boots(before_version, clip, before_character)
    after = read_boots(after_version, clip, after_character)
    if (before.cell != after.cell or before.pivot != after.pivot
            or before.durations != after.durations or before.advance != after.advance):
        raise ValueError("feet need matching registration, timing and cycle advance")
    if any(set(a["contacts"]) != set(b["contacts"])
           for a,b in zip(before.tracks["frames"],after.tracks["frames"])):
        raise ValueError("registered contact frames changed")
    frames = len(after.durations)
    crops = {s: registered_crop(before, after, s, range(frames)) for s in SIDES}
    focus_crops = {s: registered_crop(before, after, s, after.windows[s][2]) for s in SIDES}
    diffs = {s:[comparison_ink(a,b) for a,b in zip(before.tiles[s], after.tiles[s])] for s in SIDES}
    max_width = max(r-l for l,t,r,b in crops.values())
    zoom = max(1, min(12, 209//max_width))
    h = max(b-t for l,t,r,b in crops.values())*zoom
    col = max(198, max_width*zoom+16)
    width = max(660, col*3)
    col = width//3
    focus_width = max(r-l for l,t,r,b in focus_crops.values())
    focus_zoom = max(1, min(16, (col-16)//focus_width))
    focus_h = max(b-t for l,t,r,b in focus_crops.values())*focus_zoom
    period = sum(after.durations)
    title = "   /   ".join(x for x in (label, clip, "toe-off") if x)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp)/"review"
        folder.mkdir()
        info = {"clip":clip, "duration_ms":period, "cycle_advance_px":after.advance,
                "frame_numbering":"one-based", "zoom":zoom, "feet":{}}

        def panel(indices, focus=False):
            height, magnification, regions = (focus_h, focus_zoom, focus_crops) if focus else (h, zoom, crops)
            image = Image.new("RGB",(width, 106+len(indices)*(height+26)), BG)
            draw = ImageDraw.Draw(image)
            draw.text((12,8), title, font=font(19), fill=INK)
            comparison = "Heel rise to toe clearance" if focus else f"Full cycle   /   {period} ms"
            draw.text((width-12,10), comparison, anchor="rt",
                      font=font(15), fill=MUTED)
            legend(draw,38)
            for j, heading in enumerate(("Before","After","Registered overlay")):
                draw.text((col*(j+.5),61),heading,anchor="mt",font=font(15),fill=INK)
            for row,(side,i) in enumerate(indices.items()):
                y=85+row*(height+26)
                active=after.tracks["frames"][i]["contact_points"].get(after.tracks["landmarks"][side+"_toe"]["part"])
                draw.text((12,y),f"{side.capitalize()} foot   /   F{i+1:02}   /   "+(active["mark"]+" support" if active else "air"),
                          font=font(13),fill=MUTED)
                for j, tiles in enumerate((before.tiles,after.tiles,diffs)):
                    paste_foot(image,tiles[side][i],col*(j+.5),y+19,regions[side],magnification,after.windows[side][0])
            return image

        info["cycle"] = save_loop([panel({s:i for s in SIDES}) for i in range(frames)],after.durations,folder/"foot-cycle")
        strip_col = max(col, 165)
        stages_count = len(after.windows["right"][1])
        strip = Image.new("RGB",(stages_count*strip_col, 111+2*(focus_h+52)), BG)
        draw = ImageDraw.Draw(strip)
        draw.text((12,9), title+"   /   release sequence",font=font(20),fill=INK)
        legend(draw,40)
        for row,side in enumerate(SIDES):
            ground, stages, window = after.windows[side]
            if abs(ground-before.windows[side][0])>.001:
                raise ValueError("registered ground height changed")
            focus = save_loop([panel({side:i},True) for i in window], [after.durations[i] for i in window],
                              folder/("toe-off-"+side))
            info["feet"][side] = {"ground_y":ground,"crop":crops[side],"focus_crop":focus_crops[side],
                                  "focus_zoom":focus_zoom,"stages":{k:v+1 for k,v in stages.items()},
                                  "window_frames":[i+1 for i in window],"playback": focus,
                                  "changed_pixels":[int(np.any(np.asarray(b)!=np.asarray(a),axis=2).sum())
                                                    for a,b in zip(before.tiles[side],after.tiles[side])]}
            y = 87+row*(focus_h+52)
            draw.text((12,y), side.capitalize()+" foot",font=font(15),fill=INK)
            for j,(stage, i) in enumerate(stages.items()):
                center = strip_col*(j+.5)
                if row == 0:
                    draw.text((center,67),stage,anchor="mt",font=font(15),fill=MUTED)
                paste_foot(strip, diffs[side][i], center, y+22, focus_crops[side], focus_zoom, ground)
                clearance = ground-after.tracks["frames"][i]["points"][side+"_toe"][1]
                draw.text((center,y+focus_h+28),f"F{i+1:02}   /   toe {max(0,clearance):.2f} px up",
                          anchor="mt",font=font(14),fill=INK)
        right, left = (after.windows[side][2] for side in SIDES)
        rt, lt = ([after.durations[i] for i in window] for window in (right, left))
        if rt == lt:
            pairs = [panel({"right":r,"left":l},True) for r,l in zip(right,left)]
            info["pair"] = save_loop(pairs,rt,folder/"toe-off-pair")
        strip.save(folder/"toe-off-strip.png")
        info["strip"]="toe-off-strip.png"
        (folder/"index.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf-8")
        folder.rename(output)
    return output/"index.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut foot-review", description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--clip", default="walk")
    parser.add_argument("--label", default="")
    parser.add_argument("--before-character",type=Path)
    parser.add_argument("--after-character",type=Path)
    args=parser.parse_args(argv)
    try:
        print(foot_review(args.before,args.after,args.output,args.clip,args.label,args.before_character,args.after_character))
    except (OSError,ValueError,KeyError,TypeError) as error:
        parser.exit(1,f"{error}\n")
