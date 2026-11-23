"""Read authoring recipes, registered artwork and masks."""
import json

import numpy as np
from PIL import Image


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_cell(path, size, mask=False):
    with Image.open(path) as image:
        if image.size != size:
            raise ValueError(f"{path}: expected cell {size}, found {image.size}")
        if mask:
            if image.mode not in ("1", "L"):
                raise ValueError(f"{path}: mask must be a black/white grayscale image")
            values = np.asarray(image.convert("L"))
            if np.any((values != 0) & (values != 255)):
                raise ValueError(f"{path}: use binary masks to preserve source alpha")
            return values == 255
        return np.array(image.convert("RGBA"))


def read_cell(path, size):
    with path.open("rb") as handle:
        header = handle.read(26)
        if header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR" or header[24:26] != bytes((8, 6)):
            raise ValueError(f"{path}: expected an 8-bit RGBA PNG")
        handle.seek(0)
        with Image.open(handle) as image:
            if image.size != size:
                raise ValueError(f"{path}: expected registered cell {size}, got {image.size}")
            return image.copy()
