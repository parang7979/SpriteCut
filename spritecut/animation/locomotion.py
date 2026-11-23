"""Sample a right-facing walk or run on the character's registered leg chains."""

import math

import numpy as np

from .rig_gait import leg_angles


SIDES = ("right", "left")
REQUIRED = {"kind", "cycle_advance_px", "stance_fraction", "lift_px"}
RUN_OPTIONS = {"flight_height_px", "flight_tuck_px", "swing_reach_px", "rear_kick_px",
               "landing_reach_px"}
SIDE_LIMITS = {"recovery_lower_px": math.inf, "rear_lift_scale": 1.,
               "release_ease": 1., "prestrike_extend_deg": 90., "push_off_thigh_deg": 90.}
OPTIONAL = {"bob_px", "compression_at_stance", "sway_px", "heel_strike_deg", "toe_off_deg", "ground_y", "forefoot"} | RUN_OPTIONS | SIDE_LIMITS.keys()


def validate_locomotion(config):
    if not isinstance(config, dict) or not REQUIRED <= config.keys() or config.keys() - REQUIRED - OPTIONAL:
        raise ValueError("locomotion requires kind, cycle_advance_px, stance_fraction and lift_px")
    kind = config["kind"]
    if kind not in ("walk", "run"):
        raise ValueError("locomotion.kind must be walk or run")
    for key in config.keys() - {"kind", "forefoot"} - SIDE_LIMITS.keys():
        value = config[key]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"locomotion.{key} must be a finite number")
    stance = config["stance_fraction"]
    if not (0.5 <= stance < 1 if kind == "walk" else 0 < stance < 0.5):
        raise ValueError("walk requires stance_fraction in [0.5,1); run requires (0,0.5)")
    if config["cycle_advance_px"] <= 0 or config["lift_px"] <= 0:
        raise ValueError("cycle advance and foot lift must be positive pixel distances")
    if config.get("bob_px", 0) < 0 or config.get("sway_px", 0) < 0:
        raise ValueError("bob_px and sway_px must be nonnegative")
    if not 0 <= config.get("compression_at_stance", .32) <= 1:
        raise ValueError("compression_at_stance must be in [0,1]")
    for key in config.keys() & RUN_OPTIONS:
        if kind != "run" or config[key] < 0:
            raise ValueError(f"{key} requires a run and a nonnegative pixel distance")
    for key in config.keys() & SIDE_LIMITS.keys():
        values = config[key]
        if (kind != "run" or not isinstance(values, dict) or values.keys() - set(SIDES)
                or any(type(v) not in (int, float) or not math.isfinite(v)
                       or not 0 <= v <= SIDE_LIMITS[key] for v in values.values())):
            raise ValueError(f"{key} expects valid run settings keyed by left or right")
    if any(not 0 <= config.get(key, 0) < 90 for key in ("heel_strike_deg", "toe_off_deg")):
        raise ValueError("heel and toe angles must be in [0,90)")
    if "forefoot" in config:
        settings = config["forefoot"]
        if (not isinstance(settings, dict) or settings.keys() - {"follow", "ball_fraction", "blend_px"}
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in settings.values())
                or not 0 <= settings.get("follow", 1) <= 1
                or not 0 < settings.get("ball_fraction", .55) < 1 or settings.get("blend_px", 2) <= 0):
            raise ValueError("forefoot expects follow in [0,1], ball_fraction in (0,1) and positive blend_px")


def forefoot_joints(parts, roles, config):
    settings = config.get("forefoot")
    if settings is None or not settings.get("follow", 1):
        return {}
    joints = {}
    for side in SIDES:
        boot = roles[f"{side}_boot"]
        _, _, _, ankle, heel, toe = leg_geometry(parts, roles, side)
        ball = parts[boot]["landmarks"].get("ball", heel + settings.get("ball_fraction", .55) * (toe - heel))
        ball = np.asarray(ball, dtype=float)
        if (ball.shape != (2,) or not np.isfinite(ball).all() or not heel[0] < ball[0] < toe[0]
                or min(ball[1], toe[1]) <= ankle[1]):
            raise ValueError(f"{boot}: the ball must lie between the heel and toe and below the ankle")
        blend = min(settings.get("blend_px", 2), ball[0] - heel[0], 2 * (toe[0] - ball[0]))
        joints[boot] = {"pivot": ball, "heel": heel, "toe": toe, "ankle": ankle,
                        "blend_px": blend, "follow": settings.get("follow", 1)}
    return joints


