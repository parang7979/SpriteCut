"""Register a centered pixelate_pose output back onto its original RGBA matte."""
import numpy as np
from PIL import Image


def register_texture(original, cell, pose_height):
    matte = original.getchannel("A")
    bounds = matte.getbbox()
    if bounds is None or not 1 <= pose_height <= cell.height:
        raise ValueError("A visible source and a pose height within the cell are required")
    left, top, right, bottom = bounds
    w, h = right-left, bottom-top
    scale = min(pose_height/h, cell.width/w)
    width, height = max(1, round(w*scale)), max(1, round(h*scale))
    x, y = (cell.width-width)//2, (cell.height-height)//2
    sprite = cell.convert("RGBA").crop((x, y, x+width, y+height))

    # Extend edge colour before putting back the full-resolution matte.
    rgba = np.asarray(sprite)
    rgb, covered = rgba[:, :, :3].copy(), rgba[:, :, 3]>0
    for _ in range(2):
        padded = np.pad(rgb, ((1,1),(1,1),(0,0)), mode="edge")
        mask = np.pad(covered, 1)
        for dy, dx in [(0,1),(2,1),(1,0),(1,2)]:
            region = np.s_[dy:dy+height, dx:dx+width]
            fill = mask[region] & ~covered
            rgb[fill] = padded[region][fill]
            covered |= fill
    texture = Image.new("RGBA", matte.size)
    texture.paste(Image.fromarray(rgb).resize((w,h), Image.Resampling.NEAREST), (left,top))
    texture.putalpha(matte)
    return texture
