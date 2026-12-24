# Changelog

<!-- this_file: CHANGELOG.md -->

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.0.3] - 2026-12-24

### Documentation

- The code is the same as in the previous version.
- `AGENTS.md` describes the layout, rules, checks and release of this package.
- Finished and outdated entries are gone from the planning files.

## [3.0.2] - 2026-12-23

### Upgrading

- APS work folders are tied to the version that made them. Finish open APS runs with 3.0.0 first, or
  start them again in a new work folder. Older folders are refused, not changed. Reviewer
  calibrations must be repeated.

### Fixed

- On Windows, APS publishes books with the exact line endings of the accepted text. Before,
  every line ending was changed and semantic verification rejected the published books.
- APS reads its prompts, evidence, recordings and recovered responses as UTF-8 on every system.
- Semantic snapshots use the same line endings, and `current.json` the same `/` path separator,
  on every system.
- `twat-aps-books` closes its database when a command finishes or fails.

## [3.0.0]

### Changed

- Use the twat 3 launcher throughout. Numeric-looking strings stay intact. Help never runs a
  command. Unknown, abbreviated and repeated options fail before dispatch. Use full option
  names, `--lowercase=false` for a false switch, and `-h` or `--help` for help.
- Pass multiple APS roots or models as one comma-separated `--root` or `--models` value.
- APS requires `--overwrite` to replace published books or the semantic `current.json` pointer.
  All accepted book destinations are checked against every registered source before publication.
- Require Python 3.12 or later.
- `markdown-it-py` is now a core dependency.
- A missing optional dependency now raises an error naming the extra.
- The `all` extra includes the APS dependencies.

### Fixed

- APS commands now lock their work directory on Windows without requiring Unix-only `fcntl`.

- Markdown to HTML preserves headings, lists, emphasis, links, code and tables while escaping raw HTML.
- Plain text conversion preserves punctuation in code and decodes HTML entities once.

- APS checks the private FreeLLM bridge before claiming work. Configure its directory with
  `TWAT_TEXT_FREELLM_PATH`. Free-only pricing depends on the gateway.
- `detect-lang` requests and validates an ISO 639-1 language code.
- Command line switches accept `=true` or `=false` and reject other values.
- APS checks all book destinations against the sources and live database before publication.
  It creates and resolves the output directory first so paths like `out/fresh/..` cannot
  hide a linked destination until after another book has been replaced.
  It rejects linked book outputs, semantic pointers and snapshot files even with `--overwrite`.
- The frozen APS calibration files had been reformatted, breaking their recorded checksum.
- The test environment now installs the APS dependencies.

## Before 3.0.0

### Added

- `twat_text.aps`: Abstractive Proposition Segmentation for long Markdown corpora (`books`,
  `quality`, `semantics`, `transport`, `unorouter`), with `twat-aps-books`, `twat-aps-quality` and
  `twat-aps-semantics` scripts and an `aps` extra. Work paths default to `./_private` or
  `TWAT_TEXT_APS_BASE`; workers run as `python -m twat_text.aps.<module>`.
- APS test suite under `tests/aps/`; CI installs the `aps` extra.
- `docs/aps.md`.
- MkDocs Material documentation site (`mkdocs.yml`, `docs/`) with index, CLI reference, and API reference pages.

### Fixed

- APS rollback notes work on Python 3.10 (`__notes__` instead of `add_note`).

### Changed

- `build.sh --docs` mode; `publish.sh` triggers the GitHub release workflow.

## [v0.1.0] - 2026-06-29

Full rewrite of the text-processing core with a complete public API, Fire CLI, and LLM adapter.

### Added

- Deterministic helpers: `normalize_text`, `clean_text`, `chunk_text`, `context_window_chunks`,
  `extract_urls`, `extract_emails`, `extract_numbers`, `markdown_to_plain`, `html_to_plain`,
  `plain_to_html`, `convert_text`, `estimate_tokens`.
- LLM-backed helpers (lazy import of `twat_llm`): `summarize`, `rewrite`, `extract_structured`, `classify`.
- Fire-based CLI with subcommands: `version`, `tokenize`, `clean`, `markdown`, `summarize`, `detect-lang`.
- Standalone entry-points: `twat-text-version`, `twat-text-tokenize`, `twat-text-clean`,
  `twat-text-markdown`, `twat-text-summarize`, `twat-text-detect-lang`.
- `twat.plugins` entry-point so the host `twat` dispatcher exposes it as `twat text ...`.
- Compatibility `Config` dataclass and `process_data` function that clean, chunk, and extract from list data.
- `py.typed` marker for PEP 561 compliance.
- Full test suite (21 tests) covering deterministic helpers, LLM adapter mocking, and CLI invocation.
- GitHub Actions CI: ruff lint + format check, pytest matrix (Python 3.10–3.12), build verification.

## [v0.0.1] - 2025-02-15

Initial release of the twat-text package.

### Added

- Basic project structure with modern Python packaging (hatchling + hatch-vcs, PEP 621).
- Initial `twat_text.py` skeleton with type hints and `process_data` placeholder.
- Development workflow with Hatch, ruff, mypy.
- MIT License.

[unreleased]: https://github.com/twardoch/twat-text/compare/v0.1.0...HEAD
[v0.0.1]: https://github.com/twardoch/twat-text/releases/tag/v0.0.1
[v0.1.0]: https://github.com/twardoch/twat-text/compare/v0.0.1...v0.1.0
