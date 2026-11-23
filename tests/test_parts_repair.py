import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from spritecut.parts import split_parts
from spritecut.parts_exposure import inspect_exposure
from spritecut.parts_repair import compose_repaired, repair_parts


def fixture(root):
    color = Image.new("RGBA", (5, 2), (44, 24, 18, 0))
    color.putpixel((0, 0), (65, 41, 21, 255))
    color.putpixel((1, 0), (218, 152, 97, 253))
    color.putpixel((2, 0), (135, 175, 195, 1))
    color.putpixel((3, 0), (137, 110, 48, 255))  # static remainder
    color.save(root / "cell.png")
    for name, xs in (("chest", [0]), ("arm", [1, 2])):
        mask = Image.new("L", color.size)
        for x in xs:
            mask.putpixel((x, 0), 255)
        mask.save(root / f"{name}.png")
    part = lambda name, order: {"mask": f"{name}.png", "pivot": [1, 1], "order": order,
                                "landmarks": {"joint": [1, 1]}}
    view = {"image": "cell.png", "parts": {"chest": part("chest", 4), "arm": part("arm", 8),
                                           "hand": {"visibility": "hidden"}, "hat": {"visibility": "unreviewed"}}}
    parts = {"version": 1, "parts": [{"id": name} for name in view["parts"]],
             "views": {"front_right": view, "right": view}}
    inputs = root / "parts.json"
    inputs.write_text(json.dumps(parts))
    return split_parts(inputs, root / "source")


def paint_at(root, name, x):
    image = Image.new("RGBA", (5, 2))
    image.putpixel((x, 0), (43, 17, 7, 255))
    image.save(root / name)


