import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from spritecut.bake import bake
from spritecut.gait import walk_frames
from spritecut.motion import sample_motion
from spritecut.contact import bend_sole, sole_outline
from spritecut.part_turn import turn_part
from spritecut.arcs import compare
from spritecut.rig import compile_rig, pose_transforms
from spritecut.skinning import skin_surface
from spritecut.views import build_views


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "turnaround"


def walk_rig():
    parts, legs = [], []
    for side, x, sole_x in (("far", 35.5, 41), ("near", 28.5, 32.5)):
        thigh, shin, boot = (f"{side}_{segment}" for segment in ("thigh", "shin", "boot"))
        parts.extend([{"name": thigh, "pivot": [x, 46.5]},
                      {"name": shin, "parent": thigh, "pivot": [x, 52]},
                      {"name": boot, "parent": shin, "pivot": [x, 56.5]},
                      {"name": f"{side}_arm", "pivot": [x, 34]}])
        legs.append({"thigh": thigh, "shin": shin, "boot": boot, "sole": [sole_x, 62], "stance_x": sole_x-2})
    gait = {"frames": 24, "ms": 40, "drop": .2, "bob": .15, "stance_fraction": 2/3,
            "toe_off_deg": 18, "max_extension": .997, "lift": 1.25, "legs": legs,
            "swing_deg": {"near_arm": -18, "far_arm": 18}}
    return {"parts": parts, "clips": {"walk": {"cycle_advance_px": 16, "gait": gait}}}


