"""Compile a registered character and motion recipe for SpriteCut bake."""
import argparse
from bisect import bisect_right
from functools import lru_cache
from itertools import accumulate
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .foot_contact import bend_planted_sole, forefoot_angle, forefoot_mesh
from .depth import load_depth, sample_height, spatial_pose, surface_mesh, transform_pixels
from .locomotion import flight_rise, forefoot_joints, sample_locomotion, validate_locomotion
from ..prepare.parts import check_point, part_ids
from ..prepare.repairs import compose_repaired, ordered_channels
from ..io import load_json, read_cell
from ..root_motion import read_root_motion
from .rig import pose_transforms
from .planted_leg import solve_sole_targets
from .secondary import build_secondary, deform, geometry_for
from ..render.maps import normal_map


SIDES = ("right", "left")


def validate_motion(motion):
    if motion.get("version") != 1 or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", motion["clip"]):
        raise ValueError("expected a v1 motion with a valid clip name")
    if "pelvis_lock" in motion and ("poses" not in motion or motion["pelvis_lock"] not in ("airborne", "always")):
        raise ValueError("pelvis_lock expects airborne or always on a poses clip")
    if "poses" in motion:
        if motion.keys() - {"version", "clip", "direction", "poses", "loop", "depth_motion", "pelvis_lock", "cycle_advance_px"}:
            raise ValueError("posed clips take per-frame timing and transforms in poses")
        advance = motion.get("cycle_advance_px", 0)
        if type(advance) not in (int, float) or not math.isfinite(advance):
            raise ValueError("cycle_advance_px must be a finite pixel distance")
        if type(motion.get("loop", False)) is not bool:
            raise ValueError("loop must be a boolean")
        if not isinstance(motion["poses"], list) or not motion["poses"]:
            raise ValueError("poses must be a nonempty list")
        for index, frame in enumerate(motion["poses"]):
            if (not isinstance(frame, dict) or frame.keys() - {"angles", "translations", "contacts", "ms", "sole_targets"}
                    or type(frame.get("ms")) is not int or frame["ms"] <= 0
                    or not isinstance(frame.get("contacts"), list)):
                raise ValueError(f"pose {index}: expected positive ms and a contacts list")
            targets = frame.get("sole_targets", {})
            if not isinstance(targets, dict) or targets.keys() - set(SIDES):
                raise ValueError(f"pose {index}: sole_targets expects left or right")
        return
    for name in ("frames", "ms"):
        if type(motion[name]) is not int or motion[name] <= 0:
            raise ValueError(f"{name} must be a positive integer")
    if not ({"arm_swing", "locomotion", "idle", "depth_motion"} & motion.keys()):
        raise ValueError("expected an arm_swing, idle, locomotion or depth_motion driver")
    if "locomotion" in motion:
        validate_locomotion(motion["locomotion"])
    if "upper_body_follow" in motion:
        follow = motion["upper_body_follow"]
        if ("locomotion" not in motion or type(follow) not in (int, float)
                or not math.isfinite(follow) or not 0 <= follow <= 1):
            raise ValueError("upper_body_follow requires locomotion and a value in [0,1]")
    if "torso_lean_deg" in motion:
        lean = motion["torso_lean_deg"]
        if not ({"idle", "locomotion"} & motion.keys()) or type(lean) not in (int, float) or not math.isfinite(lean):
            raise ValueError("torso_lean_deg requires idle or locomotion and a finite angle")
    if "head_lean_follow" in motion:
        follow = motion["head_lean_follow"]
        if ("torso_lean_deg" not in motion or type(follow) not in (int, float)
                or not math.isfinite(follow) or not 0 <= follow <= 1):
            raise ValueError("head_lean_follow requires torso_lean_deg and a value in [0,1]")
    if "idle" in motion:
        config = motion["idle"]
        if not isinstance(config, dict) or config.keys() - {"chest_bob_px", "chest_deg", "head_deg", "phase"}:
            raise ValueError("idle expects chest_bob_px, chest_deg, head_deg or phase")
        for key, value in config.items():
            if type(value) not in (int, float) or not math.isfinite(value) or (key == "chest_bob_px" and value < 0):
                raise ValueError(f"idle: invalid {key}")
    if "secondary" in motion and not isinstance(motion["secondary"], list):
        raise ValueError("secondary must be a list of influence settings")
    if "arm_swing" not in motion:
        return
    if not isinstance(motion["arm_swing"], dict) or set(motion["arm_swing"]) != set(SIDES):
        raise ValueError("arm_swing requires right and left settings")
    for side, config in motion["arm_swing"].items():
        if (not isinstance(config, dict) or not {"forward_deg", "back_deg"} <= config.keys()
                or config.keys() - {"forward_deg", "back_deg", "phase", "elbow"}):
            raise ValueError(f"{side}: expected forward_deg, back_deg and optional phase or elbow")
        for name in config.keys() - {"elbow"}:
            value = config[name]
            if type(value) not in (int, float) or not math.isfinite(value) or (name != "phase" and value < 0):
                raise ValueError(f"{side}: invalid {name}")
        if "elbow" in config:
            elbow = config["elbow"]
            if (not isinstance(elbow, dict) or not {"forward_deg", "back_deg"} <= elbow.keys()
                    or elbow.keys() - {"forward_deg", "back_deg", "lag_phase", "front_extra_deg", "back_extend_deg"}):
                raise ValueError(f"{side}.elbow: expected forward_deg, back_deg and optional lag_phase, front_extra_deg or back_extend_deg")
            for name, value in elbow.items():
                if (type(value) not in (int, float) or not math.isfinite(value)
                        or (name != "lag_phase" and not 0 <= value <= 180)):
                    raise ValueError(f"{side}.elbow: invalid {name}")


