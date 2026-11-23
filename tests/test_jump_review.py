import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.review.jumps import jump_review


def bundle(root, name, colors, times, contacts):
    root.mkdir()
    maps = {}
    for channel in ("color", "normal", "emissive"):
        image = Image.new("RGBA", (2*len(colors), 2))
        for i, color in enumerate(colors):
            image.putpixel((2*i, 1), (color, 50, 60, 255))
        maps[channel] = channel+".png"
        image.save(root/maps[channel])
    frames = [{"x": 2*i, "y": 0, "w": 2, "h": 2, "ms": ms, "contacts": contact}
              for i, (ms, contact) in enumerate(zip(times, contacts))]
    clip = {"loop": False, "maps": maps, "frames": frames}
    path = root/"clips.json"
    path.write_text(json.dumps({"cell": [2, 2], "pivot": [1, 2], "clips": {name: clip}}))
    return path


class JumpReviewTests(unittest.TestCase):
    def test_replaces_inclusive_air_interval_and_detects_material_only_change(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = bundle(root/"first", "jump", [10,20,30,40,50], [10,20,20,20,30],
                           [["boot"], [], [], [], ["boot"]])
            second = bundle(root/"second", "double_jump", [20,70,40], [25,35,45], [[],[],[]])
            file = second.parent/"normal.png"
            with Image.open(file) as source:
                edited = source.copy()
            edited.putpixel((4,1), (40,50,60,100))
            edited.save(file)
            index = jump_review(first, second, root/"review", 2, 4)
            report = json.loads(index.read_text())
            self.assertEqual(report["second_jump_contact_frames"], [])
            self.assertEqual(report["duration_ms"], 145)
            self.assertEqual(report["changed_pixels"], {
                "entry": {"color": 0, "normal": 0, "emissive": 0},
                "exit": {"color": 0, "normal": 1, "emissive": 0}})
            with Image.open(index.parent/report["playback"]) as im:
                self.assertEqual(im.n_frames, 5)
                for i, (duration, color) in enumerate(zip([10,25,35,45,30], [10,20,70,40,50])):
                    im.seek(i)
                    self.assertEqual(im.info["duration"], duration)
                    self.assertEqual(im.convert("RGB").getpixel((76,38)), (color,50,60))
            for entry, end in [(0,4), (4,2), (2,6), (1,4)]:
                with self.assertRaises(ValueError):
                    jump_review(first, second, root/"invalid", entry, end)
                self.assertFalse((root/"invalid").exists())
