import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from spritecut.parts import rotation_pair, split_parts


class DirectionalPartsTest(unittest.TestCase):
    def test_registered_layers_preserve_rgba_and_correspondence(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            colors = np.array([[(10, 20, 30, 0), (40, 60, 80, 128), (255, 0, 0, 255)]], np.uint8)
            Image.fromarray(colors).save(root/"cell.png")
            Image.fromarray(np.array([[255, 255, 0]], np.uint8)).save(root/"arm.png")
            arm = {"pivot": [1.5, 0], "landmarks": {"shoulder": [1.5, 0], "hand": [2, 1]}, "mask": "arm.png"}
            data = {"version": 1, "parts": [{"id": "body"}, {"id": "arm", "parent": "body"}], "views": {
                "front_right": {"parts": {"body": {"visibility": "unreviewed"}, "arm": arm}},
                "right": {"image": "unused.png", "parts": {"body": {"visibility": "hidden"}, "arm": arm}}}}
            manifest = root/"parts.json"
            manifest.write_text(json.dumps(data))
            prepared = root/"views.json"
            views = [{"direction": name, "file": "cell.png"} for name in data["views"]]
            registered = {"version": 1, "views": views, "cell": [3, 1], "pivot": [1, 1]}
            prepared.write_text(json.dumps(registered))
            output = root/"bundle"
            index = json.loads(split_parts(manifest, output, prepared).read_text())
            self.assertEqual(index["pivot"], [1, 1])
            view = index["views"]["front_right"]
            self.assertEqual((view["foreground_pixels"], view["remainder_pixels"], view["difference_pixels"]), (2, 1, 0))
            with Image.open(output/view["parts"]["arm"]["file"]) as layer:
                self.assertEqual(layer.size, (3, 1))
                self.assertEqual(layer.getpixel((1, 0)), (40, 60, 80, 128))
            with Image.open(output/view["reconstructed"]) as merged:
                np.testing.assert_array_equal(merged, colors)
            self.assertEqual(index["rotation_pairs"][0]["parts"]["arm"]["status"], "ready")
            self.assertEqual(index["rotation_pairs"][0]["parts"]["body"]["status"], "unreviewed")
            self.assertTrue((output/"parts-grid.png").is_file())
            with self.assertRaisesRegex(ValueError, "already exists"):
                split_parts(manifest, output, prepared)
            for invalid, message in ((views[:1], "missing prepared"), (views*2, "duplicate")):
                prepared.write_text(json.dumps({**registered, "views": invalid}))
                with self.assertRaisesRegex(ValueError, message):
                    split_parts(manifest, root/"invalid", prepared)

    def test_invalid_manifest_leaves_no_partial_bundle(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root/"parts.json"
            output = root/"out"
            Image.new("RGBA", (2, 2), "red").save(root/"image.png")
            Image.new("L", (2, 2), 255).save(root/"both.png")
            part = {"pivot": [0, 0], "mask": "both.png"}
            view = {"image": "image.png", "parts": {"arm": part, "hand": part}}
            data = {"version": 1, "parts": [{"id": "arm"}, {"id": "hand", "parent": "arm"}],
                    "views": {"front": view}}
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "overlap"):
                split_parts(manifest, output)
            self.assertFalse(output.exists())
            data["parts"][0]["parent"] = "hand"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "cyclic"):
                split_parts(manifest, output)
            self.assertFalse(output.exists())

    def test_pair_requires_matching_distinct_landmarks(self):
        arm = {"visibility": "visible", "landmarks": {"shoulder": [0, 0], "hand": [2, 5]}}
        self.assertEqual(rotation_pair(arm, {**arm, "visibility": "partial"})["status"], "partial")
        self.assertEqual(rotation_pair(arm, {"visibility": "hidden"})["status"], "hidden")
        collapsed = {"shoulder": [2, 5], "hand": [2, 5]}
        self.assertEqual(rotation_pair(arm, {**arm, "landmarks": collapsed})["status"], "needs_landmarks")


if __name__ == "__main__":
    unittest.main()
