import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from spritecut.bake import bake
from tools.check_bake import check_bake


class BakeTest(unittest.TestCase):
    def test_pitched_surface_rotates_flat_normals_and_occludes_glow(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            color = Image.new("RGBA", (8,4), (255,0,0,255))
            color.paste((0,255,0,128), (4,0,6,4))
            color.save(root/"color.png")
            Image.new("RGBA", color.size, (128,128,255,255)).save(root/"normal.png")
            glow = Image.new("RGBA",color.size)
            glow.paste((255,0,0,255), (0,0,4,4))
            glow.save(root/"glow.png")
            uv = [[0,0],[4,0],[4,4],[0,4],[4,0],[8,0],[8,4],[4,4]]
            # Both layers cover the same rectangle after a 60-degree pitch.
            verts = [[0,0],[4,0],[4,2],[0,2]]*2
            frame = {"vertices": verts, "depths": [0,0,-np.sqrt(12),-np.sqrt(12)]*2, "ms": 60}
            data = {"version":1,"cell":[4,4],"pivot":[0,0],"uv":uv,"rest_depths":[0]*8,
                    "triangles":[[0,1,2],[0,2,3],[4,5,6],[4,6,7]],
                    "materials":{"color":"color.png","normal":"normal.png","emissive":"glow.png"},
                    "clips":{"bow":{"frames":[frame]}}}
            path = root/"recipe.json"
            path.write_text(json.dumps(data))
            bake(path, root/"baked")
            with Image.open(root/"baked/bow_normal.png") as normals:
                np.testing.assert_allclose(normals.getpixel((2,0)), [128,17,191,255], atol=2)
            with Image.open(root/"baked/bow_emissive.png") as emission:
                self.assertEqual(emission.getpixel((2,0))[3], 0)
                self.assertEqual(emission.getpixel((0,0))[3], 127)
            frame["depths"] = [0]
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "depths"):
                bake(path, root/"invalid")
            self.assertFalse((root/"invalid").exists())

    def test_frame_texture_preserves_occlusion_and_resets_next_frame(self):
        uv = [[0, 0], [2, 0], [2, 2], [0, 2], [2, 0], [4, 0], [4, 2], [2, 2]]
        frame = {"vertices": uv[:4]*2, "ms": 25}
        recipe = {"version": 1, "cell": [2, 2], "pivot": [1, 2], "uv": uv,
                  "triangles": [[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]],
                  "materials": {"color": "rest.png", "emissive": "light.png"},
                  "clips": {"walk": {"frames": [frame, {**frame, "materials": {"color": "morph.png"}}, frame]}}}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            rest = Image.new("RGBA", (4, 2), "red")
            rest.paste((0, 0, 0, 0), (2, 0, 4, 2))
            rest.save(root/"rest.png")
            rest.save(root/"light.png")
            rest.paste((0, 255, 0, 255), (2, 0, 3, 2))
            rest.paste((0, 255, 0, 128), (3, 0, 4, 2))
            rest.save(root/"morph.png")
            path = root/"recipe.json"
            path.write_text(json.dumps(recipe))
            out = root/"out"
            bake(path, out)
            for channel in ("color", "normal", "emissive"):
                with Image.open(out/f"walk_{channel}.png") as image:
                    self.assertEqual(image.crop((0, 0, 2, 2)).tobytes(), image.crop((4, 0, 6, 2)).tobytes())
                    if channel == "color":
                        self.assertEqual(image.getpixel((2, 0)), (0, 255, 0, 255))
                    elif channel == "emissive":
                        self.assertEqual(image.getpixel((2, 0))[3], 0)
                        self.assertAlmostEqual(image.getpixel((3, 0))[3], 127, delta=1)
                    else:
                        self.assertEqual(image.getpixel((2, 0))[3], 255)
                        self.assertNotEqual(image.getpixel((2, 0))[:3], image.getpixel((0, 0))[:3])

    def test_pennant_materials_and_timing(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "pennant"
            manifest = json.loads(check_bake(output).read_text())
            clip = manifest["clips"]["sway"]
            layers = []
            for channel in ("color", "normal", "emissive"):
                with Image.open(output/clip["maps"][channel]) as image:
                    layers.append(np.asarray(image).copy())
            color, normal, emission = layers
            np.testing.assert_array_equal(color[:,:,3], normal[:,:,3])
            self.assertTrue(np.all(emission[:,:,3] <= color[:,:,3]))
            self.assertGreater(emission[:,:,3].sum(), 0)
            w, h = manifest["cell"]
            first, second = color[:h,:w], color[:h,w:2*w]
            np.testing.assert_array_equal(first[4:7], second[4:7])
            self.assertFalse(np.array_equal(first, second))
            self.assertEqual(sum(f["ms"] for f in clip["frames"]), 640)
            with self.assertRaises(ValueError):
                check_bake(output)
