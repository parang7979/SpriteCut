"""Compatibility path for :mod:`spritecut.animation.motion_channels`."""
import sys

from spritecut.animation import motion_channels as _implementation

sys.modules[__name__] = _implementation
