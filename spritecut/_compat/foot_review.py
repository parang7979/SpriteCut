"""Compatibility path for :mod:`spritecut.review.foot_contacts`."""
import sys

from spritecut.review import foot_contacts as _implementation

sys.modules[__name__] = _implementation
