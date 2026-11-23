import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from spritecut.animate import compile_character, swing_angle
from spritecut.bake import bake
from spritecut.review.gait import gait_review
from spritecut.parts import split_parts
from spritecut.parts_repair import repair_parts


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def fixture(root, boot_width=1):
    size = (16, 16)
    rest = Image.new("RGBA", size)
    hierarchy = []
    specs = {}

    def part(name, parent, pixels, pivot, order, landmarks=None):
        hierarchy.append({"id": name, **({"parent": parent} if parent else {})})
        mask = Image.new("L", size)
        for xy in pixels:
            mask.putpixel(xy, 255)
            rest.putpixel(xy, (255, 32, 70, 128 if xy == (6, 7) else 255))
        mask.save(root / f"{name}.png")
        specs[name] = {"mask": f"{name}.png", "pivot": pivot, "order": order,
                       "landmarks": landmarks or {}}

    part("pelvis", None, [(8, 10)], [8, 10], 40)
    part("chest", "pelvis", [(8, 5), (8, 6), (8, 7), (8, 8)], [8, 9], 50)
    part("head", "chest", [(8, 2), (8, 3)], [8, 4], 51)
    for side, x in (("right", 6), ("left", 12)):
        part(f"{side}_upper_arm", "chest", [(x, 4), (x, 5)], [x+.5, 4.5], 20)
        part(f"{side}_forearm", f"{side}_upper_arm", [(x, 6), (x, 7)], [x+.5, 6.5], 21)
        part(f"{side}_hand", f"{side}_forearm", [(x, 8)], [x+.5, 8.5], 22,
             {"fingertip": [x+.5, 9]})
        part(f"{side}_thigh", "pelvis", [(x, 10)], [x+.5, 10], 23)
        part(f"{side}_shin", f"{side}_thigh", [(x, 12)], [x+.5, 12], 24)
        part(f"{side}_boot", f"{side}_shin", [(x+i, 14) for i in range(boot_width)], [x+.5, 13.5], 25,
             {"heel": [x, 15], "toe": [x+boot_width, 15]})
    rest.save(root/"cell.png")
    source = {"version": 1, "cell": size, "pivot": [8, 15],
              "views": [{"direction": "front_right", "file": "cell.png"}]}
    write_json(root/"views.json", source)
    split = split_parts(write_json(root/"parts.json", {"version": 1, "pivot": [8, 15], "parts": hierarchy,
                        "views": {"front_right": {"image": "cell.png", "parts": specs}}}), root/"split")
    repair = Image.new("RGBA", size)
    repair.putpixel((6, 7), (16, 130, 201, 255))
    repair.save(root/"repair.png")
    repairs = {"version": 1, "views": {"front_right": {"chest": {"image": "repair.png", "paint_order": 3}}}}
    repair_parts(split, write_json(root/"repairs.json", repairs), root/"repaired")
    Image.new("RGBA", size, (255, 128, 128, 255)).save(root/"normals.png")
    character = {"version": 1, "direction": "front_right", "views": "views.json", "parts": "repaired/index.json",
                 "materials": {"front_right": {"normal": "normals.png", "underpaint": {"chest": {"emissive": "repair.png"}}}}}
    return write_json(root/"character.json", character)


