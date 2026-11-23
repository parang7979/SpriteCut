"""Compatibility path for :mod:`spritecut.animation.part_turn`."""
import sys

from spritecut.animation import part_turn as _implementation

sys.modules[__name__] = _implementation
