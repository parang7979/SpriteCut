"""Compatibility path for :mod:`spritecut.animation.locomotion`."""
import sys

from spritecut.animation import locomotion as _implementation

sys.modules[__name__] = _implementation
