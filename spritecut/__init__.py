"""Engine-independent tools for painted pixel cutouts."""
from pathlib import Path as _Path

__version__ = "0.1.0"

# Older authoring scripts import flat names such as spritecut.rig. Consult their
# forwarding modules only after the installed package's regular modules.
__path__.append(str(_Path(__file__).with_name("_compat")))
