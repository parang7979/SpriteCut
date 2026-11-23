"""Compatibility path for :mod:`spritecut.review.playback`."""
import sys

from spritecut.review import playback as _implementation

sys.modules[__name__] = _implementation
