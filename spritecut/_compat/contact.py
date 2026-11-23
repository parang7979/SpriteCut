"""Compatibility path for :mod:`spritecut.animation.foot_contact`."""
import sys

from spritecut.animation import foot_contact as _implementation

sys.modules[__name__] = _implementation
