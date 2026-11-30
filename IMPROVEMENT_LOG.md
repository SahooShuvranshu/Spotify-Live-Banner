# Improvement Log — Spotify Live Banner

## Iteration 1 — Security, XSS Remediation & HTTP Error Semantics
- **THINK**: Security probing revealed `/about?theme=<script>alert(1)</script>` returned HTTP `500` with raw unescaped user input and full Python traceback leaked in HTML (`raw_script_in_body=True`), and invalid query params returned `500` instead of `400`. Ruff reported 95 lint warnings.
- **IDEATE**:
  1. Simple `escape()` inside existing `except Exception`.
  2. Resilient `/about` param handling + `400` SVG on invalid input.
  3. Centralized `_render_error_svg()` + `@app.after_request` security headers (`X-Content-Type-Options: nosniff`, `Referrer-Policy`) + semantic HTTP codes (`400`/`502`/`503`) + resilient `make_about_page()`.
- **CHOOSE & IMPLEMENT**: Selected (3) in `source/app/__init__.py` and `source/app/modules/functions.py`; added regression tests in `tests/test_app.py`.
- **VERIFY**:
  - `unittest`: **12/12 passed** (`0.084s`) including `test_about_xss_and_invalid_query_safe`.
  - `mypy`: **0 issues** in 8 files.
  - `ruff check`: `95 -> 90` errors.
- **SCORE**: Correctness `8/10`, Performance `8/10`, Code Quality `7/10`, Security `9/10`, Readability `8/10`.
- **WHAT'S LACKING**: Caches and `HTTP_SESSION` are not thread-safe under Gunicorn `--threads 4`; `COLOR_CACHE` lacks eviction in `get_color_from_url()`; 90 Ruff warnings remain; `widget.html` has unused `theme=apple` CSS.
- **NEXT**: Unify caches into a thread-safe `TTLCache` + thread-local `requests.Session()`.

## Iteration 2 — Thread-Safe `TTLCache`, Connection Pooling & Modern Annotations
- **THINK**: Under Gunicorn `--workers 2 --threads 4`, global `OrderedDict` caches had no locking, `COLOR_CACHE` had no eviction bound in `get_color_from_url()`, and legacy `Dict`/`Optional` annotations triggered 90 Ruff warnings.
- **IDEATE**:
  1. Add a single global lock around existing dicts.
  2. Build a generic `TTLCache[T]` with `threading.RLock()` and bounded LRU eviction + `HTTPAdapter(pool_connections=16, pool_maxsize=16)`.
  3. Build `TTLCache[T]` + thread-local `Session` + migrate `functions.py` to PEP 585/604 annotations.
- **CHOOSE & IMPLEMENT**: Implemented (3) in `source/app/modules/functions.py` and added an 8-thread stress test (`test_ttl_cache_thread_safety_and_eviction`) in `tests/test_app.py`.
- **VERIFY**:
  - `unittest`: **13/13 passed** (`0.079s`).
  - `mypy`: **0 issues** in 8 files.
  - `ruff check`: `90 -> 37` errors.
- **SCORE**: Correctness `9/10`, Performance `8.5/10`, Code Quality `8.5/10`, Security `9/10`, Readability `8.5/10`.
- **WHAT'S LACKING**: 37 Ruff errors (`TRY004`, `BLE001`, `PLW1508` `PORT` default bug in `main.py`), `theme=apple` CSS unreachable in `parsed_arguments.py`.
- **NEXT**: Fix all remaining Ruff diagnostics, `PORT` bug, and `THEME.APPLE`.

## Iteration 3 — Zero-Lint Code Quality, `PORT` Bug Fix & `THEME.APPLE`
- **THINK**: Ruff flagged `PLW1508` in `source/main.py` (`os.environ.get("PORT", 8080)` passing `int` instead of `"8080"`), `TRY004` (`ValueError` on `isinstance` checks), blind `Exception` catches in `functions.py`, and `THEME` lacked `APPLE` despite `widget.html` having `theme == 'apple'` styles.
- **IDEATE**:
  1. Auto-fix imports/typing only.
  2. Fix `TRY004`, `PLW1508`, `BLE001` with specific exceptions + debug logging.
  3. Full Ruff cleanup (0 errors) + `THEME.APPLE` + `(ValueError, TypeError)` handling in `catch_all`.
- **CHOOSE & IMPLEMENT**: Selected (3) across `colors.py`, `environment_variables.py`, `main.py`, `parsed_arguments.py`, `functions.py`, `__init__.py`, and `tests/test_app.py`.
- **VERIFY**:
  - `ruff check source tests`: **0 errors** (`37 -> 0`).
  - `mypy`: **0 issues** in 8 files.
  - `unittest`: **13/13 passed** (`0.089s`).
