"""Compatibility entry point for spritecut.prepare.pixelate."""
import sys

if __package__:
    from .prepare import pixelate as _implementation
else:
    # Direct execution places this file's directory on sys.path.
    from prepare import pixelate as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