def swing_angle(progress, config, phase):
    # A hanging arm turning counterclockwise reaches toward screen right.
    wave = math.cos(math.tau * (progress + config.get("phase", phase) % 1))
    magnitude = abs(wave)
    if magnitude < 1e-12:
        return 0.0
    # Ease only the join around neutral. Its tangent is zero from both
    # sides, so changing one reach cannot introduce a slope discontinuity.
    if magnitude < .15:
        u = magnitude / .15
        magnitude *= u * (2 - u)
    return -config["forward_deg"] * magnitude if wave > 0 else config["back_deg"] * magnitude


def tracks_for(parts, roles, overrides, size, *, body=False, locomotion=False):
    tracks = {"pelvis": {"part": roles["pelvis"], "point": parts[roles["pelvis"]]["pivot"]}}
    for side in SIDES:
        for label, segment, candidates in (("elbow", "forearm", ()), ("knee", "shin", ()),
                                          ("foot", "boot", ("heel", "sole")), ("hand", "hand", ("fingertip", "hand", "tip"))):
            key = f"{side}_{label}"
            owner = roles.get(f"{side}_{segment}")
            if owner is None:
                continue
            part = parts[owner]
            point = next((part.get("landmarks", {})[m] for m in candidates if m in part.get("landmarks", {})), None)
            if label == "hand" and point is None and key not in overrides:
                raise ValueError(f"{owner}: supply a fingertip landmark or character.tracks.{key}")
            tracks[key] = {"part": owner, "point": point if point is not None else part["pivot"]}
        if locomotion:
            boot = roles[f"{side}_boot"]
            for mark in ("heel", "toe"):
                if mark not in parts[boot].get("landmarks", {}):
                    raise ValueError(f"{boot}: locomotion needs a {mark} landmark")
                tracks[f"{side}_{mark}"] = {"part": boot, "point": parts[boot]["landmarks"][mark]}
    if body:
        for role in ("chest", "head"):
            if role in roles:
                tracks[role] = {"part": roles[role], "point": parts[roles[role]]["pivot"]}
    if not isinstance(overrides, dict):
        raise ValueError("character.tracks must map names to part landmarks")
    if locomotion:
        for side in SIDES:
            for mark in ("heel", "toe"):
                key = f"{side}_{mark}"
                if key in overrides and overrides[key] != tracks[key]:
                    raise ValueError(f"{key} must follow the registered locomotion landmark")
    tracks.update(overrides)
    for name, track in tracks.items():
        if track["part"] not in parts:
            raise ValueError(f"unknown track part: {name}")
        check_point(track["point"], f"tracks/{name}", size)
    return tracks


