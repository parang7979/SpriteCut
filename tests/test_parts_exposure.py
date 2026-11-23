import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.parts_exposure import inspect_exposure


class ExposureTest(unittest.TestCase):
    def test_registered_rotation_occlusion_and_supplied_underpaint(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            canvas = Image.new("RGBA", (5, 5))
            canvas.save(root/"remainder.png")
            target = canvas.copy()
            target.putpixel((3, 2), (200, 10, 10, 255))
            target.putpixel((4, 2), (20, 20, 220, 128))
            target.save(root/"arm.png")
            front = canvas.copy()
            front.putpixel((2, 3), (10, 80, 220, 255))
            front.save(root/"tool.png")
            view = {"remainder": "remainder.png", "parts": {
                "arm": {"visibility": "partial", "file": "arm.png", "order": 0, "pivot": [2.5, 2.5]},
                "tool": {"visibility": "visible", "file": "tool.png", "order": 1},
                "other_arm": {"visibility": "hidden"}}}
            index = root/"index.json"
            index.write_text(json.dumps({"version": 1, "cell": [5, 5], "views": {"front": view}}))
            paint = Image.new("RGBA", canvas.size, (0, 220, 0, 255))
            paint.putpixel((4, 2), (0, 180, 0, 127))
            paint.save(root/"paint.png")
            out = root/"out"
            result = json.loads(inspect_exposure(index, "front", "arm", out, 90, root/"paint.png").read_text())
            self.assertEqual(result["candidate_pixels"], 2)
            self.assertEqual(result["provided_paint_pixels"], 2)
            self.assertEqual(result["partial_underlay_pixels"], 1)
            self.assertEqual(result["unpainted_pixels"], 0)
            with Image.open(out/"pose.png") as pose:
                self.assertEqual(pose.size, (5, 5))
                self.assertEqual(pose.getpixel((2, 3)), front.getpixel((2, 3)))
                self.assertEqual(pose.getpixel((2, 4)), target.getpixel((4, 2)))
                self.assertEqual(pose.getpixel((3, 2)), paint.getpixel((3, 2)))
                self.assertEqual(pose.getpixel((0, 0))[3], 0)
            with Image.open(out/"candidate-mask.png") as mask:
                self.assertEqual(mask.size, canvas.size)
                self.assertEqual(mask.getbbox(), (3, 2, 5, 3))
            with Image.open(out/"pose-unpainted.png") as pose:
                self.assertEqual(pose.getpixel((3, 2))[3], 0)
            plain = json.loads(inspect_exposure(index, "front", "arm", root/"plain", 90).read_text())
            self.assertEqual(plain["unpainted_pixels"], 2)
            still = json.loads(inspect_exposure(index, "front", "arm", root/"still", 0).read_text())
            self.assertEqual(still["candidate_pixels"], 0)
            for name, angle in (("other_arm", 90), ("absent", 20), ("arm", float("nan"))):
                with self.assertRaises(ValueError):
                    inspect_exposure(index, "front", name, root/"invalid", angle)
                self.assertFalse((root/"invalid").exists())
