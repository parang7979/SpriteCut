from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.animation.character import compile_character, load_angle_overlay
from spritecut.animation.reference_frames import milliseconds, sheet_frames
from spritecut.animation.retarget import make_motion, retarget, track_frames
from spritecut.io import load_json
from test_animate import fixture, write_json


class RetargetTests(unittest.TestCase):
    def test_angle_overlay_respects_timing_and_wrap(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            write_json(root/"reference.json", {"version": 1, "clip": "turn", "loop": True,
                "poses": [{"ms": 25, "contacts": [], "angles": {"arm": 170}},
                          {"ms": 75, "contacts": [], "angles": {"arm": -170}}]})
            config = {"motion": "reference.json", "parts": ["arm"], "phase": .25, "weight": .5}
            overlay = load_angle_overlay(config, root, {"arm": {}, "leg": {}})
            target = {"arm": 160, "leg": 25}
            overlay(target, 0)
            self.assertEqual(target, {"arm": 175, "leg": 25})
            overlay = load_angle_overlay({**config, "phase": 0, "weight": 1}, root, {"arm": {}})
            angles = {"arm": 160}
            overlay(angles, .125)
            self.assertEqual(angles["arm"], 180)
            overlay(angles, .625)
            self.assertEqual(angles["arm"], 180)

    def test_sheet_tracking_corrects_wrist_and_compiles(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            character = fixture(root)
            sheet = Image.new("RGB", (36, 12))
            for i, (x, y) in enumerate([(7, 8), (8, 7), (9, 7)]):
                sheet.putpixel((i*12+3, 4), (255, 0, 0))
                sheet.putpixel((i*12+x, y), (0, 255, 80))
            sheet.save(root/"swing.png")
            spec = {"clip": "swing", "source": {"file": "swing.png", "frames": 3, "cell": [12, 12],
                    "durations_ms": [40, 80, 30], "patch_radius": 1, "search_radius": 2,
                    "keypoints": {"0": {"arm": [3, 4], "wrist": [7, 8]}, "2": {"wrist": [9, 7]}}},
                    "segments": {"right_forearm": {"points": ["arm", "wrist"], "tip": "right_hand"}}}
            path = retarget(character, write_json(root/"map.json", spec), root/"out")
            samples = load_json(root/"out"/"landmarks.json")
            self.assertEqual(samples[1]["points"]["wrist"], [8, 7])
            self.assertEqual(samples[2]["manual"], ["wrist"])
            self.assertEqual([p["ms"] for p in load_json(path)["poses"]], [40, 80, 30])
            self.assertTrue(compile_character(character, path, root/"compiled").is_file())

    def test_hierarchy_and_root_scale(self):
        parts = {"root": {"pivot": [0, 0]}, "sleeve": {"pivot": [1, 0], "parent": "root"},
                 "hand": {"pivot": [2, 0], "parent": "sleeve"}}
        spec = {"clip": "tilt", "root": {"point": "a", "part": "root", "scale": [2, .5]},
                "segments": {"hand": {"tip": [3, 0], "points": ["b", "c"]},
                             "root": {"tip": "sleeve", "points": ["a", "b"]}}}
        poses = make_motion(parts, spec, [{"ms": 10, "points": {"a": [i, i], "b": [i, i+2],
                            "c": [i+1, i+2]}} for i in [0, 4]])["poses"]
        self.assertEqual(poses[1]["angles"], {"hand": -90, "root": 90})
        self.assertEqual(poses[1]["translations"], {"root": [8, 2]})

    def test_irregular_sheet_uses_authored_order_and_local_landmarks(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            character = fixture(root)
            image = Image.new("RGBA", (32, 30), "black")
            image.putpixel((20, 22), (255, 0, 0, 128))
            image.putpixel((4, 3), (0, 255, 0, 255))
            path = root/"poses.png"
            image.save(path)
            source = {"file": path.name, "rects": [[18, 20, 8, 9], [2, 1, 10, 6]],
                      "durations_ms": [100, 45], "keypoints": {
                          "0": {"arm": [2, 2], "hand": [2, 5]}, "1": {"arm": [2, 2], "hand": [5, 2]}}}
            first, second = list(sheet_frames(path, source))
            self.assertEqual([first[0].size, second[0].size], [(10, 9)] * 2)
            self.assertEqual(first[0].getpixel((2, 2)), (255, 0, 0, 128))
            self.assertEqual(second[0].getpixel((2, 2)), (0, 255, 0, 255))
            self.assertEqual(second[0].getpixel((2, 8)), (0, 0, 0, 0))
            spec = {"source": source, "clip": "wave",
                    "segments": {"right_forearm": {"points": ["arm", "hand"], "tip": "right_hand"}}}
            motion = load_json(retarget(character, write_json(root/"ref.json", spec), root/"out"))
            self.assertEqual([p["ms"] for p in motion["poses"]], [100, 45])
            for invalid in ({"rects": []}, {"rects": [[28, 20, 8, 9]]},
                            {"rects": [[0, 0, 1.5, 2]]}, {"cell": [8, 9]}):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    list(sheet_frames(path, {**source, "fps": 10, **invalid, "durations_ms": None}))

    def test_sprite_gen_metadata_order_and_timing(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            im = Image.new("RGBA", (6, 3), "red")
            im.paste("green", (3, 0, 6, 3))
            im.save(root/"loop.strip.png")
            strip = write_json(root/"loop.strip.json", {"frames": 2, "w": 3, "h": 3, "delay_ms": 41.67})
            self.assertEqual([t for _, t in sheet_frames(strip, {})], [42, 41])
            rect = lambda x: {"x": x, "y": 0, "w": 3, "h": 3}
            atlas = write_json(root/"manifest.json", {"sprite_sheet_alpha": "loop.strip.png",
                "frame_layout": {"rows": {"run": [rect(3), rect(0)]}},
                "animation": {"rows": {"run": {"durations_ms": [90, 50]}}}})
            frames = list(sheet_frames(atlas, {"state": "run"}))
            self.assertEqual(frames[0][0].getpixel((0, 0)), (0, 128, 0, 255))
            self.assertEqual([t for _, t in frames], [90, 50])
            self.assertEqual(sum(milliseconds([1000/24]*24)), 1000)

    def test_marks_bad_tracks_and_rejects_invalid_corrections(self):
        frame = (Image.new("RGBA", (7, 7)), 20)
        keys = {"0": {"wrist": [3, 3]}}
        self.assertEqual(track_frames([frame]*2, {"keypoints": keys})[-1]["review"], ["wrist"])
        with self.assertRaisesRegex(ValueError, "missing frame"):
            track_frames([frame], {"keypoints": {**keys, "3": keys["0"]}})
