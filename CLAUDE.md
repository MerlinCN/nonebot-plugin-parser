# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development commands

This is a Python 3.10+ `src`-layout project managed by uv.

```bash
# Install the locked development environment (includes test and optional extras)
uv sync --locked

# Build wheel and source distribution
uv build

# Lint and formatting
ruff check .
ruff format --check .
ruff format .

# Static type checking (matches CI)
uvx basedpyright

# Run all tests
uv run pytest

# Run one test area, file, or test
uv run pytest tests/others
uv run pytest tests/parsers/test_douyin.py
uv run pytest tests/parsers/test_douyin.py::test_common_video

# Run the same test groups used by CI
uv run poe test-other
uv run poe test-parser
uv run poe test-render

# Run all pre-commit hooks and the spelling check used by CI
uvx prek run --all-files
uvx typos
```

Parser tests are live integration tests against third-party sites and download real media; they can fail because of credentials, rate limits, expired CDN URLs, or upstream changes. They use values from `.env.test`. Parser/media tests require FFmpeg, YouTube/TikTok tests require Deno for yt-dlp, and render tests require the html-rendering extras plus Chromium:

```bash
uv run playwright install chromium-headless-shell
```

CI tests Python 3.10–3.14 against both supported Pydantic generations. To reproduce either dependency variant:

```bash
uv sync --locked --group pydantic-v1
uv sync --locked --group pydantic-v2
```

## Architecture

The package is a NoneBot2 plugin whose runtime path is:

`incoming UniMsg -> keyword/regex rule -> platform parser -> ParseResult -> renderer -> UniMessage`

- `src/nonebot_plugin_parser/__init__.py` is the plugin bootstrap. Importing it loads configuration and matchers, registers plugin metadata, schedules the daily cache cleanup, and thereby initializes most runtime singletons.
- `config.py` defines all `parser_*` NoneBot settings and exposes the import-time `pconfig` singleton. Cache, config, and persistent data paths come from `nonebot_plugin_localstore`; tests set it to use repository-local directories.
- `matchers/rule.py` normalizes plain text and supported JSON-card messages, then applies keyword-first regex matching. `matchers/filter.py` implements persistent per-group enable/disable state. `matchers/__init__.py` registers one matcher at driver startup, routes a match to a parser, caches `ParseResult` objects, selects a renderer, and sends each rendered message. It also owns the `bm`, `ym`, and `blogin` commands.

### Parser registration and result model

- Platform implementations live under `parsers/`. A parser subclasses `BaseParser`, declares a class-level `Platform`, and decorates URL handlers with `@handle(keyword, pattern)`.
- `BaseParser.__init_subclass__` discovers decorated methods and registers concrete subclasses. For a parser to become active, its module must also be imported by `parsers/__init__.py`; YouTube and TikTok are imported only when the optional `yt_dlp` dependency is available.
- `BaseParser.parse()` dispatches by the keyword saved by the matcher. Short-link handlers normally call `parse_with_redirect()`, which resolves the redirect and dispatches again through the same parser's registered URL patterns.
- Parsers return the shared `ParseResult` graph from `parsers/data.py`: platform/author metadata plus media in `contents`, mixed text/images in `graphics`, and an optional nested `repost`. Keep platform-specific API response schemas close to their parser; the project primarily uses `msgspec.Struct` for those wire models.
- Media downloads are intentionally lazy. Parser helpers create `PathTask` wrappers around scheduled downloads, and renderers await those tasks only when the corresponding media is needed. This allows avatar, cover, image, audio, and video work to overlap and lets rendering suppress individual media failures where appropriate.

### Downloading, rendering, and messaging

- `download/` owns global downloader instances. `StreamDownloader` streams through httpx, retries HTTP failures with curl-cffi, enforces configured file-size limits, and stores files in the localstore cache. `YtdlpDownloader` is an optional wrapper for YouTube/TikTok extraction and downloads. FFmpeg transformations and cache-safe file operations are in `utils.py`.
- `renders/__init__.py` selects one renderer from `parser_render_type` at import time. `DefaultRenderer` emits text and media directly, `CommonRenderer` builds the default PIL card, and `HtmlRenderer` uses the optional HTML renderer. `BaseRenderer` contains shared media resolution, merged-forward behavior, rendered-image caching, and URL appending.
- `helper.py` is the adapter-neutral boundary. It converts local paths/bytes into Alconna UniSeg segments, constructs forwarded messages, and manages reaction status around parser commands. Keep adapter-specific concerns out of parsers and renderers when this layer can express them.

## Tests

`tests/conftest.py` initializes NoneBot once per session, registers the OneBot V11 adapter, loads the plugin from `pyproject.toml`, and forces async tests onto a session-scoped event loop. Test organization follows the runtime layers:

- `tests/others/`: plugin loading, matching/utilities, serialization, and downloader behavior.
- `tests/parsers/`: live platform parsing and media-download integration tests.
- `tests/renders/`: font/resource tests and PIL-versus-HTML rendering. The render suite writes `render_result_combined.md` and images beneath the local cache for CI reporting.
