# this_file: src/twat_text/__main__.py
"""CLI entry point for twat-text."""

from __future__ import annotations

from typing import Literal

from twat.common.cli import run_cli

from twat_text import __version__, clean_text, convert_text, estimate_tokens, summarize

# ISO 639-1 assignments from iso-codes, iso_639-2.json (alpha_2).
ISO_639_1 = frozenset(
    """
aa ab ae af ak am an ar as av ay az ba be bg bi bm bn bo br bs ca ce ch co cr cs cu cv cy da de dv dz ee el en
eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik io is it iu ja
jv ka kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb
nd ne ng nl nn no nr nv ny oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq
sr ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi yo za zh zu
""".split()
)


def _version() -> str:
    """Print the installed twat-text version."""
    return __version__


def _markdown(
    text: str,
    *,
    source: Literal["plain", "markdown", "html"] = "markdown",
    target: Literal["plain", "html"] = "plain",
) -> str:
    """Convert TEXT between markdown/html/plain formats (source→target)."""
    return convert_text(text, source=source, target=target)


def _detect_lang(text: str) -> str:
    """Detect the language of TEXT (returns ISO 639-1 code via twat_llm)."""
    prompt = "Identify the language. Return only its ISO 639-1 code.\n\n$input"
    code = summarize(text, instruction=prompt).strip().lower()
    if code not in ISO_639_1:
        msg = "Expected an ISO 639-1 language code from the model"
        raise ValueError(msg)
    return code


def _summarize(text: str, *, instruction: str | None = None) -> str:
    """Summarize TEXT via twat_llm (optional INSTRUCTION prompt)."""
    return summarize(text, instruction=instruction)


COMMANDS: dict[str, object] = {
    "version": _version,
    "tokenize": estimate_tokens,
    "clean": clean_text,
    "markdown": _markdown,
    "detect-lang": _detect_lang,
    "summarize": _summarize,
}


def main() -> None:
    """twat-text: text processing utilities."""
    run_cli(COMMANDS, name="twat-text")


def cmd_version() -> None:
    """twat-text version."""
    run_cli(_version, name="twat-text-version")


def cmd_tokenize() -> None:
    """Estimate token count for text."""
    run_cli(estimate_tokens, name="twat-text-tokenize")


def cmd_clean() -> None:
    """Clean and normalize text."""
    run_cli(clean_text, name="twat-text-clean")


def cmd_markdown() -> None:
    """Convert text between markdown/html/plain formats."""
    run_cli(_markdown, name="twat-text-markdown")


def cmd_detect_lang() -> None:
    """Detect language of text."""
    run_cli(_detect_lang, name="twat-text-detect-lang")


def cmd_summarize() -> None:
    """Summarize text via twat_llm."""
    run_cli(_summarize, name="twat-text-summarize")


if __name__ == "__main__":
    main()
