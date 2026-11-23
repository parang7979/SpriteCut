import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.review.gait import gait_review


MOTIONS = Path(__file__).resolve().parents[1]/"examples/production/robot/pilot-01/motions"


@unittest.skipUnless(MOTIONS.is_dir(), "local robot motion revisions")
class GaitReviewTests(unittest.TestCase):
    def test_baked_flight_clearance_and_registered_playback(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)/"review"
            index = gait_review(MOTIONS/"run/v002", MOTIONS/"run/v003", out, "run", thigh="left")
            report = json.loads(index.read_text())
            for version in ("before", "after"):
                self.assertEqual(report[version]["flight_frames"], [11, 12, 23, 24])
                self.assertEqual(report[version]["period_ms"], 720)
                self.assertEqual(report[version]["right"]["strikes"][0]["mark"], "heel")
            self.assertEqual(report["before"]["silhouette_clear_rows_in_flight"], [0, 0, 0, 0])
            self.assertEqual(report["after"]["silhouette_clear_rows_in_flight"], [3, 2, 3, 2])
            self.assertEqual(report["difference"]["advance_delta_px"], 0)
            for side in ("left", "right"):
                self.assertEqual(report["difference"][side]["changed_contact_frames"], [])
                self.assertLess(report["difference"][side]["max_matched_contact_delta_px"], 1e-8)
            angles = report["after"]["left"]["thigh_forward_deg"]
            behind = report["after"]["left"]["knee_behind_hip_frames"]
            self.assertEqual(len(angles), 24)
            self.assertEqual(behind, [1, 2, 3, 20, 21, 22, 23, 24])
            self.assertEqual(behind, [n for n, angle in enumerate(angles, 1) if angle < 0])
            for key in ("playback", "upper_body", "legs", "thigh_overlay"):
                with Image.open(out/report[key]) as im:
                    self.assertEqual(im.n_frames, 24)
                    for i in range(im.n_frames):
                        im.seek(i)
                        self.assertEqual(im.info["duration"], 30)
            with self.assertRaisesRegex(ValueError, "already exists"):
                gait_review(MOTIONS/"run/v002", MOTIONS/"run/v003", out, "run")

    def test_earlier_walk_without_forefoot_tracks_and_mismatched_material_clock(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            out = root/"walk-review"
            before, after = MOTIONS/"walk/v001", MOTIONS/"walk/v002"
            report = json.loads(gait_review(before, after, out, "walk").read_text())
            self.assertEqual(report["before"]["flight_frames"], [])
            self.assertEqual(report["difference"]["max_joint_delta_px"]["left_shin"], 0)
            self.assertLess(report["after"]["left"]["max_same_mark_world_step_px"], 1e-8)
            motion = json.loads((after/"motion.json").read_text())
            motion["ms"] = 25
            (root/"motion.json").write_text(json.dumps(motion))
            (root/"compiled").mkdir()
            (root/"compiled/tracks.json").write_bytes((after/"compiled/tracks.json").read_bytes())
            rev = json.loads((after/"revision.json").read_text(encoding="utf-8"))
            for key in ("character", "sheets"):
                rev[key] = str((after/rev[key]).resolve())
            (root/"revision.json").write_text(json.dumps(rev))
            with self.assertRaisesRegex(ValueError, "timing"):
                gait_review(before, root, root/"bad-review", "walk")
            self.assertFalse((root/"bad-review").exists())
