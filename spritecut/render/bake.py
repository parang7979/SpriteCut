"""Rasterize posed cutout meshes into synchronized material atlases."""
import argparse
import json
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .maps import normal_map
from ..root_motion import clip_positions


def surface_bases(xyz, triangles):
    """Orthonormal texture frame for each nondegenerate triangle in pixel space."""
    a, b, c = np.asarray(xyz, dtype=float)[triangles].transpose(1,0,2)
    along = b-a
    face = np.cross(along,c-a)
    along /= np.maximum(np.linalg.norm(along,axis=1,keepdims=True),1e-12)
    face /= np.maximum(np.linalg.norm(face,axis=1,keepdims=True),1e-12)
    return np.stack((along, np.cross(face,along), face),axis=2)


def rasterize(materials, uv, triangles, posed, cell, underpaint_triangles=(), rest_depths=None, depths=None):
    # Work in premultiplied RGBA at twice native resolution. Later triangles
    # cover earlier paint, including emission hidden behind an opaque part.
    w, h = cell
    out = np.zeros((2*h, 2*w, 3, 4), dtype=np.float32)
    observed = np.zeros_like(out) if underpaint_triangles else None
    dst = posed * 2
    if depths is not None:
        rest_bases = surface_bases(np.column_stack((uv,rest_depths)),triangles)
        posed_bases = surface_bases(np.column_stack((posed,depths)),triangles)
        rotations = posed_bases @ rest_bases.transpose(0,2,1)
        flat = ((np.ptp(rest_depths[triangles],axis=1) < 1e-10)
                & (np.ptp(depths[triangles],axis=1) < 1e-10)
                & (rotations[:,2,2] > 0))
    for tri_index, tri in enumerate(triangles):
        a, b, c = dst[tri]
        first, second = b-a, c-a
        det = first[0]*second[1]-first[1]*second[0]
        if abs(det) < 1e-8:
            continue
        x0, y0 = np.maximum(0, np.floor(dst[tri].min(axis=0)).astype(int))
        x1, y1 = np.minimum([2*w,2*h], np.ceil(dst[tri].max(axis=0)).astype(int))
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        dx, dy = xx+.5-a[0], yy+.5-a[1]
        s = (second[1]*dx-second[0]*dy)/det
        t = (first[0]*dy-first[1]*dx)/det
        bary = (s, t, 1-s-t)
        inside = np.ones(s.shape, dtype=bool)
        for weight, edge in zip(bary, (-second, first, second-first)):
            ex, ey = edge*np.sign(det)
            owns_edge = ey < 0 or (ey == 0 and ex > 0)
            inside &= (weight > 1e-7) | ((np.abs(weight) <= 1e-7) & owns_edge)
        if not inside.any():
            continue
        p, q, r = uv[tri]
        src = np.floor(p+s[inside,None]*(q-p)+t[inside,None]*(r-p)).astype(int)
        sx = src[:,0].clip(0, materials.shape[1]-1)
        sy = src[:,1].clip(0, materials.shape[0]-1)
        paint = materials[sy,sx].copy()
        # Transform normals in screen coordinates (texture Y points down).
        inverse = np.array([[second[1],-second[0]],[-first[1],first[0]]])/det
        jac = np.column_stack((q-p, r-p)) @ inverse
        scale = np.sqrt(abs(np.linalg.det(jac)))
        if scale > 1e-8:
            normal = paint[:,1,:3]*2-1
            normal[:,:2] *= (1,-1)
            if depths is not None and not flat[tri_index]:
                normal = normal @ rotations[tri_index].T
            else:
                normal[:,:2] = normal[:,:2] @ jac / scale
            normal[:,:2] *= (1,-1)
            normal /= np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-8)
            paint[:,1,:3] = normal*.5+.5
        paint[:,:,:3] *= paint[:,:,3:]
        y, x = yy[inside], xx[inside]
        coverage = paint[:,0:1,3:]
        if observed is not None and tri_index not in underpaint_triangles:
            # Even translucent observed ink holds out all lower repairs at this
            # subpixel. Preserve regular source-over between observed layers.
            ink = paint + observed[y,x]*(1-coverage)
            observed[y,x] = ink
            out[y,x] = np.where(coverage > 0, ink, out[y,x])
        else:
            out[y,x] = paint + out[y,x]*(1-coverage)
    compact = out.reshape(h,2,w,2,3,4).mean(axis=(1,3))
    alpha = compact[:,:,:,3:]
    compact[:,:,:,:3] /= np.maximum(alpha,1e-8)
    compact[compact[:,:,0,3] < 24/255] = 0
    rgba = np.rint(compact.clip(0,1)*255).astype("uint8")
    return [Image.fromarray(rgba[:,:,k]) for k in range(3)]


