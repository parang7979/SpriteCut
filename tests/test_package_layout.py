from importlib import import_module
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PackageLayoutTests(unittest.TestCase):
    def test_flat_imports_share_the_canonical_module(self):
        aliases = {
            "prepare": {"views": "views", "pixelate_pose": "pixelate", "parts": "parts", "parts_repair": "repairs"},
            "animation": {
                "animate": "character", "rig": "rig", "gait": "rig_gait", "contact": "foot_contact",
                "locomotion": "locomotion", "part_turn": "part_turn", "skinning": "skinning",
                "motion": "motion_channels", "motion_expr": "expressions", "secondary": "secondary",
            },
            "render": {"bake": "bake", "sprite_maps": "maps", "mesh": "mesh", "texture": "texture"},
            "review": {
                "arcs": "joint_arcs", "parts_exposure": "occlusion", "parts_review": "part_masks",
                "parts_repair_review": "repairs", "clip_preview": "playback", "foot_review": "foot_contacts",
            },
        }
        for package, names in aliases.items():
            for old, new in names.items():
                with self.subTest(module=old):
                    flat = import_module(f"spritecut.{old}")
                    self.assertIs(flat, import_module(f"spritecut.{package}.{new}"))

    def test_original_standalone_scripts_still_accept_module_and_file_invocation(self):
        with TemporaryDirectory() as temp:
            for name in ("pixelate_pose", "sprite_maps"):
                for args, cwd in [(["-m", f"spritecut.{name}"], ROOT),
                                  ([str(ROOT/"spritecut"/f"{name}.py")], temp)]:
                    with self.subTest(args=args):
                        cli = subprocess.run(
                            [sys.executable, *args, "--help"], cwd=cwd, text=True, capture_output=True,
                        )
                        self.assertEqual(cli.returncode, 0, cli.stderr)
                        self.assertIn("usage:", cli.stdout)
