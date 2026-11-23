"""Compatibility path for :mod:`spritecut.render.mesh`."""
import sys

from spritecut.render import mesh as _implementation

sys.modules[__name__] = _implementation