def smoothstep(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def flight_rise(config, phase):
    """Whole-body elevation above the underlying stride, in registered pixels."""
    height = config.get("flight_height_px", 0)
    step_phase = phase % .5
    stance = config["stance_fraction"]
    if not height or step_phase <= stance:
        return 0.
    progress = (step_phase - stance) / (.5 - stance)
    return height * math.sin(math.pi * progress) ** 2


def leg_geometry(parts, roles, side):
    names = [roles[side + "_" + key] for key in ("thigh", "shin", "boot")]
    thigh, shin, boot = names
    if any(parts[child].get("parent") != parent for child, parent in
           ((thigh, roles["pelvis"]), (shin, thigh), (boot, shin))):
        raise ValueError(f"{side}: locomotion requires a pelvis -> thigh -> shin -> boot chain")
    marks = parts[boot].get("landmarks", {})
    if not {"heel", "toe"} <= marks.keys():
        raise ValueError(f"{boot}: right-facing locomotion needs registered heel and toe landmarks")
    points = np.asarray([*(parts[name]["pivot"] for name in names), marks["heel"], marks["toe"]], dtype=float)
    if points.shape != (5,2) or not np.isfinite(points).all():
        raise ValueError(f"{side}: expected finite 2D leg pivots and heel/toe landmarks")
    hip, knee, ankle, heel, toe = points
    if toe[0] <= heel[0]:
        raise ValueError(f"{boot}: expected a right-facing heel-to-toe axis")
    return names, hip, knee, ankle, heel, toe


def ankle_target(ankle, heel, toe, t, ground, config):
    stance = config["stance_fraction"]
    u = max(0.0, (t - stance) / (1 - stance))
    step = config["cycle_advance_px"]
    # In stance, each material sole point cancels horizontal world travel.
    # The swing advances one cycle and rejoins at the same ground speed.
    heel_x = heel[0] + step * (stance / 2 - t + smoothstep(u))
    placement = config.get("landing_reach_px", 0)
    if placement:
        # Roll over one fixed world footprint throughout support. Release this
        # offset before the rear kick peaks, then unfold into the next footprint.
        release = 1 - smoothstep((u - .09) / .15)
        delivery = smoothstep((u - .64) / .36)
        heel_x += placement * (release + delivery)
    floor_y = ground - config["lift_px"] * math.sin(math.pi * u) ** 2
    tuck = config.get("flight_tuck_px", 0)
    reach = config.get("swing_reach_px", 0)
    if t > stance and (tuck or reach):
        # Fold this leg promptly after its own toe-off, then extend toward its
        # next heel strike. At the other leg's toe-off the two boots have
        # different targets even though they share the same airborne root.
        suspension = .5 - stance
        pickup = smoothstep(2 * (t - stance) / suspension)
        landing = smoothstep((1 - t) / suspension)
        weight = pickup * landing
        floor_y -= tuck * weight
        heel_x -= reach * weight * math.cos(math.pi * u)
    heel_deg = config.get("heel_strike_deg", 10)
    toe_deg = config.get("toe_off_deg", 16)
    if t <= stance:
        pitch = toe_deg * smoothstep((t / stance - .58) / .42)
        pitch -= heel_deg * (1 - smoothstep(t / (stance * .28)))
    else:
        pitch = toe_deg * (1 - smoothstep(u / .61))
        pitch -= heel_deg * smoothstep((u - .61) / .39)
    # First level the authored sole (slightly sloped soles occur in three-quarter
    # art). Rotating about a *material* heel or toe makes both endpoint speeds
    # continuous as the boot settles flat and rolls over the front of the foot.
    axis = toe - heel
    angle = math.radians(pitch) - math.atan2(axis[1], axis[0])
    c, s = math.cos(angle), math.sin(angle)
    support = heel if pitch <= 0 else toe
    offset = support - ankle
    support_x = heel_x if pitch <= 0 else heel_x + np.linalg.norm(axis)
    target = [support_x - c * offset[0] + s * offset[1],
              floor_y - s * offset[0] - c * offset[1]]
    return np.asarray(target), math.degrees(angle)


def soft_max(a, b, span=.35):
    # Avoid an abrupt pelvis velocity change when the other leg limits extension.
    return max(a,b) + max(span - abs(a-b), 0.0) ** 2 / (4 * span)


def recovery_lowering(amount, t, config, extension_room, hip_to_target, min_reach):
    """Lower the recovering ankle between opposite heel strike and its own landing."""
    stance = config["stance_fraction"]
    if not amount or t <= .5:
        return 0.
    u = (t - stance) / (1 - stance)
    lift = config["lift_px"] * math.sin(math.pi * u) ** 2
    # Keep at least half a pixel of the original swing lift when available.
    room = min(extension_room, lift - .5)
    weight = math.sin(math.tau * (t - .5)) ** 2
    return min(amount, downward_room(room, hip_to_target, min_reach)) * weight


def downward_room(room, hip_to_target, min_reach):
    dx, dy = hip_to_target
    if dy < 0 and abs(dx) < min_reach:
        # A deeply folded ankle above the hip must stay on its reachable side.
        room = min(room, -math.sqrt(min_reach ** 2 - dx ** 2) - dy)
    return max(0., room)


def rear_kick(amount, t, stance, hip_to_target, min_reach, max_reach):
    """Move the released ankle rearward during the first part of its swing."""
    swing = (t - stance) / (1 - stance)
    if not 0 < swing < .58:
        return 0.
    weight = math.sin(math.pi * swing / .58) ** 2
    return min(amount, rearward_room(hip_to_target, min_reach, max_reach)) * weight


def rearward_room(hip_to_target, min_reach, max_reach):
    dx, dy = hip_to_target
    # Preserve the selected pelvic motion. Stop within this leg's IK annulus
    # even for oversized kicks on short legs or tightly folded ankle targets.
    room = dx + math.sqrt(max(0., max_reach ** 2 - dy ** 2))
    if dx > 0 and abs(dy) < min_reach:
        room = min(room, dx - math.sqrt(min_reach ** 2 - dy ** 2))
    return max(0., room)


def prestrike_extension(degrees, u, hip, knee, ankle, thigh_angle, shin_angle, clearance):
    """Open the knee while keeping the ankle's pitch and the airborne sole clear."""
    if not degrees or u <= .73:
        return 0.
    # Open late and settle smoothly onto the existing heel footprint.
    weight = smoothstep((u - .73) / .17) * smoothstep((1 - u) / .10)
    upper, lower = knee - hip, ankle - knee
    thigh_heading = math.atan2(upper[1], upper[0]) + math.radians(thigh_angle)
    shin_heading = math.atan2(lower[1], lower[0]) + math.radians(thigh_angle + shin_angle)
    bend = (shin_heading - thigh_heading + math.pi) % math.tau - math.pi
    extension = min(math.radians(degrees), max(0., bend)) * weight
    # When the shin starts behind vertical, extending it can lower the sole.
    # Limit rotation at the first intersection with the clearance boundary.
    heading = shin_heading % math.tau
    max_sine = math.sin(heading) + max(0., clearance - .5) / np.linalg.norm(lower)
    if max_sine < 1.:
        boundary = math.pi - math.asin(max_sine)
        extension = min(extension, (heading - boundary) % math.tau)
    return math.degrees(extension)


def lower_rear_heel(scale, u, hip_to_target, reach, min_reach, clearance, heel_rise):
    dx, dy = hip_to_target
    room = math.sqrt(max(0., reach**2 - dx**2)) - dy
    room = downward_room(min(room, clearance - .5), hip_to_target, min_reach)
    fade = 1 - smoothstep((u - .56) / .26)
    return min(room, max(0., heel_rise) * (1 - scale) * fade)


def push_off_shin_scale(degrees, t, stance, upper, lower, distance):
    """Foreshorten the projected shin to let the thigh trail a fixed ankle."""
    u = (t - stance) / (1 - stance)
    weight = smoothstep((t / stance - .32) / .68) * (1 - smoothstep((u - .18) / .32))
    if (not weight or min(upper, lower, distance) <= 1e-8
            or not abs(upper - lower) <= distance <= upper + lower):
        return 1.
    # The interior hip angle is measured from the hip-to-ankle ray.
    # Retain some bend through extension so the knee never flips sides.
    bend = math.acos(np.clip((upper**2 + distance**2 - lower**2) / (2 * upper * distance), -1., 1.))
    bend -= min(math.radians(degrees), .78 * bend) * weight
    length = math.hypot(distance - upper * math.cos(bend), upper * math.sin(bend))
    return max(.70, min(1., length / lower))


def sample_locomotion(parts, roles, config, phase):
    """Return local rotations, parent-space translations and contacting boot IDs.

    Phase is measured in full right-to-right strides. Cycle advance is positive
    screen-right world travel, while the sprites are baked in place.
    """
    validate_locomotion(config)
    if type(phase) not in (int, float) or not math.isfinite(phase):
        raise ValueError("locomotion phase must be finite")
    phase %= 1
    stance = config["stance_fraction"]
    legs = [leg_geometry(parts, roles, side) for side in SIDES]
    ground = config.get("ground_y", max(max(heel[1], toe[1]) for *_, heel, toe in legs))
    sway = config.get("sway_px", 0) * math.cos(math.tau * (phase - stance / 2))
    # Maximum compression follows heel strike. Run flight places the pelvis
    # above its mid-support position, subject to the measured leg lengths.
    compression_phase = stance * config.get("compression_at_stance", .32)
    drop = config.get("bob_px", 0) * math.cos(2 * math.tau * (phase - compression_phase))
    solutions = []
    minimum_drops = []
    contacts = []
    for j, (names, hip, knee, ankle, heel, toe) in enumerate(legs):
        t = (phase + .5 * j) % 1
        target, pitch = ankle_target(ankle, heel, toe, t, ground, config)
        upper, lower = np.linalg.norm(knee - hip), np.linalg.norm(ankle - knee)
        reach = .996 * (upper + lower)
        dx = target[0] - hip[0] - sway
        if reach <= abs(dx):
            raise ValueError(f"{names[-1]}: requested horizontal stride exceeds registered leg reach")
        minimum_drops.append(target[1] - hip[1] - math.sqrt(reach ** 2 - dx ** 2))
        solutions.append((target, pitch, t, max(1e-7, abs(upper - lower)), reach))
        if t <= stance:
            contacts.append(names[-1])
    drop = soft_max(drop, soft_max(*minimum_drops))
    offset = np.array([sway, drop])
    offsets = {}
    angles = {}
    recovery = config.get("recovery_lower_px", {})
    kick = config.get("rear_kick_px", 0)
    for side, leg, solution, minimum_drop in zip(SIDES, legs, solutions, minimum_drops):
        (thigh, shin, boot), hip, knee, ankle, heel, toe = leg
        target, pitch, t, min_reach, reach = solution
        if side in recovery:
            target[1] += recovery_lowering(recovery[side], t, config, drop - minimum_drop,
                                           target - offset - hip, min_reach)
        if kick:
            target[0] -= rear_kick(kick, t, stance, target - offset - hip, min_reach, reach)
        u = (t - stance) / (1 - stance)
        scale = config.get("rear_lift_scale", {}).get(side, 1.)
        ease = config.get("release_ease", {}).get(side, 0.)
        extension = config.get("prestrike_extend_deg", {}).get(side, 0.)
        if ease and 0 < u < .22:
            # Spread the footprint release over early swing, rejoining the
            # original return curve before the rearward heel extremum.
            early = smoothstep(u / .22) - smoothstep((u - .09) / .13)
            shift = ease * config.get("landing_reach_px", 0.) * early
            target[0] -= min(shift, rearward_room(target - hip - offset, min_reach, reach))
        if u > 0 and (scale < 1 or extension):
            # The rotated heel/toe landmarks share the solved ankle translation.
            rad = math.radians(pitch)
            heel_y, toe_y = (target[1] + (mark[0] - ankle[0]) * math.sin(rad)
                             + (mark[1] - ankle[1]) * math.cos(rad) for mark in (heel, toe))
            clearance = max(0., ground - max(heel_y, toe_y))
            if scale < 1 and u < .82:
                toe_off = math.radians(config.get("toe_off_deg", 16))
                release_height = np.linalg.norm(toe - heel) * math.sin(toe_off)
                heel_rise = ground - heel_y + flight_rise(config, phase) - release_height
                lowering = lower_rear_heel(scale, u, target - offset - hip, reach, min_reach, clearance, heel_rise)
                target[1] += lowering
                clearance -= lowering
        push = config.get("push_off_thigh_deg", {}).get(side, 0.)
        if push:
            axis = ankle - knee
            scale = push_off_shin_scale(push, t, stance, np.linalg.norm(knee - hip),
                                        np.linalg.norm(axis), np.linalg.norm(target - offset - hip))
            if scale < 1.:
                # Move each shin attachment along the shaft in parent space. The
                # boot retains its own size and the IK target remains the planted sole.
                contraction = axis * ((scale - 1) / np.dot(axis, axis))
                for child, part in parts.items():
                    if part.get("parent") == shin:
                        offsets[child] = (contraction * np.dot(part["pivot"] - knee, axis)).tolist()
                ankle = ankle + offsets[boot]
        angles[thigh], angles[shin], neutral = leg_angles(hip, knee, ankle, target - offset)
        angles[boot] = neutral + pitch
        if extension and u > .73:
            delta = prestrike_extension(extension, u, hip, knee, ankle, angles[thigh], angles[shin], clearance)
            angles[shin] -= delta
            angles[boot] += delta
    # Translate the solved chain together during suspension. Applying this
    # before the length constraint would make leg extension cancel the rise.
    offset[1] -= flight_rise(config, phase)
    offsets[roles["pelvis"]] = offset.tolist()
    return angles, offsets, contacts
