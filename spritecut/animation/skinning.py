"""Rest-space meshes and linear blend weights for painted cutout parts."""
from dataclasses import dataclass

import numpy as np
from PIL import Image

from .foot_contact import forefoot_weight


@dataclass
class Surface:
    image: Image.Image
    vertices: np.ndarray
    triangles: list
    bones: list
    weights: np.ndarray
    behind: bool

    def pose(self, transforms, root_translations=None):
        result = np.zeros_like(self.vertices)
        for bone, weight in zip(self.bones, self.weights.T):
            matrix = transforms[bone]
            # The unmoving end of a root skin shares the root part's translation.
            if bone is None and len(self.bones) > 1 and root_translations and self.bones[1] in root_translations:
                matrix = matrix.copy()
                matrix[:2, 2] = root_translations[self.bones[1]]
            result += (self.vertices @ matrix[:2, :2].T + matrix[:2, 2]) * weight[:, None]
        return result


def skin_surface(images, parts, skin):
    names = skin["parts"]
    behind = parts[names[0]].get("behind_body", False)
    for i, name in enumerate(names):
        if parts[name].get("behind_body", False) != behind:
            raise ValueError("a skin must share one drawing depth")
        if i and parts[name].get("parent") != names[i-1]:
            raise ValueError(f"{name}: skin parts must follow the parent chain")
    spacing = skin.get("spacing", 2)
    bands = np.asarray(skin["bands_y"], dtype=float)
    if type(spacing) is not int or spacing < 1:
        raise ValueError("skin spacing must be positive integer pixels")
    if bands.shape != (len(names), 2) or not np.isfinite(bands).all() or np.any(bands[:,1] <= bands[:,0]):
        raise ValueError("each skin bone needs a finite increasing [top,bottom] band")
    direction = skin.get("direction_y", "down")
    if direction not in ("up", "down"):
        raise ValueError("skin direction_y must be up or down")
    image = Image.new("RGBA", images[names[0]].size)
    for name in names:
        image.alpha_composite(images[name])
    alpha = image.getchannel("A")
    if direction == "up":
        # Build the lattice from the parent end for either orientation.
        alpha = alpha.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        bands = image.height - bands[:, ::-1]
    if np.any(np.diff(bands, axis=0) < 0):
        raise ValueError(f"skin bands must follow the chain {direction} the rest cell")
    l,t,r,b = alpha.getbbox()
    # Include exact band boundaries and silhouette bounds in the common lattice.
    xs = np.r_[np.arange(l,r,spacing), r]
    toe = skin.get("forefoot")
    if toe:
        x = toe["pivot"][0]
        extra = x + np.array([-.5, 0, .5])*toe["blend_px"]
        xs = np.unique(np.r_[xs, extra[(extra>l) & (extra<r)]])
    ys = np.unique(np.r_[np.arange(t,b,spacing), b, bands[(bands>t) & (bands<b)]])
    vertices = np.stack(np.meshgrid(xs, ys), axis=-1).reshape(-1,2).astype(float)
    # Skip transparent cells outside the painted limb, even if their corners move.
    coverage = np.pad(np.asarray(alpha) > 0, ((1,0),(1,0))).cumsum(0).cumsum(1)
    x0, x1 = np.floor(xs[:-1]).astype(int), np.ceil(xs[1:]).astype(int)
    y0, y1 = np.floor(ys[:-1,None]).astype(int), np.ceil(ys[1:,None]).astype(int)
    ink = coverage[y1,x1] - coverage[y1,x0] - coverage[y0,x1] + coverage[y0,x0]
    first = np.arange(len(vertices)-len(xs)).reshape(-1,len(xs))[:,:-1][ink > 0]
    triangles = np.stack((first, first+1, first+len(xs)+1,
                          first, first+len(xs)+1, first+len(xs)), axis=1).reshape(-1,3)
    used, indices = np.unique(triangles, return_inverse=True)
    vertices = vertices[used]
    triangles = indices.reshape(-1,3)
    mix = np.clip((vertices[:,1,None]-bands[:,0])/(bands[:,1]-bands[:,0]), 0, 1)
    weights = np.column_stack((1-mix[:,0], -np.diff(mix,axis=1), mix[:,-1]))
    bones = [parts[names[0]].get("parent"), *names]
    if toe:
        share = weights[:,-1]*forefoot_weight(vertices[:,0], toe)
        weights[:,-1] -= share
        weights = np.column_stack((weights, share))
        bones.append(toe["name"])
    if direction == "up":
        vertices[:, 1] = image.height - vertices[:, 1]
        triangles = triangles[:, ::-1]
    return Surface(image, vertices, triangles, bones, weights, behind)


def surfaces(layers, parts, skins):
    images = {name: image for name, _, image in layers}
    groups = {}
    order = [name for name in images if name is not None]
    for skin in skins:
        names = skin["parts"]
        if not names or any(n not in parts or n in groups for n in names) or len(set(names)) != len(names):
            raise ValueError("skin members must be unique existing parts")
        start = order.index(names[0])
        if order[start:start+len(names)] != names:
            raise ValueError("skin members must be consecutive in drawing order")
        groups.update(dict.fromkeys(names, skin))
    for name, image in images.items():
        if name in groups:
            if name == groups[name]["parts"][0]:
                yield skin_surface(images, parts, groups[name])
            continue
        box = image.getchannel("A").getbbox()
        if box:
            l,t,r,b = box
            vertices = np.array([[l,t],[r,t],[r,b],[l,b]], dtype=float)
            yield Surface(image, vertices, [[0,1,2],[0,2,3]], [name], np.ones((4,1)),
                          parts.get(name, {}).get("behind_body", False))
