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

解析器测试包含离线回归用例和真实站点集成用例。集成测试使用 `.env.test` 的配置并下载媒体，可能受凭证、限流、CDN 链接过期或站点变更影响。媒体测试需要 FFmpeg，YouTube 和 TikTok 测试需要 Deno。HTML 渲染测试使用项目依赖 `takumi-py`。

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
- `renders/__init__.py` 在导入时根据 `parser_render_type` 选择渲染器。`DefaultRenderer` 直接发送文本和媒体，`CommonRenderer` 生成 PIL 卡片，`takumi` 和 `htmlrender` 均使用 `HtmlRenderer` 通过 `takumi-py` 渲染模板。`BaseRenderer` 负责媒体解析、合并转发、图片缓存和链接追加。
- `helper.py` 封装适配器差异，将本地路径或字节转换为 Alconna UniSeg 消息段并构造转发消息。`parser_reaction_enabled` 控制解析命令的表情回应，默认开启。

## Tests

`tests/conftest.py` initializes NoneBot once per session, registers the OneBot V11 adapter, loads the plugin from `pyproject.toml`, and forces async tests onto a session-scoped event loop. Test organization follows the runtime layers:

- `tests/others/`: plugin loading, matching/utilities, serialization, and downloader behavior.
- `tests/parsers/`: live platform parsing and media-download integration tests.
- `tests/renders/`: font/resource tests and PIL-versus-HTML rendering. The render suite writes `render_result_combined.md` and images beneath the local cache for CI reporting.
