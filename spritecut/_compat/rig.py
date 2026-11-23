"""Compatibility path for :mod:`spritecut.animation.rig`."""
import sys

from spritecut.animation import rig as _implementation

sys.modules[__name__] = _implementation
