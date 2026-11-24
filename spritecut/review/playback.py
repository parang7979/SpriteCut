"""Preview an engine clip at its authored speed and compare registered revisions."""
import argparse
from bisect import bisect_right
from itertools import accumulate
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from .drawing import font
from .joint_arcs import overlay
from ..animation.reference_frames import read_frames
from ..io import load_json
from ..root_motion import clip_positions


def read_clip(path, clip_name, *, channel="color"):
    data = load_json(path)
    clip = data["clips"][clip_name]
    size = tuple(data["cell"])
    frames = []
    durations = []
    with Image.open(path.parent / clip["maps"][channel]) as sheet:
        for record in clip["frames"]:
            x, y, w, h, ms = (record[k] for k in ("x", "y", "w", "h", "ms"))
            if ((w, h) != size or min(x, y) < 0 or x+w > sheet.width or y+h > sheet.height
                    or type(ms) is not int or ms < 1):
                raise ValueError(f"{path}: invalid frame bounds or duration")
            frames.append(sheet.crop((x, y, x+w, y+h)).convert("RGBA"))
            durations.append(ms)
    if not frames:
        raise ValueError(f"{path}: empty clip")
    return data, clip, frames, durations


AXIS_COLORS = ("#74e5e0", "#ffc86f", "#e7a9fb", "#b8e490")


