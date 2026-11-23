import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from spritecut.animation.motion_start import start_motion
from spritecut.io import load_json


class MotionStartTest(unittest.TestCase):
    def test_descendants_resolve_the_original_depth_maps(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            material = root/"materials/v001"
            material.mkdir(parents=True)
            (material/"character.json").write_text('{"direction":"front_right"}')
            parent = start_motion(root, "sweep", material="v001")
            sources = parent/"art"
            sources.mkdir()
            depth = sources/"chest.png"
            depth.touch()
            spec = {"map": depth.name, "range_px": 12}
            (sources/"pose.json").write_text(json.dumps({"clip": "sweep", "depth_motion": {"surfaces": {"chest": spec}}}))
            record = load_json(parent/"revision.json")
            record.update(status="candidate", motion="art/pose.json")
            (parent/"revision.json").write_text(json.dumps(record))
            for _ in range(2):
                child = start_motion(root, "sweep", parent=parent.name)
                record = load_json(child/"revision.json")
                motion = load_json(child/record["motion"])
                inherited = motion["depth_motion"]["surfaces"]["chest"]
                self.assertEqual((child/inherited["map"]).resolve(strict=True), depth)
                self.assertEqual(inherited["range_px"], 12)
                record["status"] = "candidate"
                (child/"revision.json").write_text(json.dumps(record))
                parent = child

    def test_revision_inherits_dash_displacement_file(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            material = root/"materials/v001"
            material.mkdir(parents=True)
            (material/"character.json").write_text('{"direction":"front_right"}')
            parent = start_motion(root, "dash_backward", material="v001")
            record = load_json(parent/"revision.json")
            record.update(status="verified_candidate", root_motion="travel.json")
            (parent/"revision.json").write_text(json.dumps(record))
            (parent/"travel.json").write_bytes(b'{"advance_px":-17}')
            child = start_motion(root, "dash_backward", parent="v001")
            inherited = child/load_json(child/"revision.json")["root_motion"]
            self.assertEqual(inherited.read_bytes(), (parent/"travel.json").read_bytes())

    def test_parallel_revisions_pin_parent_material_and_preserve_selection(self):
        with TemporaryDirectory() as tmp:
            prod = Path(tmp)
            for revision in ("v001", "v002"):
                material = prod / "materials" / revision
                material.mkdir(parents=True)
                (material / "character.json").write_text('{"direction":"front_right"}')
            for revision in ("v001", "v002"):
                parent = prod / "motions/run" / revision
                parent.mkdir(parents=True)
                (parent / "revision.json").write_text(json.dumps({
                    "id": revision, "character": "../../../materials/v001/character.json", "motion": "motion.json"}))
                (parent / "motion.json").write_text(json.dumps({"clip": "run", "seed": revision}))
            sheet = prod / "selection.json"
            initial = json.dumps({"version": 1, "material": "v002", "motions": {"run": "v001"},
                                  "reviewed": {"run": "v002"}})
            sheet.write_text(initial)
            with ThreadPoolExecutor(max_workers=4) as pool:
                a, b, c, idle = list(pool.map(lambda name: start_motion(prod, name), ("run","run","run","idle")))
            self.assertEqual({a.name,b.name,c.name}, {"v003","v004","v005"})
            for candidate in (a,b,c):
                draft = load_json(candidate/"revision.json")
                self.assertEqual(draft["status"], "draft")
                self.assertEqual(draft["parent"], "../v001/revision.json")
                self.assertEqual((candidate / draft["character"]).resolve(), prod/"materials/v001/character.json")
                self.assertEqual(load_json(candidate/draft["motion"])["seed"], "v001")
            self.assertEqual(idle.name, "v001")
            record = load_json(idle/"revision.json")
            self.assertNotIn("parent", record)
            self.assertEqual((idle/record["character"]).resolve(), prod/"materials/v002/character.json")
            revised = start_motion(prod, "run", parent="v002", material="v002")
            self.assertEqual(load_json(revised/"revision.json")["parent_source"], "explicit")
            self.assertEqual(load_json(revised/"motion.json")["seed"], "v002")
            with self.assertRaisesRegex(ValueError, "finished parent"):
                start_motion(prod, "run", parent=a.name)
            with self.assertRaises(ValueError):
                start_motion(prod, "../run")
            self.assertEqual(sheet.read_text(), initial)
