import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from spritecut.render.terrain import build, diamond_mask


class TerrainTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.recipe = self.root / "terrain.json"
        tile = Image.new("RGBA", (8, 4), "#797083")
        tile.putalpha(diamond_mask(tile.size))
        tile.save(self.root / "tile.png")
        self.prop = Image.new("RGBA", (3, 5), (56, 99, 163, 92))
        self.prop.save(self.root / "prop.png")
        self.data = {
            "version": 1, "region": "pass", "tileCell": [8, 4], "propCell": [3, 5],
            "backdrop": {"image": "tile.png", "size": [12, 6]},
            "tiles": [{"id": "stone", "image": "tile.png"}],
            "props": [{"id": "rock", "image": "prop.png", "pivot": [2, 4], "offset": [0, 1]}],
            "terrain": {"floor": {"tiles": ["stone"], "props": ["rock"]}},
            "preview": [["floor", "floor"]],
        }

    def build(self, name=None):
        self.recipe.write_text(json.dumps(self.data), encoding="utf-8")
        return build(self.recipe, self.root / name if name else None)

    def test_isometric_mask_tiles_without_gaps_or_overlap(self):
        mask = diamond_mask((48, 24))
        coverage = Image.new("L", (240, 120))
        for y in range(-2, 3):
            for x in range(-2, 3):
                offset_x, offset_y = 96 + (x - y) * 24, 48 + (x + y) * 12
                for row in range(24):
                    for col in range(48):
                        if mask.getpixel((col, row)):
                            point = (offset_x + col, offset_y + row)
                            coverage.putpixel(point, coverage.getpixel(point) + 1)
        self.assertEqual(set(coverage.crop((96, 48, 144, 72)).tobytes()), {1})

    def test_build_preserves_rgba_and_is_reproducible(self):
        self.assertEqual(self.build("first"), self.build("second"))
        for name in ("backdrop.png", "tops.png", "props.png", "terrain.json", "preview.png", "preview-anchors.png"):
            self.assertEqual((self.root / "first" / name).read_bytes(), (self.root / "second" / name).read_bytes())
        with Image.open(self.root / "first" / "props.png") as props:
            self.assertEqual(props.tobytes(), self.prop.tobytes())

    def test_legacy_reuses_pixels_that_fail_strict_mask(self):
        Image.new("RGBA", (8, 4), "#82685f").save(self.root / "tile.png")
        with self.assertRaisesRegex(ValueError, "outside alpha"):
            self.build("invalid")
        self.assertFalse((self.root / "invalid").exists())
        self.data["tiles"][0]["validation"] = "legacy"
        self.build("legacy")
        with Image.open(self.root / "legacy" / "tops.png") as output:
            self.assertEqual(output.getpixel((0, 0)), (130, 104, 95, 255))

    def test_validate_pivot_and_variants(self):
        self.data["props"][0]["pivot"] = [-1, 4]
        with self.assertRaisesRegex(ValueError, "rock.*pivot.*outside"):
            self.build()
        self.data["props"][0]["pivot"] = [2, 4]
        with Image.open(self.root / "tile.png") as image:
            image.putpixel((3, 0), (130, 100, 90, 255))
            image.save(self.root / "second.png")
        self.data["tiles"].append({"id": "second", "image": "second.png"})
        self.data["terrain"]["floor"]["tiles"].append("second")
        with self.assertRaisesRegex(ValueError, "share their boundary"):
            self.build()