def shading(art, settings, root):
    """Read registered material maps or generate the normal from the intact artwork."""
    if not isinstance(settings, dict) or settings.keys() - {"normal", "emissive"}:
        raise ValueError("expected optional normal and emissive material paths")
    normal = (read_cell(root/settings["normal"], art.size) if "normal" in settings else
              Image.fromarray(normal_map(np.asarray(art), 1.15)))
    emission = (read_cell(root/settings["emissive"], art.size) if "emissive" in settings else
                Image.new("RGBA", art.size))
    return normal, emission


def attachment_parts(character, hierarchy, parts, size):
    records = character.get("attachments", [])
    if not isinstance(records, list):
        raise ValueError("attachments must be a list of registered props")
    for prop in records:
        required = {"id", "parent", "pivot", "order", "color"}
        if (not isinstance(prop, dict) or not required <= prop.keys()
                or prop.keys() - required - {"normal", "emissive"}
                or not isinstance(prop["parent"], str) or prop["parent"] not in parts
                or type(prop["order"]) is not int):
            raise ValueError("attachment requires an id, registered parent, pivot, order and color")
        check_point(prop["pivot"], "attachment pivot", size)
    if records:
        part_ids([*hierarchy, *records])
    return {prop["id"]: prop for prop in records}


def rest_geometry(root, view, size, material_root, settings, work, secondary=None, forefeet=None, surfaces=None,
                  attachments=None):
    """Pack observed and backing channels separately so rasterized coverage moves with each bone."""
    remainder = read_cell(root/view["remainder"], size)
    rest = read_cell(root/view["reconstructed"], size)
    layers, owners = [], []
    for name, record in view["parts"].items():
        if "file" not in record:
            continue
        observed = read_cell(root/record.get("observed_file", record["file"]), size)
        paint = read_cell(root/record["underpaint_file"], size) if "underpaint_file" in record else None
        layers.append((record["order"], observed, paint, record.get("paint_order", record["order"])))
        owners.append(name)
    if compose_repaired(remainder, layers).tobytes() != rest.tobytes():
        raise ValueError("registered channels do not reconstruct the rest view")
    rest_maps = shading(rest, {k: v for k, v in settings.items() if k != "underpaint"}, material_root)
    backing_config = settings.get("underpaint", {})
    if not isinstance(backing_config, dict) or backing_config.keys() - set(owners):
        raise ValueError("underpaint material overrides must name registered parts")
    prop_maps = {}
    for name, prop in (attachments or {}).items():
        art = read_cell(material_root/prop["color"], size)
        if not art.getchannel("A").getbbox():
            raise ValueError(f"{name}: attachment color is empty")
        maps = {key: prop[key] for key in ("normal", "emissive") if key in prop}
        prop_maps[name] = shading(art, maps, material_root)
        layers.append((prop["order"], art, None))
        owners.append(name)
    channels = [(None, True, remainder)]
    channels.extend((owners[i], observed, image) for i, observed, image in ordered_channels(layers, size))
    channels = [c for c in channels if c[2].getchannel("A").getbbox()]
    atlas_size = (size[0]*len(channels), size[1])
    atlases = [Image.new("RGBA", atlas_size) for _ in range(3)]
    uv, triangles, backing_triangles, pieces = [], [], [], []
    for i, (name, observed, art) in enumerate(channels):
        n = len(uv)
        x = i*size[0]
        bounds = art.getchannel("A").getbbox()
        if surfaces and name in surfaces:
            mesh = surface_mesh(bounds)
        elif forefeet and name in forefeet:
            mesh = forefoot_mesh(bounds, forefeet[name])
        else:
            mesh = geometry_for(name, bounds, secondary) if secondary else None
        if mesh is None:
            l, t, r, b = bounds
            vertices = np.array([[l,t,1], [r,t,1], [r,b,1], [l,b,1]])
            faces = np.array([[0,1,2], [0,2,3]])
        else:
            xy, faces = mesh
            vertices = np.column_stack((xy, np.ones(len(xy))))
        pieces.append((name, vertices))
        uv.extend((vertices[:,:2]+[x,0]).tolist())
        if observed:
            normal, emission = prop_maps.get(name, rest_maps)
        else:
            backing_triangles.extend(range(len(triangles), len(triangles)+len(faces)))
            complete = read_cell(root/view["parts"][name]["file"], size)
            normal, emission = shading(complete, backing_config.get(name, {}), material_root)
        triangles.extend((faces+n).tolist())
        for atlas, image in zip(atlases, (art, normal, emission)):
            atlas.paste(image, (x,0))
    maps = {}
    for key, atlas in zip(("color", "normal", "emissive"), atlases):
        maps[key] = f"rest_{key}.png"
        atlas.save(work/maps[key])
    return {"uv": uv, "triangles": triangles, "underpaint_triangles": backing_triangles,
            "materials": maps}, pieces


