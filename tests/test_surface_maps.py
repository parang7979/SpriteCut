import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from spritecut.render.maps import main


class SurfaceMapTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.art = self.root / "art.png"
        Image.new("RGBA", (4, 3), (205, 186, 162, 128)).save(self.art)
        mask = Image.new("RGBA", (4, 3))
        mask.putpixel((1, 1), (128, 128, 128, 128))
        mask.putpixel((2, 1), (255, 255, 255, 255))
        mask.save(self.root / "mask.png")
        self.args = [str(self.art), "--frame-size", "4", "3"]

    def test_soft_emission_and_normal(self):
        base = self.root / "base.png"
        Image.new("RGB", (4, 3), (168, 128, 248)).save(base)
        main(self.args + ["--strength", "0", "--normal-base", str(base),
                          "--emit-mask", str(self.root/"mask.png"), "--emit-tint", "ffc47d"])
        with Image.open(self.root/"art_emissive.png") as img:
            self.assertEqual(img.getpixel((1, 1)), (255, 196, 125, 32))
            self.assertEqual(img.getpixel((0, 1)), (0, 0, 0, 0))
        with Image.open(self.root/"art_normal.png") as img:
            p = img.getpixel((2, 1))
            self.assertGreater(p[0], 160)
            self.assertEqual(p[3], 128)

    def test_reflection_and_validation(self):
        recipe = {"version": 1, "size": [4, 3], "wall_axis_y": 1.5, "actor_axis_y": 2,
                  "surfaces": [{"mask":"mask.png", "strength":1, "ripple":0.5, "blur":0}]}
        path = self.root / "surface.json"
        path.write_text(json.dumps(recipe))
        main(self.args + ["--reflect-surfaces", str(path), "--reflect-preview", str(self.art)])
        with Image.open(self.root/"art_reflection_preview.png") as image:
            self.assertEqual(image.size, (4, 3))
        with Image.open(self.root/"art_reflection.png") as img:
            self.assertEqual(img.getpixel((2, 1)), (128, 64, 0))
            self.assertEqual(img.getpixel((1, 1)), (32, 16, 0))
            self.assertEqual(img.getpixel((0, 0)), (0, 0, 0))
        meta = json.loads((self.root/"art_reflection.json").read_text())
        self.assertEqual((meta["wall_axis_y"], meta["actor_axis_y"], meta["map"]),
                         (1.5, 2, "art_reflection.png"))
        recipe["surfaces"][0]["ripple"] = 1.2
        path.write_text(json.dumps(recipe))
        with self.assertRaises(SystemExit):
            main(self.args + ["--reflect-surfaces", str(path)])
        Image.new("L", (2, 2)).save(self.root/"wrong.png")
        with self.assertRaises(SystemExit):
            main(self.args + ["--emit-mask", str(self.root/"wrong.png")])

    def test_metallic_atlas_intersects_mask_palette_and_source_alpha(self):
        with Image.open(self.art) as image:
            image.putpixel((2, 1), (0, 0, 0, 255))
            image.putpixel((3, 1), (205, 186, 162, 0))
            image.save(self.art)
        args = [str(self.art), "--frame-size", "2", "3"]
        main(args + ["--metallic-color", "cebaa2", "--tolerance", "1"])
        with Image.open(self.root/"art_metallic.png") as image:
            self.assertEqual(image.mode, "L")
            self.assertEqual(list(image.crop((0, 1, 4, 2)).getdata()), [128, 128, 0, 0])
        main(args + ["--metallic-mask", str(self.root/"mask.png"), "--metallic-color", "cdbaa2", "--preview"])
        with Image.open(self.root/"art_metallic.png") as image:
            self.assertEqual(list(image.crop((0, 1, 4, 2)).getdata()), [0, 32, 0, 0])
        self.assertTrue((self.root/"art_lighting.gif").is_file())
        self.assertFalse((self.root/"art_emissive.png").exists())
        with self.assertRaises(SystemExit):
            main(args + ["--metallic-mask", str(self.art.parent/"missing.png")])
