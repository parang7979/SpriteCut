"""Review two registered walking or running revisions on the authored frame clock."""
import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from ..animation.character import motion_roles
from ..animation.rig import pose_transforms
from ..io import load_json
from .drawing import font
from .foot_contacts import save_loop
from .playback import playback, read_clip


SIDES = ("right", "left")
ARMS = ("upper_arm", "forearm", "hand")
LEGS = ("thigh", "shin", "boot")


@dataclass
class Gait:
    label: str
    cell: list
    pivot: list
    kind: str
    direction: str
    advance: float
    times: list
    images: list
    tracks: list
    roles: dict
    joints: dict
    ground: float


def read_gait(folder, clip):
    rev = load_json(folder/"revision.json")
    motion = load_json(folder/rev["motion"])
    char_path = folder/rev["character"]
    char = load_json(char_path)
    index = load_json(char_path.parent/char["parts"])
    track = load_json(folder/"compiled"/"tracks.json")
    meta, baked, images, times = read_clip(folder/rev["sheets"], clip)
    kind = motion.get("locomotion", {}).get("kind")
    if motion["clip"] != clip or kind not in ("walk", "run") or not baked["loop"]:
        raise ValueError(f"{folder}: expected an animate locomotion loop for {clip}")
    if (index["cell"] != meta["cell"] or index["pivot"] != meta["pivot"]
            or track["cell"] != meta["cell"] or track["pivot"] != meta["pivot"]
            or track["direction"] != char["direction"] or track["cycle_advance_px"] != baked["cycle_advance_px"]
            or motion["locomotion"]["cycle_advance_px"] != baked["cycle_advance_px"]
            or len(track["frames"]) != len(times) or times != [motion["ms"]]*motion["frames"]):
        raise ValueError(f"{folder}: material, tracks, recipe and baked timing or registration differ")
    view = index["views"][track["direction"]]["parts"]
    parts = {r["id"]: {**r, **view[r["id"]]} for r in index["parts"] if "pivot" in view[r["id"]]}
    roles = motion_roles(char, parts, motion)
    joints = {role: [] for role in roles}
    floors = []
    for i, (sample, frame) in enumerate(zip(track["frames"], baked["frames"])):
        if (frame["contacts"] != sample["contacts"] or set(frame["contacts"]) != sample["contact_points"].keys()
                or not math.isclose(sample["phase"], i/len(times), abs_tol=1e-9)):
            raise ValueError(f"{folder}: baked contacts or track phase mismatch at frame {i+1}")
        floors.extend(c["point"][1] for c in sample["contact_points"].values())
        pose = pose_transforms(parts, {"angles": sample["angles"], "translations": sample["offsets"]})
        for role, name in roles.items():
            joints[role].append((pose[name] @ [*parts[name]["pivot"], 1])[:2])
    if not floors or np.ptp(floors) > .001:
        raise ValueError(f"{folder}: expected contacts on a shared ground plane")
    return Gait(rev.get("id", folder.name), meta["cell"], meta["pivot"], kind, track["direction"],
                baked["cycle_advance_px"], times, images, track["frames"], roles,
                {k: np.asarray(v) for k, v in joints.items()}, float(np.mean(floors)))


def side_roles(side, segments):
    return tuple(f"{side}_{segment}" for segment in segments)