def motion_roles(character, parts, motion):
    bindings = character.get("bindings", {})
    if not isinstance(bindings, dict):
        raise ValueError("expected role-to-part bindings")
    role_names = ["pelvis"]
    body_motion = bool({"idle", "locomotion", "poses", "depth_motion"} & motion.keys()) or bool(motion.get("secondary"))
    if body_motion:
        role_names.extend(("chest", "head"))
    required = {"pelvis"}
    if "idle" in motion or "upper_body_follow" in motion or "torso_lean_deg" in motion or motion.get("secondary"):
        required.add("chest")
    if motion.get("idle", {}).get("head_deg", 0) or "head_lean_follow" in motion:
        required.add("head")
    for side in SIDES:
        segments = ["upper_arm", "forearm", "hand", "shin", "boot"]
        if "locomotion" in motion or any(side in f.get("sole_targets", {}) for f in motion.get("poses", [])):
            segments.append("thigh")
            required.update(f"{side}_{p}" for p in ("thigh", "shin"))
        names = [f"{side}_{part}" for part in segments]
        role_names.extend(names)
        required.update(names if "arm_swing" in motion else [f"{side}_boot"])
    roles = {}
    for role in role_names:
        name = bindings.get(role, role)
        if isinstance(name, str) and name in parts:
            roles[role] = name
        elif role in required or role in bindings:
            raise ValueError(f"{role}: bind a registered part with a pivot")
    if len(set(roles.values())) != len(roles):
        raise ValueError("anatomical roles must bind distinct parts")
    if "arm_swing" in motion:
        for side in SIDES:
            shoulder, forearm, hand = (roles[f"{side}_{p}"] for p in ("upper_arm", "forearm", "hand"))
            if parts[forearm].get("parent") != shoulder or parts[hand].get("parent") != forearm:
                raise ValueError(f"{side}: expected an upper_arm, forearm, hand chain")
    if "upper_body_follow" in motion or "torso_lean_deg" in motion:
        if parts[roles["chest"]].get("parent") != roles["pelvis"]:
            raise ValueError("upper body motion requires a pelvis -> chest chain")
    if "head_lean_follow" in motion and parts[roles["head"]].get("parent") != roles["chest"]:
        raise ValueError("head_lean_follow requires a chest -> head chain")
    return roles


