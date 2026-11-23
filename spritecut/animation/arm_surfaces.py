"""Measure camera-facing hand and elbow surfaces from evaluated world landmarks."""
import numpy as np


def unit(v):
    length = np.linalg.norm(v)
    return v / length if length > 1e-10 else np.zeros(3)


def transverse(v, axis):
    return v - axis * (v @ axis)


def reading(axis, outward, eye):
    # Small projected vectors make even tiny landmark noise look like a large turn.
    normal = unit(outward)
    eye = unit(eye)
    sight = transverse(eye, axis)
    if (np.linalg.norm(axis) == 0 or np.linalg.norm(outward) <= .12
            or np.linalg.norm(sight) <= .16):
        return None
    angle = np.arctan2(axis @ np.cross(normal, sight), normal @ sight)
    return float(angle), float(np.clip(normal @ eye, -1., 1.))


def arm_surfaces(samples, sides):
    if not isinstance(sides, dict) or not sides or sides.keys() - {"left", "right"}:
        raise ValueError("source.arm_surfaces must map left or right to landmark names")
    frames = np.array([sample["source_frame"] for sample in samples])
    result = [{} for _ in samples]
    for side, marks in sides.items():
        names = ("shoulder", "elbow", "wrist", "index", "middle", "little")
        if not isinstance(marks, dict) or marks.keys() != set(names):
            raise ValueError(f"{side}: expected shoulder, elbow, wrist, index, middle and little")
        readings = {"elbow": [], "hand": []}
        for sample in samples:
            source = sample["_surface_input"]
            shoulder, elbow, wrist, index, middle, little = (
                np.asarray(source["points"][marks[name]], dtype=float) for name in names)
            forearm = unit(wrist - elbow)
            crease = transverse(unit(shoulder - elbow), forearm)
            axis = unit(middle - wrist)
            dorsal = np.cross(unit(little - index), axis)
            if side == "left":
                dorsal = -dorsal
            for part, origin, shaft, normal in (("elbow", elbow, forearm, crease),
                                                ("hand", wrist, axis, dorsal)):
                eye = (source["camera_position"] - origin if "camera_position" in source
                       else source["toward_camera"])
                readings[part].append(reading(shaft, normal, eye))
        for part, values in readings.items():
            valid = [i for i, value in enumerate(values) if value is not None]
            if not valid:
                raise ValueError(f"{side} {part}: no readable surface in the selected range")
            measured = np.unwrap([values[i][0] for i in valid])
            angles = np.rad2deg(np.interp(frames, frames[valid], measured))
            for row, value, angle in zip(result, values, angles):
                row.setdefault(side, {})[part] = {
                    "angle_deg": float(angle), "facing_dot": value[1] if value else None,
                    "estimated": value is None}
    return result
