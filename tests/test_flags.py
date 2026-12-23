# this_file: tests/test_flags.py
"""CLI booleans through the real parsers, and publication over a source."""

import sys
from pathlib import Path

import pytest

from twat_text import __main__ as cli
from twat_text import twat_text
from twat_text.aps import books


def _run(monkeypatch: pytest.MonkeyPatch, entry, *args: str) -> None:
    monkeypatch.setattr(sys, "argv", ["twat-text", *args])
    entry()


@pytest.mark.parametrize("entry", [cli.main, twat_text.main], ids=["fire", "argparse"])
@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        (["--lowercase=false"], "ABC"),
        (["--lowercase=FALSE"], "ABC"),
        (["--lowercase=True"], "abc"),
        (["--lowercase"], "abc"),
    ],
)
def test_clean_when_lowercase_given_then_parsed_as_boolean(
    entry, flags: list[str], expected: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(monkeypatch, entry, "clean", "ABC", *flags)
    assert expected in capsys.readouterr().out


@pytest.mark.parametrize("entry", [cli.main, twat_text.main], ids=["fire", "argparse"])
def test_clean_when_value_is_not_boolean_then_refused(entry, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit):
        _run(monkeypatch, entry, "clean", "ABC", "--lowercase=nope")


def test_publish_guard_when_target_links_to_a_source_then_refused(tmp_path: Path) -> None:
    source = tmp_path / "chapter.md"
    source.write_text("original")
    target = tmp_path / "book.md"
    target.hardlink_to(source)
    with pytest.raises(ValueError, match="source file"):
        books._refuse_source(target, [str(source)])
