"""Generate a registered transition between two baked sprite clips."""
import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt
from scipy.spatial import Delaunay

from ..io import load_json
from ..review.playback import read_clip, registered_paths
from ..root_motion import clip_positions


CHANNELS = ("color", "normal", "emissive")


@dataclass
class Source:
    frames: list
    clip: dict
    cell: np.ndarray
    pivot: np.ndarray
    pins: dict
    speeds: list
    anchor: int

    def sample_index(self, offset):
        i = self.anchor + offset
        return i % len(self.frames) if self.clip["loop"] else min(max(0, i), len(self.frames)-1)

    def speed(self, offset):
        if not self.clip["loop"] and not 0 <= self.anchor + offset < len(self.frames)-1:
            return 0
        return self.speeds[self.sample_index(offset)]


def read_source(root, spec, outgoing):
    path = root / spec["manifest"]
    channels = []
    for channel in CHANNELS:
        meta, clip, tiles, times = read_clip(path, spec["clip"], channel=channel)
        channels.append(tiles)
    frames = list(zip(*channels))
    cell, pivot = np.array(meta["cell"]), np.array(meta["pivot"], dtype=float)
    if pivot.shape != (2,) or not np.isfinite(pivot).all() or min(cell) < 2:
        raise ValueError("expected a finite pivot and a cell at least 2 by 2")
    pins = spec.get("points", {})
    if "tracks" in spec:
        if pins:
            raise ValueError("choose either tracks or points")
        paths = registered_paths(load_json(root / spec["tracks"]), meta, len(frames))
        pins = {name: paths[name] for name in spec["landmarks"]}
    if not isinstance(pins, dict) or not pins:
        raise ValueError("supply named points or select named landmarks from tracks")
    result = {}
    for name, track in pins.items():
        values = np.asarray(track, dtype=float)
        if values.shape == (2,):
            values = np.broadcast_to(values, (len(frames), 2))
        if values.shape != (len(frames), 2) or not np.isfinite(values).all():
            raise ValueError(f"{name}: expected one XY point or one per source frame")
        result[name] = values
    anchor = spec.get("frame", len(frames)-1 if outgoing else 0)
    if type(anchor) is not int or not 0 <= anchor < len(frames):
        raise ValueError("frame must index an existing source frame (zero-based)")
    advance = clip.get("cycle_advance_px", 0)
    positions = clip_positions(clip)
    if positions is None:
        speeds = [advance / sum(times)] * len(times)
    else:
        speeds = [(b-a)/ms for a,b,ms in zip(positions, positions[1:]+[advance], times)]
    if not np.isfinite(speeds).all():
        raise ValueError("non-finite root speed")
    return Source(frames, clip, cell, pivot, result, speeds, anchor)


def register(source, index, size, pivot):
    offset = pivot - source.pivot
    if not np.allclose(offset, np.rint(offset), rtol=0, atol=1e-8):
        raise ValueError("source pivots must differ by whole pixels for lossless registration")
    x,y = np.rint(offset).astype(int)
    w,h = source.cell
    maps = np.zeros((3,size[1],size[0],4),dtype=np.uint8)
    for layer,image in zip(maps,source.frames[index]):
        layer[y:y+h,x:x+w] = image
    corners = [[0,0],[size[0]-1,0],[size[0]-1,size[1]-1],[0,size[1]-1]]
    pins = np.vstack([corners, [source.pins[n][index]+offset for n in sorted(source.pins)]])
    if (pins < 0).any() or (pins > size-1).any():
        raise ValueError("landmarks must lie inside the registered cell")
    return maps,pins


def warp(maps, pins, mesh, simplex, weights):
    triangles = pins[mesh.simplices]
    xy = np.einsum("...i,...ij->...j",weights,triangles[simplex]).round().astype(int)
    sample = maps[:,xy[:,:,1],xy[:,:,0]].astype(float)
    # Transform texture normals using the same inverse Jacobian and screen
    # Y convention as the mesh baker, then mix in the shared posed space.
    edges = np.transpose(triangles[:,:2]-triangles[:,2:3],(0,2,1))
    jac = edges @ mesh.transform[:,:2,:]
    scale = np.sqrt(np.abs(np.linalg.det(jac)))
    jac[scale < 1e-8] = np.eye(2)
    jac /= np.where(scale < 1e-8,1,scale)[:,None,None]
    normals = sample[1,:,:,:3]/127.5-1
    normals[:,:,:2] *= [1,-1]
    normals[:,:,:2] = np.einsum("...i,...ij->...j",normals[:,:,:2],jac[simplex])
    normals[:,:,:2] *= [1,-1]
    normals /= np.maximum(np.linalg.norm(normals,axis=2,keepdims=True),1e-8)
    sample[1,:,:,:3] = (normals+1)*127.5
    return sample


def silhouette(alpha):
    inside = alpha > 0
    if inside.all() or not inside.any():
        return np.full(alpha.shape, math.hypot(*alpha.shape)*(1 if inside.all() else -1))
    return distance_transform_edt(inside)-distance_transform_edt(~inside)


