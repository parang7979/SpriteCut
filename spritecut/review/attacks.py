"""Review a sequence of in-place weapon clips on a common pixel grid."""
import argparse
from itertools import accumulate, groupby
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .playback import path_motion, playback, read_clip, registered_paths
from ..io import load_json
from ..root_motion import clip_positions


CHANNELS = ("color", "normal", "emissive")


def foot_contacts(points, landmarks, frames, starts):
    """Measure heel drift from the first frame of each uninterrupted contact."""
    result = {}
    for key in ("left_foot", "right_foot"):
        if key not in landmarks:
            continue
        owner = landmarks[key]["part"]
        xy = np.asarray(points[key], dtype=float)
        if xy.shape != (len(frames), 2) or not np.isfinite(xy).all():
            raise ValueError(f"{key}: expected one finite XY pair per frame")
        spans = []
        for planted, group in groupby(range(len(frames)), lambda i: owner in frames[i]["contacts"]):
            if planted:
                indices = list(group)
                first, last = indices[0], indices[-1]
                drift = np.linalg.norm(xy[indices] - xy[first], axis=1)
                spans.append({"start_ms": starts[first], "end_ms": starts[last] + frames[last]["ms"],
                              "offset_from_first_frame_px": (xy[first] - xy[0]).tolist(),
                              "max_drift_px": float(drift.max())})
        result[key] = spans
    return result


def read_attack(version, tip, grip, palm):
    revision = load_json(version / "revision.json")
    name = revision["clip"]
    index = version / revision["sheets"]
    meta, clip, cells, durations = read_clip(index, name)
    if clip["loop"] or clip.get("cycle_advance_px", 0) or any(clip_positions(clip) or []):
        raise ValueError(f"{name}: expected an in-place one-shot attack")
    tracks = load_json(version / revision["tracks"])
    points = registered_paths(tracks, meta, len(cells))
    metrics = {}
    for key in dict.fromkeys([tip, grip, palm, "pelvis", "head"]):
        if key not in points:
            raise ValueError(f"{name}: missing landmark {key}")
        metrics[key] = path_motion(points[key], durations, False)
        metrics[key]["horizontal_range_px"] = float(np.ptp(points[key], axis=0)[0])
    error = np.linalg.norm(np.subtract(points[grip], points[palm]), axis=1)
    starts = list(accumulate([0, *durations]))[:-1]
    contacts = []
    for t, frame in zip(starts, clip["frames"]):
        parts = sorted(frame.get("contacts", []))
        if not contacts or parts != contacts[-1]["parts"]:
            contacts.append({"ms": t, "parts": parts})
    report = {"clip": name, "revision": revision["id"], "cell": meta["cell"], "pivot": meta["pivot"],
              "frames": len(cells), "duration_ms": sum(durations), "contacts": contacts,
              "landmarks": metrics, "max_grip_error_px": float(error.max()),
              "foot_contacts": foot_contacts(points, tracks["landmarks"], clip["frames"], starts)}
    ends = {"color": (cells[0], cells[-1])}
    for channel in CHANNELS[1:]:
        _, _, maps, _ = read_clip(index, name, channel=channel)
        ends[channel] = (maps[0], maps[-1])
    return report, cells, durations, ends


def attack_review(versions, output, *, tip="blade_tip", grip="blade_grip", palm="palm"):
    output = Path(output)
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    if not versions:
        raise ValueError("at least one attack revision is required")
    attacks = [read_attack(Path(v), tip, grip, palm) for v in versions]
    pivots = np.array([report["pivot"] for report, *_ in attacks], dtype=float)
    if pivots.shape != (len(attacks), 2) or not np.isfinite(pivots).all():
        raise ValueError("expected finite XY pivots")
    pivot = pivots.max(axis=0)
    shifts = pivot - pivots
    if not np.allclose(shifts, np.rint(shifts), rtol=0, atol=1e-8):
        raise ValueError("attack pivots must align on the same pixel grid")
    shifts = np.rint(shifts).astype(int)
    sizes = [report["cell"] for report, *_ in attacks]
    canvas = tuple(map(int, (shifts + sizes).max(axis=0)))
    frames, durations, joins, reports = [], [], [], []
    previous = {}
    for (report, cells, timing, ends), shift in zip(attacks, shifts):
        def align(cell):
            tile = Image.new("RGBA", canvas)
            tile.paste(cell, tuple(shift))
            return tile

        report["start_ms"] = sum(durations)
        if previous:
            differences = {}
            for channel in CHANNELS:
                delta = np.asarray(previous[channel]) != np.asarray(align(ends[channel][0]))
                differences[channel] = int(np.any(delta, axis=2).sum())
            joins.append({"from": reports[-1]["clip"], "to": report["clip"],
                          "ms": report["start_ms"], "changed_pixels": differences})
        previous = {k: align(pair[1]) for k, pair in ends.items()}
        frames.extend(align(c) for c in cells)
        durations.extend(timing)
        reports.append(report)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)/"review"
        folder.mkdir()
        labels = [f"{r['clip']} / {r['revision']}" for r in reports for _ in range(r["frames"])]
        animation = playback([frames], [labels], durations,
                             pivot.tolist(), False, folder/"attacks", [0])
        result = {"cell": canvas, "pivot": pivot.tolist(), "playback": animation,
                  "duration_ms": sum(durations), "clips": reports, "transitions": joins}
        (folder/"index.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
        folder.rename(output)
    return output/"index.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut attack-review", description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("versions", type=Path, nargs="+", help="motion revision folders in playback order")
    parser.add_argument("--tip", default="blade_tip", help="blade-tip landmark")
    parser.add_argument("--grip", default="blade_grip", help="weapon grip landmark")
    parser.add_argument("--palm", default="palm", help="corresponding point on the hand")
    try:
        print(attack_review(**vars(parser.parse_args(argv))))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