class SideRigTest(unittest.TestCase):
    def test_swing_offset_ends_at_the_loop_contact(self):
        rig = walk_rig()
        clip = rig["clips"]["walk"]
        first, second = clip["gait"]["legs"]
        parts = {p["name"]: p for p in rig["parts"]}
        before = walk_frames(clip, parts)
        first["swing_offset_keys"] = [[.5, -.7, -.2]]
        after = walk_frames(clip, parts)
        stance = first.get("stance_fraction", clip["gait"].get("stance_fraction", .5))
        for i, (a, b) in enumerate(zip(before, after)):
            self.assertEqual(a["contacts"], b["contacts"])
            ta, tb = pose_transforms(parts, a), pose_transforms(parts, b)
            u = max(0, (i/len(after)-stance)/(1-stance))
            weight = 1-abs(2*u-1)
            for leg in (first, second):
                boot = leg["boot"]
                delta = (tb[boot]-ta[boot]) @ [*leg["sole"], 1]
                expected = weight*np.array([-.7, -.2]) if leg is first else [0, 0]
                np.testing.assert_allclose(delta[:2], expected, atol=1e-8)
        for invalid in ([], [[1, 1, 2]], [[.8, 1, 0], [.5, 0, 0]], [[.5, float("nan"), 0]]):
            first["swing_offset_keys"] = invalid
            with self.assertRaisesRegex(ValueError, "swing_offset_keys"):
                walk_frames(clip, parts)

    def test_per_leg_swing_timing_and_extension(self):
        rig = walk_rig()
        clip = rig["clips"]["walk"]
        parts = {p["name"]: p for p in rig["parts"]}
        first, second = clip["gait"]["legs"]
        motion = {"swing_advance": .2}
        original = walk_frames(clip, parts, motion=motion)
        first.update(swing_advance=.9, max_extension=.93)
        tuned = walk_frames(clip, parts, motion=motion)
        rest = np.array([parts[first[k]]["pivot"] for k in ("thigh", "shin", "boot")])
        length = np.linalg.norm(np.diff(rest, axis=0), axis=1).sum()
        extended, advance = [], []
        for a, b in zip(original, tuned):
            self.assertEqual(a["contacts"], b["contacts"])
            before, after = pose_transforms(parts, a), pose_transforms(parts, b)
            hip = after[first["thigh"]] @ [*rest[0], 1]
            ankle = after[first["boot"]] @ [*rest[2], 1]
            extended.append(np.linalg.norm(ankle-hip)/length)
            for leg in (first, second):
                boot = leg["boot"]
                delta = (after[boot]-before[boot]) @ [*leg["sole"], 1]
                if leg is second or boot in b["contacts"]:
                    np.testing.assert_allclose(delta, 0, atol=1e-8)
                else:
                    advance.append(delta[0])
        self.assertAlmostEqual(max(extended), .93)
        self.assertGreater(max(advance), 1)

    def test_longer_stance_keeps_one_sole_planted(self):
        rig = walk_rig()
        clip = rig["clips"]["walk"]
        gait = clip["gait"]
        gait["stance_fraction"] = .55
        left, right = gait["legs"]
        parts = {p["name"]: p for p in rig["parts"]}
        before = walk_frames(clip, parts)
        left["stance_fraction"] = .60
        after = walk_frames(clip, parts)
        self.assertNotIn(left["boot"], before[14]["contacts"])
        self.assertIn(left["boot"], after[14]["contacts"])
        self.assertNotIn(left["boot"], after[15]["contacts"])
        self.assertEqual([right["boot"] in f["contacts"] for f in before],
                         [right["boot"] in f["contacts"] for f in after])
        step = clip["cycle_advance_px"]/len(after)
        for i in (13, 14):
            tf = pose_transforms(parts, after[i])[left["boot"]]
            x, y, _ = tf @ [*left["sole"], 1]
            self.assertAlmostEqual(x+i*step, left["stance_x"] + clip["cycle_advance_px"]*.60/2)
            self.assertAlmostEqual(y, left["sole"][1])

    def test_terminal_reach_and_individual_swing_pitch(self):
        rig = walk_rig()
        clip = rig["clips"]["walk"]
        parts = {p["name"]: p for p in rig["parts"]}
        first, second = clip["gait"]["legs"]
        first["swing_toe_down_deg"] = 0
        baseline = walk_frames(clip, parts, motion={"swing_toe_down_deg": 14})
        tuned = walk_frames(clip, parts, motion={"swing_toe_down_deg": 14, "prestrike_reach_px": 2})
        no_pitch = walk_frames(clip, parts)
        for j, leg in enumerate((first, second)):
            extra_pitch = []
            reach = []
            for i, (a, b, c) in enumerate(zip(baseline, tuned, no_pitch)):
                sole = [*leg["sole"], 1]
                boot = leg["boot"]
                delta = (pose_transforms(parts, b)[boot] - pose_transforms(parts, a)[boot]) @ sole
                reach.append(delta[0])
                self.assertAlmostEqual(delta[1], 0)
                phase = (i/len(tuned) + j*.5) % 1
                stance = clip["gait"]["stance_fraction"]
                if phase <= stance + .45*(1-stance):
                    self.assertAlmostEqual(delta[0], 0)
                extra_pitch.append(sum(a["angles"][leg[k]]-c["angles"][leg[k]] for k in ("thigh","shin","boot")))
            self.assertGreater(max(reach), 1.8)
            if j == 0:
                np.testing.assert_allclose(extra_pitch, 0, atol=1e-8)
            else:
                self.assertGreater(max(extra_pitch), 10)

    def test_per_leg_lift_and_forward_reach(self):
        rig = walk_rig()
        clip = rig["clips"]["walk"]
        parts = {p["name"]: p for p in rig["parts"]}
        first, second = clip["gait"]["legs"]

        def feet(advance):
            poses = walk_frames(clip, parts, motion={"swing_advance": advance})
            return {leg["boot"]: np.array([(pose_transforms(parts, f)[leg["boot"]] @ [*leg["sole"], 1])[:2]
                                           for f in poses]) for leg in (first, second)}

        original = feet(0)
        first["lift_scale"] = .7
        tuned = feet(.7)
        for j, leg in enumerate((first, second)):
            boot = leg["boot"]
            phase = (np.arange(len(tuned[boot]))/len(tuned[boot]) + j*.5) % 1
            support = clip["gait"]["stance_fraction"]
            np.testing.assert_allclose(tuned[boot][phase <= support], original[boot][phase <= support])
            late = phase > support + .35*(1-support)
            self.assertTrue(np.all(tuned[boot][late, 0] > original[boot][late, 0]))
            ground = leg["sole"][1]
            np.testing.assert_allclose(ground-tuned[boot][:, 1], leg.get("lift_scale", 1)*(ground-original[boot][:, 1]), atol=1e-8)

    def test_pelvis_path_wraps_without_moving_feet(self):
        rig = walk_rig()
        clip = rig["clips"]["walk"]
        clip["cycle_advance_px"] = 4
        parts = {p["name"]: p for p in rig["parts"]}
        before = walk_frames(clip, parts)
        path = [[0, 3], [.6, 3.6]]
        after = walk_frames(clip, parts, motion={"pelvis_path_px": path})
        for i, (a, b) in enumerate(zip(before, after)):
            weight = 1-abs(2*i/len(after)-1)
            np.testing.assert_allclose(b["offset"], [.6*weight, 3+.6*weight])
            self.assertEqual(a["contacts"], b["contacts"])
            tf_a, tf_b = pose_transforms(parts, a), pose_transforms(parts, b)
            for leg in clip["gait"]["legs"]:
                boot = leg["boot"]
                np.testing.assert_allclose(tf_a[boot], tf_b[boot], atol=1e-8)
        for invalid in ([], [[0, 0]], [[0], [1]], [[0, 0], [0, float("nan")]]):
            with self.assertRaisesRegex(ValueError, "pelvis_path_px"):
                walk_frames(clip, parts, motion={"pelvis_path_px": invalid})

    def test_upper_body_path_keeps_leg_transforms(self):
        rig = walk_rig()
        clip = rig["clips"]["walk"]
        parts = {p["name"]: p for p in rig["parts"]}
        pelvis = {"level_hips": True}
        original = walk_frames(clip, parts, motion=pelvis)
        poses = walk_frames(clip, parts, motion={**pelvis, "upper_body_path_px": [[0, 0], [1, .5]]})
        legs = {leg[k] for leg in clip["gait"]["legs"] for k in ("thigh", "shin", "boot")}
        thigh = clip["gait"]["legs"][0]["thigh"]
        mesh = skin_surface({thigh: Image.new("RGBA", (4, 4), "white")}, parts,
                            {"parts": [thigh], "bands_y": [[1, 3]]})
        for i, (old, new) in enumerate(zip(original, poses)):
            a, b = pose_transforms(parts, old), pose_transforms(parts, new)
            weight = 1-abs(2*i/len(poses)-1)
            np.testing.assert_allclose(b[None][:2, 2], [weight, .5*weight])
            self.assertEqual(old["contacts"], new["contacts"])
            for name in legs:
                np.testing.assert_array_equal(a[name], b[name])
            np.testing.assert_array_equal(mesh.pose(a), mesh.pose(b, new["root_translations"]))
            for name in parts.keys()-legs:
                np.testing.assert_allclose(b[name]-a[name], b[None]-a[None], atol=1e-12)

    def test_swing_pitch_and_pelvis_timing(self):
        rig = walk_rig()
        clip = rig["clips"]["walk"]
        parts = {p["name"]: p for p in rig["parts"]}
        # Keep the targets within reach so the authored pelvis curve is measurable.
        clip["gait"].update(drop=3, bob=.5)
        clip["cycle_advance_px"] = 4
        base = walk_frames(clip, parts)
        tuned = walk_frames(clip, parts, motion={"swing_toe_down_deg": 15, "pelvis_bob_delay": 2/24})
        self.assertEqual([f["contacts"] for f in tuned], [f["contacts"] for f in base])
        for i, frame in enumerate(tuned):
            self.assertAlmostEqual(frame["offset"][1], base[i-2]["offset"][1])
        for leg in clip["gait"]["legs"]:
            chain = [leg[k] for k in ("thigh", "shin", "boot")]
            delta = [sum(b["angles"][n]-a["angles"][n] for n in chain) for a, b in zip(base, tuned)]
            self.assertGreater(max(delta), 14)
            for d, frame in zip(delta, tuned):
                if leg["boot"] in frame["contacts"]:
                    self.assertAlmostEqual(d, 0)

    def test_leveled_hips_preserve_chain_lengths_and_ground_contact(self):
        rig = walk_rig()
        parts = {p["name"]: p for p in rig["parts"]}
        parts["near_thigh"]["pivot"][1] += .6
        clip = rig["clips"]["walk"]
        frames = walk_frames(clip, parts, motion={"level_hips": True})
        for frame in frames:
            tf = pose_transforms(parts, frame)
            hips = []
            for leg in clip["gait"]["legs"]:
                names = [leg[k] for k in ("thigh", "shin", "boot")]
                rest = np.array([parts[n]["pivot"] for n in names])
                posed = np.array([(tf[n] @ [*point, 1])[:2] for n, point in zip(names, rest)])
                np.testing.assert_allclose(np.linalg.norm(np.diff(posed, axis=0), axis=1),
                                           np.linalg.norm(np.diff(rest, axis=0), axis=1))
                hips.append(posed[0,1])
                if names[-1] in frame["contacts"]:
                    self.assertAlmostEqual((tf[names[-1]] @ [*leg["sole"], 1])[1], leg["sole"][1])
            self.assertAlmostEqual(*hips)

    def test_upward_skin_keeps_rest_pixels_and_blends_along_parent_chain(self):
        cloth = Image.new("RGBA", (5, 11))
        cloth.paste((60, 20, 90, 145), (1, 1, 3, 10))
        cloth.putpixel((3, 2), (13, 22, 33, 255))
        parts = {"waist": {"parent": "hips"}, "chest": {"parent": "waist"}}
        images = {"waist": cloth, "chest": Image.new("RGBA", cloth.size)}
        skin = {"parts": list(parts), "bands_y": [[6, 8], [2, 4]], "direction_y": "up",
                "spacing": 1}
        mesh = skin_surface(images, parts, skin)
        self.assertEqual(mesh.image.tobytes(), cloth.tobytes())
        self.assertEqual(mesh.bones, ["hips", "waist", "chest"])
        for y, weights in [(9, [1, 0, 0]), (7, [.5, .5, 0]), (5, [0, 1, 0]),
                           (3, [0, .5, .5]), (1, [0, 0, 1])]:
            row = mesh.weights[mesh.vertices[:, 1] == y]
            self.assertGreater(len(row), 0)
            self.assertTrue(np.allclose(row, weights))
        a, b, c = mesh.vertices[mesh.triangles].transpose(1, 0, 2)
        self.assertTrue(np.all(np.linalg.det(np.stack([b-a, c-a], axis=1)) > 0))
        with self.assertRaisesRegex(ValueError, "follow the chain"):
            skin_surface(images, parts, {**skin, "bands_y": [[2, 4], [6, 8]]})
        with self.assertRaisesRegex(ValueError, "direction_y"):
            skin_surface(images, parts, {**skin, "direction_y": "left"})

    def test_forefoot_contact_and_skin_use_same_hinge(self):
        shoe = Image.new("RGBA", (12, 8), "white")
        joint = {"name": "toe", "pivot": [6, 7], "blend_px": 2}
        parts = {"boot": {"pivot": [2, 4]}, "toe": {"pivot": [6, 7], "parent": "boot"}}
        skin = {"parts": ["boot"], "bands_y": [[0, 2]], "forefoot": joint}
        surface = skin_surface({"boot": shoe}, parts, skin)
        transforms = pose_transforms(parts, {"angles": {"boot": 24, "toe": -24}, "offset": [.7, 1]})
        sole = surface.vertices[:,1] == 8
        expected = bend_sole(surface.vertices[sole], joint, np.deg2rad(-24))
        boot = transforms["boot"]
        posed = surface.pose(transforms)[sole]
        np.testing.assert_allclose(posed, expected @ boot[:2,:2].T + boot[:2,2])
        tip = surface.vertices[sole,0] >= 7
        self.assertLess(np.ptp(posed[tip,1]), 1e-10)
        self.assertGreater(posed[tip,1].min() - posed[0,1], 2)

    def test_painted_sole_follows_visible_lower_edge(self):
        boot = Image.new("RGBA", (5, 6))
        boot.putpixel((1, 3), (30, 20, 20, 255))
        boot.putpixel((1, 4), (30, 20, 20, 160))
        boot.putpixel((1, 5), (30, 20, 20, 12))
        boot.putpixel((3, 3), (30, 20, 20, 255))
        boot.putpixel((4, 4), (30, 20, 20, 4))
        np.testing.assert_allclose(sole_outline(boot, [0, 0], 2, min_alpha=96), [[1.5, 5], [3.5, 4]])
        np.testing.assert_allclose(sole_outline(boot, [0, 0], 2), [[1.5, 4], [3.5, 4], [4.5, 5]])

    def test_two_view_turn_keeps_attachment_and_registers_reference_ankle(self):
        base = Image.new("RGBA", (16, 8))
        base.paste("#ba683d", (2, 1, 10, 7))
        front = Image.new("RGBA", base.size)
        front.paste("#c49051", (9, 1, 13, 7))
        settings = {"reference_rect": [8, 0, 14, 8], "reference_pivot": [10, 2],
                    "blend_rows": [2.5, 5.5], "toward": .5}
        result = np.asarray(turn_part(base, front, [3, 2], settings))
        np.testing.assert_array_equal(result[:3], np.asarray(base)[:3])
        np.testing.assert_array_equal(np.flatnonzero(result[6,:,3]), np.arange(2, 8))
        unchanged = turn_part(base, front, [3, 2], {**settings, "toward": 0})
        np.testing.assert_array_equal(np.asarray(base), np.asarray(unchanged))
        aligned = turn_part(base, front, [3, 2], {**settings, "toward": 1})
        np.testing.assert_array_equal(np.asarray(aligned)[6,2:6], np.asarray(front)[6,9:13])

    def test_key_motion_eases_and_preserves_event_timing(self):
        motion = {"keys": [{"set": {"arm": 0}, "ms": 40, "tween": 1, "ease": "in",
                            "tween_ms": 40, "event": "plant"}, {"ms": 40, "set": {"arm": 20}}]}
        poses = sample_motion(motion, {"arm"}, direction="front_right", yaw=45)
        self.assertEqual([env["arm"] for env, _, _ in poses], [0, 5, 20])
        self.assertEqual([(ms, events) for _, ms, events in poses], [(40, ["plant"]), (40, []), (40, [])])
        with self.assertRaisesRegex(ValueError, "unknown channel"):
            sample_motion({"channels": {"shin": 0}}, {"arm"}, direction="front_right", yaw=45)

    @unittest.skipUnless((EXAMPLE/"recipe.json").is_file(), "local robot artwork")
    def test_robot_motion_comparison(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            views = build_views(EXAMPLE/"recipe.json", root/"view", prepare=True, only="front_right")
            walk = EXAMPLE/"walk"
            motion = json.loads((walk/"motion.json").read_text())
            motion["clips"]["walk"]["angles"]["events"] = {"12": "heel"}
            spec = root/"motion.json"
            spec.write_text(json.dumps(motion))
            out = root/"comparison"
            compare(views, walk/"rig.json", spec, out)
            reports = [json.loads((out/side/"compiled/gait-review.json").read_text())["walk"]
                       for side in ("before", "after")]
            a, b = reports
            self.assertEqual(a["frame_ms"], b["frame_ms"])
            self.assertEqual(a["cycle_advance_px"], b["cycle_advance_px"])
            self.assertEqual(set(b["tracks"]), set(motion["tracks"]))
            self.assertLess(max(b["max_planted_sole_drift_px"].values()), .02)
            for side in ("near", "far"):
                hand = side+"_hand"
                self.assertGreater(np.ptp(b["tracks"][hand], axis=0)[0], np.ptp(a["tracks"][hand], axis=0)[0])
                foot = side+"_foot"
                self.assertLess(np.min(b["tracks"][foot], axis=0)[0], np.min(a["tracks"][foot], axis=0)[0])
                self.assertLess(max(b["knee_flex_deg"][side+"_boot"]), 65)
            with Image.open(out/"walk.gif") as preview:
                self.assertEqual(preview.n_frames, 24)
            frames = json.loads((out/"after/baked/clips.json").read_text())["clips"]["walk"]["frames"]
            self.assertEqual(frames[12]["events"], ["heel"])
            self.assertTrue((out/"arcs.png").is_file())

    def test_shared_strip_blends_across_part_boundary(self):
        thigh = Image.new("RGBA", (6, 10))
        shin = thigh.copy()
        thigh.paste("#964020", (1, 0, 5, 5))
        shin.paste("#206080", (1, 5, 5, 10))
        mesh = skin_surface(
            {"thigh": thigh, "shin": shin}, {"thigh": {}, "shin": {"parent": "thigh"}},
            {"parts": ["thigh", "shin"], "bands_y": [[0, 2], [3, 7]], "spacing": 1},
        )
        matrices = {name: np.eye(3) for name in mesh.bones}
        np.testing.assert_allclose(mesh.pose(matrices), mesh.vertices)
        np.testing.assert_allclose(mesh.weights.sum(axis=1), 1)
        matrices["shin"][0, 2] = 4
        posed = mesh.pose(matrices)
        for y, expected_shift in ((3, 0), (5, 2), (7, 4)):
            row = mesh.vertices[:, 1] == y
            self.assertTrue(row.any())
            np.testing.assert_allclose(posed[row, 0] - mesh.vertices[row, 0], expected_shift)
        self.assertEqual(mesh.image.getpixel((2, 4)), thigh.getpixel((2, 4)))
        self.assertEqual(mesh.image.getpixel((2, 5)), shin.getpixel((2, 5)))

    @unittest.skipUnless((EXAMPLE/"recipe.json").is_file(), "local robot artwork")
    def test_planted_walk_across_wrap(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            views = build_views(EXAMPLE/"recipe.json", root/"view", prepare=True, only="front_right")
            recipe = compile_rig(views, EXAMPLE/"walk"/"rig.json", root/"rig")
            result = json.loads(recipe.read_text())
            clip = result["clips"]["walk"]
            frames = clip["frames"]
            self.assertEqual(len(frames), 24)
            self.assertEqual(sum(f["ms"] for f in frames), 960)
            self.assertEqual(frames[6]["contacts"], ["far_boot"])
            self.assertEqual(frames[18]["contacts"], ["near_boot"])
            self.assertEqual(set(frames[0]["contacts"]), {"near_boot", "far_boot"})
            rig = json.loads((EXAMPLE/"walk"/"rig.json").read_text())
            gait = rig["clips"]["walk"]["gait"]
            parts = {p["name"]: p for p in rig["parts"]}
            poses = walk_frames(rig["clips"]["walk"], parts)
            posed = np.asarray([f["vertices"] for f in frames])
            triangles = np.asarray(result["triangles"])
            uv = np.asarray(result["uv"])
            # A folded material triangle changes its winding in screen space.
            a, b, c = posed[:,triangles].transpose(2,0,1,3)
            ab, ac = b-a, c-a
            self.assertGreater((ab[:,:,0]*ac[:,:,1]-ab[:,:,1]*ac[:,:,0]).min(), 0)
            for side, sign in (("far", 1), ("near", -1)):
                arm = side+"_arm"
                self.assertGreater(sign*(poses[0]["angles"][arm]-poses[12]["angles"][arm]), 20)
                # Rest leg is straight. A positive or negative wrapped angle has the same flexion.
                flex = np.abs([(f["angles"][side+"_shin"]+180)%360-180 for f in poses])
                support = [side+"_boot" in f["contacts"] for f in poses]
                self.assertLess(flex[support].max(), 45)
                self.assertLess(flex.max(), 70)
            for slot, leg in enumerate(gait["legs"], 1):
                # Sample the actual baked mesh at the toe, including non-integer UVs.
                toe = np.array(leg["sole"]) + [slot*64, 0]
                for tri in triangles:
                    a, b, c = uv[tri]
                    st = np.linalg.solve(np.array([b-a, c-a]).T, toe-a)
                    weights = np.array([1-st.sum(), *st])
                    if weights.min() >= -1e-9:
                        break
                else:
                    self.fail("Toe must lie on the painted leg mesh")
                points = weights @ posed[:,tri]
                anchor = None
                for i, frame in enumerate(frames*2):
                    if leg["boot"] not in frame["contacts"]:
                        anchor = None
                        continue
                    world = points[i%len(frames)] + [clip["cycle_advance_px"]*i/len(frames), 0]
                    if anchor is None:
                        anchor = world
                    np.testing.assert_allclose(world, anchor, atol=1e-8)

    @unittest.skipUnless((EXAMPLE/"recipe.json").is_file(), "local robot artwork")
    def test_single_direction_arm_and_stationary_feet(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = json.loads((EXAMPLE/"recipe.json").read_text())
            for entry in data["views"]:
                entry["image"] = str(EXAMPLE/entry["image"]) if entry["direction"] == "front_right" else "absent.png"
            inputs = root/"input.json"
            inputs.write_text(json.dumps(data))
            views = build_views(inputs, root/"view", prepare=True, only="front_right")
            manifest = json.loads(views.read_text())
            self.assertEqual(manifest["reference"], "front_right")
            self.assertEqual([v["direction"] for v in manifest["views"]], ["front_right"])
            # A five-view bundle may have another registration reference first.
            manifest["views"].insert(0, {"direction": "front", "file": "absent.png"})
            manifest["reference"] = "front"
            views.write_text(json.dumps(manifest))
            rig = json.loads((EXAMPLE/"side-rig.json").read_text())
            del rig["direction"]
            rig["underpaint"] = str(EXAMPLE/rig["underpaint"])
            rig["parts"][0]["mask"] = str(EXAMPLE/rig["parts"][0]["mask"])
            spec = root/"rig.json"
            spec.write_text(json.dumps(rig))
            recipe = compile_rig(views, spec, root/"rig")
            clips = json.loads(bake(recipe, root/"clip").read_text())
            self.assertEqual(clips["pivot"], manifest["pivot"])
            clip = clips["clips"]["arm-lift"]
            self.assertTrue(all(f["contacts"] == ["left_foot", "right_foot"] for f in clip["frames"]))
            self.assertEqual(sum(f["ms"] for f in clip["frames"]), 920)
            with Image.open(root/"clip"/clip["maps"]["color"]) as img:
                sheet = np.array(img)
            with Image.open(views.parent/"front_right.png") as img:
                source = np.array(img)
            frames = np.split(sheet, len(clip["frames"]), axis=1)
            np.testing.assert_array_equal(source[:, :, 3]>=24, frames[0][:, :, 3]>0)
            np.testing.assert_array_equal(frames[0], frames[-1])
            self.assertFalse(np.array_equal(frames[0], frames[3]))
            for frame in frames:
                np.testing.assert_array_equal(frame[50:], frames[0][50:])
            rig["parts"].append({**rig["parts"][0], "name": "overlap"})
            spec.write_text(json.dumps(rig))
            with self.assertRaisesRegex(ValueError, "masks overlap"):
                compile_rig(views, spec, root/"bad")
            self.assertFalse((root/"bad").exists())
