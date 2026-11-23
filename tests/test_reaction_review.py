import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.review.reactions import reaction_review


class ReactionReviewTests(unittest.TestCase):
    def bundle(self, root, name, samples, loop=False):
        sheet = Image.new("RGBA", (4 * len(samples), 4))
        records = []
        for i, (x, y, ms) in enumerate(samples):
            sheet.putpixel((4*i+x, y), (245, 91, 22, 255))
            records.append({"x": 4*i, "y": 0, "w": 4, "h": 4, "ms": ms, "contacts": ["boot"]})
        sheet.save(root/f"{name}.png")
        clip = {"maps": {"color": f"{name}.png"}, "frames": records, "loop": loop}
        path = root/f"{name}.json"
        path.write_text(json.dumps({"cell": [4, 4], "pivot": [2, 4], "clips": {name: clip}}))
        return path

    def test_short_hit_recovers_while_death_continues_on_its_own_clock(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            idle = self.bundle(root, "rest", [(1, 2, 40)], loop=True)
            hit = self.bundle(root, "hit", [(2, 2, 20), (1, 2, 10)])
            death = self.bundle(root, "death", [(1, 2, 40), (3, 3, 50)])
            path = reaction_review(idle, root/"review", [("hit", hit), ("death", death)], "rest")
            data = json.loads(path.read_text())
            self.assertEqual(data["duration_ms"], 90)
            self.assertEqual(data["clips"]["hit"]["duration_ms"], 30)
            self.assertTrue(data["clips"]["hit"]["ends_in_idle"])
            self.assertFalse(data["clips"]["death"]["ends_in_idle"])
            self.assertTrue(data["clips"]["death"]["starts_in_idle"])
            self.assertEqual(data["clips"]["death"]["final_frame_ms"], 50)
            self.assertEqual(data["clips"]["death"]["final_ground_gap_px"], 0)
            self.assertEqual(data["clips"]["death"]["final_contacts"], ["boot"])
            with Image.open(path.parent/data["playback"]) as animation:
                self.assertEqual(animation.info["loop"], 0)
                elapsed = 0
                for i in range(animation.n_frames):
                    animation.seek(i)
                    rgb = animation.convert("RGB")
                    hit_x = 2 if elapsed < 20 else 1
                    death_x, death_y = (1, 2) if elapsed < 40 else (3, 3)
                    for panel, x, y in ((0, hit_x, 2), (1, death_x, death_y)):
                        self.assertEqual(rgb.getpixel((panel*160+70+5*x, 32+5*y)), (245, 91, 22))
                    elapsed += animation.info["duration"]
                self.assertEqual(elapsed, 90)

    def test_rejects_loop_or_unregistered_clip_without_publishing(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            idle = self.bundle(root, "idle", [(1, 2, 40)], loop=True)
            with self.assertRaisesRegex(ValueError, "one-shot"):
                reaction_review(idle, root/"review", [("idle", idle)])
            hit = self.bundle(root, "hit", [(2, 2, 40)])
            data = json.loads(hit.read_text())
            data["pivot"][0] += 1
            hit.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "pivot"):
                reaction_review(idle, root/"review", [("hit", hit)])
            self.assertFalse((root/"review").exists())