class ArmSwingTest(unittest.TestCase):
    def test_in_place_pose_lock_allows_ground_compression_and_separate_world_motion(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            frames = [{"ms": 40, "contacts": ["left_boot"], "translations": {"pelvis": [0, 2]}},
                      {"ms": 60, "contacts": [], "angles": {"pelvis": 10, "left_thigh": -45}}]
            motion = {"version": 1, "clip": "jump", "poses": frames, "pelvis_lock": "airborne"}
            world = write_json(root/"root.json", {"version": 1, "unit": "pixels", "sample_time": "frame start",
                "advance_px": 3, "samples": [{"ms": 40, "x_px": 0}, {"ms": 60, "x_px": 3}]})
            def compile_into(name):
                return compile_character(character, write_json(root/"motion.json", motion),
                                         root/name, root_motion=world, top_padding=4)
            recipe = compile_into("valid")
            track = json.loads((recipe.parent/"tracks.json").read_text())["frames"][1]
            np.testing.assert_allclose(track["points"]["pelvis"], [8, 14])
            self.assertEqual(track["root_x_px"], 3)
            for delta in ([1, 0], [0, -3]):
                frames[1]["translations"] = {"pelvis": delta}
                with self.assertRaisesRegex(ValueError, "pose 1: pelvis_lock"):
                    compile_into("bad")
                self.assertFalse((root/"bad").exists())
            del frames[1]["translations"]
            motion["pelvis_lock"] = "always"
            with self.assertRaisesRegex(ValueError, "pose 0: pelvis_lock"):
                compile_into("bad")
            del frames[0]["translations"]
            compile_into("fixed")

    def test_attachment_follows_hand_and_keeps_its_materials_behind_the_grip(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            bundle = json.loads(character.read_text())
            blade = Image.new("RGBA", (16, 16))
            for x in range(6, 10):
                blade.putpixel((x, 8), (0, 200, 40, 128 if x == 9 else 255))
            blade.save(root/"blade.png")
            bundle["attachments"] = [{"id": "blade", "parent": "right_hand", "pivot": [6.5, 8.5],
                                      "order": 21, "color": "blade.png", "emissive": "blade.png",
                                      "normal": "normals.png"}]
            bundle["tracks"] = {"tip": {"part": "blade", "point": [9.5, 8.5]}}
            poses = [{"ms": 40, "contacts": []},
                     {"ms": 80, "contacts": [], "angles": {"blade": -90},
                      "translations": {"right_hand": [-2, 2]}}]
            motion = write_json(root/"motion.json", {"version": 1, "clip": "sweep", "poses": poses})
            recipe = compile_character(write_json(character, bundle), motion, root/"compiled")
            frames = json.loads((recipe.parent/"tracks.json").read_text())["frames"]
            np.testing.assert_allclose(frames[1]["points"]["tip"], [4.5, 7.5])
            sheets = bake(recipe, root/"sheets").parent
            for name in ("color", "normal", "emissive"):
                with Image.open(sheets/f"sweep_{name}.png") as sheet:
                    self.assertEqual(sheet.getpixel((9, 8))[3], 128)
                    self.assertEqual(sheet.getpixel((20, 7))[3], 128)
                    if name == "normal":
                        self.assertGreater(sheet.getpixel((20, 7))[1], 250)
                    elif name == "emissive":
                        self.assertEqual(sheet.getpixel((6, 8))[3], 0)
                    else:
                        self.assertEqual(sheet.getpixel((6, 8)), (255, 32, 70, 255))
            for invalid in ({"parent": "missing"}, {"id": "head"}, {"pivot": [17, 0]}):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    bad = {**bundle, "attachments": [{**bundle["attachments"][0], **invalid}]}
                    compile_character(write_json(character, bad), motion, root/"invalid")

    def test_step_targets_keep_the_support_sole_and_place_the_landing(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root, boot_width=2)
            bundle = json.loads(character.read_text())
            bundle["tracks"] = {f"{side}_toe": {"part": f"{side}_boot", "point": [x + 2, 15]}
                                for side, x in (("right", 6), ("left", 12))}
            write_json(character, bundle)
            both = ["right_boot", "left_boot"]
            rest = {"ms": 80, "contacts": both}
            support = {"offset_px": [0, 0]}
            lift = {"ms": 50, "contacts": ["right_boot"], "angles": {"pelvis": 6, "left_upper_arm": -60},
                    "translations": {"pelvis": [0, 1.1]}, "sole_targets": {
                        "right": support, "left": {"offset_px": [1, -1], "angle_deg": -20}}}
            land = {"ms": 180, "contacts": both, "translations": {"pelvis": [.5, 1]},
                    "sole_targets": {"right": support, "left": {"offset_px": [2, 0]}}}
            poses = [rest, lift, land, rest]
            motion = write_json(root/"motion.json", {"version": 1, "clip": "step", "poses": poses})
            recipe = compile_character(character, motion, root/"compiled")
            samples = json.loads((recipe.parent/"tracks.json").read_text())["frames"]
            for sample in samples:
                np.testing.assert_allclose(sample["points"]["right_foot"], [6, 15], atol=1e-8)
                np.testing.assert_allclose(sample["points"]["right_toe"], [8, 15], atol=1e-8)
            heel, toe = (np.array(samples[1]["points"][k]) for k in ("left_foot", "left_toe"))
            np.testing.assert_allclose((heel + toe) / 2, [14, 14])
            dx, dy = toe - heel
            self.assertAlmostEqual(np.degrees(np.arctan2(dy, dx)), -20)
            self.assertEqual(samples[1]["angles"]["left_upper_arm"], -60)
            np.testing.assert_allclose(samples[2]["points"]["left_foot"], [14, 15])
            self.assertEqual(samples[-1]["points"], samples[0]["points"])
            baked = json.loads(bake(recipe, root/"sheets").read_text())["clips"]["step"]
            self.assertEqual([(f["contacts"], f["ms"]) for f in baked["frames"]],
                             [(f["contacts"], f["ms"]) for f in poses])
            self.assertEqual(baked["cycle_advance_px"], 0)

    def test_invalid_sole_target_does_not_publish_a_clip(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            for target, extra, message in [
                ({"offset_px": [float("nan"), 0]}, {}, "finite"),
                ({"offset_px": [40, 0]}, {}, "unreachable"),
                ({"offset_px": [0, 0]}, {"angles": {"left_shin": 12}}, "already controls"),
            ]:
                pose = {"ms": 80, "contacts": [], "sole_targets": {"left": target}, **extra}
                motion = write_json(root/"motion.json", {"version": 1, "clip": "step", "poses": [pose]})
                with self.subTest(target=target, extra=extra), self.assertRaisesRegex(ValueError, message):
                    compile_character(character, motion, root/"invalid")
                self.assertFalse((root/"invalid").exists())

    def test_signed_root_motion_survives_bake_without_shifting_cell_pixels(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            durations = [20, 30, 50, 20]
            poses = [{"ms": ms, "contacts": ["left_boot"]} for ms in durations]
            motion = write_json(root/"motion.json", {"version": 1, "clip": "dash", "poses": poses})
            for distance in (-12.5, 12.5):
                xs = [0, 0, distance * .8, distance]
                data = {"version": 1, "unit": "pixels", "sample_time": "frame start", "advance_px": distance,
                        "samples": [{"ms": ms, "x_px": x} for ms, x in zip(durations, xs)]}
                path = write_json(root/"root_motion.json", data)
                recipe = compile_character(character, motion, root/str(distance), root_motion=path)
                tracks = json.loads((recipe.parent/"tracks.json").read_text())
                baked = json.loads(bake(recipe, recipe.parent/"sheets").read_text())["clips"]["dash"]
                for clip in (tracks, baked):
                    self.assertEqual(clip["cycle_advance_px"], distance)
                    self.assertEqual([f["root_x_px"] for f in clip["frames"]], xs)
                self.assertTrue(all(f["points"] == tracks["frames"][0]["points"] for f in tracks["frames"]))
                with Image.open(recipe.parent/"sheets/dash_color.png") as sheet:
                    self.assertEqual(sheet.crop((0,0,16,16)).tobytes(), sheet.crop((48,0,64,16)).tobytes())
            data["samples"][1]["ms"] += 1
            with self.assertRaisesRegex(ValueError, "durations"):
                compile_character(character, motion, root/"invalid", root_motion=write_json(path, data))
            data["samples"][1]["ms"] -= 1
            data["advance_px"] *= -1
            with self.assertRaisesRegex(ValueError, "signed advance"):
                compile_character(character, motion, root/"invalid", root_motion=write_json(path, data))
            self.assertFalse((root/"invalid").exists())

    def test_constant_advance_on_timed_poses(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            poses = [{"ms": ms, "contacts": ["right_boot"]} for ms in (30, 20, 50)]
            motion = {"version": 1, "clip": "step", "loop": True, "poses": poses, "cycle_advance_px": -12.5}
            path = write_json(root/"motion.json", motion)
            recipe = compile_character(character, path, root/"compiled")
            tracks = json.loads((recipe.parent/"tracks.json").read_text())
            clip = json.loads(bake(recipe, root/"sheets").read_text())["clips"]["step"]
            self.assertEqual([s["phase"] for s in tracks["frames"]], [0, .3, .5])
            for record in (tracks, clip):
                self.assertEqual(record["cycle_advance_px"], -12.5)
                self.assertTrue(all("root_x_px" not in frame for frame in record["frames"]))
            root_file = write_json(root/"root.json", {"version": 1, "unit": "pixels",
                "sample_time": "frame start", "advance_px": 3, "samples": [
                    {"ms": p["ms"], "x_px": x} for p, x in zip(poses, (0, 1, 3))]})
            with self.assertRaisesRegex(ValueError, "differs"):
                compile_character(character, path, root/"invalid", root_motion=root_file)
            for value in (True, "12", float("nan")):
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, "finite pixel distance"):
                    compile_character(character, write_json(path, {**motion, "cycle_advance_px": value}), root/"invalid")

    def test_jump_padding_preserves_rest_art_and_exposes_airborne_pixels(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            motion = write_json(root/"jump.json", {"version": 1, "clip": "jump", "poses": [
                {"ms": 40, "contacts": ["left_boot", "right_boot"]},
                {"ms": 80, "contacts": [], "translations": {"pelvis": [0, -6]}}]})
            recipe = compile_character(character, motion, root/"compiled", top_padding=6)
            tracks = json.loads((recipe.parent/"tracks.json").read_text())
            self.assertEqual(tracks["landmarks"]["pelvis"]["point"], [8, 10])
            self.assertEqual([f["points"]["pelvis"] for f in tracks["frames"]], [[8, 16], [8, 10]])
            meta = json.loads(bake(recipe, root/"sheets").read_text())
            self.assertEqual((meta["cell"], meta["pivot"]), ([16, 22], [8, 21]))
            for path in meta["clips"]["jump"]["maps"].values():
                with Image.open(root/"sheets"/path) as im:
                    self.assertEqual(im.crop((0, 6, 16, 22)).tobytes(), im.crop((16, 0, 32, 16)).tobytes())
            with Image.open(root/"sheets/jump_color.png") as im:
                self.assertEqual(im.getpixel((24, 2))[3], 255)
            with self.assertRaisesRegex(ValueError, "padding"):
                compile_character(character, motion, root/"invalid", top_padding=-1)

    def test_pitch_projects_pixels_children_and_raised_landmarks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            bundle = json.loads(character.read_text())
            bundle["tracks"] = {"forehead": {"part": "head", "point": [8.5, 2.5]}}
            write_json(character, bundle)
            relief = Image.new("L", (16, 16))
            relief.putpixel((8, 2), 255)
            relief.save(root/"depth.png")
            contacts = ["right_boot", "left_boot"]
            rest = {"ms": 40, "contacts": contacts}
            motion = {"version": 1, "clip": "bow", "poses": [rest, rest, rest]}
            original = compile_character(character, write_json(root/"pose.json", motion), root/"flat")
            flat = bake(original, root/"old-sheets")
            motion["depth_motion"] = {"frames": [{}, {"chest": [60, 0]}, {}],
                                      "surfaces": {"head": {"map": "depth.png", "range_px": 2}}}
            recipe = compile_character(character, write_json(root/"pose.json", motion), root/"spatial")
            baked = bake(recipe, root/"new-sheets")
            samples = json.loads((recipe.parent/"tracks.json").read_text())["frames"]
            self.assertEqual(samples[0]["points"], samples[-1]["points"])
            p = samples[1]["points"]
            np.testing.assert_allclose(p["head"], [8, 9-5*.5])
            np.testing.assert_allclose(p["forehead"], [8.5, 9-6.5*.5+2*np.sin(np.pi/3)])
            self.assertEqual(p["right_foot"], samples[0]["points"]["right_foot"])
            for name in ("color", "normal", "emissive"):
                with Image.open(baked.parent/f"bow_{name}.png") as new, Image.open(flat.parent/f"bow_{name}.png") as old:
                    for x in (0, 32):
                        box = (x,0,x+16,16)
                        self.assertEqual(new.crop(box).tobytes(),old.crop(box).tobytes())
            motion["depth_motion"]["frames"].pop()
            with self.assertRaisesRegex(ValueError, "frame count"):
                compile_character(character, write_json(root/"pose.json", motion), root/"invalid")

    def test_depth_yaw_combines_with_periodic_driver(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            motion = {"version": 1, "clip": "turn", "frames": 2, "ms": 50,
                      "idle": {"chest_bob_px": 0},
                      "depth_motion": {"frames": [{}, {"chest": [0, 60]}]}}
            recipe = compile_character(character, write_json(root/"motion.json", motion), root/"compiled")
            tracks = json.loads((recipe.parent/"tracks.json").read_text())["frames"]
            x,y = tracks[0]["points"]["left_elbow"]
            np.testing.assert_allclose(tracks[1]["points"]["left_elbow"], [8+(x-8)*.5,y])
            del motion["idle"]
            standalone = compile_character(character, write_json(root/"motion.json", motion), root/"depth-only")
            alone = json.loads((standalone.parent/"tracks.json").read_text())["frames"]
            self.assertEqual(alone[1]["points"], tracks[1]["points"])
            motion["depth_motion"]["frames"][1] = {"hat": [0, 60]}
            with self.assertRaisesRegex(ValueError, "registered parts"):
                compile_character(character, write_json(root/"motion.json", motion), root/"invalid")

    def test_registered_poses_preserve_timing_contacts_and_materials(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            grounded = ["left_boot", "right_boot"]
            poses = [{"ms": 60, "contacts": grounded},
                     {"ms": 250, "angles": {"right_upper_arm": 80},
                      "translations": {"pelvis": [0, 1]}, "contacts": ["left_shin"]},
                     {"ms": 90, "contacts": grounded}]
            motion = {"version": 1, "clip": "greet", "poses": poses}
            path = write_json(root/"motion.json", motion)
            recipe = compile_character(character, path, root/"compiled")
            tracks = json.loads((recipe.parent/"tracks.json").read_text())["frames"]
            self.assertEqual(tracks[0]["points"], tracks[2]["points"])
            self.assertEqual(tracks[1]["points"]["pelvis"], [8, 11])
            self.assertNotEqual(tracks[0]["points"]["right_hand"], tracks[1]["points"]["right_hand"])
            clip = json.loads(bake(recipe, root/"sheets").read_text())["clips"]["greet"]
            self.assertFalse(clip["loop"])
            self.assertEqual(clip["cycle_advance_px"], 0)
            self.assertEqual([(f["ms"], f["contacts"]) for f in clip["frames"]],
                             [(f["ms"], f["contacts"]) for f in poses])
            self.assertEqual(set(clip["maps"]), {"color", "emissive", "normal"})
            poses[1]["contacts"] = ["unknown"]
            with self.assertRaisesRegex(ValueError, "contacts"):
                compile_character(character, write_json(path, motion), root/"invalid")
            self.assertFalse((root/"invalid").exists())

    def test_rooted_breath_can_lean_without_moving_feet(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            motion = {"version": 1, "clip": "pant", "frames": 8, "ms": 60,
                      "idle": {"chest_deg": 4}, "torso_lean_deg": 14, "head_lean_follow": .5}
            recipe = compile_character(character, write_json(root/"motion.json", motion), root/"compiled")
            frames = json.loads((recipe.parent/"tracks.json").read_text())["frames"]
            self.assertEqual([frames[i]["angles"]["chest"] for i in (2, 6)], [18, 10])
            for frame in frames:
                self.assertEqual(frame["angles"]["head"], -7)
                self.assertEqual(frame["contacts"], ["right_boot", "left_boot"])
                for name in ("pelvis", "left_foot", "right_foot"):
                    self.assertEqual(frame["points"][name], frames[0]["points"][name])

    def test_gait_review_of_generated_character(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            for version, height in (("v001", 0), ("v002", 2)):
                folder = root/version
                folder.mkdir()
                motion = {"version": 1, "clip": "run", "frames": 16, "ms": 30,
                          "locomotion": {"kind": "run", "stance_fraction": .25, "cycle_advance_px": 2,
                                         "lift_px": .8, "flight_height_px": height}}
                write_json(folder/"revision.json", {"id": version, "motion": "motion.json",
                           "character": "../character.json", "sheets": "sheets/clips.json"})
                compiled = compile_character(character, write_json(folder/"motion.json", motion), folder/"compiled")
                bake(compiled, folder/"sheets")
            report = json.loads(gait_review(root/"v001", root/"v002", root/"review", "run", thigh="left").read_text())
            self.assertEqual(report["before"]["flight_frames"], report["after"]["flight_frames"])
            self.assertGreater(max(report["after"]["silhouette_clear_rows_in_flight"]),
                               max(report["before"]["silhouette_clear_rows_in_flight"]))
            self.assertEqual(report["difference"]["left"]["changed_contact_frames"], [])
            with Image.open(root/"review"/report["thigh_overlay"]) as im:
                self.assertEqual(im.n_frames, 16)
                self.assertEqual(im.info["duration"], 30)

    def test_lean_and_delayed_elbow_compose_with_breath_and_preserve_footprints(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            motion = {"version": 1, "clip": "walk", "frames": 8, "ms": 50,
                      "locomotion": {"kind": "walk", "cycle_advance_px": 2, "stance_fraction": .56,
                                     "lift_px": .8},
                      "idle": {"chest_deg": 3}, "upper_body_follow": .6,
                      "arm_swing": {"right": {"forward_deg": 20, "back_deg": 10, "phase": .5},
                                    "left": {"forward_deg": 20, "back_deg": 10}}}

            def tracks(name):
                recipe = compile_character(character, write_json(root/"motion.json", motion), root/name)
                return json.loads((recipe.parent/"tracks.json").read_text())["frames"]

            base = tracks("base")
            motion["torso_lean_deg"] = 0
            arm = motion["arm_swing"]["right"]
            arm["elbow"] = {"back_deg": 0, "forward_deg": 0}
            self.assertEqual(base, tracks("neutral"))
            motion["torso_lean_deg"] = 10
            motion["head_lean_follow"] = .2
            leaned = tracks("leaned")
            arm["elbow"] = {"back_deg": 12, "forward_deg": 44, "lag_phase": .125}
            bent = tracks("bent")
            self.assertEqual(bent[5]["angles"]["right_forearm"], -44)
            self.assertEqual(bent[1]["angles"]["right_forearm"], -12)
            for old, upright, final in zip(base, leaned, bent):
                self.assertAlmostEqual(final["angles"]["chest"], 10+old["angles"]["chest"])
                self.assertEqual(final["angles"]["head"], -8)
                self.assertGreater(final["points"]["head"][0], old["points"]["head"][0])
                self.assertEqual(old["contact_points"], final["contact_points"])
                for name in ("pelvis", "right_heel", "left_toe", "right_knee", "left_knee"):
                    self.assertEqual(old["points"][name], final["points"][name])
                for name in ("right_elbow", "left_elbow", "left_hand", "head"):
                    np.testing.assert_allclose(upright["points"][name], final["points"][name], atol=1e-12, rtol=0)
                self.assertNotEqual(upright["points"]["right_hand"], final["points"]["right_hand"])
            arm["elbow"]["front_extra_deg"] = 12
            accented = tracks("front_curl")
            self.assertAlmostEqual(accented[4]["angles"]["right_forearm"], bent[4]["angles"]["right_forearm"]-12)
            for before, after in zip(bent, accented):
                if before["angles"]["right_upper_arm"] >= 0:
                    self.assertEqual(before, after)
                else:
                    self.assertLess(after["angles"]["right_forearm"], before["angles"]["right_forearm"])
                    self.assertEqual(after["points"]["left_hand"], before["points"]["left_hand"])
            arm["elbow"]["back_extend_deg"] = 180
            extended = tracks("rear_extension")
            self.assertEqual(extended[0]["angles"].get("right_forearm", 0), 0)
            for before, after in zip(accented, extended):
                if before["angles"]["right_upper_arm"] <= 0:
                    self.assertEqual(before, after)
                else:
                    angle = after["angles"].get("right_forearm", 0)
                    self.assertLess(before["angles"]["right_forearm"], angle)
                    self.assertLessEqual(angle, 0)
                    self.assertEqual(before["points"]["left_hand"], after["points"]["left_hand"])
                    self.assertEqual(before["contact_points"], after["contact_points"])
            arm["elbow"]["forward_deg"] = -1
            with self.assertRaisesRegex(ValueError, "elbow"):
                tracks("invalid")

    def test_forefoot_holds_material_toe_and_leg_ik_while_the_sole_flexes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root, boot_width=3)
            motion = {"version": 1, "clip": "walk", "frames": 24, "ms": 40,
                      "locomotion": {"kind": "walk", "cycle_advance_px": 2, "stance_fraction": .57,
                                     "lift_px": .8, "toe_off_deg": 32}}

            def compile_walk(name, settings):
                compiled = compile_character(character, write_json(root/"motion.json", settings), root/name)
                return compiled, json.loads((compiled.parent/"tracks.json").read_text())["frames"]

            base, before = compile_walk("rigid", motion)
            motion["locomotion"]["forefoot"] = {"follow": 0}
            disabled, disabled_tracks = compile_walk("disabled", motion)
            self.assertEqual(before, disabled_tracks)
            self.assertEqual(base.read_bytes(), disabled.read_bytes())
            motion["locomotion"]["forefoot"]["follow"] = 1
            bent, after = compile_walk("bent", motion)
            rigid_maps = bake(base, root/"base_sheets").parent
            flex_maps = bake(bent, root/"flex_sheets").parent
            with Image.open(rigid_maps/"walk_color.png") as a, Image.open(flex_maps/"walk_color.png") as b:
                self.assertTrue(np.any(np.array(a) != np.array(b)))
            for rigid, flexible in zip(before, after):
                for key in ("phase", "angles", "offsets", "contacts", "contact_points"):
                    self.assertEqual(rigid[key], flexible[key])
                for name, point in rigid["points"].items():
                    self.assertEqual(point, flexible["points"][name])
            for side in ("right", "left"):
                boot = f"{side}_boot"
                late = min((s for s in after if boot in s["contacts"]), key=lambda s: s["forefoot_deg"][boot])
                self.assertLess(late["forefoot_deg"][boot], -25)
                pts = late["points"]
                self.assertLess(pts[side+"_heel"][1]+1, pts[side+"_toe"][1])
                self.assertAlmostEqual(pts[side+"_ball"][1], pts[side+"_toe"][1])
                self.assertEqual(late["contact_points"][boot]["mark"], "toe")
                for s in after:
                    if s["contact_points"].get(boot, {}).get("mark") == "heel":
                        self.assertEqual(s["forefoot_deg"][boot], 0)

            motion["locomotion"]["forefoot"] = {"blend_px": 0}
            with self.assertRaisesRegex(ValueError, "forefoot"):
                compile_walk("invalid", motion)

    def test_front_extreme_can_change_without_modifying_rear_half(self):
        base = {"forward_deg": 24, "back_deg": 17}
        more = {**base, "forward_deg": 32}
        self.assertEqual(swing_angle(0, more, 0)-swing_angle(0, base, 0), -8)
        for i in range(6, 19):
            self.assertEqual(swing_angle(i/24, base, 0), swing_angle(i/24, more, 0))
        self.assertEqual(swing_angle(0, more, .5), 17)
        self.assertEqual(swing_angle(.25, more, 0), 0)

    def test_compile_bake_rotates_descendants_and_reveals_held_out_material(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            motion = {"version": 1, "clip": "arm_swing", "frames": 4, "ms": 40,
                      "arm_swing": {"right": {"forward_deg": 90, "back_deg": 0},
                                    "left": {"forward_deg": 0, "back_deg": 0}}}
            path = write_json(root/"motion.json", motion)
            compiled = compile_character(character, path, root/"compiled")
            tracks = json.loads((compiled.parent/"tracks.json").read_text())["frames"]
            np.testing.assert_allclose(tracks[0]["points"]["right_hand"], [11, 4.5])
            for key in ("left_hand", "left_knee", "right_knee", "left_foot", "right_foot", "pelvis"):
                self.assertEqual(tracks[0]["points"][key], tracks[1]["points"][key])
            out = bake(compiled, root/"sheets")
            manifest = json.loads(out.read_text())
            clip = manifest["clips"]["arm_swing"]
            self.assertEqual((manifest["pivot"], clip["cycle_advance_px"]), ([8, 15], 0))
            for f in clip["frames"]:
                self.assertEqual((f["ms"],f["contacts"]), (40, ["right_boot", "left_boot"]))
            for channel in ("color", "normal", "emissive"):
                with Image.open(out.parent/clip["maps"][channel]) as im:
                    bent = im.crop((0, 0, 16, 16))
                    rest = im.crop((16, 0, 32, 16))
                if channel == "color":
                    with Image.open(root/"cell.png") as source:
                        self.assertEqual(source.tobytes(), rest.tobytes())
                    self.assertEqual(bent.getpixel((6, 7)), (16, 130, 201, 255))
                elif channel == "emissive":
                    self.assertEqual(rest.getpixel((6, 7))[3], 0)
                    self.assertEqual(bent.getpixel((6, 7)), (16, 130, 201, 255))
                else:
                    self.assertEqual(rest.getpixel((6, 7))[3], 128)
                    self.assertGreater(bent.getpixel((9, 4))[1], 250)
            with self.assertRaisesRegex(ValueError, "already exists"):
                compile_character(character, path, root/"compiled")
            motion["arm_swing"]["right"]["forward_deg"] = -8
            with self.assertRaisesRegex(ValueError, "forward_deg"):
                compile_character(character, write_json(path,motion), root/"bad")
            self.assertFalse((root/"bad").exists())

    def test_idle_is_rooted_and_breathes_with_a_periodic_secondary_layer(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character_path = fixture(root)
            character = json.loads(character_path.read_text())
            weights = Image.new("L", (16, 16))
            for y, weight in ((5, 255), (6, 255), (7, 100)):
                weights.putpixel((8, y), weight)
            weights.save(root/"weights.png")
            write_json(root/"influences.json", {"version": 1, "cell": [16,16],
                "layers": {"cloth": {"owner": "chest"}}, "views": {"front_right": {
                    "weights": {"cloth": "weights.png"}}}})
            write_json(character_path, {**character, "influences": "influences.json"})
            idle = {"version": 1, "clip": "idle", "frames": 8, "ms": 100,
                    "idle": {"chest_bob_px": 1, "chest_deg": 0}}
            baseline = compile_character(character_path, write_json(root/"idle.json", idle), root/"base")
            baseline_color = bake(baseline, root/"base_sheets").parent/"idle_color.png"
            idle["secondary"] = [{"layer": "cloth", "gain": [1.4, 0], "lag_phase": .25, "max_px": 1.5}]
            compiled = compile_character(character_path, write_json(root/"idle.json", idle), root/"cloth")
            samples = json.loads((compiled.parent/"tracks.json").read_text())["frames"]
            for frame in samples:
                self.assertEqual(frame["contacts"], ["right_boot", "left_boot"])
                for mark in ("right_foot", "left_foot", "right_knee", "left_knee", "pelvis"):
                    self.assertEqual(frame["points"][mark], samples[0]["points"][mark])
            self.assertEqual(samples[2]["points"]["head"], [8, 3])
            self.assertEqual(samples[6]["points"]["head"], [8, 5])
            output = bake(compiled, root/"cloth_sheets")
            with Image.open(baseline_color) as baseline_im, Image.open(output.parent/"idle_color.png") as im:
                before, after = np.array(baseline_im), np.array(im)
            self.assertFalse(np.array_equal(before, after))
            np.testing.assert_array_equal(before[10:], after[10:])
            with Image.open(output.parent/"idle_normal.png") as normal:
                normal = np.array(normal)
                np.testing.assert_array_equal(normal[:,:,3], after[:,:,3])
            # Upper cloth shears right on the rise, then left on the fall.
            # Its initially +X normal must tilt toward opposing green directions.
            for frame_index, tilts_down in ((2, True), (6, False)):
                x = frame_index * 16 + 7
                cloth = normal[4:11, x:x+3]
                green = cloth[:,:,1][cloth[:,:,3] > 32]
                if tilts_down:
                    self.assertLess(green.min(), 90)
                    self.assertLessEqual(green.max(), 129)
                else:
                    self.assertGreater(green.max(), 166)
                    self.assertGreaterEqual(green.min(), 127)

    def test_walk_and_run_contacts_and_upper_body_follow(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            for kind, stance in (("walk", .56), ("run", .35)):
                motion = {"version": 1, "clip": kind, "frames": 16, "ms": 40,
                          "locomotion": {"kind": kind, "stance_fraction": stance,
                                         "cycle_advance_px": 2, "lift_px": .8, "bob_px": .3}}
                path = write_json(root/"motion.json", motion)
                baseline = compile_character(character, path, root/kind)
                full = json.loads((baseline.parent/"tracks.json").read_text())["frames"]
                reduced = {**motion, "upper_body_follow": .4}
                path = write_json(path, reduced)
                compiled = compile_character(character, path, root/(kind+"_damped"))
                tracks = json.loads((compiled.parent/"tracks.json").read_text())
                self.assertEqual(tracks["cycle_advance_px"], 2)
                frames = tracks["frames"]
                self.assertEqual(any(not f["contacts"] for f in frames), kind == "run")
                seen = set()
                for frame, original in zip(frames, full):
                    self.assertEqual(frame["contacts"], original["contacts"])
                    for boot, contact in frame["contact_points"].items():
                        seen.add(contact["mark"])
                        self.assertIn(boot, frame["contacts"])
                        self.assertAlmostEqual(contact["point"][1], 15)
                    for mark in ("right_heel", "left_toe", "right_knee", "left_knee", "pelvis"):
                        self.assertEqual(frame["points"][mark], original["points"][mark])
                    self.assertAlmostEqual(frame["points"]["chest"][1]-9, .4*(original["points"]["chest"][1]-9))
                self.assertEqual(seen, {"heel", "toe"})
                manifest = json.loads(bake(compiled, root/(kind+"_sheets")).read_text())
                clip = manifest["clips"][kind]
                self.assertEqual(clip["cycle_advance_px"], 2)
                self.assertEqual([f["contacts"] for f in clip["frames"]], [f["contacts"] for f in frames])
            # A continuous run can still miss both airborne windows on a coarse timeline.
            with self.assertRaisesRegex(ValueError, "run flight"):
                compile_character(character, write_json(path, {**motion, "frames": 2}), root/"no_flight")

    def test_airborne_root_carries_chest_even_with_pelvis_bob_damped(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            character = fixture(root)
            motion = {"version": 1, "clip": "run", "frames": 16, "ms": 30,
                      "upper_body_follow": 0, "locomotion": {"kind": "run", "cycle_advance_px": 2,
                      "stance_fraction": .25, "lift_px": .8, "bob_px": .2}}

            def compile_frames(name, height):
                motion["locomotion"]["flight_height_px"] = height
                recipe = compile_character(character, write_json(root/"motion.json", motion), root/name)
                return json.loads((recipe.parent/"tracks.json").read_text())["frames"]

            old, new = compile_frames("flat", 0), compile_frames("rise", 2)
            for n, (before, after) in enumerate(zip(old, new)):
                self.assertEqual(before["contacts"], after["contacts"])
                expected = (0, 0, 0, 0, 0, 1, 2, 1)[n % 8]
                for mark in ("pelvis", "head", "chest", "left_foot", "right_foot"):
                    self.assertAlmostEqual(before["points"][mark][1]-after["points"][mark][1], expected)