def load_angle_overlay(config, root, parts):
    if not isinstance(config, dict) or config.keys() - {"motion", "parts", "weight", "phase"}:
        raise ValueError("angle_overlay expects motion, parts and optional weight and phase")
    names = config["parts"]
    if (not isinstance(names, list) or not names or any(n not in parts for n in names)
            or len(names) != len(set(names))):
        raise ValueError("angle_overlay.parts must name distinct registered parts")
    weight, shift = config.get("weight", 1), config.get("phase", 0)
    if (type(weight) not in (int, float) or not 0 <= weight <= 1
            or type(shift) not in (int, float) or not math.isfinite(shift)):
        raise ValueError("angle_overlay needs a weight in [0,1] and a finite phase")
    reference = load_json(root / config["motion"])
    validate_motion(reference)
    if not reference.get("poses") or not reference.get("loop"):
        raise ValueError("angle_overlay requires a looping poses reference")
    poses = reference["poses"]
    angles = [{n: p.get("angles", {}).get(n) for n in names} for p in poses]
    if any(type(x) not in (int, float) or not math.isfinite(x) for row in angles for x in row.values()):
        raise ValueError("angle_overlay parts require explicit finite angles in every reference frame")
    ends = list(accumulate(p["ms"] for p in poses))

    def apply(target, phase):
        time = ((phase+shift) % 1)*ends[-1]
        i = min(bisect_right(ends, time), len(ends)-1)
        start = ends[i-1] if i else 0
        frac = (time-start)/(ends[i]-start)
        for name, a in angles[i].items():
            b = angles[(i+1) % len(angles)][name]
            sample = a + frac * ((b-a+180) % 360-180)
            current = target.get(name, 0)
            target[name] = current + weight * ((sample-current+180) % 360-180)
    return apply


def sample_pose(parts, roles, motion, phase, overlay=None):
    if "locomotion" in motion:
        angles, offsets, contacts = sample_locomotion(parts, roles, motion["locomotion"], phase)
    else:
        angles, offsets, contacts = {}, {}, [roles[f"{side}_boot"] for side in SIDES]
    if "upper_body_follow" in motion:
        # Suspension moves the entire rig; damp only the local pelvis bob.
        bob = offsets[roles["pelvis"]][1] + flight_rise(motion["locomotion"], phase)
        offsets[roles["chest"]] = [0, bob * (motion["upper_body_follow"] - 1)]
    if "idle" in motion:
        idle = motion["idle"]
        # Rooted breathing starts at rest, rises in the first quarter of the loop.
        breath = math.sin(math.tau * (phase + idle.get("phase", 0) % 1))
        chest = roles["chest"]
        offsets.setdefault(chest, [0, 0])[1] -= idle.get("chest_bob_px", .6) * breath
        angles[chest] = idle.get("chest_deg", 0) * breath
        if idle.get("head_deg", 0):
            angles[roles["head"]] = idle["head_deg"] * breath
    if motion.get("torso_lean_deg"):
        chest = roles["chest"]
        angles[chest] = angles.get(chest, 0) + motion["torso_lean_deg"]
        counter = motion["torso_lean_deg"] * (1 - motion.get("head_lean_follow", 1))
        if counter:
            head = roles["head"]
            angles[head] = angles.get(head, 0) - counter
    if "arm_swing" in motion:
        for j, side in enumerate(SIDES):
            arm = motion["arm_swing"][side]
            shoulder = swing_angle(phase, arm, j*.5)
            angles[roles[f"{side}_upper_arm"]] = shoulder
            if "elbow" in arm:
                elbow = arm["elbow"]
                swing_phase = phase + arm.get("phase", j*.5) % 1 - elbow.get("lag_phase", 0) % 1
                forward = (1 + math.cos(math.tau * swing_phase)) * .5
                flex = elbow["back_deg"] + (elbow["forward_deg"] - elbow["back_deg"]) * forward
                if shoulder < 0 and elbow.get("front_extra_deg", 0):
                    # Use the actual forward shoulder excursion, leaving the delayed base curl intact.
                    reach = -shoulder / arm["forward_deg"]
                    blend = reach * reach * (3 - 2 * reach)
                    flex += min(elbow["front_extra_deg"], 180 - flex) * blend
                elif shoulder > 0 and elbow.get("back_extend_deg", 0):
                    reach = shoulder / arm["back_deg"]
                    blend = reach * reach * (3 - 2 * reach)
                    flex -= min(elbow["back_extend_deg"], flex) * blend
                if flex:
                    angles[roles[f"{side}_forearm"]] = -flex
    if overlay:
        overlay(angles, phase)
    pose = pose_transforms(parts, {"angles": angles, "translations": offsets})
    for side in motion.get("locomotion", {}).get("push_off_thigh_deg", {}):
        boot, shin = roles[side + "_boot"], roles[side + "_shin"]
        if boot in offsets:
            # Attachment translations already place the boot and other children.
            # Apply the same axial projection to the shin's artwork and landmarks.
            knee = np.asarray(parts[shin]["pivot"])
            axis = np.asarray(parts[boot]["pivot"]) - knee
            delta = np.outer(offsets[boot], axis) / np.dot(axis, axis)
            projection = np.eye(3)
            projection[:2, :2] += delta
            projection[:2, 2] = -delta @ knee
            pose[shin] = pose[shin] @ projection
    return angles, offsets, list(contacts), pose


