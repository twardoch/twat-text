# this_file: tests/test_cli.py
"""CLI tests for twat-text entry points."""

from __future__ import annotations

import subprocess
import sys
from unittest.mock import patch

import pytest

from twat_text import __main__ as cli


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "twat_text", *args],
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("args", [(), ("tokenize",), ("clean",), ("markdown",), ("summarize",), ("detect-lang",)])
def test_help_exits_zero(args: tuple[str, ...]) -> None:
    result = _run(*args, "--help")
    assert result.returncode == 0, result.stderr
    assert "twat-text" in result.stdout + result.stderr


def test_version_subcommand():
    """twat-text version should print a semver string."""
    result = _run("version")
    assert result.returncode == 0, result.stderr
    out = result.stdout.strip()
    assert out, "Expected version string"
    parts = out.split(".")
    assert len(parts) >= 2, f"Unexpected version format: {out!r}"


@pytest.mark.parametrize(
    ("args", "output"),
    [
        (["clean", "2024_01"], "2024_01"),
        (["clean", "  hello   world  "], "hello world"),
        (["tokenize", "Hello world"], "3"),
        (["markdown", "**bold** text", "--source=markdown", "--target=plain"], "bold text"),
    ],
)
def test_text_commands(args: list[str], output: str) -> None:
    result = _run(*args)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == output


def test_summarize_validates_before_calling_llm() -> None:
    with patch("twat_text.twat_text._twat_llm") as llm:
        llm.return_value.summarize_text.return_value = "summary"
        with patch("sys.argv", ["twat-text-summarize", "hello", "--unknown"]):
            with pytest.raises(SystemExit) as exc:
                cli.cmd_summarize()
            assert exc.value.code == 2
        with patch("sys.argv", ["twat-text", "summarize", "hello", "--help"]):
            cli.main()
        llm.assert_not_called()


def test_detect_lang_requests_and_checks_iso_code(capsys: pytest.CaptureFixture[str]) -> None:
    with patch("twat_text.twat_text._twat_llm") as llm, patch("sys.argv", ["twat-text-detect-lang", "Bonjour"]):
        summarize = llm.return_value.summarize_text
        summarize.side_effect = [" FR\n", "zz", "French"]
        cli.cmd_detect_lang()
        assert capsys.readouterr().out == "fr\n"
        assert summarize.call_args.args == ("Bonjour",)
        assert "ISO 639-1" in summarize.call_args.kwargs["instruction"]
        for _ in range(2):
            with pytest.raises(SystemExit) as exc:
                cli.cmd_detect_lang()
            assert exc.value.code == 1
            assert "ISO 639-1" in capsys.readouterr().err
