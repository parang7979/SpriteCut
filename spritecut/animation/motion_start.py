"""Reserve one motion revision and pin its production inputs."""
import argparse
import json
import os
from pathlib import Path
import re

from ..io import load_json


def version_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"v[0-9]{3,}", value):
        raise ValueError(f"expected a revision such as v001, got {value!r}")
    return value


def start_motion(production, clip, parent=None, material=None):
    production = Path(production).resolve(strict=True)
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", clip) or Path(clip).is_reserved():
        raise ValueError("expected a lowercase clip name usable as a directory")
    selection_file = production / "selection.json"
    selection = load_json(selection_file) if selection_file.exists() else {}
    if selection_file.exists() and (not isinstance(selection, dict) or selection.get("version") != 1
                                    or any(not isinstance(selection.get(k, {}), dict) for k in ("motions", "reviewed"))):
        raise ValueError("expected a v1 production selection.json with motion mappings")
    origin = "explicit"
    if parent is None:
        for origin in ("motions", "reviewed"):
            parent = selection.get(origin, {}).get(clip)
            if parent is not None:
                break
    clips = production / "motions" / clip
    recipe = None
    root_motion = None
    if parent is not None:
        previous = clips / version_id(parent)
        record = load_json(previous / "revision.json")
        if record.get("id") != parent or record.get("status") == "draft":
            raise ValueError(f"{previous}: expected a finished parent revision")
        character = previous / record["character"]
        if "motion" in record:
            source = previous / record["motion"]
            motion = load_json(source)
            if motion["clip"] != clip:
                raise ValueError(f"{source}: parent clip differs from {clip}")
            recipe = source.read_bytes()
            # Sibling revisions share a parent directory. Anchor relative maps to
            # the original artwork even when the parent's recipe lives in a subfolder.
            surfaces = motion.get("depth_motion", {}).get("surfaces", {})
            for surface in surfaces.values():
                path = (source.parent / surface["map"]).resolve(strict=True)
                if not Path(surface["map"]).is_absolute():
                    relative = os.path.relpath(path, clips)
                    surface["map"] = (Path("..") / relative).as_posix()
            if surfaces:
                recipe = (json.dumps(motion, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        if "root_motion" in record:
            root_motion = (previous / record["root_motion"]).read_bytes()
    if material is not None or parent is None:
        material = material or selection.get("material")
        if not material:
            raise ValueError("select a prepared material in selection.json or pass --material vNNN")
        character = production / "materials" / version_id(material) / "character.json"
    character = character.resolve(strict=True)
    direction = load_json(character)["direction"]
    clips.mkdir(parents=True, exist_ok=True)
    numbers = (int(p.name[1:]) for p in clips.iterdir() if re.fullmatch(r"v[0-9]{3,}", p.name))
    number = max(numbers, default=0) + 1
    while True:
        folder = clips / f"v{number:03d}"
        try:
            folder.mkdir()
            break
        except FileExistsError:
            number += 1

    record = {"version": 1, "id": folder.name, "clip": clip, "status": "draft", "direction": direction,
              "character": Path(os.path.relpath(character, folder)).as_posix()}
    if parent is not None:
        record.update(parent=f"../{parent}/revision.json", parent_source=origin)
    if recipe is not None:
        (folder / "motion.json").write_bytes(recipe)
        record["motion"] = "motion.json"
    if root_motion is not None:
        (folder / "root_motion.json").write_bytes(root_motion)
        record["root_motion"] = "root_motion.json"
    (folder / "revision.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return folder


def main(argv=None):
    parser = argparse.ArgumentParser(prog="spritecut motion-start", description=__doc__)
    parser.add_argument("production", type=Path)
    parser.add_argument("clip")
    parser.add_argument("--parent", help="parent revision of this clip, e.g. v003")
    parser.add_argument("--material", help="prepared material revision, e.g. v002")
    args = parser.parse_args(argv)
    try:
        print(start_motion(**vars(args)))
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")
