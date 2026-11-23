"""Review a second jump spliced into the airborne frames of the first jump."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .playback import playback, read_clip
from ..root_motion import clip_positions


def endpoint_tiles(index, clip, indices, channel):
    with Image.open(index.parent/clip["maps"][channel]) as sheet:
        tiles = []
        for i in indices:
            frame = clip["frames"][i]
            x, y, w, h = (frame[k] for k in ("x", "y", "w", "h"))
            if x < 0 or y < 0 or x+w > sheet.width or y+h > sheet.height:
                raise ValueError(f"{index}: frame {i+1} outside {channel} sheet")
            tiles.append(np.array(sheet.crop((x, y, x+w, y+h)).convert("RGBA")))
    return tiles


def jump_review(first_index, second_index, output, entry_frame, exit_frame):
    first_index, second_index, output = map(Path, (first_index, second_index, output))
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    meta, first, first_cells, first_ms = read_clip(first_index, "jump")
    second_meta, second, second_cells, second_ms = read_clip(second_index, "double_jump")
    if meta["cell"] != second_meta["cell"] or meta["pivot"] != second_meta["pivot"]:
        raise ValueError("jump clips must share a cell and pivot")
    for clip in (first, second):
        if clip["loop"] or clip.get("cycle_advance_px", 0) or any(clip_positions(clip) or []):
            raise ValueError("expected non-looping jumps with game-owned travel")
    if not 1 <= entry_frame <= exit_frame <= len(first_cells):
        raise ValueError("entry and exit must be ordered, 1-based frames of the first jump")
    entry, exit_ = entry_frame-1, exit_frame-1
    if any(frame["contacts"] for frame in first["frames"][entry:exit_+1]):
        raise ValueError("the replaced interval of the first jump must be airborne")
    differences = {"entry": {}, "exit": {}}
    for channel in ("color", "normal", "emissive"):
        original = endpoint_tiles(first_index, first, (entry, exit_), channel)
        inserted = endpoint_tiles(second_index, second, (0, len(second_cells)-1), channel)
        for label, a, b in zip(("entry", "exit"), original, inserted):
            differences[label][channel] = int(np.any(a != b, axis=2).sum())
    cells = first_cells[:entry] + second_cells + first_cells[exit_+1:]
    durations = first_ms[:entry] + second_ms + first_ms[exit_+1:]
    report = {"entry_frame": entry_frame, "exit_frame": exit_frame,
              "second_jump_frames": len(second_cells), "second_jump_ms": sum(second_ms),
              "second_jump_contact_frames": [i for i, f in enumerate(second["frames"], 1) if f["contacts"]],
              "changed_pixels": differences, "duration_ms": sum(durations)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp)/"review"
        folder.mkdir()
        report["playback"] = playback([cells], ["Jump / Second jump"], durations, meta["pivot"],
                                      False, folder/"jump-chain", [0])
        (folder/"index.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
        folder.rename(output)
    return output/"index.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut jump-review", description=__doc__)
    parser.add_argument("first_index", type=Path, help="clips.json containing jump")
    parser.add_argument("second_index", type=Path, help="clips.json containing double_jump")
    parser.add_argument("output", type=Path)
    parser.add_argument("--entry-frame", type=int, required=True, help="first replaced jump frame (1-based)")
    parser.add_argument("--exit-frame", type=int, required=True, help="last replaced jump frame (inclusive)")
    try:
        print(jump_review(**vars(parser.parse_args(argv))))
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
