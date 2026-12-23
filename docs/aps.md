# Proposition segmentation (APS)

<!-- this_file: docs/aps.md -->

`twat_text.aps` rewrites long Markdown corpora into *atomic propositions*: short, self-contained
sentences that each carry one fact, with paragraph structure preserved. Headings, code blocks and
tables are protected and copied through unchanged.

It is built for runs that take hours over many files, where a crash, a timeout or a provider that
silently changes behaviour must never corrupt finished work.

```bash
pip install "twat-text[aps]"
```

## Pipeline

| Module                    | Command              | What it does                                                     |
| ------------------------- | -------------------- | ---------------------------------------------------------------- |
| `twat_text.aps.books`     | `twat-aps-books`     | Chunk sources, dispatch APS jobs, publish accepted output        |
| `twat_text.aps.quality`   | `twat-aps-quality`   | Audit accepted output against the source and calibrate reviewers |
| `twat_text.aps.semantics` | `twat-aps-semantics` | Extract a semantic hierarchy from accepted APS output            |
| `twat_text.aps.transport` | —                    | One raw POST per attempt, run in a killable worker process       |
| `twat_text.aps.unorouter` | —                    | Direct dispatch to pinned free UnoRouter models                  |

Each command is also runnable as `python -m twat_text.aps.<module> --help`.

## Books

Put each book in its own subdirectory under a root. For generation, ask the owner for the
private `freellm.py` script. It is unavailable on PyPI. Neither `aps` nor `all`
includes it. Install its imports with `pip install openai fire python-dotenv` in the same environment.
Set `TWAT_TEXT_FREELLM_PATH` to the directory containing the script. It must provide
`setting("FREELLMAPI_API_KEY", "FREE_LLMAPI_API_KEY")` returning a nonempty key and
`base_url()` returning an HTTP(S) gateway base URL. A missing bridge stops generation before
a job is claimed or an attempt is recorded. Direct live calibration and review use the same
script’s `setting()` to read `UNOROUTER_API_KEY`. Recorded review works offline.

```bash
twat-aps-books prepare --root docs/ --work work/ --output out/
twat-aps-books status  --root docs/ --work work/
twat-aps-books run     --root docs/ --work work/ --output out/ \
  --models freellm:unorouter:solar-pro4:free,freellm:unorouter:step-5-preview:free
```

- **State** lives in `work/aps.sqlite3` (WAL). Every raw response is committed before it is
  validated, so a crash never loses a paid-for or rate-limited answer.
- **Fingerprints** cover sources, prompt, processor code, chunker, tokenizer and dependency
  versions. If any of them changes, the run stops rather than mixing incompatible output.
  Upgrading `twat-text` therefore starts a new work directory.
- **Routes** for generation must name at least two distinct models. Separate models in
  `--models` and directories in `--root` with commas. FreeLLM routing trusts the gateway
  to enforce free-only service. APS checks selector syntax and does no gateway price check.
  Verify availability, pricing and privacy before sending your corpus.
- **Publication** checks all accepted destinations against every registered source before writing.
  Use `--overwrite` to replace existing Markdown outputs or the semantic `current.json` pointer.
  Published books, the pointer and snapshot files must be regular files with no other links.
  APS rejects symlinks, including redirected snapshot directories, even with `--overwrite`.
  Only reviewed books are published.
- **Retries**: an explicit rejection is retried on a different model, up to 3 attempts. 5xx
  responses, redirects, timeouts and malformed bodies are recorded as `unknown` and never retried,
  because the request may still have been billed or executed.
- **Context**: each target chunk is sent with up to 6 neighbouring fragments (at most 6000
  characters) as JSON context.
- A file lock prevents two runs from sharing a work directory.

The system prompt ships as `aps-prompt.txt` inside the package.

## Paths and environment

| Variable                 | Default        | Purpose                                              |
| ------------------------ | -------------- | ---------------------------------------------------- |
| `TWAT_TEXT_APS_BASE`     | `./_private`   | Base for default `--work` and `--output` paths       |
| `TWAT_TEXT_FREELLM_PATH` | Python import path | Directory containing the private `freellm.py` |

Pass `--work` and `--output` explicitly in scripts; the defaults exist for interactive use.

## Quality and semantics

`twat-aps-quality status|review-live|review-recorded|calibrate-live|calibration-inputs|check-calibration`
reviews accepted chunks against their sources and holds anything whose provenance or billing
evidence is incomplete. A calibration fixture ships with the package.

`twat-aps-semantics verify-input|run|status|reconcile-job --task1-db work/aps.sqlite3 --aps-output out/`
reads only accepted output and keeps its own `semantics.sqlite3`.
