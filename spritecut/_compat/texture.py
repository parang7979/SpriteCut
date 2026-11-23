"""Compatibility path for :mod:`spritecut.render.texture`."""
import sys

from spritecut.render import texture as _implementation

sys.modules[__name__] = _implementation
