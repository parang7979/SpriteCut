"""Compatibility path for :mod:`spritecut.animation.secondary`."""
import sys

from spritecut.animation import secondary as _implementation

sys.modules[__name__] = _implementation
