"""Compatibility path for :mod:`spritecut.prepare.repairs`."""
import sys

from spritecut.prepare import repairs as _implementation

sys.modules[__name__] = _implementation
