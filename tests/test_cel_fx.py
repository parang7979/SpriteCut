import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.render.cel_fx import render


class CelEffectTests(unittest.TestCase):
    def test_delayed_scaled_layer_and_cleanup(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            strip = Image.new("RGBA", (8, 4), "red")
            strip.paste((0, 0, 255, 255), (4, 0, 8, 4))
            strip.save(root / "art.png")
            shot = {"version": 1, "clip": "cloud", "strip": "art.png", "holds": [1, 2],
                    "source_pivot": [0, 0], "cell": [22, 14], "pivot": [2, 3], "frame_ms": 50,
                    "instances": [{"start": [0, 0], "end": [4, 0], "scale": 1, "delay": 0},
                                  {"start": [12, 2], "end": [12, 2], "scale": 2, "delay": 1, "mirror_x": True}]}
            path = root / "shot.json"
            path.write_text(json.dumps(shot))
            manifest = json.loads(render(path, root / "sheets").read_text())
            clip = manifest["clips"]["cloud"]
            self.assertEqual(manifest["pivot"], [2, 3])
            self.assertFalse(clip["loop"])
            self.assertEqual([f["ms"] for f in clip["frames"]], [50] * 5)
            with Image.open(root / "sheets" / clip["maps"]["color"]) as sheet:
                tiles = [sheet.crop((f["x"], f["y"], f["x"]+22, f["y"]+14)) for f in clip["frames"]]
                self.assertEqual(tiles[0].getbbox(), (2, 3, 6, 7))
                self.assertEqual(tiles[1].getpixel((7, 6)), (255, 0, 0, 255))
                self.assertEqual(tiles[2].getpixel((6, 3)), (0, 0, 255, 255))
                self.assertEqual(tiles[3].getbbox(), (6, 5, 14, 13))
                self.assertIsNone(tiles[-1].getbbox())
            shot["holds"] = [0, 1]
            path.write_text(json.dumps(shot))
            with self.assertRaises(ValueError):
                render(path, root / "invalid")
