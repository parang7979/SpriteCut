import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

from spritecut.review.viewer import TEMPLATE, build_viewer
from spritecut.review.viewer_server import create_server


class ViewerTests(unittest.TestCase):
    def test_launcher_serves_its_root_and_reads_disk_on_reload(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            originals = root/"sources"/"v001"/"originals"
            originals.mkdir(parents=True)
            image = originals/"첫 그림 #1.png"
            image.write_bytes(b"first")
            output = build_viewer(root)
            self.assertTrue(output.with_suffix(".py").is_file())
            if os.name == "nt":
                self.assertTrue(output.with_suffix(".cmd").is_file())
            with create_server(root) as server:
                thread = Thread(target=server.serve_forever)
                thread.start()
                base = f"http://127.0.0.1:{server.server_port}"

                def read(route):
                    with urlopen(base+route, timeout=5) as response:
                        self.assertEqual(response.headers["Cache-Control"], "no-store")
                        return response.read()
                try:
                    self.assertEqual(read("/spritecut-viewer.html?project"), output.read_bytes())
                    selection = {"reviewed": {"walk": "v002"}, "sequences": [
                        {"name": "Walk twice", "steps": [{"motion": "walk", "repeat": 2}]}]}
                    (root/"selection.json").write_text(json.dumps(selection))
                    self.assertEqual(json.loads(read("/project.json"))["documents"]["selection.json"], selection)
                    key = image.relative_to(root).as_posix()
                    self.assertIn(key, json.loads(read("/project.json"))["paths"])
                    self.assertEqual(read("/assets/"+quote(key)), b"first")
                    image.write_bytes(b"second")
                    self.assertEqual(read("/assets/"+quote(key)), b"second")
                    image.unlink()
                    sheets = root/"motions"/"walk"/"v002"/"sheets"
                    sheets.mkdir(parents=True)
                    (sheets/"clips.json").write_text('{"clips":{"walk":{}}}')
                    after = json.loads(read("/project.json"))
                    self.assertNotIn(key, after["paths"])
                    self.assertIn("walk", after["documents"]["motions/walk/v002/sheets/clips.json"]["clips"])
                    with self.assertRaises(HTTPError):
                        read("/assets/%2e%2e/outside.png")
                finally:
                    server.shutdown()
                    thread.join()

    def test_viewer_installs_once_and_upgrades_old_snapshot(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"sources").mkdir()
            output = root/"spritecut-viewer.html"
            old = b'<!doctype html>\n<!-- SpriteCut production viewer -->\n<script id="catalog">{}</script>'
            output.write_bytes(old)
            self.assertEqual(build_viewer(root), output)
            self.assertEqual(output.read_bytes(), TEMPLATE.read_bytes())
            original_time = output.stat().st_mtime_ns
            (root/"materials").mkdir()
            self.assertEqual(build_viewer(root), output)
            self.assertEqual(output.stat().st_mtime_ns, original_time)
            self.assertEqual(output.read_bytes(), TEMPLATE.read_bytes())

    def test_preserve_unrelated_html_at_destination(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"materials").mkdir()
            output = root/"spritecut-viewer.html"
            output.write_text("user file")
            with self.assertRaises(ValueError):
                build_viewer(root)
            self.assertEqual(output.read_text(), "user file")
