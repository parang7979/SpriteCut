"""Bake a small procedural test input without local production artwork."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from spritecut.render.bake import bake


def check_bake(output):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        art = Image.new("RGBA", (12, 20))
        ImageDraw.Draw(art).polygon([(1, 0), (10, 0), (10, 17), (5, 14), (1, 17)], fill="#5d78a8")
        glow = Image.new("RGBA", art.size)
        ImageDraw.Draw(glow).rectangle((4, 10, 6, 12), fill="#f9d68a")
        art.alpha_composite(glow)
        art.save(root/"color.png")
        glow.save(root/"emissive.png")
        uv = [[x, y] for y in (0, 6, 20) for x in (0, 12)]
        frames = [{"vertices": [[x+5+(shift if y==20 else 0), y+2] for x,y in uv], "ms": 160}
                  for shift in (0, 3, 0, -3)]
        recipe = {"version": 1, "cell": [24, 24], "pivot": [11, 2], "uv": uv,
                  "triangles": [[0,1,2], [1,3,2], [2,3,4], [3,5,4]],
                  "materials": {"color": "color.png", "emissive": "emissive.png"},
                  "clips": {"sway": {"loop": True, "columns": 4, "frames": frames}}}
        path = root/"recipe.json"
        path.write_text(json.dumps(recipe), encoding="utf-8")
        return bake(path, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(check_bake(parser.parse_args().output))
