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


@pytest.mark.parametrize(
    ("source", "target", "text", "expected"),
    [
        (
            "markdown",
            "html",
            "# hi\n\n- *one*\n- [two](/url) `a_b`\n\n```\nx < y\n```",
            (
                '<h1>hi</h1>\n<ul>\n<li><em>one</em></li>\n<li><a href="/url">two</a> <code>a_b</code></li>\n'
                "</ul>\n<pre><code>x &lt; y\n</code></pre>"
            ),
        ),
        ("markdown", "html", "<script>bad()</script>", "<p>&lt;script&gt;bad()&lt;/script&gt;</p>"),
        (
            "markdown",
            "html",
            "| a |\n|---|\n| b |",
            "<table>\n<thead>\n<tr>\n<th>a</th>\n</tr>\n</thead>\n<tbody>\n<tr>\n<td>b</td>\n</tr>\n</tbody>\n</table>",
        ),
        ("plain", "html", "# hi\n\n<a>", "<p># hi</p>\n<p>&lt;a&gt;</p>"),
        ("markdown", "plain", "# hi\n\n1. [one](/url)\n2. `a_b &lt;`", "hi\n\none\n\na_b &lt;"),
        (
            "html",
            "plain",
            '<h1>hi</h1><ul><li><a href="/url">one</a></li><li><code>a_b &amp;lt;</code></li></ul>',
            "hi\n\none\n\na_b &lt;",
        ),
    ],
)
def test_markdown_command(
    source: str, target: str, text: str, expected: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with patch("sys.argv", ["twat-text", "markdown", text, f"--source={source}", f"--target={target}"]):
        cli.main()
    assert capsys.readouterr().out.strip() == expected
