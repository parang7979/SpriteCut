"""Compatibility path for :mod:`spritecut.animation.rig_gait`."""
import sys

from spritecut.animation import rig_gait as _implementation

sys.modules[__name__] = _implementation
