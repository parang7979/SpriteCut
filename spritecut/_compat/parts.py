"""Compatibility path for :mod:`spritecut.prepare.parts`."""
import sys

from spritecut.prepare import parts as _implementation

sys.modules[__name__] = _implementation
