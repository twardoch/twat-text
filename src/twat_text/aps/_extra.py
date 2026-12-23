# this_file: src/twat_text/aps/_extra.py
"""Lazy imports of the packages in the ``aps`` extra."""

from importlib import import_module
from types import ModuleType


def require(module: str) -> ModuleType:
    """Import an ``aps`` dependency, naming the extra when it is missing."""
    try:
        return import_module(module)
    except ImportError as error:
        msg = f"{module} is not installed: run `uv pip install 'twat-text[aps]'`"
        raise ImportError(msg) from error
