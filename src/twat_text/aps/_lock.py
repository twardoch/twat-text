# this_file: src/twat_text/aps/_lock.py
import sys
from typing import TextIO


def lock_exclusive(lock: TextIO) -> None:
    """Take a nonblocking lock until the caller closes the file."""
    if sys.platform == "win32":
        import msvcrt

        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
