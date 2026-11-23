"""Compatibility entry point for spritecut.render.maps."""
import sys

if __package__:
    from .render import maps as _implementation
else:
    # Direct execution places this file's directory on sys.path.
    from render import maps as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
