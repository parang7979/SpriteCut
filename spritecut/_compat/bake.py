"""Compatibility path for :mod:`spritecut.render.bake`."""
import sys

from spritecut.render import bake as _implementation

sys.modules[__name__] = _implementation
