# this_file: tests/aps/test_aps_lock.py
import sys
from pathlib import Path
from unittest.mock import ANY, Mock

import pytest

from twat_text.aps import books, quality, semantics


@pytest.mark.parametrize("module", [books, quality, semantics])
def test_windows_busy_lock_stops_command(module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "aps.sqlite3").touch()
    crt = Mock()
    crt.locking.side_effect = PermissionError("busy")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "fcntl", None)
    monkeypatch.setitem(sys.modules, "msvcrt", crt)

    with pytest.raises(PermissionError, match="busy"):
        module._cli("status", work=tmp_path)
    crt.locking.assert_called_once_with(ANY, crt.LK_NBLCK, 1)
