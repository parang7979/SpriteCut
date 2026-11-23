import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.review.attacks import attack_review


class AttackReviewTests(unittest.TestCase):
    def revision(self, root, name, padding, light):
        folder = root/name
        folder.mkdir()
        height = 4 + padding
        meta = {"cell": [4, height], "pivot": [2, height]}
        timing = (35, 65)
        keys = ("tip", "grip", "hand", "head", "pelvis", "right_foot")
        tracks = {**meta, "landmarks": dict.fromkeys(keys), "frames": []}
        tracks["landmarks"]["right_foot"] = {"part": "back"}
        maps = {}
        for channel in ("color", "normal", "emissive"):
            sheet = Image.new("RGBA", (8, height))
            color = light if channel == "emissive" else (99, 54, 13, 255)
            for x in (1, 5):
                sheet.putpixel((x, height-2), color)
            maps[channel] = f"{channel}.png"
            sheet.save(folder/maps[channel])
        frames = []
        for i, ms in enumerate(timing):
            points = {key: [1, height-2] for key in keys}
            points["tip"] = [1+i, height-2-i]
            points["grip"] = [2, height-2]
            points["right_foot"] = [1+i, height-1]
            tracks["frames"].append({"points": points})
            frames.append({"x": i*4, "y": 0, "w": 4, "h": height, "ms": ms,
                           "contacts": ["back"] if i else ["front", "back"]})
        clip = {"loop": False, "frames": frames, "maps": maps}
        for file, obj in (("sheets", {**meta, "clips": {name: clip}}), ("tracks", tracks),
                          ("revision", {"id": "v001", "clip": name, "sheets": "sheets.json",
                                        "tracks": "tracks.json"})):
            (folder/f"{file}.json").write_text(json.dumps(obj))
        return folder

    def test_padding_timing_material_seams_and_weapon_tracks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = self.revision(root, "horizontal", 0, (4, 255, 10, 128))
            b = self.revision(root, "vertical", 2, (4, 250, 10, 128))
            out = attack_review([a, b], root/"review", tip="tip", grip="grip", palm="hand")
            data = json.loads(out.read_text())
            self.assertEqual((data["cell"], data["pivot"], data["duration_ms"]), ([4, 6], [2, 6], 200))
            seam, = data["transitions"]
            self.assertEqual(seam["ms"], 100)
            self.assertEqual(seam["changed_pixels"], {"color": 0, "normal": 0, "emissive": 1})
            second = data["clips"][1]
            self.assertEqual(second["max_grip_error_px"], 1)
            self.assertEqual(second["contacts"][-1], {"ms": 35, "parts": ["back"]})
            self.assertEqual(second["foot_contacts"]["right_foot"], [
                {"start_ms": 0, "end_ms": 100, "offset_from_first_frame_px": [0, 0], "max_drift_px": 1}])
            self.assertAlmostEqual(second["landmarks"]["tip"]["peak_speed_px_s"], 2**.5 / .035)
            with Image.open(out.parent/data["playback"]) as animation:
                duration = 0
                for i in range(animation.n_frames):
                    animation.seek(i)
                    duration += animation.info["duration"]
                self.assertEqual(duration, 200)
            with self.assertRaisesRegex(ValueError, "already exists"):
                attack_review([a], out.parent)

    def test_rejects_wrong_tracks_or_subpixel_alignment_before_publication(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = self.revision(root, "a", 0, (0, 0, 0, 0))
            b = self.revision(root, "b", 2, (0, 0, 0, 0))
            with self.assertRaisesRegex(ValueError, "missing landmark"):
                attack_review([a], root/"review")
            for filename in ("sheets.json", "tracks.json"):
                path = b/filename
                data = json.loads(path.read_text())
                data["pivot"][0] += .5
                path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "pixel grid"):
                attack_review([a,b], root/"review", tip="tip", grip="grip", palm="hand")
            self.assertFalse((root/"review").exists())
