"""Typography shared by SpriteCut review images."""
from PIL import ImageFont


def font(size):
    for face in ("DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(face, size)
        except OSError:
            continue
    return ImageFont.load_default()
