"""In-between two registered views of a pixel part, keeping the attachment fixed."""
import numpy as np
from PIL import Image


def turn_part(base, reference, pivot, settings):
    """Warp both row silhouettes to a common outline before sampling their paint.

    Coordinates are cell-edge pixels. Rows correspond by their distance below
    the two pivots. Suitable for an upright part viewed at the same elevation.
    """
    mix = settings["toward"]
    pin, free = settings["blend_rows"]
    reference_pivot = np.asarray(settings["reference_pivot"], float)
    rect = settings["reference_rect"]
    if not 0 <= mix <= 1 or not 0 <= pin < free <= base.height:
        raise ValueError("turn requires toward in [0,1] and increasing blend_rows inside the cell")
    if len(rect) != 4 or any(type(n) is not int for n in rect):
        raise ValueError("reference_rect must contain four integer edges")
    left, top, right, bottom = rect
    if not (0 <= left < right <= reference.width and 0 <= top < bottom <= reference.height):
        raise ValueError("reference_rect must lie inside the registered reference cell")
    if reference_pivot.shape != (2,) or not np.isfinite(reference_pivot).all():
        raise ValueError("reference_pivot must be a finite pixel position")
    source = np.asarray(base.convert("RGBA"))
    other = np.asarray(reference.crop(rect).convert("RGBA"))
    result = source.copy()
    offset = np.asarray(pivot) - reference_pivot
    grid = np.arange(base.width) + .5
    for y, row in enumerate(source):
        weight = np.clip((y+.5-pin)/(free-pin), 0, 1)
        weight = mix*weight**2*(3-2*weight)
        if not weight or not row[:,3].any():
            continue
        ref_y = int(np.floor(y+.5-offset[1]))-top
        if not 0 <= ref_y < other.shape[0]:
            raise ValueError(f"reference_rect misses part row {y}")
        ref = other[ref_y]
        # Ignore faint registration halos when estimating the silhouette.
        a = np.flatnonzero(row[:,3] >= 16)
        b = np.flatnonzero(ref[:,3] >= 16)
        if not len(a):
            continue
        if not len(b):
            raise ValueError(f"no reference coverage for part row {y}")
        x0, x1 = a[0], a[-1]+1
        r0, r1 = b[0], b[-1]+1
        l = (1-weight)*x0 + weight*(left+r0+offset[0])
        r = (1-weight)*x1 + weight*(left+r1+offset[0])
        u = (grid-l)/(r-l)
        src = row[np.floor(x0+u*(x1-x0)).astype(int).clip(x0,x1-1)].astype(float)
        dst = ref[np.floor(r0+u*(r1-r0)).astype(int).clip(r0,r1-1)].astype(float)
        alpha = (1-weight)*src[:,3] + weight*dst[:,3]
        color = ((1-weight)*src[:,:3]*src[:,3,None] + weight*dst[:,:3]*dst[:,3,None])
        color /= np.maximum(alpha[:,None], 1)
        # Snap to paint actually present in this row of either view.
        palette = np.concatenate((row[a,:3], ref[b,:3])).astype(float)
        nearest = ((color[:,None]-palette)**2).sum(axis=2).argmin(axis=1)
        coverage = np.maximum(0, np.minimum(grid+.5, r)-np.maximum(grid-.5, l))
        result[y,:,3] = np.rint(coverage*alpha)
        result[y,:,:3] = np.where(result[y,:,3,None] > 0, palette[nearest], 0)
    return Image.fromarray(result)