- **SCORE**: Correctness `9/10`, Performance `8.5/10`, Code Quality `9.5/10`, Security `9/10`, Readability `9.5/10`.
- **WHAT'S LACKING**: Non-deterministic `randint()` in EQ bars prevents `ETag`/`304 Not Modified` caching on `/`, and `prepare_widget_template_variables()` looks up album art twice when `adaptive=true`.
- **NEXT**: Benchmark `/` SVG rendering, replace `randint` with deterministic track-seeded timings, add `ETag`/`304 Not Modified`, and unify image+color loading.

## Iteration 4 — Single-Pass Cover/Color Resolution, Deterministic Equalizer & ETag/304 Caching
- **THINK**: Profiling 100 SVG requests (`/?provider=listenbrainz&theme=glass&adaptive=true`) revealed `89,898.99 ms` (~900 ms/req) because `get_color_from_url()` missed cache and executed duplicate network retries on failures, `prepare_widget_template_variables()` loaded cover art twice, and `randint()` prevented HTTP `ETag` / `304 Not Modified` caching.
- **IDEATE**:
  1. Only cache failures in `COLOR_CACHE` (still duplicates lookup paths).
  2. Add `get_base_64_track_image_with_url()` to resolve artwork and color in one pass.
  3. Unify artwork+color resolution (`get_base_64_track_image_with_url()` + Base64 fallback decode) + deterministic BLAKE2b track-seeded EQ timings + HTTP `ETag` / `304 Not Modified` negotiation in `catch_all()`.
- **CHOOSE & IMPLEMENT**: Implemented (3) across `source/app/modules/functions.py`, `source/app/__init__.py`, and added conditional `304` assertions in `tests/test_app.py`.
- **VERIFY**:
  - `ruff check source tests`: **0 errors** (`All checks passed!`).
  - `mypy`: **0 issues** in 8 files.
  - `unittest`: **13/13 passed** (`0.166s`).
  - Benchmark (`100` SVG requests): **`89,898.99 ms -> 201.01 ms`** (~447× faster); `unique_etags=1`; `If-None-Match` returns HTTP `304` with `0` bytes.
- **SCORE**: Correctness `9.5/10`, Performance `9.5/10`, Code Quality `9.5/10`, Security `9.5/10`, Readability `9.5/10`.
- **WHAT'S LACKING**: Final adversarial edge-case review (`artists: []`, `album: None`, malformed payloads, XML/HTML escaping in SVG) and updating `.github/workflows/ci.yml` to run `ruff` & `mypy`.
- **NEXT**: Run final adversarial test battery, fix any edge cases discovered, and update CI workflow.

## Iteration 5 — Final Adversarial Review & Hardening
- **THINK**: Adversarial probing with malformed track dicts (`{"name": None, "artists": [], "album": None}`) triggered `IndexError: list index out of range` in `prepare_widget_template_variables()` and `get_base_64_track_image_with_url()`. CI workflow also needed `ruff` and `mypy` gates.
- **IDEATE**:
  1. Add quick `try/except IndexError` around `track["artists"][0]`.
  2. Guard `album`, `images`, `artists`, and `name` structurally with type checks + add adversarial unit test + CI gates.
  3. Structural guards + SVG XSS escaping verification (`<script>alert(1)</script>` in track title) + Ruff/Mypy enforcement in `.github/workflows/ci.yml`.
- **CHOOSE & IMPLEMENT**: Implemented (3) in `source/app/modules/functions.py`, `tests/test_app.py`, and `.github/workflows/ci.yml`.
- **VERIFY**:
  - `ruff check source tests`: **0 errors** (`All checks passed!`).
  - `mypy`: **0 issues** in 8 files (`strict = True`).
  - `unittest`: **14/14 passed** (`0.100s`).
  - `py_compile` & JSON validation (`app.json`, `railway.json`, `source/vercel.json`): **Passed (`ALL_ADVERSARIAL_CHECKS_PASSED`)**.
- **FINAL SCORES**:
  - **Correctness**: `9.5/10`
  - **Performance**: `9.5/10`
  - **Code Quality**: `9.5/10`
  - **Security**: `9.5/10`
  - **Readability**: `9.5/10`
- **REMAINING RISKS**: In-memory `TTLCache` is per-worker (`gunicorn --workers 2`) and ephemeral on serverless cold starts (Redis would be needed for multi-instance shared caching); live upstream API responses depend on third-party uptime (ListenBrainz, CAA, iTunes, Spotify, Last.fm).
