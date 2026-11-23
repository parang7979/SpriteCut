"""Compatibility path for :mod:`spritecut.animation.character`."""
import sys

from spritecut.animation import character as _implementation

sys.modules[__name__] = _implementation
