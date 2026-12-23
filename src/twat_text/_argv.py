# this_file: src/twat_text/_argv.py
"""Let argparse switches also take ``=true`` or ``=false``."""

import argparse
import sys
from collections.abc import Sequence


def switch_values(
    parser: argparse.ArgumentParser, switches: Sequence[str], argv: Sequence[str] | None = None
) -> list[str]:
    """Turn ``--switch=true`` into ``--switch`` and drop ``--switch=false``; refuse other values."""
    result: list[str] = []
    for argument in sys.argv[1:] if argv is None else argv:
        name, separator, value = argument.partition("=")
        if not separator or name not in switches:
            result.append(argument)
        elif value.lower() == "true":
            result.append(name)
        elif value.lower() != "false":
            parser.error(f"{name} must be true or false, got {value!r}")
    return result
