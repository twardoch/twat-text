# this_file: tests/test_flags.py
"""Switches through the installed command targets."""

import sys
from pathlib import Path

import pytest

import twat_text
from twat_text import __main__ as cli
from twat_text.aps import books, semantics


@pytest.mark.parametrize("entry", [cli.main, twat_text.main, cli.cmd_clean])
@pytest.mark.parametrize(
    "flag, expected", [("=false", "ABC"), ("=FALSE", "ABC"), ("=True", "abc"), ("", "abc"), ("=nope", None)]
)
def test_clean_switch(entry, flag, expected, monkeypatch, capsys) -> None:
    verb = [] if entry is cli.cmd_clean else ["clean"]
    monkeypatch.setattr(sys, "argv", ["twat-text", *verb, "ABC", "--lowercase" + flag])
    if expected is None:
        with pytest.raises(SystemExit):
            entry()
    else:
        entry()
        assert capsys.readouterr().out.strip() == expected


@pytest.mark.parametrize("entry", [books.main, semantics.main])
def test_status_switches(entry, tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    argv = ["aps", "status", "--work=2024_01", "--verbose=false"]
    for flag in ("--unknown", "--verbose=true", "--help"):
        monkeypatch.setattr(sys, "argv", [*argv, flag])
        if flag == "--help":
            entry()
        else:
            with pytest.raises(SystemExit, match="2"):
                entry()
        assert not list(tmp_path.iterdir())
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", argv)
    entry()
    assert Path("2024_01").is_dir()
    assert not capsys.readouterr().err
