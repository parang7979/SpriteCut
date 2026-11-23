"""Compile rigid pixel cutouts and pivot angles to a SpriteCut v1 bake recipe."""

import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from ..io import load_cell, load_json
from .foot_contact import bend_sole, rolling_slip, sole_outline
from .rig_gait import walk_frames
from .part_turn import turn_part
from .skinning import surfaces


def cut_parts(source, rig, root):
    size = source.shape[1], source.shape[0]
    occupied = np.zeros(source.shape[:2], dtype=bool)
    layers = []
    names = set()
    for part in rig["parts"]:
        name = part["name"]
        if not isinstance(name, str) or not name or name in names:
            raise ValueError(f"empty or duplicate part name: {name}")
        names.add(name)
        pivot = np.asarray(part["pivot"], dtype=float)
        if pivot.shape != (2,) or not np.isfinite(pivot).all():
            raise ValueError(f"{name}: expected finite [x,y] pivot")
        mask = load_cell(root/part["mask"], size, mask=True)
        if (occupied & mask).any():
            raise ValueError(f"{name}: masks overlap")
        if not source[:, :, 3][mask].any():
            raise ValueError(f"{name}: mask contains no visible art")
        layer = np.zeros_like(source)
        layer[mask] = source[mask]
        layers.append((name, pivot, Image.fromarray(layer)))
        occupied |= mask
    if not layers:
        raise ValueError("at least one movable part is required")
    base = source.copy()
    base[occupied] = 0
    if "underpaint" in rig:
        repair = load_cell(root/rig["underpaint"], size)
        if repair[~occupied, 3].any():
            raise ValueError("underpaint extends outside the removed masks")
        base[occupied] = repair[occupied]
    return [(None, None, Image.fromarray(base)), *layers]


def pose_transforms(parts, frame):
    angles = frame.get("angles", {})
    if not isinstance(angles, dict) or angles.keys() - parts.keys():
        raise ValueError("expected angles keyed by movable part name")
    offset = np.asarray(frame.get("offset", [0, 0]), dtype=float)
    if offset.shape != (2,) or not np.isfinite(offset).all():
        raise ValueError("expected finite frame offset [x,y]")
    root = np.eye(3)
    root[:2, 2] = offset
    transforms = {None: root}
    root_translations = frame.get("root_translations", {})
    if not isinstance(root_translations, dict):
        raise ValueError("expected root_translations keyed by root part name")
    for name, xy in root_translations.items():
        if name not in parts or parts[name].get("parent") or np.shape(xy) != (2,) or not np.isfinite(xy).all():
            raise ValueError("root_translations requires a root part and a finite [x,y] offset")
    translations = frame.get("translations", {})
    if not isinstance(translations, dict) or any(
        name not in parts or np.shape(xy) != (2,) or not np.isfinite(xy).all()
        for name, xy in translations.items()
    ):
        raise ValueError("translations requires part names and finite local [x,y] offsets")
    visiting = set()
    root_y_offsets = frame.get("root_y_offsets", {})
    if not isinstance(root_y_offsets, dict):
        raise ValueError("expected root_y_offsets keyed by root part name")
    for name, dy in root_y_offsets.items():
        if name not in parts or parts[name].get("parent") or type(dy) not in (int, float) or not math.isfinite(dy):
            raise ValueError("root_y_offsets requires a root part and a finite pixel offset")

    def resolve(name):
        if name in transforms:
            return transforms[name]
        if name not in parts or name in visiting:
            raise ValueError(f"unknown or cyclic parent at {name}")
        visiting.add(name)
        part = parts[name]
        parent = resolve(part.get("parent"))
        if name in root_translations:
            parent = root.copy()
            parent[:2, 2] = root_translations[name]
        degrees = angles.get(name, 0)
        if type(degrees) not in (int, float) or not math.isfinite(degrees):
            raise ValueError(f"{name}: expected a finite angle")
        rad = math.radians(degrees)
        c, s = math.cos(rad), math.sin(rad)
        local = np.eye(3)
        local[:2, :2] = [[c, -s], [s, c]]
        pivot = np.asarray(part["pivot"])
        local[:2, 2] = pivot-local[:2, :2] @ pivot
        local[1, 2] += root_y_offsets.get(name, 0)
        if name in translations:
            local[:2, 2] += translations[name]
        transforms[name] = parent @ local
        visiting.remove(name)
        return transforms[name]

    for name in parts:
        resolve(name)
    return transforms


