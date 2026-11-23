import json
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from spritecut.bake import rasterize
from spritecut.secondary import build_secondary, deform, geometry_for


class SecondaryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.owner = np.zeros((12, 12, 4), dtype=np.uint8)
        self.owner[2:10, 3:8] = [151, 54, 72, 255]
        self.owner[4:8, 3:5, :3] = [27, 234, 98]
        Image.fromarray(self.owner).save(self.root / "hair.png")
        self.weights = np.zeros((12, 12), dtype=np.uint8)
        self.weights[4:10, 3:8] = np.linspace(64, 255, 6, dtype=np.uint8)[:,None]
        Image.fromarray(self.weights).save(self.root / "follow.png")
        self.character = {"parts":"parts.json", "influences":"influences.json"}
        self.parts = {"hair":{"file":"hair.png", "landmarks":{"knot":[5.5,3],"middle":[5.5,6],"end":[5.5,9]}}}
        index = {"version":1, "cell":[12,12], "layers":{"follow":{"owner":"hair"}},
                 "views":{"front_right":{"weights":{"follow":"follow.png"}}}}
        (self.root / "influences.json").write_text(json.dumps(index), encoding="utf-8")
        self.layer = {"layer":"follow", "lag_phase":.25, "gain":[2,1], "max_px":1.75}

    def plan(self, **change):
        return build_secondary(self.root, self.character, "front_right", self.parts,
                               {"secondary":[{**self.layer, **change}]})

    def test_masked_submesh_preserves_rest_maps_and_pins(self):
        plan = self.plan()
        vertices, triangles = geometry_for("hair", (3,2,8,10), plan)
        rest = np.array([[3,2],[8,2],[8,10],[3,10]], dtype=float)
        normals = self.owner.copy()
        normals[:,:,:3] = [110, 156, 246]
        emissive = self.owner.copy()
        mats = np.stack((self.owner, normals, emissive), axis=2).astype(np.float32)/255
        baseline = rasterize(mats, rest, np.array([[0,1,2],[0,2,3]]), rest, (12,12))
        rigid = rasterize(mats, vertices, triangles, vertices, (12,12))
        self.assertTrue(all(a.tobytes()==b.tobytes() for a,b in zip(baseline, rigid)))
        wave = lambda phase: math.sin(math.tau*phase)
        posed = deform("hair", vertices, plan, .25, wave)
        self.assertTrue(np.array_equal(posed[vertices[:,1]<=4], vertices[vertices[:,1]<=4]))
        self.assertGreater(np.linalg.norm(posed-vertices, axis=1).max(), 1)
        self.assertLessEqual(np.linalg.norm(posed-vertices, axis=1).max(), 1.751)
        self.assertTrue(np.allclose(posed, deform("hair", vertices, plan, 1.25, wave)))
        baked = rasterize(mats, vertices, triangles, posed, (12,12))
        self.assertNotEqual(baked[0].tobytes(), rigid[0].tobytes())
        self.assertEqual(baked[0].tobytes(), baked[2].tobytes())
        self.assertEqual(baked[0].getchannel("A").tobytes(), baked[1].getchannel("A").tobytes())
        self.assertEqual(baked[0].crop((0,0,12,4)).tobytes(), rigid[0].crop((0,0,12,4)).tobytes())
        self.assertIsNone(geometry_for(None, (0,0,12,12), plan))
        self.assertIs(deform("other", vertices, plan, .25, wave), vertices)

    def test_two_joint_follow_differs_from_a_pixel_morph(self):
        follow = self.plan(chain=["knot","middle","end"])
        morph = self.plan()
        vertices, _ = geometry_for("hair", (3,2,8,10), follow)
        wave = lambda phase: math.cos(math.tau*phase)
        curved = deform("hair", vertices, follow, .25, wave)
        translated = deform("hair", vertices, morph, .25, wave)
        self.assertFalse(np.allclose(curved, translated))
        self.assertGreater(np.linalg.norm(curved - vertices, axis=1)[vertices[:,1]==6].max(), .05)
        self.assertGreater(np.linalg.norm(curved - vertices, axis=1)[vertices[:,1]==9].max(), .35)
        self.assertTrue(np.array_equal(vertices[vertices[:,1]<=4],curved[vertices[:,1]<=4]))
        with self.assertRaisesRegex(ValueError, "landmark"):
            self.plan(chain=["knot","missing","end"])

    def test_rejects_foreign_weight_and_unknown_layer(self):
        self.weights[0,0] = 255
        Image.fromarray(self.weights).save(self.root / "follow.png")
        with self.assertRaisesRegex(ValueError, "outside owner"):
            self.plan()
        with self.assertRaisesRegex(ValueError, "unknown secondary"):
            self.plan(layer="missing")
