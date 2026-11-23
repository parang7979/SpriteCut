"""Compatibility path for :mod:`spritecut.animation.expressions`."""
import sys

from spritecut.animation import expressions as _implementation

sys.modules[__name__] = _implementation
