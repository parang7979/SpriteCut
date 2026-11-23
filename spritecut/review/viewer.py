"""Install the standalone live production viewer in a character folder."""
import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


TEMPLATE = Path(__file__).with_name("viewer.html")
SIGNATURE = '<!-- SpriteCut production viewer -->'
SERVER = Path(__file__).with_name("viewer_server.py")
WINDOWS_LAUNCHER = """@echo off
rem SpriteCut production viewer launcher
setlocal DisableDelayedExpansion
where.exe py.exe >nul 2>nul
if errorlevel 1 (
    python "%~dp0spritecut-viewer.py"
) else (
    py -3 "%~dp0spritecut-viewer.py"
)
if errorlevel 1 pause
"""


def build_viewer(folder):
    root = Path(folder).resolve(strict=True)
    if not root.is_dir() or not any((root/d).is_dir() for d in ("sources", "materials", "motions")):
        raise ValueError("Choose the character production folder containing sources, materials or motions")
    output = root/"spritecut-viewer.html"
    files = [(output, SIGNATURE.encode(), TEMPLATE.read_bytes()),
             (root/"spritecut-viewer.py", b"# SpriteCut production viewer launcher", SERVER.read_bytes())]
    if os.name == "nt":
        files.append((root/"spritecut-viewer.cmd", b"rem SpriteCut production viewer launcher",
                      WINDOWS_LAUNCHER.replace("\n", "\r\n").encode("ascii")))
    for path, signature, _ in files:
        if path.exists():
            with path.open("rb") as existing:
                if signature not in existing.read(128):
                    raise ValueError(f"Existing file belongs to another tool: {path}")
    for path, _, content in files:
        if path.exists() and path.stat().st_size == len(content) and path.read_bytes() == content:
            continue
        with NamedTemporaryFile(dir=root, delete=False) as stream:
            temp = Path(stream.name)
        try:
            temp.write_bytes(content)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Character production root")
    args = parser.parse_args(argv)
    try:
        html = build_viewer(args.folder)
        print(html.with_suffix(".cmd" if os.name == "nt" else ".py"))
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
