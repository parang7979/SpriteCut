"""Compatibility path for :mod:`spritecut.review.part_masks`."""
import sys

from spritecut.review import part_masks as _implementation

sys.modules[__name__] = _implementation