def slip_report(samples, stride):
    # Repeat one cycle to include the contact interval crossing the seam.
    anchors = {}
    peaks = {}
    for i in range(2*len(samples)):
        sample = samples[i % len(samples)]
        anchors = {name: point for name, point in anchors.items() if name in sample}
        for name, point in sample.items():
            world = point + [stride*i/len(samples), 0]
            anchor = anchors.setdefault(name, world)
            peaks[name] = max(peaks.get(name, 0), float(np.linalg.norm(world-anchor)))
    return peaks


def compile_rig(views_path, rig_path, output, *, motion=None, tracks=None, part_turns=None):
    views_path, rig_path, output = map(Path, (views_path, rig_path, output))
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    views, rig = load_json(views_path), load_json(rig_path)
    if views["version"] != 1 or rig["version"] != 1:
        raise ValueError("expected version 1 views and rig")
    direction = rig.get("direction", "front_right")
    matches = [v for v in views["views"] if v["direction"] == direction]
    if len(matches) != 1:
        raise ValueError(f"expected one prepared {direction} view")
    size = tuple(views["cell"])
    source = load_cell(views_path.parent/matches[0]["file"], size)
    layers = cut_parts(source, rig, rig_path.parent)
    parts = {p["name"]: p for p in rig["parts"]}
    # Keep the authored kinematic sole for a texture-only direction change.
    images = {name: layer for name, _, layer in layers}
    if part_turns:
        if part_turns.keys() - parts.keys():
            raise ValueError("part_turns references an unknown part")
        for i, (name, pivot, layer) in enumerate(layers):
            if name in part_turns:
                turn = part_turns[name]
                refs = [v for v in views["views"] if v["direction"] == turn["reference"]]
                if len(refs) != 1:
                    raise ValueError(f"{name}: expected one prepared {turn['reference']} view")
                reference = Image.fromarray(load_cell(views_path.parent/refs[0]["file"], size))
                layers[i] = name, pivot, turn_part(layer, reference, pivot, turn)
    for skin in rig.get("skins", []):
        if "forefoot" in skin:
            joint = skin["forefoot"]
            name, pivot, width = joint["name"], joint["pivot"], joint["blend_px"]
            if not isinstance(name, str) or not name or name in parts or np.shape(pivot) != (2,) or not np.isfinite(pivot).all():
                raise ValueError("forefoot requires a unique name and finite rest pivot")
            if type(width) not in (int, float) or not math.isfinite(width) or width <= 0:
                raise ValueError("forefoot blend_px must be positive")
            boot = skin["parts"][-1]
            parts[boot] = {**parts[boot], "forefoot": joint}
            parts[name] = {"parent": boot, "pivot": pivot}
    tracks = tracks or {}
    for name, marker in tracks.items():
        point = marker["point"]
        if marker["part"] not in parts or np.shape(point) != (2,) or not np.isfinite(point).all():
            raise ValueError(f"{name}: expected existing part and finite rest point")
    motion = motion or {}
    if motion.keys() - rig["clips"].keys():
        raise ValueError("motion references an unknown clip")
    meshes = list(surfaces(layers, parts, rig.get("skins", [])))
    painted_layers = {name: layer for name, _, layer in layers}
    atlas = Image.new("RGBA", (size[0]*len(meshes), size[1]))
    uv, triangles = [], []
    behind = []
    for i, mesh in enumerate(meshes):
        atlas.paste(mesh.image, (i*size[0], 0))
        start = len(uv)
        uv.extend((mesh.vertices+[i*size[0], 0]).tolist())
        draw_order = behind if mesh.behind else triangles
        draw_order.extend((np.asarray(mesh.triangles)+start).tolist())
    clips = {}
    reports = {}
    if not rig["clips"]:
        raise ValueError("at least one clip is required")
    for clip_name, clip in rig["clips"].items():
        frames = []
        samples = []
        rolling = []
        paths = {name: [] for name in tracks}
        knee_flex = {}
        outlines = {}
        settings = motion.get(clip_name, {})
        if settings and "gait" not in clip:
            raise ValueError("walk motion settings require a gait")
        if settings.get("outline_roll"):
            for leg in clip["gait"]["legs"]:
                boot = leg["boot"]
                ankle = np.asarray(parts[boot]["pivot"])
                if "painted_sole_alpha" in settings:
                    outlines[boot] = sole_outline(painted_layers[boot], ankle, 0,
                                                  min_alpha=settings["painted_sole_alpha"])
                else:
                    outlines[boot] = sole_outline(images[boot], ankle, 0)
        elif "painted_sole_alpha" in settings:
            raise ValueError("painted_sole_alpha requires outline_roll")
        if "gait" in clip and "frames" in clip:
            raise ValueError("choose authored frames or a gait in a clip")
        keys = walk_frames(clip, parts, outlines, settings, direction) if "gait" in clip else clip["frames"]
        for frame in keys:
            transforms = pose_transforms(parts, frame)
            for name, marker in tracks.items():
                point = transforms[marker["part"]] @ [*marker["point"], 1]
                paths[name].append(point[:2].tolist())
            vertices = np.concatenate([mesh.pose(transforms, frame.get("root_translations")) for mesh in meshes]).tolist()
            if "gait" in clip:
                contact = {leg["boot"]: (transforms[leg["boot"]] @ [*leg["sole"], 1])[:2]
                           for leg in clip["gait"]["legs"] if leg["boot"] in frame["contacts"]}
                if outlines:
                    edges = {}
                    for boot in contact:
                        matrix = transforms[boot]
                        edge = outlines[boot] + parts[boot]["pivot"]
                        toe = parts[boot].get("forefoot")
                        if toe:
                            edge = bend_sole(edge, toe, math.radians(frame["angles"].get(toe["name"], 0)))
                        edges[boot] = edge @ matrix[:2,:2].T + matrix[:2,2]
                        contact[boot] = edges[boot][np.argmax(edges[boot][:,1])]
                    rolling.append(edges)
                samples.append(contact)
                if tracks:
                    for leg in clip["gait"]["legs"]:
                        joints = [(transforms[leg[k]] @ [*parts[leg[k]]["pivot"], 1])[:2]
                                  for k in ("thigh", "shin", "boot")]
                        upper, lower = np.diff(joints, axis=0)
                        cosine = upper @ lower / (np.linalg.norm(upper)*np.linalg.norm(lower))
                        knee_flex.setdefault(leg["boot"], []).append(float(np.degrees(np.arccos(np.clip(cosine, -1, 1)))))
            frames.append({"vertices": vertices, "ms": frame["ms"], "contacts": frame.get("contacts", [])})
            if frame.get("events"):
                frames[-1]["events"] = frame["events"]
        if samples:
            stride = clip["cycle_advance_px"]
            drift = rolling_slip(rolling, stride) if outlines else slip_report(samples, stride)
            reports[clip_name] = {"max_planted_sole_drift_px": drift,
                "contact_cell_px": [{k: v.tolist() for k, v in sample.items()} for sample in samples]}
        if tracks:
            reports.setdefault(clip_name, {}).update(tracks=paths, frame_ms=[f["ms"] for f in frames],
                direction=direction, cell=list(size), pivot=views["pivot"], cycle_advance_px=clip.get("cycle_advance_px", 0))
            if knee_flex:
                reports[clip_name]["knee_flex_deg"] = knee_flex
        clips[clip_name] = {k: v for k, v in clip.items() if k != "gait"}
        clips[clip_name]["frames"] = frames
    recipe = {"version": 1, "cell": size, "pivot": views["pivot"], "materials": {"color": "parts.png"},
              "uv": uv, "triangles": behind + triangles, "clips": clips}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".spritecut-") as temp:
        bundle = Path(temp)/"bundle"
        bundle.mkdir()
        atlas.save(bundle/"parts.png")
        if reports:
            (bundle/"gait-review.json").write_text(json.dumps(reports, indent=2)+"\n", encoding="utf-8")
        (bundle/"recipe.json").write_text(json.dumps(recipe, indent=2)+"\n", encoding="utf-8")
        bundle.rename(output)
    return output/"recipe.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut rig", description=__doc__)
    parser.add_argument("views", type=Path)
    parser.add_argument("rig", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--motion", type=Path, help="optional cutout motion and review landmarks JSON")
    args = parser.parse_args(argv)
    try:
        settings = load_json(args.motion) if args.motion else {}
        print(compile_rig(args.views, args.rig, args.output, motion=settings.get("clips"),
                          tracks=settings.get("tracks"), part_turns=settings.get("part_turns")))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
