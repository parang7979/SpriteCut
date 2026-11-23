"""Sample a side-scrolling walk with a planted sole and a two-link leg."""
import math

import numpy as np

from .foot_contact import bend_sole, contact_offset
from .motion_channels import sample_motion


def angle(vector):
    return math.atan2(vector[1], vector[0])


def leg_angles(hip, knee, ankle, target, pole=None):
    upper, lower, reach = knee-hip, ankle-knee, target-hip
    a, b, d = map(np.linalg.norm, (upper, lower, reach))
    if min(a, b, d) <= 1e-8 or not abs(a-b)-1e-8 <= d <= a+b+1e-8:
        raise ValueError(f"unreachable walk ankle target {target.tolist()} at distance {d:.2f}")
    if pole is None:
        bend = math.acos(np.clip((a*a+d*d-b*b)/(2*a*d), -1, 1))
        theta = angle(reach)-bend
        joint = hip+a*np.array([math.cos(theta), math.sin(theta)])
    else:
        # Planar adaptation of SpriteKiln rig.Ctx._ik, v0.4.0 (MIT).
        unit = reach/d
        normal = pole - np.dot(pole, unit)*unit
        if np.linalg.norm(normal) < 1e-9:
            raise ValueError("knee_pole must point away from the hip-to-ankle line")
        along = (a*a - b*b + d*d)/(2*d)
        height = math.sqrt(max(0, a*a-along*along))
        joint = hip + along*unit + height*normal/np.linalg.norm(normal)
        theta = angle(joint-hip)
    thigh = math.degrees(theta-angle(upper))
    shin = math.degrees(angle(target-joint)-angle(lower))
    return thigh, shin-thigh, -shin


def offset_path(motion, name):
    if motion.get(name) is None:
        return None
    path = np.asarray(motion[name], dtype=float)
    if path.ndim != 2 or path.shape[1] != 2 or len(path) < 2 or not np.isfinite(path).all():
        raise ValueError(f"{name} requires at least two finite [x,y] offsets")
    return path


def sample_offset(path, index, count):
    key, remainder = divmod(index*len(path), count)
    following = path[(key+1) % len(path)]
    return path[key] + (following-path[key])*(remainder/count)


