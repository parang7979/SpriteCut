import unittest

import numpy as np

from spritecut.locomotion import sample_locomotion, validate_locomotion
from spritecut.animation.character import sample_pose
from spritecut.rig import pose_transforms


def character(tall):
    # Two proportions, unequal left/right rest positions, slightly sloped soles
    # and non-default role names exercise the registered material contract.
    roles = {"pelvis": "base"}
    parts = {"base": {"pivot": [30, 41]}}
    for i, side in enumerate(("right", "left")):
        x = 26 + 8*i
        joints = ([x,32+.3*i], [x-1,44], [x-3+i,56]) if tall else ([x,47+.1*i], [x,53], [x,58])
        parent = "base"
        for label, xy in zip(("thigh", "shin", "boot"), joints):
            key = side + "_" + label
            name = "rig_" + key
            roles[key] = name
            parts[name] = {"pivot": xy, "parent": parent}
            parent = name
        ankle_x = joints[-1][0]
        parts[name]["landmarks"] = {"heel": [ankle_x-2.5,61.3+i*.1], "toe":[ankle_x+4.5,61.1+i*.5]}
    return parts, roles


def config(kind):
    return {"kind":kind,"cycle_advance_px":14 if kind == "walk" else 24,
            "stance_fraction":.56 if kind == "walk" else .38,
            "lift_px":2.6 if kind == "walk" else 4.2,
            "bob_px":.8,"sway_px":.35,"ground_y":61.8}


