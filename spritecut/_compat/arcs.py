"""Compatibility path for :mod:`spritecut.review.joint_arcs`."""
import sys

from spritecut.review import joint_arcs as _implementation

sys.modules[__name__] = _implementation
