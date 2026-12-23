# twat-text

`twat-text` is the user-facing text utility package in the twat ecosystem.

It keeps deterministic text algorithms local and delegates LLM-powered operations to `twat_llm` through a narrow adapter. Generated images, video, audio, and speech belong in `twat_genai` and media domain packages, not here.

## Install

```bash
pip install twat-text
```

Requires Python 3.12 or later.

## Deterministic API

```python
from twat_text import clean_text, chunk_text, extract_emails, convert_text, estimate_tokens

text = clean_text(" “Hello”\tworld ")
chunks = chunk_text(long_document, max_chars=2000, overlap=100)
emails = extract_emails("Ada <ada@example.com>")
plain = convert_text("<p>Hello &amp; welcome</p>", source="html", target="plain")
tokens = estimate_tokens(plain)
```

Available deterministic helpers include:

- `normalize_text` and `clean_text`
- `chunk_text` and `context_window_chunks`
- `extract_urls`, `extract_emails`, and `extract_numbers`
- `markdown_to_plain`, `html_to_plain`, `plain_to_html`, and `convert_text`
- `estimate_tokens`

## LLM-backed API

```python
from twat_text import summarize, rewrite, extract_structured, classify

summary = summarize(long_text)
rewrite = rewrite(draft, instruction="Make this friendlier")
data = extract_structured(note, schema_hint="Return JSON with date and total")
label = classify(message, labels=["support", "sales", "spam"])
```

These functions import `twat_llm` only when called, so deterministic utilities stay dependency-light and testable.

## CLI

```bash
twat-text clean "  Hello   world  " --lowercase=false
twat-text tokenize "Hello world" --chars-per-token 3
twat-text markdown "<p>Hello</p>" --source html --target plain
# With twat-text[llm] and a configured provider
twat-text summarize "long text..."
twat-text detect-lang "Bonjour"
```

Use full option names. `--help` shows usage without executing the command.
The host also accepts these commands as `twat text ...` and adds `chunk`, `convert` and `rewrite`.

## Proposition segmentation (APS)

`twat_text.aps` rewrites Markdown books into self-contained propositions and records progress in SQLite.
Put each book in its own subdirectory of `docs/`. Preparation works offline. Generation requires
the owner's private `freellm.py` script. Neither `aps` nor `all` installs it from PyPI.
Ask the owner for the script and set `TWAT_TEXT_FREELLM_PATH` to
its directory. Its `setting("FREELLMAPI_API_KEY", "FREE_LLMAPI_API_KEY")` must return a key
and `base_url()` an HTTP(S) gateway URL. Direct live review also needs `UNOROUTER_API_KEY`.
APS trusts the gateway to enforce free routing and does no price check.
Confirm both routes are available and free before sending text.

```bash
pip install "twat-text[aps]" openai fire python-dotenv
twat-aps-books prepare --root docs/ --work work/ --output out/
twat-aps-books run --root docs/ --work work/ --output out/ \
  --models freellm:unorouter:solar-pro4:free,freellm:unorouter:step-5-preview:free
```

See [docs/aps.md](docs/aps.md) for the quality audit and semantic hierarchy commands.

## Development

```bash
uvx hatch test
uvx ruff check --no-fix src tests
uvx ruff format --check src tests
uv build
```

The compatibility `Config` and `process_data` API remains available, but `process_data` now returns cleaned text, chunks, simple extracted values, and an estimated token count instead of an empty placeholder.
