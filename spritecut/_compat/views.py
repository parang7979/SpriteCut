"""Compatibility path for :mod:`spritecut.prepare.views`."""
import sys

from spritecut.prepare import views as _implementation

sys.modules[__name__] = _implementation