class PartsRepairTest(unittest.TestCase):
    def test_held_out_ink_moves_with_its_owner_and_hidden_estimate_is_explicit(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = fixture(root)
            for i, name in enumerate(("body.png", "hand.png"), start=1):
                paint_at(root, name, i)
            recipe = root / "repairs.json"
            recipe.write_text(json.dumps({"version": 1, "views": {"front_right": {
                "chest": "body.png", "hand": {"image": "hand.png", "order": 5,
                                              "pivot": [2, 1], "landmarks": {"finger": [2, 0]}}}}}))
            output = root / "out"
            index = json.loads(repair_parts(src, recipe, output).read_text())
            self.assertTrue((output / "parts-before-after.png").is_file())
            v = index["views"]["front_right"]
            self.assertEqual(v["repair_report"]["ordinary_blend_difference_pixels"], 2)
            self.assertEqual(v["repair_report"]["holdout_difference_pixels"], 0)
            self.assertEqual(index["views"]["right"]["repair_report"]["added_pixels"], 0)
            self.assertEqual(v["parts"]["chest"]["landmarks"], {"joint": [1, 1]})
            hand = v["parts"]["hand"]
            self.assertEqual((hand["source_visibility"], hand["reconstruction"], hand["source_pixels"]),
                             ("hidden", "inferred", 0))
            with Image.open(output / v["reconstructed"]) as rest, Image.open(root / "cell.png") as original:
                np.testing.assert_array_equal(rest, original)
            with Image.open(output / v["parts"]["chest"]["file"]) as chest:
                self.assertEqual(chest.getpixel((1, 0)), (43, 17, 7, 255))

            def read(path):
                with Image.open(output / path) as im:
                    return im.copy()
            # Moving the occluding arm one row down exposes both formerly held-out repairs.
            layers = []
            for name, r in v["parts"].items():
                if "file" not in r:
                    continue
                observed = read(r["observed_file"])
                if name == "arm":
                    moved = Image.new("RGBA", observed.size)
                    moved.paste(observed, (0, 1))
                    observed = moved
                underpaint = read(r["underpaint_file"]) if "underpaint_file" in r else None
                layers.append((r["order"], observed, underpaint))
            moved = compose_repaired(read(v["remainder"]), layers)
            for x in (1, 2):
                self.assertEqual(moved.getpixel((x, 0)), (43, 17, 7, 255))
            self.assertEqual(moved.getpixel((1, 1)), (218, 152, 97, 253))

            with self.assertRaisesRegex(ValueError, "already exists"):
                repair_parts(src, recipe, output)
            for i, spec in enumerate((json.loads(recipe.read_text()), {"version": 1, "views": {}})):
                recipe.write_text(json.dumps(spec))
                second = repair_parts(output / "index.json", recipe, root / f"next-{i}")
                self.assertEqual(json.loads(second.read_text())["views"]["front_right"]["repair_report"], v["repair_report"])

    def test_backing_depth_follows_owner_and_moving_occluder_reveals_original_color(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = fixture(root)
            # The front arm can have a local backing patch below the chest, while
            # its observed pixels still draw in front. A plain arm PNG cannot do both.
            paint_at(root, "ink.png", 0)
            recipe = root / "repairs.json"
            spec = {"version": 1, "views": {"front_right": {"arm": {"image": "ink.png", "paint_order": 3}}}}
            recipe.write_text(json.dumps(spec))
            out = root / "out"
            index_path = repair_parts(src, recipe, out)
            view = json.loads(index_path.read_text())["views"]["front_right"]
            arm = view["parts"]["arm"]
            self.assertEqual((arm["order"], arm["paint_order"]), (8, 3))
            self.assertEqual(view["repair_report"]["holdout_difference_pixels"], 0)
            still = root / "still"
            inspect_exposure(index_path, "front_right", "arm", still, 0)
            with Image.open(still / "pose.png") as posed, Image.open(root / "cell.png") as original:
                np.testing.assert_array_equal(posed, original)
            moved = root / "moved"
            inspect_exposure(index_path, "front_right", "chest", moved, 180)
            with Image.open(moved / "pose.png") as posed:
                self.assertEqual(posed.getpixel((0, 0)), (43, 17, 7, 255))
            moved_arm = root / "moved-arm"
            result = json.loads(inspect_exposure(index_path, "front_right", "arm", moved_arm, 180).read_text())
            self.assertEqual(result["paint_order"], 3)
            with Image.open(moved_arm / "pose.png") as posed:
                self.assertEqual(posed.getpixel((1, 1)), (43, 17, 7, 255))
                self.assertEqual(posed.getpixel((0, 0)), (65, 41, 21, 255))
            with Image.open(moved_arm / "candidate-mask.png") as mask:
                self.assertEqual(mask.getpixel((0, 0)), 0)  # the hidden backing had no rest contribution

    def test_invalid_support_or_geometry_leaves_no_bundle(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            index = fixture(root)
            recipe = root / "repairs.json"
            out = root / "out"
            def rejected(spec, message):
                recipe.write_text(json.dumps({"version": 1, "views": {"front_right": spec}}))
                with self.assertRaisesRegex(ValueError, message):
                    repair_parts(index, recipe, out)
                self.assertFalse(out.exists())
            for x, name, error in ((0, "chest", "overlaps original"), (0, "arm", "no higher"),
                                   (3, "chest", "no higher"), (4, "chest", "no higher")):
                paint_at(root, "ink.png", x)
                rejected({name: "ink.png"}, error)
            rejected({"nonsense": "ink.png"}, "unknown repair part")
            rejected({"hat": "ink.png"}, "before repairing")
            rejected({"hand": "ink.png"}, "hidden estimate needs")
            rejected({"hand": {"image": "ink.png", "order": 1, "pivot": [-1, 0]}}, "coordinates")
            rejected({"hand": {"image": "ink.png", "order": 1.5, "pivot": [0, 0]}}, "integer order")
            rejected({"arm": {"image": "ink.png", "paint_order": 9}}, "paint_order")
            Image.new("RGBA", (4, 2)).save(root / "ink.png")
            rejected({"chest": "ink.png"}, "registered cell")
            Image.new("RGB", (5, 2)).save(root / "ink.png")
            rejected({"chest": "ink.png"}, "8-bit RGBA")
            Image.new("RGBA", (5, 2)).save(root / "source/front_right/reconstructed.png")
            rejected({}, "observed source layers")


if __name__ == "__main__":
    unittest.main()
