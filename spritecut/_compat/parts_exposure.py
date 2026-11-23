"""Compatibility path for :mod:`spritecut.review.occlusion`."""
import sys

from spritecut.review import occlusion as _implementation

sys.modules[__name__] = _implementation
