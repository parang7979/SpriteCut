"""Read timed frames from local footage, registered sheets and sprite-gen metadata."""
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageSequence

from ..io import load_json


def milliseconds(delays):
    """Round boundaries, so fractional frame periods do not accumulate drift."""
    total = previous = 0
    for delay in delays:
        if not math.isfinite(delay) or delay <= 0:
            raise ValueError("frame durations must be finite and positive")
        total += delay
        end = round(total)
        if end <= previous:
            raise ValueError("source timing is finer than SpriteCut milliseconds")
        yield end - previous
        previous = end


def grid(size, cell, count):
    w, h = cell
    if any(type(v) is not int or v < 1 for v in (w, h, count)):
        raise ValueError("cell dimensions and frame count must be positive integers")
    columns, rows = size[0] // w, size[1] // h
    if size != (columns*w, rows*h) or count > columns*rows:
        raise ValueError("sheet dimensions or frame count disagree with grid")
    return [(i % columns*w, i // columns*h, w, h) for i in range(count)]


def period(fps):
    if type(fps) not in (float, int) or not math.isfinite(fps) or fps <= 0:
        raise ValueError("expected a positive fps")
    return 1000 / fps


def sheet_frames(path, source):
    if path.suffix.lower() == ".json":
        data = load_json(path)
        if "frame_layout" in data:
            rows = data["frame_layout"]["rows"]
            state = source.get("state", next(iter(rows)) if len(rows) == 1 else None)
            if state not in rows:
                raise ValueError(f"select a sprite-gen atlas state from {list(rows)}")
            rects = [tuple(r[k] for k in ("x", "y", "w", "h")) for r in rows[state]]
            timing = data["animation"]["rows"][state]
            sheet = path.parent / data["sprite_sheet_alpha"]
        else:
            w, h, count = (data[k] for k in ("w", "h", "frames"))
            sheet = path.with_suffix(".png")
            with Image.open(sheet) as im:
                if im.size != (w*count, h):
                    raise ValueError("sprite-gen strip dimensions disagree with metadata")
                rects = grid(im.size, (w, h), count)
            timing = data
    else:
        sheet, timing = path, source
        if "rects" in source:
            if "cell" in source or "frames" in source:
                raise ValueError("choose rects or a cell and frame count for a PNG sheet")
            rects = source["rects"]
            if not isinstance(rects, list) or not rects or any(
                not isinstance(r, list) or len(r) != 4 or any(type(v) is not int for v in r)
                for r in rects
            ):
                raise ValueError("rects must list [x, y, width, height] in playback order")
        else:
            with Image.open(sheet) as im:
                rects = grid(im.size, source["cell"], source["frames"])
    delays = timing.get("durations_ms")
    if delays is None:
        delay = period(timing["fps"]) if "fps" in timing else timing["delay_ms"]
        delays = [delay] * len(rects)
    if len(delays) != len(rects) or not rects:
        raise ValueError("expected one duration per sheet frame")
    with Image.open(sheet) as im:
        for x, y, w, h in rects:
            if (any(type(v) is not int for v in (x, y, w, h)) or min(x, y) < 0
                    or min(w, h) < 1 or x+w > im.width or y+h > im.height):
                raise ValueError("frame rectangle outside sheet")
        canvas = None
        if path.suffix.lower() == ".png" and "rects" in source:
            canvas = (max(r[2] for r in rects), max(r[3] for r in rects))
        for (x, y, w, h), ms in zip(rects, milliseconds(delays)):
            frame = im.crop((x, y, x+w, y+h)).convert("RGBA")
            if canvas and frame.size != canvas:
                padded = Image.new("RGBA", canvas)
                padded.paste(frame, (0, 0))
                frame = padded
            yield frame, ms


def video_frames(path, ffmpeg, ffprobe):
    options = ["-v", "error", "-select_streams", "v:0", "-show_frames", "-show_entries",
               "frame=best_effort_timestamp_time,duration_time,pkt_duration_time", "-of", "json"]
    frames = json.loads(subprocess.check_output([ffprobe, *options, str(path)]))["frames"]
    times = [float(frame["best_effort_timestamp_time"])*1000 for frame in frames]
    if not times:
        raise ValueError("video contains no frames")
    delays = [b-a for a, b in zip(times, times[1:])]
    last = frames[-1].get("duration_time") or frames[-1].get("pkt_duration_time")
    if not last and not delays:
        raise ValueError("video frame duration unavailable")
    delays.append(float(last)*1000 if last else delays[-1])
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-map", "0:v:0",
                        "-fps_mode", "passthrough", str(folder/"%08d.png")], check=True)
        images = sorted(folder.glob("*.png"))
        if len(images) != len(times):
            raise ValueError("video frame count differs from presentation timestamps")
        for filename, ms in zip(images, milliseconds(delays)):
            with Image.open(filename) as image:
                yield image.convert("RGBA"), ms


def read_frames(path, source, ffmpeg, ffprobe):
    if not path.is_file():
        raise ValueError(f"missing local reference: {path}")
    if path.suffix.lower() in (".gif", ".webp"):
        with Image.open(path) as im:
            for frame in ImageSequence.Iterator(im):
                rgba = frame.convert("RGBA")
                ms = frame.info.get("duration")
                if not ms:
                    ms = round(period(source.get("fps")))
                yield rgba, ms
    elif path.suffix.lower() in (".json", ".png"):
        yield from sheet_frames(path, source)
    else:
        yield from video_frames(path, ffmpeg, ffprobe)