def walk_frames(clip, parts, outlines=None, motion=None, direction="front_right"):
    gait = clip["gait"]
    count, ms = gait["frames"], gait["ms"]
    if type(count) is not int or count < 4 or count % 2 or type(ms) is not int or ms < 1:
        raise ValueError("walk requires an even frame count >= 4 and positive integer ms")
    stride = clip["cycle_advance_px"]
    if not math.isfinite(stride) or stride <= 0:
        raise ValueError("walk requires positive cycle_advance_px")
    legs = gait["legs"]
    if len(legs) != 2 or len({leg["boot"] for leg in legs}) != 2:
        raise ValueError("walk requires two distinct legs")
    support = gait.get("stance_fraction", 0.5)
    motion = motion or {}
    level_hips = motion.get("level_hips", False)
    if type(level_hips) is not bool:
        raise ValueError("level_hips must be a boolean")
    hip_offsets = {}
    if level_hips:
        heights = {leg["thigh"]: parts[leg["thigh"]]["pivot"][1] for leg in legs}
        center = sum(heights.values())/len(heights)
        hip_offsets = {name: float(center-y) for name, y in heights.items()}
    placements = motion.get("stance_offset_by_boot_px", {})
    if not isinstance(placements, dict) or placements.keys() - {leg["boot"] for leg in legs}:
        raise ValueError("stance_offset_by_boot_px expects gait boot names")
    if not all(type(v) in (float, int) and math.isfinite(v) for v in placements.values()):
        raise ValueError("stance offsets must be finite pixel distances")
    toe_off = motion.get("toe_off_deg", gait.get("toe_off_deg", 0))
    lift = motion.get("lift_px", gait["lift"])
    lift_power = motion.get("lift_power", 2)
    if not math.isfinite(lift_power) or lift_power < 1:
        raise ValueError("lift_power must be finite and at least 1")
    if not math.isfinite(lift) or lift < 0:
        raise ValueError("foot lift must be finite and nonnegative")
    if any(not math.isfinite(leg.get("lift_scale", 1)) or leg.get("lift_scale", 1) < 0 for leg in legs):
        raise ValueError("leg lift_scale must be finite and nonnegative")
    advance = motion.get("swing_advance", 0)
    advances = {leg["boot"]: leg.get("swing_advance", advance) for leg in legs}
    if not 0 <= advance <= 1 or any(not 0 <= value <= 1 for value in advances.values()):
        raise ValueError("swing_advance must be in [0,1]")
    extension = gait.get("max_extension")
    extensions = {leg["boot"]: leg.get("max_extension", extension) for leg in legs}
    if any(value is not None and not 0 < value <= 1 for value in (extension, *extensions.values())):
        raise ValueError("max_extension must be a fraction in (0, 1]")
    stances = {leg["boot"]: leg.get("stance_fraction", support) for leg in legs}
    if not 0.5 <= support < 1 or any(not .5 <= v < 1 for v in stances.values()) or not 0 <= toe_off < 90:
        raise ValueError("walk needs stance_fraction in [0.5, 1) and toe_off_deg in [0, 90)")
    pole = motion.get("knee_pole")
    if pole is not None and (np.shape(pole) != (2,) or not np.isfinite(pole).all()):
        raise ValueError("knee_pole must be a finite direction [x,y]")
    heel = motion.get("heel_strike_deg", 0)
    if not 0 <= heel < 90 or (heel and not outlines):
        raise ValueError("heel_strike_deg requires a sole outline and an angle in [0,90)")
    poses = None
    sway = motion.get("pelvis_sway_px", 0)
    if not math.isfinite(sway):
        raise ValueError("pelvis_sway_px must be finite")
    bob_delay = motion.get("pelvis_bob_delay", 0)
    if not 0 <= bob_delay < .5:
        raise ValueError("pelvis_bob_delay must be a cycle fraction in [0,.5)")
    pelvis_path = offset_path(motion, "pelvis_path_px")
    upper_path = offset_path(motion, "upper_body_path_px")
    toe_follow = motion.get("forefoot_follow", 1)
    if not 0 <= toe_follow <= 1:
        raise ValueError("forefoot_follow must be in [0,1]")
    swing_pitch = motion.get("swing_toe_down_deg", 0)
    swing_pitches = {leg["boot"]: leg.get("swing_toe_down_deg", swing_pitch) for leg in legs}
    if not 0 <= swing_pitch < 90 or any(not 0 <= pitch < 90 for pitch in swing_pitches.values()):
        raise ValueError("swing_toe_down_deg must be in [0,90)")
    reach = motion.get("prestrike_reach_px", 0)
    if not math.isfinite(reach) or reach < 0:
        raise ValueError("prestrike_reach_px must be finite and nonnegative")
    swing_offsets = {}
    for leg in legs:
        if "swing_offset_keys" in leg:
            keys = np.asarray(leg["swing_offset_keys"], dtype=float)
            if (keys.ndim != 2 or keys.shape[1] != 3 or not len(keys)
                    or not np.isfinite(keys).all() or not np.all(np.diff(keys[:, 0]) > 0)
                    or keys[0, 0] <= 0 or keys[-1, 0] >= 1):
                raise ValueError("swing_offset_keys requires increasing [swing fraction, dx, dy] keys strictly inside (0,1)")
            swing_offsets[leg["boot"]] = np.vstack(([0, 0, 0], keys, [1, 0, 0]))
    toes = {leg["boot"]: parts[leg["boot"]]["forefoot"] for leg in legs if "forefoot" in parts[leg["boot"]]}
    if toes and not outlines:
        raise ValueError("a forefoot gait requires outline_roll")
    if "angles" in motion:
        ik_bones = {leg[k] for leg in legs for k in ("thigh", "shin", "boot")}
        ik_bones.update(toe["name"] for toe in toes.values())
        movable = parts.keys() - ik_bones
        animation = {"frames": count, "ms": ms, "loop": clip.get("loop", True), **motion["angles"]}
        driven = set(animation.get("channels", {}))
        for key in animation.get("keys", []):
            driven.update(key.get("set", {}))
        poses = sample_motion(animation, movable, direction=direction, yaw=motion.get("yaw", 0))
        if len(poses) != count or any(duration != ms for _, duration, _ in poses):
            raise ValueError("walk angle tracks must match the gait frame count and frame duration")
    frames = []
    for i in range(count):
        phase = i/count
        # Signed screen-space shift peaks halfway through the first leg's stance.
        shift = sway*math.cos(2*math.pi*(phase-support/2))
        drop = gait["drop"] + gait.get("bob", 0)*math.cos(4*math.pi*(phase-bob_delay))
        if pelvis_path is not None:
            shift, drop = sample_offset(pelvis_path, i, count)
        targets = []
        angles = {name: amplitude*math.cos(2*math.pi*phase)
                  for name, amplitude in gait.get("swing_deg", {}).items()}
        if poses is not None:
            angles.update({name: float(poses[i][0][name]) for name in driven})
        contacts = []
        for j, leg in enumerate(legs):
            thigh, shin, boot = (leg[k] for k in ("thigh", "shin", "boot"))
            leg_swing_pitch = swing_pitches[boot]
            if parts[thigh].get("parent") or parts[shin].get("parent") != thigh or parts[boot].get("parent") != shin:
                raise ValueError(f"expected root thigh -> shin -> boot chain for {boot}")
            hip, knee, ankle = (np.array(parts[k]["pivot"], dtype=float) for k in (thigh, shin, boot))
            t = (phase + 0.5*j) % 1
            stance = stances[boot]
            u = max(0.0, (t-stance)/(1-stance))
            # Advance the reach after recovery. Both endpoints keep their stance velocity.
            late = max(0., (u-.35)/.65)
            travel = u + advances[boot]*(1-u)*math.sin(math.pi*late/2)**2
            x = leg["stance_x"] + motion.get("stance_offset_px", 0) + stride*(stance/2-t+travel*travel*(3-2*travel))
            x += placements.get(boot, 0)
            if reach and u > .45:
                # Reach before heel strike, then match the planted sole's velocity.
                weight = min((u-.45)/.42, (1-u)/.13)
                x += reach*weight**2*(3-2*weight)
            y = leg["sole"][1] - lift*leg.get("lift_scale", 1)*math.sin(math.pi*u)**lift_power
            if u > 0 and boot in swing_offsets:
                keys = swing_offsets[boot]
                x += np.interp(u, keys[:, 0], keys[:, 1])
                y += np.interp(u, keys[:, 0], keys[:, 2])
            # Roll around the planted toe late in stance, then level the boot in swing.
            if t <= stance:
                roll = max(0.0, (t/stance-0.55)/0.45)
            else:
                roll = max(0.0, 1-u/0.7)
            pitch = toe_off*roll*roll*(3-2*roll)
            # Smooth heel strike through the loop boundary and settle to flat.
            heel_mix = max(0, 1-t/(stance*0.25)) if t <= stance else max(0, (u-0.65)/0.35)
            pitch -= heel*heel_mix**2*(3-2*heel_mix)
            # After unloading, let the toe leave the floor with the heel.
            # Fade the recovery pose out before the next heel strike.
            release = math.sin(math.pi * u/.7)**2 if leg_swing_pitch and 0 < u < .7 else 0.0
            pitch += leg_swing_pitch*release
            follow = toe_follow*(1-release)
            rad = math.radians(pitch)
            c, s = math.cos(rad), math.sin(rad)
            to_sole = (leg["sole"]-ankle) @ [[c, s], [-s, c]]
            target = np.array([x, y]) - to_sole
            if outlines:
                outline = outlines[boot]
                toe = toes.get(boot)
                if toe:
                    angles[toe["name"]] = -max(0, pitch)*follow
                def rotated(a):
                    c, s = math.cos(a), math.sin(a)
                    edge = outline
                    if toe:
                        edge = bend_sole(outline+ankle, toe, -max(0,a)*follow)-ankle
                    return edge @ [[c, s], [-s, c]]
                target = np.array([x-(leg["sole"][0]-ankle[0]), y-outline[:,1].max()])
                target += contact_offset(outline, rad, rotated)
            leg_extension = extensions[boot]
            if leg_extension is not None:
                limit = leg_extension*(np.linalg.norm(knee-hip)+np.linalg.norm(ankle-knee))
                dx = target[0]-hip[0]-shift
                if abs(dx) >= limit:
                    raise ValueError(f"{boot}: stride exceeds horizontal leg reach")
                drop = max(drop, target[1]-hip[1]-hip_offsets.get(thigh, 0)-math.sqrt(limit*limit-dx*dx))
            targets.append((thigh, shin, boot, hip, knee, ankle, target, pitch))
            if t <= stance:
                contacts.append(boot)
        offset = np.array([shift, drop])
        for thigh, shin, boot, hip, knee, ankle, target, pitch in targets:
            local_target = target-offset-[0, hip_offsets.get(thigh, 0)]
            angles[thigh], angles[shin], angles[boot] = leg_angles(hip, knee, ankle, local_target, pole)
            angles[boot] += pitch
        frames.append({"ms": ms, "angles": angles, "offset": offset.tolist(), "contacts": contacts})
        if upper_path is not None:
            frames[-1]["root_translations"] = {leg["thigh"]: offset.tolist() for leg in legs}
            frames[-1]["offset"] = sample_offset(upper_path, i, count).tolist()
        if hip_offsets:
            frames[-1]["root_y_offsets"] = hip_offsets
        if poses is not None and poses[i][2]:
            frames[-1]["events"] = poses[i][2]
    return frames
