"""Compatibility path for :mod:`spritecut.review.repairs`."""
import sys

from spritecut.review import repairs as _implementation

sys.modules[__name__] = _implementation
