"""Painted coverage and planar reflection parameters for static artwork."""
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def read_coverage(path, size):
    with Image.open(path, formats=["PNG"]) as image:
        if image.size != size:
            raise ValueError(f"{path}: expected a {size[0]}x{size[1]} coverage image")
        rgba = image.convert("RGBA")
        gray = np.asarray(rgba.convert("L"), dtype=np.uint16)
        alpha = np.asarray(rgba.getchannel("A"), dtype=np.uint16)
        return ((gray * alpha + 127) // 255).astype(np.uint8)


def reflect_surfaces(path, size, alpha):
    recipe = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(recipe, dict) or type(recipe.get("version")) is not int or recipe["version"] != 1:
        raise ValueError(f"{path}: expected reflection recipe version 1")
    if recipe.get("size") != list(size):
        raise ValueError(f"{path}: expected size {list(size)}")
    axes = {}
    for key in ("wall_axis_y", "actor_axis_y"):
        value = recipe.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= size[1]:
            raise ValueError(f"{path}: {key} must be a pixel coordinate within the image")
        axes[key] = value
    for key in ("wall_scale_y", "actor_scale_y"):
        value = recipe.get(key, 1.0)
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{path}: {key} must be positive")
        axes[key] = value
    regions = recipe.get("surfaces")
    if not isinstance(regions, list) or not regions:
        raise ValueError(f"{path}: surfaces must be a nonempty list")
    # Blend coverage in authored order. An opaque later region replaces the earlier material.
    result = np.zeros((*alpha.shape, 3), dtype=np.float32)
    for region in regions:
        if not isinstance(region, dict) or not isinstance(region.get("mask"), str) or not region["mask"]:
            raise ValueError(f"{path}: each surface needs a PNG mask path")
        values = []
        for key in ("strength", "ripple", "blur"):
            value = region.get(key)
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"{path}: surface {key} must be between 0 and 1")
            values.append(value)
        coverage = read_coverage(path.parent / region["mask"], size)[:, :, None] / 255.0
        result += (np.asarray(values) - result) * coverage
    packed = np.rint(result * alpha[:, :, None]).astype("uint8")
    return Image.fromarray(packed), {"version": 1, "size": list(size), **axes}


def reflection_preview(source, packed, meta, actor_path):
    """One fixed phase for inspecting surfaces and feet before engine integration."""
    stage = Image.fromarray(source)
    w, h = stage.size
    x, y = np.meshgrid(np.arange(w), np.arange(h))
    params = np.asarray(packed, dtype=np.float32) / 255
    sx = np.clip(np.rint(x + np.sin(y * 0.5) * params[:, :, 1] * w * 0.002), 0, w-1).astype(int)

    def mirror(layer, axis, scale):
        sy = np.floor(axis - (y + 0.5 - axis) / scale).astype(int)
        pixels = np.array(layer)[np.clip(sy, 0, h-1), sx]
        pixels[(sy < 0) | (sy >= h)] = 0
        return Image.fromarray(pixels)

    reflected = mirror(stage, meta["wall_axis_y"], meta["wall_scale_y"])
    if actor_path:
        with Image.open(actor_path, formats=["PNG"]) as image:
            actor = image.convert("RGBA")
        bounds = actor.getchannel("A").getbbox()
        if bounds is None:
            raise ValueError("preview actor is fully transparent")
        actor = actor.crop(bounds)
        layer = Image.new("RGBA", stage.size)
        layer.alpha_composite(actor, ((w - actor.width)//2, round(meta["actor_axis_y"]) - actor.height))
        reflected.alpha_composite(mirror(layer, meta["actor_axis_y"], meta["actor_scale_y"]))
        stage.alpha_composite(layer)
    blend = packed.getchannel("B")
    reflected = Image.composite(reflected.filter(ImageFilter.GaussianBlur(3)), reflected, blend)
    return Image.composite(reflected, stage, packed.getchannel("R"))


def add_normal_detail(base_path, details):
    """Combine tangent-plane slopes while preserving the original artwork alpha."""
    with Image.open(base_path, formats=["PNG"]) as image:
        if image.size != (details.shape[1], details.shape[0]):
            raise ValueError(f"{base_path}: base normal must match the artwork size")
        base = np.asarray(image.convert("RGB"), dtype=np.float32)
    # Neutral XY is exactly byte 128 for both source maps.
    base_xy = (base[:, :, :2] - 128) / np.maximum(base[:, :, 2:] - 127.5, 0.5)
    fine = details[:, :, :3].astype(np.float32)
    xy = base_xy + (fine[:, :, :2] - 128) / np.maximum(fine[:, :, 2:] - 127.5, 0.5)
    z = 1.0 / np.sqrt((xy * xy).sum(axis=2, keepdims=True) + 1.0)
    n = np.concatenate((xy * z, z), axis=2)
    active = details[:, :, 3] > 0
    details[active, :3] = np.rint((n[active] + 1.0) * 127.5).astype(np.uint8)
