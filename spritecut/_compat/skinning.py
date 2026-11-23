"""Compatibility path for :mod:`spritecut.animation.skinning`."""
import sys

from spritecut.animation import skinning as _implementation

sys.modules[__name__] = _implementation
