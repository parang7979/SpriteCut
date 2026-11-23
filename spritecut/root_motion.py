"""Frame-start world displacement shared by the compiler, baker and preview."""
import math

from .io import load_json


def validate_positions(positions, advance):
    if (not positions or any(type(x) not in (int, float) or not math.isfinite(x)
                             for x in [advance, *positions])
            or positions[0] != 0 or positions[-1] != advance):
        raise ValueError("root motion needs finite pixel positions from 0 to the signed advance")
    return positions


def read_root_motion(path, durations):
    data = load_json(path)
    if (not isinstance(data, dict) or data.get("version") != 1 or data.get("unit") != "pixels"
            or data.get("sample_time") != "frame start"):
        raise ValueError("expected v1 root motion in pixels sampled at frame start")
    samples = data.get("samples")
    if (not isinstance(samples, list) or len(samples) != len(durations)
            or any(not isinstance(s, dict) or type(s.get("ms")) is not int or s["ms"] != ms
                   for s, ms in zip(samples, durations))):
        raise ValueError("root motion sample durations must match the clip frames")
    return validate_positions([s.get("x_px") for s in samples], data.get("advance_px"))


def clip_positions(clip):
    frames = clip["frames"]
    if any("root_x_px" in f for f in frames):
        return validate_positions([f.get("root_x_px") for f in frames], clip.get("cycle_advance_px", 0))
    return None
