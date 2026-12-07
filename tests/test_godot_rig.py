import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.prepare.parts import split_parts


ROOT = Path(__file__).resolve().parents[1]
GODOT = os.environ.get("GODOT_BIN") or shutil.which("godot")


@unittest.skipUnless(GODOT, "set GODOT_BIN to run the Godot editor integration test")
class GodotRigTest(unittest.TestCase):
    def test_native_scene_survives_addon_removal(self):
        with TemporaryDirectory() as temp:
            project = Path(temp)
            addon = project / "addons" / "spritecut_rig"
            shutil.copytree(ROOT / "addons" / "spritecut_rig", addon)
            (project / "project.godot").write_text(
                'config_version=5\n[application]\nconfig/name="Rig test"\n'
                '[editor_plugins]\nenabled=PackedStringArray("res://addons/spritecut_rig/plugin.cfg", '
                '"res://addons/rig_test/plugin.cfg")\n'
            )
            source = Image.new("RGBA", (8, 8))
            records = {}
            for name, box, pivot in [("tip", (3, 2, 8, 5), [3.5, 2]), ("base", (0, 0, 3, 5), [1, 4])]:
                source.paste((100, 50, 20, 128), box)
                mask = Image.new("L", source.size)
                mask.paste(255, box)
                mask.save(project / f"{name}.png")
                records[name] = {"mask": f"{name}.png", "pivot": pivot, "order": 7}
            source.putpixel((0, 7), (90, 80, 70, 255))
            source.save(project / "image.png")
            records["link"] = {"visibility": "hidden"}
            manifest = project / "parts.json"
            manifest.write_text(json.dumps({
                "version": 1, "pivot": [4, 7], "parts": [
                    {"id": "tip", "parent": "link"}, {"id": "link", "parent": "base"}, {"id": "base"},
                ],
                "views": {"right": {"image": "image.png", "parts": records}},
            }))
            split_parts(manifest, project / "bundle")

            def run(*args):
                proc = subprocess.run([GODOT, "--headless", "--path", str(project),
                                       "--log-file", str(project / "engine.log"), *args],
                                      capture_output=True, encoding="utf-8", errors="replace", timeout=90)
                output = proc.stdout + proc.stderr
                self.assertEqual(proc.returncode, 0, output)
                self.assertNotIn("ERROR:", output)

            driver = project / "addons" / "rig_test"
            driver.mkdir()
            (driver / "plugin.cfg").write_text(
                '[plugin]\nname="Rig test"\ndescription="Editor workflow test"\n'
                'author="SpriteCut"\nversion="1"\nscript="generate.gd"\n'
            )
            shutil.copy(ROOT / "tests" / "godot_rig" / "generate.gd", driver)
            shutil.copy(ROOT / "tests" / "godot_rig" / "verify.gd", project)
            run("--import")
            run("--editor", "--", "--build-test-rig")
            shutil.rmtree(addon)
            run("--script", "res://verify.gd")