class RegisteredLocomotionTest(unittest.TestCase):
    def test_compression_timing_moves_pelvis_peak_and_preserves_stance(self):
        parts, roles = character(True)
        run = {**config("run"), "bob_px": 2.5}
        tuned = {**run, "compression_at_stance": .65}
        for half in (0, .5):
            old_peak = half + run["stance_fraction"] * .32
            new_peak = half + run["stance_fraction"] * .65
            for phase in (old_peak, new_peak):
                _, old_offsets, old_feet, old_pose = sample_pose(parts, roles, {"locomotion": run}, phase)
                _, offsets, feet, pose = sample_pose(parts, roles, {"locomotion": tuned}, phase)
                self.assertEqual(feet, old_feet)
                for foot in feet:
                    np.testing.assert_allclose(pose[foot], old_pose[foot], atol=1e-10)
                old_y = old_offsets[roles["pelvis"]][1]
                new_y = offsets[roles["pelvis"]][1]
                if phase == new_peak:
                    self.assertGreater(new_y, old_y)
                else:
                    self.assertLess(new_y, old_y)
        for value in (-.1, 1.1, True):
            with self.assertRaisesRegex(ValueError, "compression_at_stance"):
                validate_locomotion({**run, "compression_at_stance": value})

    def test_push_off_thigh_keeps_boot_pose_and_shin_attachments_registered(self):
        parts, roles = character(True)
        run = config("run")
        shin, boot = (roles["left_" + name] for name in ("shin", "boot"))
        knee, ankle = (np.array(parts[name]["pivot"]) for name in (shin, boot))
        parts["guard"] = {"parent": shin, "pivot": ((knee + ankle) / 2 + [1, 0]).tolist()}
        tuned = {**run, "push_off_thigh_deg": {"left": 19}}
        rear_steps = []
        for i in range(60):
            phase = i / 60
            *_, contacts, old = sample_pose(parts, roles, {"locomotion": run}, phase)
            _, _, new_contacts, new = sample_pose(parts, roles, {"locomotion": tuned}, phase)
            self.assertEqual(new_contacts, contacts)
            for key in (boot, roles["pelvis"], roles["right_thigh"], roles["right_boot"]):
                np.testing.assert_allclose(new[key], old[key], atol=1e-10, rtol=0)
            for child in (boot, "guard"):
                pivot = [*parts[child]["pivot"], 1]
                np.testing.assert_allclose(new[child] @ pivot, new[shin] @ pivot, atol=1e-10)
            rear_steps.append((old[shin] @ [*knee, 1] - new[shin] @ [*knee, 1])[0])
        self.assertGreater(max(rear_steps), 1)
        for phase in (.5, .52, .4):
            self.assertEqual(sample_locomotion(parts, roles, run, phase), sample_locomotion(parts, roles, tuned, phase))
        with self.assertRaisesRegex(ValueError, "push_off_thigh_deg"):
            validate_locomotion({**config("walk"), "push_off_thigh_deg": {"right": 19}})

    def test_world_contact_and_swing(self):
        for tall in (False,True):
            parts, roles = character(tall)
            for kind in ("walk","run"):
                motion = config(kind)
                samples = [sample_locomotion(parts,roles,motion,n/100) for n in range(100)]
                count = [len(c) for _,_,c in samples]
                with self.subTest(tall=tall, kind=kind):
                    self.assertEqual(min(count), 1 if kind == "walk" else 0)
                    self.assertEqual(max(count), 2 if kind == "walk" else 1)
                    for n,(angles, offsets, contacts) in enumerate(samples):
                        phase = n/100
                        poses = pose_transforms(parts, {"angles":angles, "offset":offsets["base"]})
                        for j,side in enumerate(("right","left")):
                            t = (phase+j*.5)%1
                            boot = roles[side+"_boot"]
                            marks = parts[boot]["landmarks"]
                            heel, toe = [(poses[boot] @ [*marks[label],1])[:2] for label in ("heel","toe")]
                            ground = max(heel[1],toe[1])
                            if boot not in contacts:
                                self.assertLess(ground,motion["ground_y"]+1e-9)
                                if abs(t-motion["stance_fraction"])>.01:
                                    self.assertLess(ground,motion["ground_y"]-1e-9)
                                continue
                            self.assertAlmostEqual(ground,motion["ground_y"],places=7)
                            # The active heel or toe stays at its planted world X
                            # even while the ankle turns about that material point.
                            active = toe if toe[1]>heel[1]+1e-8 else heel
                            expected = marks["heel"][0] + motion["cycle_advance_px"]*motion["stance_fraction"]/2
                            if active is toe:
                                expected += np.linalg.norm(np.subtract(marks["toe"], marks["heel"]))
                            self.assertAlmostEqual(active[0]+motion["cycle_advance_px"]*t,expected,places=7)
                            if t < 1e-8:
                                self.assertGreater(heel[1],toe[1])
                            if motion["stance_fraction"]-.02<t<motion["stance_fraction"]:
                                self.assertGreater(toe[1],heel[1])

    def test_phase_wrap_preserves_hip_and_leg_velocities(self):
        parts, roles = character(False)
        for kind in ("walk","run"):
            motion = config(kind)
            def pose(t):
                angles,offsets,_ = sample_locomotion(parts,roles,motion,t)
                return np.asarray([*angles.values(), *offsets["base"]])
            np.testing.assert_allclose(pose(0), pose(1), atol=1e-12)
            dt = 1e-5
            np.testing.assert_allclose((pose(dt)-pose(0))/dt, (pose(0)-pose(-dt))/dt,
                                       rtol=.002, atol=.25)

    def test_run_flight_and_recovery_keep_the_stance_soles_planted(self):
        parts, roles = character(True)
        baseline = config("run")
        lifted = {**baseline, "flight_height_px": 2, "flight_tuck_px": 3, "swing_reach_px": 2}
        ground = baseline["ground_y"]

        def soles(motion, phase):
            angles, offsets, contacts = sample_locomotion(parts, roles, motion, phase)
            pose = pose_transforms(parts, {"angles": angles, "offset": offsets["base"]})
            points = {}
            for side in ("right", "left"):
                boot = roles[side + "_boot"]
                points[boot] = [(pose[boot] @ [*xy, 1])[:2] for xy in parts[boot]["landmarks"].values()]
            return points, contacts

        for n in range(24):
            phase = n / 24
            old, contacts = soles(baseline, phase)
            new, active = soles(lifted, phase)
            self.assertEqual(active, contacts)
            for boot in contacts:
                np.testing.assert_allclose(new[boot], old[boot], atol=1e-9)
            if not active:
                self.assertGreater(ground - max(p[1] for ankle in new.values() for p in ankle), 2)
        for half in (0, .5):
            start = half + baseline["stance_fraction"]
            apex = (start + half + .5) / 2
            # At the apex both feet rise 2px together; the leg that just pushed
            # off folds more than the one reaching for its next heel strike.
            old, _ = soles(baseline, apex)
            new, _ = soles(lifted, apex)
            trailing, leading = ("right", "left") if half == 0 else ("left", "right")
            for side, elevation, direction in ((trailing, 5, -1), (leading, 3.5, 1)):
                boot = roles[side + "_boot"]
                delta = np.asarray(new[boot]) - old[boot]
                np.testing.assert_allclose(delta[:,1], -elevation, atol=1e-8)
                self.assertTrue(np.all(delta[:,0] * direction > .9))
        for boundary in (0, baseline["stance_fraction"], .5, .5 + baseline["stance_fraction"]):
            near = [np.asarray(list(soles(lifted, boundary+t)[0].values())) for t in (-1e-6,0,1e-6)]
            np.testing.assert_allclose((near[1]-near[0])/1e-6, (near[2]-near[1])/1e-6, atol=.02)

    def test_invalid_gait_roll_and_stride(self):
        for kind,stance in (("walk",.49),("run",.5)):
            with self.assertRaisesRegex(ValueError,"stance_fraction"):
                validate_locomotion({**config(kind),"stance_fraction":stance})
        parts, roles = character(False)
        with self.assertRaisesRegex(ValueError,"leg reach"):
            sample_locomotion(parts,roles,{**config("walk"),"cycle_advance_px":100},0)
        with self.assertRaisesRegex(ValueError,"heel and toe"):
            validate_locomotion({**config("walk"),"toe_off_deg":90})
        for name in ("flight_height_px", "flight_tuck_px", "swing_reach_px", "rear_kick_px", "landing_reach_px"):
            with self.assertRaisesRegex(ValueError, name):
                validate_locomotion({**config("run"), name: -1})
            with self.assertRaisesRegex(ValueError, name):
                validate_locomotion({**config("walk"), name: 1})
        for value in (2, {"far": 2}, {"right": -1}, {"left": float("nan")}, {"left": True}):
            with self.assertRaisesRegex(ValueError, "recovery_lower_px"):
                validate_locomotion({**config("run"), "recovery_lower_px": value})
        with self.assertRaisesRegex(ValueError, "recovery_lower_px"):
            validate_locomotion({**config("walk"), "recovery_lower_px": {"left": 2}})
        del parts[roles["right_boot"]]["landmarks"]["toe"]
        with self.assertRaisesRegex(ValueError,"landmarks"):
            sample_locomotion(parts,roles,config("walk"),0)

    def test_recovery_lowering_is_local_to_one_airborne_leg_after_opposite_heel_strike(self):
        parts, roles = character(True)
        run = {**config("run"), "flight_height_px": 2, "flight_tuck_px": 3, "swing_reach_px": 2}
        for side, other, shift in (("left", "right", .5), ("right", "left", 0)):
            tuned = {**run, "recovery_lower_px": {side: 2.5}}
            for n in range(100):
                phase = n / 100
                before = sample_locomotion(parts, roles, run, phase)
                after = sample_locomotion(parts, roles, tuned, phase)
                self.assertEqual(after[1:], before[1:])  # exact pelvis and contacts
                for joint in ("thigh", "shin", "boot"):
                    name = roles[other + "_" + joint]
                    self.assertEqual(after[0][name], before[0][name])
                if (phase + shift) % 1 <= .5:
                    self.assertEqual(after, before)
            knee, boot = (roles[side + "_" + joint] for joint in ("shin", "boot"))

            def landmarks(motion, phase):
                angles, offsets, _ = sample_locomotion(parts, roles, motion, phase)
                pose = pose_transforms(parts, {"angles": angles, "offset": offsets["base"]})
                return [(pose[name] @ [*point, 1])[:2] for name, point in
                        ((knee, parts[knee]["pivot"]), (boot, parts[boot]["landmarks"]["toe"]))]

            phase = (.75 - shift) % 1
            before_knee, before_toe = landmarks(run, phase)
            after_knee, after_toe = landmarks(tuned, phase)
            np.testing.assert_allclose(after_toe - before_toe, [0, 2.5], atol=1e-9)
            self.assertGreater(after_knee[1], before_knee[1])
            self.assertLess(after_knee[0], before_knee[0])
            _, limited_toe = landmarks({**run, "recovery_lower_px": {side: 100}}, phase)
            self.assertLess(limited_toe[1], run["ground_y"])
            self.assertEqual(sample_locomotion(parts, roles, {**run, "recovery_lower_px": {side: 0}}, phase),
                             sample_locomotion(parts, roles, run, phase))
            # The ankle is still settling in late flight, before this leg lands.
            flight = (.90 - shift) % 1
            _, original_toe = landmarks(run, flight)
            _, tuned_toe = landmarks(tuned, flight)
            self.assertGreater(tuned_toe[1], original_toe[1])
            self.assertLess(tuned_toe[1], run["ground_y"])

    def test_rear_kick_ends_before_delivery_and_does_not_pull_the_pelvis(self):
        parts, roles = character(True)
        for stance in (.29, .38):
            run = {**config("run"), "stance_fraction": stance, "flight_height_px": 1.4,
                   "flight_tuck_px": 3, "recovery_lower_px": {"left": 2.5}}
            kick = {**run, "rear_kick_px": 2}
            end = stance + .58 * (1 - stance)
            peak = stance + .29 * (1 - stance)

            def sample(motion, phase):
                angles, offsets, contacts = sample_locomotion(parts, roles, motion, phase)
                poses = pose_transforms(parts, {"angles": angles, "offset": offsets["base"]})
                return offsets, contacts, poses

            for phase in [0, stance, peak, end, .5 + stance, .9999]:
                for step in (0, .5):
                    # Place each leg in turn at this exact point in its own stride.
                    p = (phase + step) % 1
                    offsets, contacts, original = sample(run, p)
                    new_offsets, new_contacts, modified = sample(kick, p)
                    self.assertEqual((offsets, contacts), (new_offsets, new_contacts))
                    for side, shift in (("right", 0), ("left", .5)):
                        t = (p + shift) % 1
                        boot = roles[side + "_boot"]
                        for xy in parts[boot]["landmarks"].values():
                            mark = [*xy, 1]
                            delta = ((modified[boot] - original[boot]) @ mark)[:2]
                            self.assertAlmostEqual(delta[1], 0, places=9)
                            if not stance < t < end:
                                self.assertAlmostEqual(delta[0], 0, places=9)
                            if abs(t - peak) < 1e-10:
                                self.assertAlmostEqual(delta[0], -2, places=9)
            boot = roles["right_boot"]
            toe = [*parts[boot]["landmarks"]["toe"], 1]
            for boundary in (stance, end):
                # Both ends should join the original horizontal velocity.
                dt = 1e-5
                for phase in (boundary - dt, boundary + dt):
                    original = sample(run, phase)[2][boot]
                    modified = sample(kick, phase)[2][boot]
                    self.assertLess(np.linalg.norm((modified - original) @ toe) / dt, .01)
            # Large requests should still yield a reachable ankle throughout
            # its orbit, including when the other recovery control is active.
            for n in range(100):
                sample_locomotion(parts, roles, {**run, "rear_kick_px": 1000}, n / 100)

    def test_landing_placement_keeps_the_footprint_planted_and_clears_the_rear_kick(self):
        parts, roles = character(True)
        run = {**config("run"), "rear_kick_px": 2, "stance_fraction": .30}
        placed = {**run, "landing_reach_px": 3}
        for side, shift in (("right", 0), ("left", .5)):
            boot = roles[side + "_boot"]
            def footprint(motion, t):
                angles, offsets, contacts = sample_locomotion(parts, roles, motion, (t + shift) % 1)
                pose = pose_transforms(parts, {"angles": angles, "offset": offsets["base"]})[boot]
                return np.array([(pose @ [*parts[boot]["landmarks"][k], 1])[:2] for k in ("heel", "toe")]), contacts

            for t, expected_dx in [(0, 3), (.1, 3), (.29, 3), (.50, 0), (.70, 0), (.99999, 3)]:
                original, contacts = footprint(run, t)
                adjusted, now = footprint(placed, t)
                self.assertEqual(contacts, now)
                np.testing.assert_allclose(adjusted-original, [[expected_dx, 0]] * 2, atol=1e-6)
            # Both ends of the loop meet the planted heel at ground speed.
            dt = 1e-5
            for a,b in [(-dt,0),(0,dt)]:
                heel_speed = (footprint(placed,b)[0][0]-footprint(placed,a)[0][0])/dt
                np.testing.assert_allclose(heel_speed, [-run["cycle_advance_px"], 0], atol=.02)

    def test_side_specific_swing_retains_support_and_separates_recovery_from_delivery(self):
        parts, roles = character(True)
        run = {**config("run"), "landing_reach_px": 2, "rear_kick_px": 2, "flight_tuck_px": 2}
        stance = run["stance_fraction"]
        for side, other, shift in (("right", "left", 0.), ("left", "right", .5)):
            tuned = {**run, "rear_lift_scale": {side: .7}, "release_ease": {side: .8},
                     "prestrike_extend_deg": {side: 8}}
            boot = roles[side+"_boot"]
            heel = [*parts[boot]["landmarks"]["heel"], 1]
            toe = [*parts[boot]["landmarks"]["toe"], 1]
            for u in (-.1, 0., .12, .29, .50, .90, 1.):
                phase = (stance + u*(1-stance) + shift) % 1
                original = sample_locomotion(parts, roles, run, phase)
                edited = sample_locomotion(parts, roles, tuned, phase)
                self.assertEqual(original[1:], edited[1:])
                for role in ("thigh", "shin", "boot"):
                    name = roles[other+"_"+role]
                    self.assertEqual(original[0][name], edited[0][name])
                if u <= 0 or u == 1:
                    for name in original[0]:
                        self.assertAlmostEqual(original[0][name], edited[0][name], places=8)
                    continue
                poses = [pose_transforms(parts, {"angles": a, "offset": offsets["base"]})[boot]
                         for a, offsets, _ in (original, edited)]
                old, new = [transform @ heel for transform in poses]
                np.testing.assert_allclose(poses[1] @ toe-new, poses[0] @ toe-old, atol=1e-8)
                if u <= .5:
                    self.assertGreater(new[1], old[1])
                    if u < .22:
                        self.assertLess(new[0], old[0])
                    else:
                        self.assertAlmostEqual(new[0], old[0])
                else:
                    self.assertGreater(new[0], old[0])
                    self.assertEqual(original[0][roles[side+"_thigh"]], edited[0][roles[side+"_thigh"]])

        for key, invalid in (("rear_lift_scale", 1.1), ("release_ease", -.1), ("prestrike_extend_deg", 91)):
            for bad in ({"left": invalid}, {"outside": 1}, {"right": True}, 1):
                with self.assertRaisesRegex(ValueError, key):
                    validate_locomotion({**run, key: bad})
            with self.assertRaisesRegex(ValueError, key):
                validate_locomotion({**config("walk"), key: {"right": .5}})


if __name__ == "__main__":
    unittest.main()
