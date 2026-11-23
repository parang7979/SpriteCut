"""Compare baked one-shot reactions against the first frame of a registered idle."""
import argparse
from bisect import bisect_right
from itertools import accumulate
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .playback import playback, read_clip
from ..root_motion import clip_positions


def reaction_review(idle_index, output, reactions, idle_name="idle"):
    """Start every clip together and hold its last frame after it ends."""
    output = Path(output)
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    registered, _, idle_frames, _ = read_clip(Path(idle_index), idle_name)
    idle_pixels = idle_frames[0].tobytes()
    sequences = {}
    reports = {}
    boundaries = {0}
    for name, path in reactions:
        if name in sequences:
            raise ValueError(f"duplicate reaction: {name}")
        data, clip, frames, durations = read_clip(Path(path), name)
        if data["cell"] != registered["cell"] or data["pivot"] != registered["pivot"]:
            raise ValueError(f"{name}: cell and pivot must match the idle")
        if clip["loop"]:
            raise ValueError(f"{name}: expected a one-shot clip")
        ends = list(accumulate(durations))
        boundaries.update(ends)
        sequences[name] = frames, ends, clip_positions(clip)
        final = clip["frames"][-1]
        bounds = frames[-1].getchannel("A").getbbox()
        reports[name] = {
            "frames": len(frames), "duration_ms": ends[-1], "final_frame_ms": durations[-1],
            "starts_in_idle": frames[0].tobytes() == idle_pixels,
            "ends_in_idle": frames[-1].tobytes() == idle_pixels,
            "final_contacts": final.get("contacts", []), "final_alpha_bounds": bounds,
            "final_ground_gap_px": data["pivot"][1] - bounds[3] if bounds else None,
        }
    if not sequences:
        raise ValueError("at least one reaction clip is required")

    times = sorted(boundaries)
    intervals = [b - a for a, b in zip(times, times[1:])]
    groups, positions = [], []
    for frames, ends, root_x in sequences.values():
        indices = [min(bisect_right(ends, t), len(frames) - 1) for t in times[:-1]]
        groups.append([frames[i] for i in indices])
        positions.append([root_x[i] for i in indices] if root_x is not None else None)

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp)/"review"
        folder.mkdir()
        animation = playback(groups, list(sequences), intervals, registered["pivot"], True,
                             folder/"reactions", [0] * len(groups), positions)
        report = {"idle": idle_name, "cell": registered["cell"], "pivot": registered["pivot"],
                  "playback": animation, "duration_ms": times[-1], "clips": reports}
        (folder/"index.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        folder.rename(output)
    return output/"index.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut reaction-review", description=__doc__)
    parser.add_argument("idle_index", type=Path, help="baked clips.json containing the reference idle")
    parser.add_argument("output", type=Path)
    parser.add_argument("--idle", default="idle", help="reference clip name")
    parser.add_argument("--clip", nargs=2, action="append", required=True, metavar=("NAME", "CLIPS_JSON"))
    args = parser.parse_args(argv)
    try:
        print(reaction_review(args.idle_index, args.output, args.clip, args.idle))
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
