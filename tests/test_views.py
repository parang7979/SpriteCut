import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

from spritecut.views import DIRECTIONS, build_views


class DirectionalViewsTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.recipe = self.root / "input.json"
        self.output = self.root / "bundle"
        sheet = Image.new("RGBA", (64*5, 72))
        brush = ImageDraw.Draw(sheet)
        self.entries = []
        for index, name in enumerate(DIRECTIONS):
            x = 64*index
            # Deliberately different margins and source ground positions.
            brush.rectangle((x+20, 4+index, x+35, 51+index), fill=(128, 90, 21, 255))
            self.entries.append({"direction": name, "image": "input.png", "origin": "supplied",
                "crop": [x, 0, x+64, 72], "ground": [28, 52+index],
                "levels": {"crown": 4+index, "chin": 16+index}})
        # Detached accessory on the side view.
        brush.point((2*64+59, 8), fill=(88, 100, 255, 128))
        sheet.save(self.root / "input.png")
        self.data = {"version": 1, "cell": [64, 64], "height": 48, "pivot": [32, 56],
                     "views": self.entries, "resample": "nearest"}

    def run_views(self, prepare=False, output=None):
        self.recipe.write_text(json.dumps(self.data), encoding="utf-8")
        path = build_views(self.recipe, output or self.output, prepare=prepare)
        return json.loads(path.read_text(encoding="utf-8"))

    def test_partial_inputs_and_full_sheet(self):
        for count in (1, 3, 5):
            with self.subTest(count=count):
                self.data["views"] = self.entries[:count][::-1]
                report = self.run_views(output=self.root / f"review-{count}")
                self.assertEqual(report["missing"], list(DIRECTIONS[count:]))
                if count < 5:
                    with self.assertRaisesRegex(ValueError, "missing directions"):
                        self.run_views(prepare=True)
                    self.assertFalse(self.output.exists())
        bundle = self.run_views(prepare=True)
        self.assertEqual([v["direction"] for v in bundle["views"]], list(DIRECTIONS))
        with Image.open(self.output / bundle["sheet"]) as sheet, Image.open(self.output / bundle["source_sheet"]) as full:
            self.assertEqual(sheet.size, (320, 64))
            for view in bundle["views"]:
                x, y, w, h = view["rect"]
                with Image.open(self.output / view["file"]) as pixel:
                    self.assertEqual(pixel.tobytes(), sheet.crop((x, y, x+w, y+h)).tobytes())
                    self.assertEqual(pixel.getpixel((32, 55))[3], 255)
                    self.assertEqual(pixel.getpixel((32, 56))[3], 0)
                    self.assertEqual(pixel.getpixel((32, 8))[3], 255)
                    if view["direction"] == "right":
                        self.assertEqual(pixel.getpixel((63, 10))[3], 128)
                sx, sy, sw, sh = view["source_rect"]
                px, py = bundle["source_pivot"]
                self.assertEqual(full.getpixel((sx+px, sy+py-1))[3], 255)
                self.assertEqual(sw*5, full.width)
                self.assertEqual(sh, full.height)
                self.assertTrue((self.output / view["image"]).exists())
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.run_views(prepare=True)

    def test_mismeasured_head_contact_and_missing_landmark(self):
        self.entries[1]["levels"]["chin"] += 5
        self.entries[2]["ground"][1] -= 4
        del self.entries[3]["levels"]["chin"]
        report = self.run_views()
        measures = report["measurements"]
        self.assertEqual(measures["front_right"]["delta_px"]["chin"], -5)
        self.assertEqual(measures["front_right"]["review_levels"], ["chin"])
        self.assertIn("bottom_from_ground", measures["right"]["review_levels"])
        self.assertIn("chin", measures["back_right"]["unmeasured"])
        self.assertEqual(report["overflow"], [])

    def test_long_accessory_is_reported_without_shrinking_character(self):
        self.data.update(cell=[48, 64], pivot=[24, 56])
        report = self.run_views(output=self.root / "inspection")
        self.assertEqual(report["measurements"]["right"]["overflow_px"], [0, 0, 8, 0])
        with self.assertRaisesRegex(ValueError, "right overflow"):
            self.run_views(prepare=True)
        self.assertFalse(self.output.exists())

    def test_mixed_source_resolution_and_white_background(self):
        side = Image.new("RGB", (32, 36), "white")
        draw = ImageDraw.Draw(side)
        draw.rectangle((10, 3, 17, 26), fill="teal")
        draw.point((25, 5), fill="black")
        side.save(self.root / "side.png")
        self.entries[2] = {"direction": "right", "image": "side.png", "origin": "generated",
            "ground": [14, 27], "levels": {"crown": 3, "chin": 9}, "source_scale": 2}
        self.run_views(prepare=True)
        with Image.open(self.output / "right.png") as side:
            self.assertEqual(side.getpixel((32, 8))[3], 255)
            self.assertEqual(side.getpixel((54, 12))[3], 255)
            self.assertEqual(side.getpixel((20, 30))[3], 0)

    def test_duplicate_direction_and_bad_crop(self):
        self.entries[1]["direction"] = "front"
        with self.assertRaisesRegex(ValueError, "duplicate direction"):
            self.run_views()
        self.entries[1]["direction"] = "front_right"
        self.entries[0]["crop"][0] = -1
        with self.assertRaisesRegex(ValueError, "front: crop"):
            self.run_views()
        self.assertFalse(self.output.exists())