def inbetween(left, right, t):
    a,pa = left
    b,pb = right
    target = (1-t)*pa+t*pb
    if len(np.unique(target,axis=0)) != len(target):
        raise ValueError("coincident transition landmarks: separate them or remove a redundant pair")
    mesh = Delaunay(target)
    yy,xx = np.indices(a.shape[1:3])
    xy = np.stack((xx,yy),axis=-1)
    simplex = mesh.find_simplex(xy)
    transform = mesh.transform[simplex]
    bary = np.einsum("...ij,...j->...i",transform[:,:,:2,:],xy-transform[:,:,2,:])
    weights = np.concatenate((bary,1-bary.sum(axis=2,keepdims=True)),axis=2)
    a,b = warp(a,pa,mesh,simplex,weights),warp(b,pb,mesh,simplex,weights)
    alpha = (1-t)*a[:,:,:,3]+t*b[:,:,:,3]
    colors = ((1-t)*a[:,:,:,:3]*a[:,:,:,3:] + t*b[:,:,:,:3]*b[:,:,:,3:]) / np.maximum(alpha[:,:,:,None],1e-8)
    normals = colors[1]/127.5-1
    colors[1] = (normals/np.maximum(np.linalg.norm(normals,axis=2,keepdims=True),1e-8)+1)*127.5
    # Distance-based hard outlines, while preserving authored soft coverage.
    aa,ab = a[0,:,:,3],b[0,:,:,3]
    hard = ((aa==0)|(aa==255)) & ((ab==0)|(ab==255))
    distance = (1-t)*silhouette(aa)+t*silhouette(ab)
    boundary = 255*np.clip(distance+.5,0,1)
    coverage = np.where(hard,boundary,np.minimum(boundary,alpha[0]))
    glow = np.minimum(1,alpha[2]/np.maximum(alpha[0],1e-8))
    alpha = np.stack((coverage,coverage,coverage*glow))
    result = np.concatenate((colors,alpha[:,:,:,None]),axis=3).round().clip(0,255).astype(np.uint8)
    result[result[:,:,:,3]==0] = 0
    return result


def render_clip(bundle, name, spec, left, right, size, pivot):
    count = spec["frames"]
    if type(count) is not int or count < 2:
        raise ValueError("a transition needs at least two frames")
    times = spec.get("ms")
    if type(times) is int:
        times = [times]*count
    if times is not None and (not isinstance(times,list) or len(times)!=count or
                              any(type(ms) is not int or ms<1 for ms in times)):
        raise ValueError("ms must be positive milliseconds, constant or one value per output frame")
    if left.pins.keys()!=right.pins.keys():
        raise ValueError("source and target must have the same named landmarks")
    w,h = map(int,size)
    cols = min(8,count)
    sheets = [Image.new("RGBA",(cols*w,math.ceil(count/cols)*h)) for _ in CHANNELS]
    records = []
    world = 0.
    for i in range(count):
        u = i/(count-1)
        t = u*u*(3-2*u)
        ia,ib = left.sample_index(i),right.sample_index(i-count+1)
        a,b = register(left,ia,size,pivot),register(right,ib,size,pivot)
        pixels = a[0] if i==0 else b[0] if i==count-1 else inbetween(a,b,t)
        x,y = (i%cols)*w,(i//cols)*h
        for sheet,tile in zip(sheets,pixels):
            sheet.paste(Image.fromarray(tile),(x,y))
        fa,fb = left.clip["frames"][ia],right.clip["frames"][ib]
        ms = times[i] if times is not None else round((1-t)*fa["ms"]+t*fb["ms"])
        records.append(dict(x=x,y=y,w=w,h=h,ms=ms,root_x_px=round(world,6),
                            contacts=(fa if t<.5 else fb).get("contacts",[])))
        world += ms*((1-t)*left.speed(i)+t*right.speed(i-count+1))
    maps = {}
    for channel,sheet in zip(CHANNELS,sheets):
        maps[channel] = f"{name}_{channel}.png"
        sheet.save(bundle/maps[channel])
    return dict(loop=False,cycle_advance_px=records[-1]["root_x_px"],maps=maps,frames=records)


def transition(recipe, output):
    recipe,output = Path(recipe),Path(output)
    spec = load_json(recipe)
    if spec.get("version")!=1 or not isinstance(spec.get("clips"),dict) or not spec["clips"]:
        raise ValueError("expected a v1 transition recipe with named clips")
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    pairs = {}
    sources = []
    for name,clip in spec["clips"].items():
        if not re.fullmatch("[a-z0-9][a-z0-9_-]*",name):
            raise ValueError(f"invalid output clip name: {name}")
        pair = [read_source(recipe.parent,clip[k],k=="from") for k in ("from","to")]
        sources.extend(pair)
        pairs[name] = pair
    pivot = np.max([s.pivot for s in sources],axis=0)
    size = np.rint(pivot+np.max([s.cell-s.pivot for s in sources],axis=0)).astype(int)
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent,prefix=".spritecut-") as temp:
        bundle = Path(temp)/"bundle"
        bundle.mkdir()
        clips = {name:render_clip(bundle,name,spec["clips"][name],*pair,size,pivot)
                 for name,pair in pairs.items()}
        origin = [int(v) if v.is_integer() else float(v) for v in pivot]
        manifest = dict(version=1,cell=size.tolist(),pivot=origin,clips=clips)
        (bundle/"clips.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
        bundle.rename(output)
    return output/"clips.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut transition",description=__doc__)
    parser.add_argument("recipe",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args(argv)
    try:
        print(transition(args.recipe,args.output))
    except (OSError,ValueError,KeyError,TypeError) as error:
        parser.exit(1,f"{error}\n")