def measurements(gait):
    air = [i for i, sample in enumerate(gait.tracks) if not sample["contacts"]]
    ground_row = math.ceil(round(gait.ground, 6))
    bounds = [image.getchannel("A").getbbox() for image in gait.images]
    if any(b is None for b in bounds):
        raise ValueError(f"{gait.label}: empty character frame")
    result = {"period_ms": sum(gait.times), "cycle_advance_px": gait.advance,
              "flight_frames": [i+1 for i in air], "ground_y": gait.ground,
              "silhouette_clear_rows_in_flight": [max(0, ground_row-bounds[i][3]) for i in air],
              "min_headroom_px": min(b[1] for b in bounds)}
    if "chest" in gait.joints and "head" in gait.joints:
        axis = gait.joints["head"] - gait.joints["chest"]
        result["mean_torso_forward_deg"] = float(np.degrees(np.arctan2(axis[:, 0], -axis[:, 1])).mean())
    for side in SIDES:
        hip, knee, ankle = (gait.joints[k] for k in side_roles(side, LEGS))
        thigh = knee - hip
        thigh_angle = np.degrees(np.arctan2(thigh[:, 0], thigh[:, 1]))
        height = knee[:, 1] - hip[:, 1]
        step = np.roll(knee, -1, axis=0) - knee
        change = np.linalg.norm(step - np.roll(step, 1, axis=0), axis=1)
        foot = gait.roles[side+"_boot"]
        contacts = [f["contact_points"].get(foot) for f in gait.tracks]
        strikes = []
        slip_steps = []
        for i, contact in enumerate(contacts):
            if not contact:
                continue
            previous = contacts[i-1]
            if previous is None:
                heel_x = gait.tracks[i]["points"][side+"_heel"][0]
                shin = ankle[i-1]-knee[i-1]
                strikes.append({"frame": i+1, "mark": contact["mark"],
                                "heel_ahead_of_pelvis_px": float(heel_x-gait.joints["pelvis"][i, 0]),
                                "prestrike_shin_forward_deg": float(np.degrees(np.arctan2(shin[0], shin[1])))})
            elif previous["mark"] == contact["mark"]:
                shift = gait.advance*gait.times[i-1]/sum(gait.times)
                slip_steps.append(np.linalg.norm(np.subtract(contact["point"], previous["point"])+[shift, 0]))
        side_result = {"thigh_forward_deg": thigh_angle.tolist(),
                       "knee_behind_hip_frames": (np.flatnonzero(thigh[:, 0] < -1e-8) + 1).tolist(),
                       "min_knee_below_hip_px": float(height.min()), "highest_knee_frame": int(height.argmin())+1,
                       "peak_knee_velocity_change_px_per_frame2": float(change.max()),
                       "peak_knee_velocity_change_frame": int(change.argmax())+1,
                       "loop_knee_step_px": float(np.linalg.norm(step[-1])),
                       "strikes": strikes,
                       "max_same_mark_world_step_px": float(max(slip_steps)) if slip_steps else None,
                       "last_support": [{"frame": i+1, "mark": c["mark"]} for i,c in enumerate(contacts)
                                       if c and not contacts[(i+1) % len(contacts)]]}
        arm = side_roles(side, ARMS)
        if all(k in gait.joints for k in arm):
            shoulder, elbow, wrist = (gait.joints[k] for k in arm)
            upper, lower = elbow-shoulder, wrist-elbow
            if np.all(np.linalg.norm(upper, axis=1)>0) and np.all(np.linalg.norm(lower, axis=1)>0):
                angle = np.degrees(np.arctan2(lower[:, 0], lower[:, 1]) - np.arctan2(upper[:, 0], upper[:, 1]))
                flex = (angle+180) % 360 - 180
                side_result["elbow_bend_from_straight_deg"] = [float(flex.min()), float(flex.max())]
        result[side] = side_result
    return result


def differences(before, after):
    result = {"advance_delta_px": after.advance-before.advance}
    for side in SIDES:
        marks = []
        contact_deltas = []
        rear_hand = []
        front_hand = []
        for i,(a,b) in enumerate(zip(before.tracks, after.tracks)):
            arm = side+"_upper_arm"
            hand = side+"_hand"
            if arm in before.roles and arm in after.roles and hand in a["points"] and hand in b["points"]:
                shoulder = a["angles"].get(before.roles[arm], 0)
                delta = np.linalg.norm(np.subtract(b["points"][hand], a["points"][hand]))
                if shoulder >= 0:
                    rear_hand.append(delta)
                if shoulder <= 0:
                    front_hand.append(delta)
            old = a["contact_points"].get(before.roles[side+"_boot"])
            new = b["contact_points"].get(after.roles[side+"_boot"])
            if (old and old["mark"]) != (new and new["mark"]):
                marks.append(i+1)
            elif old:
                contact_deltas.append(np.linalg.norm(np.subtract(new["point"], old["point"])))
        result[side] = {"changed_contact_frames": marks,
                        "max_hand_delta_at_baseline_front_or_neutral_px": float(max(front_hand)) if front_hand else None,
                        "max_matched_contact_delta_px": float(max(contact_deltas)) if contact_deltas else None,
                        "max_hand_delta_at_baseline_rear_or_neutral_px": float(max(rear_hand)) if rear_hand else None}
    result["max_joint_delta_px"] = {k: float(np.linalg.norm(after.joints[k]-v, axis=1).max())
                                    for k,v in before.joints.items() if k in after.joints}
    return result