def playback(groups, labels, durations, pivot, loop, dest, advances, positions=None, periods=None, *,
             axis_panels=None):
    w, h = groups[0][0].size
    zoom = max(1, min(5, 256//max(w, h)))
    positions = positions or [None] * len(groups)
    offsets = [x for path in positions if path is not None for x in path]
    # Reserve up to one extra cell each way, then follow longer dashes with the camera.
    low = max(-w, math.floor(min([0, *offsets])))
    high = min(w, math.ceil(max([0, *offsets])))
    field_width = w + high - low
    width = max(160, field_width*zoom + 18)
    images = []
    elapsed = 0
    periods = periods or [sum(durations)] * len(groups)
    for frame_idx in range(len(durations)):
        im = Image.new("RGB", (width*len(groups), h*zoom+54), "#1e303c")
        draw = ImageDraw.Draw(im)
        for j, (sequence, label) in enumerate(zip(groups, labels)):
            left = width*j+(width-field_width*zoom)//2
            caption = label if isinstance(label, str) else label[frame_idx]
            draw.text((width*(j+.5), 6), caption, anchor="mt", fill="#e6efee", font=font(16))
            floor = 32+round(pivot[1]*zoom)
            draw.line((left, floor, left+field_width*zoom-1, floor), fill="#698485")
            position = 0
            if positions[j] is not None:
                world_x = positions[j][frame_idx]
                position = min(high, max(low, world_x))
                camera_x = world_x - position
            else:
                camera_x = min(elapsed, periods[j]) * advances[j] / periods[j]
            if positions[j] is not None or advances[j]:
                shift = (camera_x + low) % 8
                for marker in range(0, field_width+8, 8):
                    px = left+round((marker-shift)*zoom)
                    if left <= px < left+field_width*zoom:
                        draw.line((px, floor+1, px, floor+3), fill="#92a9a5")
            tile = sequence[frame_idx].resize((w*zoom, h*zoom), Image.Resampling.NEAREST)
            if axis_panels and axis_panels[j] is not None:
                report, indices = axis_panels[j]
                sample = report["frames"][indices[frame_idx]]
                marks = ImageDraw.Draw(tile)
                for name, line in sample["axes"].items():
                    color = report["axes"][name]["color"]
                    start, end = [tuple(np.asarray(p)*zoom)
                                  for p in (line["origin_px"], line["tip_px"])]
                    marks.line((start, end), fill="#17222d", width=4)
                    marks.line((start, end), fill=color, width=2)
                    x, y = end
                    marks.ellipse((x-2, y-2, x+2, y+2), fill=color)
                draw.text((width*(j+.5), h*zoom+36),
                          f'Frame {sample["frame_index"]+1}  ·  {sample["elapsed_ms"]} ms',
                          anchor="mt", fill="#e6efee", font=font(12))
            im.paste(tile, (left+round((position-low)*zoom), 32), tile)
        images.append(im)
        elapsed += durations[frame_idx]
    # GIF encodes centiseconds. APNG keeps authored millisecond durations as well as RGB colors.
    path = dest.with_suffix(".gif" if all(ms % 10 == 0 for ms in durations) else ".png")
    options = {"save_all": True, "append_images": images[1:], "duration": durations}
    if loop:
        options["loop"] = 0
    elif path.suffix == ".png":
        options["loop"] = 1
    images[0].save(path, **options)
    return path.name


def paths_for(track_path, meta, count):
    return registered_paths(load_json(track_path), meta, count)


def registered_paths(data, meta, count):
    if (data["cell"] != meta["cell"] or data["pivot"] != meta["pivot"]
            or len(data["frames"]) != count):
        raise ValueError("track samples must match the clip cell, pivot and frame count")
    names = data["landmarks"]
    return {k: [frame["points"][k] for frame in data["frames"]] for k in names}


def pose_axis_report(paths, definitions, frames):
    """Measure named screen-space axes and retain the authored contact timeline."""
    legend = {}
    lines = {}
    for i, (name, origin, tip) in enumerate(definitions):
        if name in legend or origin == tip or origin not in paths or tip not in paths:
            raise ValueError("each axis needs a unique name and two distinct registered landmarks")
        endpoints = np.array([paths[origin], paths[tip]], dtype=float)
        if endpoints.shape != (2, len(frames), 2) or not np.isfinite(endpoints).all():
            raise ValueError(f"axis {name}: expected finite XY landmarks for every frame")
        legend[name] = {"origin_landmark": origin, "tip_landmark": tip,
                        "color": AXIS_COLORS[i % len(AXIS_COLORS)]}
        lines[name] = endpoints.transpose(1, 0, 2)
    records = []
    elapsed = 0
    for i, frame in enumerate(frames):
        axes = {}
        for name, endpoints in lines.items():
            origin, tip = endpoints[i]
            dx, dy = tip-origin
            length = math.hypot(dx, dy)
            axes[name] = {"origin_px": origin.tolist(), "tip_px": tip.tolist(), "length_px": length,
                          "clockwise_from_up_deg": math.degrees(math.atan2(dx, -dy)) if length else None}
        records.append({"frame_index": i, "elapsed_ms": elapsed, "contacts": frame.get("contacts", []),
                        "events": frame.get("events", []), "axes": axes})
        elapsed += frame["ms"]
    return {"axes": legend, "frames": records}


def axis_argument(value):
    fields = value.split(":")
    if len(fields) != 3 or not all(fields):
        raise argparse.ArgumentTypeError("expected NAME:ORIGIN:TIP")
    return tuple(fields)


def comparison_timeline(before, after, *others, hold_last=False):
    """Sample every sequence when any displayed frame changes."""
    ends = [list(accumulate(times)) for times in (before, after, *others)]
    if not hold_last and len({seq[-1] for seq in ends}) > 1:
        raise ValueError("comparison requires matching total duration")
    bounds = sorted({0}.union(*ends))
    starts = bounds[:-1]
    indices = [[min(bisect_right(seq, t), len(seq)-1) for t in starts] for seq in ends]
    return (*indices, [end - start for start, end in zip(starts, bounds[1:])])


def registered_reference(spec_path, data):
    spec = load_json(spec_path)
    source = spec["source"]
    path = spec_path.parent / source["file"]
    if path.suffix.lower() == ".blend":
        raise ValueError("use a rendered clip or sheet for the Blender reference panel")
    cell = tuple(data["cell"])
    frames, durations = [], []
    for image, ms in read_frames(path, source, spec.get("ffmpeg", "ffmpeg"), spec.get("ffprobe", "ffprobe")):
        pivot = spec.get("pivot", data["pivot"] if image.size == cell else None)
        if (not isinstance(pivot, list) or len(pivot) != 2
                or not all(type(n) in (float, int) and math.isfinite(n) for n in pivot)):
            raise ValueError("reference needs a finite pivot [x, y] in source pixels")
        scale = spec.get("scale", min(cell[0]/image.width, cell[1]/image.height))
        if type(scale) not in (float, int) or not math.isfinite(scale) or scale <= 0:
            raise ValueError("reference scale must be positive")
        # Map output pixels back to source pixels, aligning the two pivots exactly.
        dx, dy = (a-b/scale for a, b in zip(pivot, data["pivot"]))
        frames.append(image.transform(cell, Image.Transform.AFFINE,
                                      (1/scale, 0, dx, 0, 1/scale, dy),
                                      resample=Image.Resampling.NEAREST))
        durations.append(ms)
    if not frames:
        raise ValueError("reference contains no frames")
    return frames, durations


def path_motion(points, durations, loop):
    """Measure a landmark at frame starts using this clip's own clock."""
    xy = np.asarray(points, dtype=float)
    if xy.shape != (len(durations), 2) or not np.isfinite(xy).all():
        raise ValueError("expected a finite XY landmark for every frame")
    path = np.concatenate((xy, xy[:1])) if loop else xy
    distances = np.linalg.norm(np.diff(path, axis=0), axis=1)
    speeds = distances * 1000 / np.asarray(durations[:len(distances)])
    return {"vertical_range_px": float(np.ptp(xy[:, 1])), "path_length_px": float(distances.sum()),
            "peak_speed_px_s": float(speeds.max(initial=0)), "segment_speeds_px_s": speeds.tolist()}


def split_silhouettes(frames, durations, *, alpha_min, min_area_px):
    """Locate disconnected color islands on the clip's own clock and pixel grid."""
    splits = []
    elapsed = 0
    neighbors = np.ones((3, 3), dtype=bool)
    for index, (frame, duration) in enumerate(zip(frames, durations)):
        labels, _ = ndimage.label(np.asarray(frame.getchannel("A")) >= alpha_min, neighbors)
        areas = np.bincount(labels.ravel())
        ids = np.flatnonzero(areas[1:] >= min_area_px) + 1
        if len(ids) > 1:
            bounds = ndimage.find_objects(labels)
            components = []
            for part in ids:
                y, x = bounds[part - 1]
                components.append({"area_px": int(areas[part]),
                                   "rect": [x.start, y.start, x.stop-x.start, y.stop-y.start]})
            splits.append({"frame_index": index, "elapsed_ms": elapsed, "components": components})
        elapsed += duration
    return {"frames_checked": len(frames), "split_frames": splits}


def clip_preview(current, output, clip_name, before=None, tracks=None, before_tracks=None,
                 label="Current", before_label="Before", *, reference=None, check_gaps=False,
                 before_clip=None, axes=()):
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    if (before and bool(tracks) != bool(before_tracks)) or (not before and (before_tracks or (tracks and not axes))):
        raise ValueError("track comparison requires both track files and a before clip")
    if axes and not tracks:
        raise ValueError("axis review requires registered tracks")
    if before_clip and not before:
        raise ValueError("a comparison clip name requires a before manifest")
    if reference and not before:
        raise ValueError("reference comparison requires a before clip")
    data, clip, frames, durations = read_clip(current, clip_name)
    prior = None
    if before:
        other, old_clip, prior, old_durations = read_clip(before, before_clip or clip_name)
        if (other["cell"] != data["cell"] or other["pivot"] != data["pivot"]
                or old_clip["loop"] != clip["loop"]):
            raise ValueError("comparison requires matching cells, pivots and loop")
        clocks = [old_durations, durations]
        if reference:
            ref_frames, ref_durations = registered_reference(reference, data)
            clocks.append(ref_durations)
        old_indices, new_indices, *extra, intervals = comparison_timeline(*clocks, hold_last=not clip["loop"])
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)/"previews"
        folder.mkdir()
        result = {"clip": clip_name, "duration_ms": sum(durations), "label": label}
        if before_clip:
            result["before_clip"] = before_clip
        if check_gaps:
            thresholds = {"alpha_min": 96, "min_area_px": 4}
            gaps = {**thresholds, "connectivity": 8,
                    "current": split_silhouettes(frames, durations, **thresholds)}
            if prior is not None:
                gaps["before"] = split_silhouettes(prior, old_durations, **thresholds)
            result["gaps"] = gaps
        advance = clip.get("cycle_advance_px", 0)
        positions = clip_positions(clip)
        result["playback"] = playback([frames], [label], durations, data["pivot"], clip["loop"],
                                      folder/"full-speed", [advance], [positions])
        if prior is not None:
            old_positions = clip_positions(old_clip)
            result["before_label"] = before_label
            result["before_duration_ms"] = sum(old_durations)
            result["comparison_duration_ms"] = sum(intervals)
            groups = [[prior[i] for i in old_indices], [frames[i] for i in new_indices]]
            labels = [before_label, label]
            advances = [old_clip.get("cycle_advance_px", 0), advance]
            paths = [[old_positions[i] for i in old_indices] if old_positions else None,
                     [positions[i] for i in new_indices] if positions else None]
            periods = [sum(old_durations), sum(durations)]
            if reference:
                groups.insert(0, [ref_frames[i] for i in extra[0]])
                labels.insert(0, "Reference")
                paths.insert(0, None)
                advances.insert(0, 0)
                periods.insert(0, sum(ref_durations))
                result["reference_duration_ms"] = sum(ref_durations)
            result["comparison"] = playback(groups, labels, intervals, data["pivot"], clip["loop"],
                                            folder/("reference-before-after" if reference else "before-after"),
                                            advances, paths, periods)
        if tracks:
            second = paths_for(tracks, data, len(frames))
            first = paths_for(before_tracks, data, len(prior)) if prior is not None else None
        if tracks and prior is not None:
            if first.keys() != second.keys():
                raise ValueError("compared tracks must name the same landmarks")
            result["tracks"] = "tracks.png"
            metrics = overlay(prior[0], first, second, f"{clip_name} / {before_label} vs {label}",
                              folder/"tracks.png", clip["loop"])
            for key in metrics:
                delta = np.asarray(second[key])[new_indices]-np.asarray(first[key])[old_indices]
                metrics[key]["max_delta_px"] = float(np.linalg.norm(delta, axis=1).max())
                metrics[key]["before"] = path_motion(first[key], old_durations, old_clip["loop"])
                metrics[key]["after"] = path_motion(second[key], durations, clip["loop"])
            result["landmarks"] = metrics
        if axes:
            current_axes = pose_axis_report(second, axes, clip["frames"])
            result["pose_axes"] = {"current": current_axes}
            if prior is None:
                result["axis_playback"] = playback(
                    [frames], [label], durations, data["pivot"], clip["loop"], folder/"pose-axes",
                    [advance], [positions], axis_panels=[(current_axes, range(len(frames)))])
            else:
                prior_axes = pose_axis_report(first, axes, old_clip["frames"])
                result["pose_axes"]["before"] = prior_axes
                panels = [(prior_axes, old_indices), (current_axes, new_indices)]
                if reference:
                    panels.insert(0, None)
                result["axis_playback"] = playback(
                    groups, labels, intervals, data["pivot"], clip["loop"], folder/"pose-axes",
                    advances, paths, periods, axis_panels=panels)
        (folder/"index.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
        folder.rename(output)
    return output/"index.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut preview", description=__doc__)
    parser.add_argument("clips", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--clip", required=True)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--before-clip", help="clip name in the comparison manifest (defaults to --clip)")
    parser.add_argument("--axis", dest="axes", action="append", type=axis_argument, default=[],
                        metavar="NAME:ORIGIN:TIP", help="draw a directed axis between tracked landmarks")
    parser.add_argument("--check-gaps", action="store_true",
                        help="record frames with disconnected color silhouettes in index.json")
    parser.add_argument("--reference", type=Path, help="reference JSON with source, registration pivot and optional scale")
    parser.add_argument("--tracks", type=Path)
    parser.add_argument("--before-tracks", type=Path)
    parser.add_argument("--label", default="Current")
    parser.add_argument("--before-label", default="Before")
    args = parser.parse_args(argv)
    try:
        print(clip_preview(args.clips, args.output, args.clip, args.before, args.tracks,
                           args.before_tracks, args.label, args.before_label, reference=args.reference,
                           check_gaps=args.check_gaps, before_clip=args.before_clip, axes=args.axes))
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