def compile_character(character_path, motion_path, output, *, top_padding=0, root_motion=None):
    if type(top_padding) is not int or top_padding < 0:
        raise ValueError("top_padding must be a nonnegative integer")
    character_path, motion_path, output = map(Path, (character_path, motion_path, output))
    character, motion = load_json(character_path), load_json(motion_path)
    validate_motion(motion)
    root = character_path.parent
    index_path = root/character["parts"]
    views_path = root/character["views"]
    index, registered = load_json(index_path), load_json(views_path)
    direction = character["direction"]
    if any(r.get("version") != 1 for r in (character, index, registered)) or direction != "front_right":
        raise ValueError("expected version 1 registered front_right character material")
    if motion.get("direction", direction) != direction:
        raise ValueError("character and motion directions differ")
    if index.get("compositor") != "observed_holdout_v1":
        raise ValueError("character.parts must reference the parts-repair output index")
    size = tuple(index["cell"])
    if size != tuple(registered["cell"]) or registered["pivot"] != index["pivot"]:
        raise ValueError("registered cells or ground pivots differ")
    sources = [v for v in registered["views"] if v["direction"] == direction]
    if len(sources) != 1:
        raise ValueError("expected exactly one registered cell for the clip direction")
    view = index["views"][direction]
    source = read_cell(views_path.parent/sources[0]["file"], size)
    if read_cell(index_path.parent/view["reconstructed"], size).tobytes() != source.tobytes():
        raise ValueError("repaired index references a different source view")
    names = part_ids(index["parts"])
    if set(names) != view["parts"].keys():
        raise ValueError("directional part IDs disagree with the character hierarchy")
    parts = {p["id"]: {**p, **view["parts"][p["id"]]} for p in index["parts"] if "pivot" in view["parts"][p["id"]]}
    attachments = attachment_parts(character, index["parts"], parts, size)
    parts.update(attachments)
    overlay = load_angle_overlay(motion["angle_overlay"], motion_path.parent, parts) if "angle_overlay" in motion else None
    roles = motion_roles(character, parts, motion)
    strides = "locomotion" in motion
    poses = motion.get("poses")
    root_positions = None
    if root_motion is not None:
        if poses is None:
            raise ValueError("sampled root motion requires a poses clip")
        root_positions = read_root_motion(Path(root_motion), [pose["ms"] for pose in poses])
        if "cycle_advance_px" in motion and motion["cycle_advance_px"] != root_positions[-1]:
            raise ValueError("cycle_advance_px differs from the sampled root motion advance")
    depth_frames, surfaces = None, {}
    if "depth_motion" in motion:
        count = len(poses) if poses is not None else motion["frames"]
        depth_frames, surfaces = load_depth(motion["depth_motion"], motion_path.parent, size, parts, count)
    body = "idle" in motion or strides or poses is not None or depth_frames is not None or bool(motion.get("secondary"))
    tracks = tracks_for(parts, roles, character.get("tracks", {}), size, body=body, locomotion=strides)
    forefeet = forefoot_joints(parts, roles, motion.get("locomotion", {}))
    if forefeet:
        for side in SIDES:
            boot = roles[f"{side}_boot"]
            mark = {"part": boot, "point": forefeet[boot]["pivot"].tolist()}
            key = f"{side}_ball"
            if key in tracks and tracks[key] != mark:
                raise ValueError(f"{key} must follow the registered forefoot hinge")
            tracks[key] = mark
    secondary = None
    if motion.get("secondary"):
        secondary = build_secondary(root, character, direction, parts, motion)

    @lru_cache(maxsize=None)
    def chest_height(phase):
        chest = roles["chest"]
        pivot = parts[chest]["pivot"]
        pose = sample_pose(parts, roles, motion, phase % 1, overlay)[3]
        return float((pose[chest] @ [*pivot, 1])[1] - pivot[1])

    if output.exists():
        raise ValueError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        bundle = Path(temp)/"compiled"
        bundle.mkdir()
        geometry, pieces = rest_geometry(index_path.parent, view, size, root,
            character.get("materials", {}).get(direction, {}), bundle, secondary, forefeet, surfaces, attachments)
        if depth_frames is not None:
            heights = [sample_height(surfaces.get(name), vertices[:,:2]) for name, vertices in pieces]
            geometry["rest_depths"] = np.concatenate(heights).tolist()
        frames, samples = [], []
        durations = [f["ms"] for f in poses] if poses is not None else [motion["ms"]] * motion["frames"]
        total_ms = sum(durations)
        elapsed_ms = 0
        for i, ms in enumerate(durations):
            progress = elapsed_ms / total_ms
            elapsed_ms += ms
            turns = depth_frames[i] if depth_frames is not None else {}
            if poses is None:
                angles, offsets, contacts, pose = sample_pose(parts, roles, motion, progress, overlay)
            else:
                frame = poses[i]
                angles, offsets, contacts = frame.get("angles", {}), frame.get("translations", {}), frame["contacts"]
                if (any(not isinstance(part, str) or part not in parts for part in contacts)
                        or len(set(contacts)) != len(contacts)):
                    raise ValueError(f"pose {i}: contacts must name distinct registered parts")
                pose = pose_transforms(parts, frame)
                if frame.get("sole_targets"):
                    try:
                        angles = solve_sole_targets(parts, roles, frame, pose, turns)
                    except ValueError as error:
                        raise ValueError(f"pose {i}: {error}") from error
                    pose = pose_transforms(parts, {**frame, "angles": angles})
            bends = {name: forefoot_angle(joint, pose[name]) for name, joint in forefeet.items()}
            spatial = spatial_pose(parts, pose, turns, surfaces) if any(x or y for x,y in turns.values()) else None
            lock = motion.get("pelvis_lock")
            if lock == "always" or (lock == "airborne" and not contacts):
                pelvis = roles["pelvis"]
                pivot = parts[pelvis]["pivot"]
                # Test the actual joint in cell space, independent of custom tracking landmarks.
                xy = ((spatial[pelvis] @ [*pivot, 0, 1]) if spatial else (pose[pelvis] @ [*pivot, 1]))[:2]
                if not np.allclose(xy, pivot, rtol=0, atol=1e-6):
                    raise ValueError(f"pose {i}: pelvis_lock requires a stationary pelvis; apply world travel in game")
            points = {}
            for key, mark in tracks.items():
                owner = mark["part"]
                xy = np.array([mark["point"]])
                if spatial:
                    z = sample_height(surfaces.get(owner), xy)
                if bends.get(owner):
                    xy = bend_planted_sole(xy, forefeet[owner], bends[owner])
                if spatial:
                    points[key] = transform_pixels(xy, z, spatial[owner])[0,:2].tolist()
                else:
                    points[key] = (pose[owner] @ [*xy[0], 1])[:2].tolist()
                if top_padding:
                    points[key][1] += top_padding
            posed_pieces = []
            for piece_index, (name, vertices) in enumerate(pieces):
                if secondary:
                    xy = deform(name, vertices[:, :2], secondary, progress, chest_height)
                    vertices = np.column_stack((xy, np.ones(len(xy))))
                if bends.get(name):
                    xy = bend_planted_sole(vertices[:, :2], forefeet[name], bends[name])
                    vertices = np.column_stack((xy, np.ones(len(xy))))
                if spatial:
                    posed_pieces.append(transform_pixels(vertices[:,:2], heights[piece_index], spatial[name]))
                else:
                    posed_pieces.append((vertices @ pose[name].T)[:, :2])
            vertices = np.concatenate(posed_pieces)
            if top_padding:
                vertices[:, 1] += top_padding
            frames.append({"ms": ms, "contacts": contacts, "vertices": vertices[:,:2].tolist()})
            if spatial:
                frames[-1]["depths"] = vertices[:,2].tolist()
            sample = {"phase": progress, "angles": angles, "contacts": contacts, "points": points}
            if root_positions is not None:
                frames[-1]["root_x_px"] = sample["root_x_px"] = root_positions[i]
            if depth_frames is not None:
                sample["depth_turns"] = turns
            if bends:
                sample["forefoot_deg"] = {name: math.degrees(rad) for name, rad in bends.items()}
            if body:
                sample["offsets"] = offsets
            if strides:
                sample["contact_points"] = {}
                for side in SIDES:
                    boot = roles[f"{side}_boot"]
                    if boot in contacts:
                        heel, toe = (points[f"{side}_{mark}"] for mark in ("heel", "toe"))
                        is_heel = heel[1] >= toe[1] - 1e-7
                        sample["contact_points"][boot] = {"mark": "heel" if is_heel else "toe",
                                                          "point": heel if is_heel else toe}
            samples.append(sample)
        if strides:
            for side in SIDES:
                if not any(roles[f"{side}_boot"] in f["contacts"] for f in frames):
                    raise ValueError(f"{side}: increase frame count to sample both strikes")
            if motion["locomotion"]["kind"] == "run" and all(f["contacts"] for f in frames):
                raise ValueError("increase frame count or shorten stance_fraction to sample run flight")
        px, py = index["pivot"]
        common = {"version": 1, "cell": [size[0], size[1] + top_padding], "pivot": [px, py + top_padding]}
        advance = (motion if poses is not None else motion.get("locomotion", {})).get("cycle_advance_px", 0)
        if root_positions is not None:
            advance = root_positions[-1]
        recipe = {**common, **geometry, "clips": {motion["clip"]: {
            "loop": motion.get("loop", False) if poses is not None else True,
            "cycle_advance_px": advance, "frames": frames}}}
        report = {**common, "direction": direction, "landmarks": tracks, "frames": samples}
        if body:
            report["cycle_advance_px"] = advance
        for filename, content in (("recipe.json", recipe), ("tracks.json", report)):
            (bundle/filename).write_text(json.dumps(content, indent=2)+"\n", encoding="utf-8")
        bundle.rename(output)
    return output/"recipe.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut animate", description=__doc__)
    parser.add_argument("character", type=Path)
    parser.add_argument("motion", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--top-padding", type=int, default=0, metavar="PX",
                        help="add rows above the registered cell and shift the ground pivot by the same amount")
    parser.add_argument("--root-motion", type=Path, metavar="JSON",
                        help="frame-start horizontal world positions for a poses clip")
    args = parser.parse_args(argv)
    try:
        print(compile_character(args.character, args.motion, args.output,
                                top_padding=args.top_padding, root_motion=args.root_motion))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")