def joint_playback(pair, segments, dest):
    chains = [(side_roles(s, segments), color) for s,color in zip(SIDES, ("#ffb16b", "#65e0d4"))]
    if segments == ARMS:
        chains.append((("chest","head"), "#ece6b7"))
    chains = [(keys,color) for keys,color in chains if all(k in gait.joints for gait in pair for k in keys)]
    if not chains:
        return None
    points = np.concatenate([gait.joints[k] for gait in pair for keys,_ in chains for k in keys])
    lo = np.maximum(0, np.floor(points.min(0)).astype(int)-6)
    hi = np.minimum(pair[0].cell, np.ceil(points.max(0)).astype(int)+7)
    if np.any(hi <= lo):
        raise ValueError("joint crop falls outside the registered cell")
    zoom = max(1, min(8, 320//max(hi-lo)))
    w,h = (hi-lo)*zoom
    col = max(200, int(w)+16)
    title_font, small = font(17), font(14)
    frames = []
    for i in range(len(pair[0].times)):
        im = Image.new("RGB",(2*col, int(h)+76),"#182a35")
        draw = ImageDraw.Draw(im)
        draw.text((10,6), dest.stem.replace("-", " ").title(), font=title_font, fill="#f1f4ed")
        draw.text((im.width-10,8),f"F{i+1:02d}", anchor="rt", font=small, fill="#d2e0df")
        for j,gait in enumerate(pair):
            x,y = j*col+(col-int(w))//2, 50
            draw.text((x,29), ("Before" if j==0 else "After")+"  "+gait.label, font=small, fill="#d2e0df")
            draw.rectangle((x,y,x+w-1,y+h-1), fill="#2c424f")
            tile = gait.images[i].crop((*lo,*hi)).resize((int(w),int(h)),Image.Resampling.NEAREST)
            im.paste(tile,(x,y),tile)
            for keys,color in chains:
                coords = [tuple((gait.joints[k][i]-lo)*zoom+[x,y]) for k in keys]
                draw.line(coords, fill=color, width=2)
                if len(keys)==3:
                    ex,ey=coords[1]
                    draw.ellipse((ex-3,ey-3,ex+3,ey+3),outline=color,width=2)
        draw.text((10,h+54),"Right",font=small,fill="#ffb16b")
        draw.text((72,h+54),"Left",font=small,fill="#65e0d4")
        if chains[-1][0] == ("chest","head"):
            draw.text((132,h+54),"Waist to neck",font=small,fill="#ece6b7")
        frames.append(im)
    return save_loop(frames,pair[0].times,dest)


def thigh_overlay(pair, side, dest):
    segments = side_roles(side, LEGS)
    joints = np.concatenate([g.joints[key] for g in pair for key in segments])
    lo = np.maximum(0, np.floor(joints.min(axis=0)).astype(int) - 4)
    hi = np.minimum(pair[0].cell, np.ceil(joints.max(axis=0)).astype(int) + 5)
    if np.any(hi <= lo):
        raise ValueError("thigh crop falls outside registered cell")
    zoom = max(1, min(8, 320 // max(hi-lo)))
    w, h = (hi-lo)*zoom
    width = max(280, int(w)+16)
    origin = np.array([(width-w)//2, 55])
    colors = ("#ffad6f", "#60e5d9")
    small = font(15)
    frames = []
    for i, sprite in enumerate(pair[1].images):
        im = Image.new("RGB", (width, int(h)+63), "#203440")
        tile = sprite.crop((*lo, *hi)).resize((int(w), int(h)), Image.Resampling.NEAREST)
        im.paste(tile, tuple(origin), tile)
        draw = ImageDraw.Draw(im)
        draw.text((8, 5), f"{side.title()} thigh   F{i+1:02d}", font=small, fill="white")
        for j, gait in enumerate(pair):
            label = ("Before " if j==0 else "After ") + gait.label
            draw.text((8+j*(width//2), 29), label, font=small, fill=colors[j])
            hip, knee = [tuple((gait.joints[k][i]-lo)*zoom+origin) for k in segments[:2]]
            draw.line((hip, knee), fill=colors[j], width=6 if j==0 else 3)
            draw.ellipse((knee[0]-3, knee[1]-3, knee[0]+3, knee[1]+3), outline=colors[j], width=2)
        frames.append(im)
    return save_loop(frames, pair[0].times, dest)


def gait_review(before, after, output, clip, thigh=None):
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    if thigh is not None and thigh not in SIDES:
        raise ValueError("thigh must be left or right")
    pair = [read_gait(v, clip) for v in (before, after)]
    a,b = pair
    if (a.cell,a.pivot,a.times,a.kind,a.direction) != (b.cell,b.pivot,b.times,b.kind,b.direction):
        raise ValueError("comparison needs matching cells, pivots, frame times, gait kind and direction")
    report = {"clip":clip, "direction":b.direction,"frame_numbering":"one-based",
              "before":{"id":a.label, **measurements(a)}, "after":{"id":b.label, **measurements(b)},
              "difference":differences(a,b)}
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        folder=Path(temp)/"review"
        folder.mkdir()
        report["playback"]=playback([a.images,b.images],["Before "+a.label,"After "+b.label],a.times,
                                    a.pivot,True,folder/"before-after",[a.advance,b.advance])
        report["upper_body"]=joint_playback(pair,ARMS,folder/"upper-body")
        report["legs"]=joint_playback(pair,LEGS,folder/"legs")
        if thigh:
            report["thigh_overlay"] = thigh_overlay(pair, thigh, folder/(thigh+"-thigh"))
        (folder/"index.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        folder.rename(output)
    return output/"index.json"


def main(argv=None):
    parser=argparse.ArgumentParser(prog="spritecut gait-review",description=__doc__)
    for name in ("before","after","output"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--clip",required=True)
    parser.add_argument("--thigh", choices=SIDES, help="overlay one anatomical hip-to-knee segment before and after")
    args=parser.parse_args(argv)
    try:
        print(gait_review(**vars(args)))
    except (KeyError,ValueError,TypeError,OSError) as error:
        parser.exit(1,f"{error}\n")
