import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.render.fx import compose


class EffectTimingTest(unittest.TestCase):
    def test_independent_frame_boundaries_and_anchor_modes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.new("RGBA", (12, 4)).save(root / "body.png")
            Image.new("RGBA", (1, 1), "red").save(root / "effect.png")
            body = {"maps": {"color": "body.png"}, "frames": [
                dict(x=i*4, y=0, w=4, h=4, ms=t) for i, t in enumerate([20, 30, 40])]}
            (root / "clips.json").write_text(json.dumps({"clips": {"hit": body}}))
            fx = {"frames": [{"duration": 60, "frame": dict(x=0, y=0, w=1, h=1)}],
                  "meta": {"image": "effect.png", "pixelfx": {"pivot": [0, 0]}}}
            (root / "effect.json").write_text(json.dumps(fx))
            for mode, end_x in [("release", 1), ("follow", 3)]:
                recipe = {"clips": "clips.json", "clip": "hit", "cueFrame": 1,
                          "anchor": {"mode": mode, "points": [[0, 0], [1, 0], [3, 0]]}}
                self.assertEqual(compose(recipe, root, root), 20)
                with Image.open(root / "preview.webp") as im:
                    playback = {}
                    for i in range(im.n_frames):
                        im.seek(i)
                        frame = im.convert("RGB")
                        playback[im.info["timestamp"]] = frame
                    self.assertNotEqual(playback[0].getpixel((1, 0)), (255, 0, 0))
                    self.assertEqual(playback[20].getpixel((1, 0)), (255, 0, 0))
                    self.assertEqual(playback.get(50, playback[20]).getpixel((end_x, 0)), (255, 0, 0))
                    self.assertNotEqual(playback[80].getpixel((end_x, 0)), (255, 0, 0))