def read_rgba(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGBA"))


def load_materials(root, maps):
    color = read_rgba(root/maps["color"])
    normal = read_rgba(root/maps["normal"]) if "normal" in maps else normal_map(color, 1.15)
    emission = read_rgba(root/maps["emissive"]) if "emissive" in maps else np.zeros_like(color)
    if not (normal.shape == emission.shape == color.shape):
        raise ValueError("Rest maps must have identical dimensions")
    normal[:,:,3] = color[:,:,3]
    emission[:,:,3] = np.minimum(emission[:,:,3], color[:,:,3])
    return np.stack([color,normal,emission], axis=2).astype(np.float32)/255


def bake(recipe_path, output):
    recipe_path = Path(recipe_path)
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    root = recipe_path.parent
    if recipe["version"] != 1:
        raise ValueError("Unsupported recipe version")
    w, h = recipe["cell"]
    if min(w,h) < 1:
        raise ValueError("Cell dimensions must be positive")
    maps = recipe["materials"]
    materials = load_materials(root, maps)
    uv = np.asarray(recipe["uv"], dtype=float)
    triangles = np.asarray(recipe["triangles"])
    if uv.ndim != 2 or uv.shape[1] != 2 or not np.isfinite(uv).all():
        raise ValueError("Expected finite UV pixel coordinates")
    if triangles.ndim != 2 or triangles.shape[1] != 3 or triangles.dtype.kind not in "iu" or triangles.min()<0 or triangles.max()>=len(uv):
        raise ValueError("Expected triangles indexing the rest vertices")
    repair_indices = recipe.get("underpaint_triangles", [])
    if not isinstance(repair_indices, list) or any(
        type(i) is not int or not 0 <= i < len(triangles) for i in repair_indices
    ):
        raise ValueError("Expected underpaint triangle indices in the drawing order")
    underpaint = set(repair_indices)
    rest_depths = None
    if "rest_depths" in recipe:
        rest_depths = np.asarray(recipe["rest_depths"],dtype=float)
        if rest_depths.shape != (len(uv),) or not np.isfinite(rest_depths).all():
            raise ValueError("rest_depths must give a finite depth per vertex")
    output = Path(output)
    if output.exists():
        raise ValueError(f"Output already exists: {output}. Choose a new bundle directory.")
    if not recipe["clips"]:
        raise ValueError("At least one clip is required")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".spritecut-") as temp:
        bundle = Path(temp)/"bundle"
        bundle.mkdir()
        manifest = {"version":1, "cell":[w,h], "pivot":recipe["pivot"], "clips":{}}
        for name, clip in recipe["clips"].items():
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*",name):
                raise ValueError(f"Invalid clip name: {name}")
            frames = clip["frames"]
            positions = clip_positions(clip)
            cols = min(clip.get("columns",8),len(frames))
            if cols < 1:
                raise ValueError("A clip needs frames and positive columns")
            size = (cols*w, math.ceil(len(frames)/cols)*h)
            atlases = [Image.new("RGBA",size) for _ in range(3)]
            records = []
            for i, frame in enumerate(frames):
                posed = np.asarray(frame["vertices"],dtype=float)
                ms = frame["ms"]
                if posed.shape != uv.shape or not np.isfinite(posed).all() or not isinstance(ms,int) or ms<=0:
                    raise ValueError(f"{name} frame {i}: invalid vertices or duration")
                at = (i%cols*w, i//cols*h)
                frame_materials = materials
                if "materials" in frame:
                    overrides = frame["materials"]
                    if not isinstance(overrides, dict) or overrides.keys() - {"color", "normal", "emissive"}:
                        raise ValueError(f"{name} frame {i}: invalid material overrides")
                    frame_materials = load_materials(root, {**maps, **overrides})
                    if frame_materials.shape != materials.shape:
                        raise ValueError(f"{name} frame {i}: material atlas size changed")
                depths = None
                if "depths" in frame:
                    depths = np.asarray(frame["depths"],dtype=float)
                    if rest_depths is None or depths.shape != rest_depths.shape or not np.isfinite(depths).all():
                        raise ValueError(f"{name} frame {i}: depths must match rest_depths")
                for sheet, tile in zip(atlases, rasterize(frame_materials,uv,triangles,posed,(w,h),underpaint,rest_depths,depths)):
                    sheet.paste(tile,at)
                records.append({"x":at[0],"y":at[1],"w":w,"h":h,"ms":ms,"contacts":frame.get("contacts",[])})
                if positions is not None:
                    records[-1]["root_x_px"] = positions[i]
                if frame.get("events"):
                    records[-1]["events"] = frame["events"]
            images = {}
            for channel, sheet in zip(("color","normal","emissive"),atlases):
                images[channel] = f"{name}_{channel}.png"
                sheet.save(bundle/images[channel])
            manifest["clips"][name] = {"maps":images, "loop":clip.get("loop",True),
                "cycle_advance_px":clip.get("cycle_advance_px",0), "frames":records}
        (bundle/"clips.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
        bundle.rename(output)
    return output/"clips.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut bake",description=__doc__)
    parser.add_argument("recipe",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args(argv)
    try:
        print(bake(args.recipe,args.output))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1,f"{error}\n")
