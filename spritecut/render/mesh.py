"""Rasterize painted RGBA layers from their rest grid to posed vertices."""
from math import ceil

import numpy as np
from PIL import Image


def screen(ctx, name):
    """Project a SpriteKiln bone origin to the side-view, y-down painting plane."""
    pos = ctx.frame(name, name).o
    return np.array([pos[0], -pos[1]])


def rigid(ctx, name, source_origin, points):
    """Bind painted points to a bone's rotation and origin on that plane."""
    bone = ctx.frame(name, name)
    linear = bone.R[:2, :2] * np.array([[1, -1], [-1, 1]])
    return (points-source_origin) @ linear.T + screen(ctx, name)


def segment(points, a, b, c, d):
    """Map the rest segment a–b to c–d by translation, rotation and scale."""
    u, v = b-a, d-c
    divisor = u @ u
    if divisor == 0:
        raise ValueError("Rest segment endpoints must be distinct")
    re, im = (u @ v)/divisor, (u[0]*v[1]-u[1]*v[0])/divisor
    return (points-a) @ np.array([[re, im], [-im, re]]) + c


def blend(a, b, t):
    return a+(b-a)*np.asarray(t)[..., None]


class SkinMesh:
    """Texture one layer into a canvas whose upper-left is at origin in pose space."""
    def __init__(self, art, *, canvas_size, spacing, origin=(0, 0)):
        self.art = np.asarray(art.convert("RGBA"))
        self.canvas_size = canvas_size
        self.origin = np.asarray(origin)
        bounds = Image.fromarray(self.art[:, :, 3]).getbbox()
        if bounds is None or min(canvas_size) <= 0 or min(spacing) <= 0:
            raise ValueError("A visible layer, positive canvas size and spacing are required")
        left, top, right, bottom = bounds
        xx = np.linspace(left-2, right+2, ceil((right-left+4)/spacing[0])+1)
        yy = np.linspace(top-2, bottom+2, ceil((bottom-top+4)/spacing[1])+1)
        self.vertices = np.stack(np.meshgrid(xx, yy), axis=-1).reshape(-1, 2)
        nx = len(xx)
        self.triangles = []
        for row in range(len(yy)-1):
            for col in range(nx-1):
                i = row*nx+col
                self.triangles.extend(((i, i+1, i+nx), (i+1, i+nx+1, i+nx)))

    def draw(self, posed):
        width, height = self.canvas_size
        out = np.zeros((height, width, 4), dtype=np.uint8)
        for triangle in self.triangles:
            indices = list(triangle)
            src = self.vertices[indices]
            dst = posed[indices]-self.origin
            lo = np.maximum(np.floor(dst.min(axis=0)).astype(int), 0)
            hi = np.minimum(np.ceil(dst.max(axis=0)).astype(int), [width, height])
            if np.any(hi <= lo):
                continue
            edges = dst[1:]-dst[0]
            if edges[0, 0]*edges[1, 1] == edges[0, 1]*edges[1, 0]:
                continue
            yy, xx = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]]
            uv = (np.stack((xx+.5, yy+.5), axis=-1)-dst[0]) @ np.linalg.inv(edges)
            inside = (uv.min(axis=2)>=-1e-7) & (uv.sum(axis=2)<=1.0000001)
            at = np.floor(uv[inside] @ (src[1:]-src[0])+src[0]).astype(int)
            at = np.clip(at, [0, 0], [self.art.shape[1]-1, self.art.shape[0]-1])
            out[yy[inside], xx[inside]] = self.art[at[:, 1], at[:, 0]]
        return Image.fromarray(out)
