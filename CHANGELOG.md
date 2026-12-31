# Changelog

## 0.6.0 (2026-12-31)

Evidence layer. A result is only worth comparing when you know what run produced it.

The evidence layer is covered by tests, but it has not been checked against a finished backtest from a real
terminal yet. Please open an issue if `date_range`, `provenance` or `diff_runs` disagrees with your report.

### Added
- **`date_range` on every backtest run**: what the ini asked for, what the run actually covered,
  and `matched`. The effective range is taken from the report's `Period:` cell, falling back to the
  tester journal's `start time changed to …`. A run that quietly covered a shorter period now says so
  in `warnings` instead of looking like a normal result. Without dates from a report `matched` is null and
  the effective range is empty: the requested dates are never passed off as covered.
- **`provenance` on every backtest run**: the ini path and its sha256, the `[Tester]` fields, the
  `.ex5` that ran (path, sha256, mtime), and the terminal (exe, data folder, hash, edition, build
  parsed from the journal, `[Common] Server`). Credentials are never recorded. Persisted with the run
  under `.mt5tmp/runs/<id>.json`, so an old run can still be identified months later.
- **`comparability` on `compare_reports`**: two reports are only comparable when symbol, model,
  deposit, currency, leverage, broker and the tested period agree. A differing `expert` is a note, not
  a blocker (comparing two EAs is a valid thing to do). With `guards`, an incomparable pair is itself a
  violation, because the percentages would otherwise be measuring the setup instead of the change.
- **`diff_runs`** (new tool, 28 total): compare two runs across code, config and environment before
  comparing their numbers. `attributable` is true only when a single axis changed over the same
  effective period; otherwise `conclusion` says what changed and that the evidence cannot explain the
  difference. Two runs with no recorded difference are reported as noise, not explained. A run that did
  not finish or left no report is never used to explain anything.
- `parser_version` alongside every parsed result (`read_tester_report`, journal notes, run records), so
  a parser fix can be re-run over old runs instead of silently changing their meaning.
- `read_tester_report` returns `period` split into timeframe and the dates the report covers.

### Removed (breaking)
- The 16 tool names from before 0.5.0, deprecated since 0.5.0: `syntax_check`, `deploy_ea`, `install_include`,
  `extract_inputs`, `resolve_includes`, `extract_doc`, `find_symbol`, `find_magic_collision`, `lint_basic`,
  `check_deprecated`, `code_metrics`, `format_check`, `parse_optimization`, `top_passes`, `regression_check`
  and `list_backtests`. The README lists what to use instead. `MCP_MT5_LEGACY_TOOLS` no longer does anything.
- The `exts` filter of `find_symbol` has no replacement: `inspect_source` searches `.mq4`, `.mq5` and `.mqh`.

### Fixed
- `format_mql` is a dry run unless `write=true`, as its description and the README have said since 0.4.2.
  The tool itself defaulted to `write=true` and rewrote the source.
- A backtest that times out or is cancelled no longer leaves `metatester64.exe` running.
- A run without a report, or a terminal that could not log in to its trade server, now says so in `warnings`.

### Security
- `compile(log_file=...)` accepts only a `.log` file in the source folder (or below it) or in
  `MT5_WORK_DIR`. Before, MetaEditor could be pointed at any path and would replace the file there,
  including the source itself.

## 0.5.1 (2026-12-31)

### Security
- `deploy(name=...)` and `compile_and_deploy(ea_name=...)` accept only a plain file name with the same
  extension as the file being copied. Before, a name such as `..\..\x.bat` or an absolute path was joined
  as it was, so the copy could land outside `Experts/` or `Include/`. The deprecated `deploy_ea` and
  `install_include` go through the same check. A name with a subfolder (`Sub\MyEA.ex5`) is now refused.

## 0.5.0 — 2026-09-04

Protocol-quality release. The tool surface shrinks from 39 to 27 so the catalogue costs less
context per call, and every tool now behaves the way MCP clients expect.

### Changed (breaking)
- **Consolidated tools** — the old names remain as deprecated aliases until 0.6.0 (hide them with `MCP_MT5_LEGACY_TOOLS=0`); see the README table: `syntax_check` → `compile(syntax_only=true)`; `deploy_ea` + `install_include` → `deploy`; `extract_inputs`/`resolve_includes`/`extract_doc`/`find_symbol`/`find_magic_collision` → `inspect_source`; `lint_basic`/`check_deprecated`/`code_metrics` → `analyze_mql`; `format_check` → `format_mql` (dry run by default); `parse_optimization`/`top_passes` → `read_optimization`; `regression_check` → `compare_reports(guards=…)`; `list_backtests` → `get_backtest()`.
- Resources `mt5://livelog`, `mt5://journal`, `mt5://tester-log` → template `mt5://log/{mode}`.
- `read_tester_report` no longer inlines HTML by default (`raw_truncate=0`); the HTML is the `mt5://report/{id}` resource. `response_format="detailed"` returns trade rows.
- Failures raise tool errors (`isError=true`) instead of returning `{"error": ...}`.

### Fixed (found by running against a real MT5 build 6162 data folder)
- `MT5_DATA` env var was documented but never read.
- Journal parsing understands the tab-separated `<code>\t<n>\t<time>\t<source>\t<message>` format current builds write (date taken from the file name); `tail_log(mode="terminal")` and `mt5://log/terminal` expose the terminal's Journal-tab log.
- Comment/string stripping is a single-pass scanner: a `//` inside `#property link "https://…"` used to be treated as a comment and swallow the rest of the file, producing false `unused_input` findings and hiding symbol uses on nearly every EA.
- Lint accepts `OnInit(void)` / `OnTick(void)`; metrics count `Class::Method` definitions; `check_deprecated` no longer flags `obj.Ask()` or the MQL5 `Bars(...)` function.
- `resolve_includes` does far fewer filesystem round-trips (WSL `/mnt/c` was 4 s per EA).
- WSL support: paths passed to MetaEditor/terminal are translated with `wslpath -w` when the server runs under WSL against `/mnt/<drive>/...`.

### Verified end to end against MetaTrader 5 build 6162 (compile → deploy → backtest → report → optimisation → `.opt`)
- `.opt` reader corrected on a real cache: input descriptors follow the fixed header, pass records start at `header_size + snapshot`; all 6 passes, their inputs and statistics parse exactly.
- `compile(syntax_only=true)`: MetaEditor's `/s` log writes `result 0 errors` (lower case, no colon); the parser now accepts both spellings. MetaEditor's exit code is 1 even on success and is ignored.
- First headless start after login: the tester begins before the history download finishes and reports `cannot synchronize history`; `run_backtest` detects this and retries once (`retried_after_history_sync`), and the warning explains it otherwise.
- Tester/agent logs are daily files shared by every run; runs now remember the log sizes at launch and only read what they appended, so an earlier failure no longer poisons `smoke_test` or `journal_notes`. Agent logs under `%APPDATA%\MetaQuotes\Tester\<hash>\Agent-*\logs` are included (`history_synchronized`, `final_balance`, `test_passed`, `history_sync_failed`, `pass_error` notes).
- Run status is published only after the report path and notes are collected (a fast poller could see `completed` with no result).

### Added
- Typed output (`outputSchema` / `structuredContent`) for every tool; `ToolAnnotations` (read-only / destructive hints) on every tool; per-parameter descriptions; server `instructions` describing the pipeline.
- `run_backtest` is async and streams progress notifications while waiting.
- Background runs: `start_backtest` (returns `run_id`), `get_backtest` (status, journal tail, report path/URI, or list all), `cancel_backtest`. Runs persist as JSON under `.mt5tmp/runs/`.
- `mt5://report/{id}` and `mt5://report/latest` resources.
- Protocol test suite (`tests/test_protocol.py`) driving the server through an in-process MCP client; CI runs a fast Linux lane plus the Windows matrix.

## 0.4.2 — 2026-09-04

Bug-fix release. No new tools; several results that were silently wrong are now correct.

### Fixed
- **Install**: pin `mcp>=1.28,<2`. `mcp` 2.x renamed `FastMCP`, so every fresh install of 0.4.1 failed to import.
- **CI**: pin the ruff rule set (`E4,E7,E9,F`) so default-rule changes in newer ruff cannot turn CI red.
- **Compile success** now requires a `Result:` line with zero errors *and* an `.ex5`/`.ex4` newer than the invocation. A log without `Result:` (MetaEditor's silent-failure shape) is no longer treated as success. `compile` returns `result_line_found`, `binary_path`, `binary_fresh`.
- **`smoke_test`** used `"0 errors" not in log`, which matched `"10 errors"`; it now uses the compile-log parser and the freshness check, and only scans tester logs written by its own run.
- **`read_tester_report`** looked in `Tester/`; MT5 writes `Report=` relative to the data folder (or the install dir in `/portable`). Discovery now covers both plus `Tester/`, newest first, and `run_backtest` resolves the expected report path from the ini it ran (`report_path`).
- **`run_backtest` / `smoke_test`** detach the terminal's stdout/stderr (a child writing to stdout corrupts the MCP stdio transport), track the terminal PID, and surface tester journal notes: `start time changed to …` (the tester moved `FromDate`), `history data begins from`, `tested with error`.
- **`kill_terminal`** kills only terminals launched by this server; `all_instances=true` restores the old kill-everything behaviour. A live-trading terminal on the same machine is no longer collateral.
- **`top_passes`** ranked only the first 50 passes; it now ranks the complete pass list.
- **`parse_optimization`** replaces the guessed `.opt` record offsets with the `TesterOptCache` layout MetaQuotes published (`OptReader.mqh`): full header, input descriptors, all ENUM_STATISTICS fields and the optimised input values per pass. Unknown layouts are reported, never guessed. `find_latest_opt` can select by expert/symbol/period from the documented filename schema instead of mtime.
- **`format_mql`** defaults to a dry run (`write=false`) and protects `D'…'`, `C'…'`, `S'…'` literals and `input group` / `#property` / `#resource` / `#import` lines, which clang-format used to mangle.
- **Encoding**: UTF-16 files without a BOM are detected; `patch_tester_ini`, `gen_tester_inputs`, `rename_symbol`, `extract_function` and `format_mql` write back in the file's original encoding (MT5 writes ini/set files as UTF-16 LE).
- **`list_experts`** defaults to `*.ex4` on MT4.
- **`extract_function`** only turns declarations inside the enclosing function into parameters (globals and other functions' locals leaked before).
- **`find_symbol`** no longer re-splits the file for every match (quadratic on large files).
- Shared `workdir()` helper replaces two copies; `list_terminals` reuses `paths.list_terminal_origins`; a `reset_layout_cache()` helper fixes test-order dependence on the layout cache.
- README: tool/test counts and the stale "optimisation not parsed yet" limitation.
- **Report parser, verified against real MT5 and MT4 reports from public repositories**: labels are matched case-insensitively for both MT5 ("Total Net Profit") and MT4 ("Total net profit") spellings, the first value seen wins (the deals-table header "Symbol | Type" no longer overwrites `symbol`), and ~45 additional fields are extracted (balance/equity drawdown absolute/maximal/relative, History Quality, AHPR/GHPR, LR correlation, Z-Score, consecutive-trade stats, holding times). `compare_reports`/`regression_check` now parse MT5's space-grouped numbers ("10 000.00") and composite cells ("359.61 (3.34%)").

## 0.4.1 — 2026-05-04

### Changed
- `compile`, `syntax_check`, and `smoke_test` now write logs and temporary tester ini
  files into a hidden `.mt5tmp/` directory next to the source instead of leaking
  `*.log` and `*.smoke.ini` files into the project root.
- Override the working directory via the `MT5_WORK_DIR` environment variable.
- Add `.mt5tmp/` to your project `.gitignore` to keep these artefacts out of VCS.

## 0.4.0 — 2026-05-04

Roadmap completion: cross-broker selection, smoke harness, log subscription, AST refactor.

### New tools
- `select_terminal` — switch the active MetaTrader data folder mid-session by origin path, hash, or install dir
- `smoke_test` — compile + deploy + run a 1-day headless backtest + scan the journal for runtime errors (compile pass ≠ runtime pass)
- `extract_function` — brace-aware refactor that extracts a contiguous block into a new helper, either inline or into an external `.mqh`

### New MCP resources
- `mt5://livelog` — latest tail of `MQL5/Files/LiveLog.txt`
- `mt5://journal` — today's daily MT5 journal log
- `mt5://tester-log` — most recent Strategy Tester journal

Resources let MCP clients re-read on demand for log subscription / polling without a dedicated tool call.

### Internal
- New modules: `smoke.py`, `ast_refactor.py`
- `paths.list_terminal_origins()` helper
- Test count: 38 → 46

## 0.3.0 — 2026-05-04

Full dev-loop expansion: 18 new tools across 7 modules.

### Source analysis
- `extract_inputs` — parse `input <type> <name> = <default>;` declarations into JSON
- `gen_tester_inputs` — auto-build a `[TesterInputs]` block from EA source (translates `PERIOD_*` enums to numeric codes)
- `resolve_includes` — recursive `#include` resolution, reports missing files
- `find_symbol` — grep MQL files skipping comments and string literals
- `code_metrics` — LOC, function count, max nesting per file or aggregated across a tree
- `extract_doc` — pull MetaEditor `//+--+ //| ... +--+` doc blocks into markdown
- `find_magic_collision` — detect duplicate magic-number assignments

### Lint / validation
- `syntax_check` — MetaEditor `/s` syntax-only mode for fast feedback
- `lint_basic` — structural rules (missing `OnInit`/`OnDeinit`, unused inputs, hardcoded magic, hardcoded symbol)
- `check_deprecated` — flag MT4-style API calls (`OrderSend`, `Ask`, `AccountBalance`, …) with CTrade-style replacements
- `validate_tester_ini` — required keys, date format, numeric sanity, cross-check inputs vs EA source

### Formatting
- `format_mql` / `format_check` — clang-format wrap (treats MQL as C++ with an MQL-friendly default style)

### Refactor
- `rename_symbol` — whole-word rename across the project, with `dry_run` preview

### Optimization
- `parse_optimization` — best-effort `.opt` binary reader
- `top_passes` — sort optimization passes by criterion

### Reports
- `compare_reports` — diff two tester reports key-by-key with absolute and percent deltas
- `regression_check` — guard thresholds (e.g. "net_profit may not drop more than 5%") with violation reporting

### Snapshots
- `snapshot_sources` — freeze a copy of source files into a timestamped manifest folder
- `list_snapshots` — enumerate previously captured snapshots

### Internal
- New modules: `analysis.py`, `lint.py`, `formatting.py`, `refactor.py`, `optimization.py`, `reports.py`, `snapshot.py`
- Test suite expanded from 18 → 38 cases

## 0.2.0 — 2026-05-04

- Refactor into `paths.py` (layout detection) + `parsers.py` (compile log + tester report) + `server.py` (MCP tools)
- Auto-detect terminal data folder via `origin.txt` scan
- MT4 support (`MT5_EDITION=mt4`, `metaeditor.exe`, `MQL4/` tree)
- Structured tester report parser (summary key/values + trade row detection)
- New tools: `list_terminals`, `kill_terminal`, `compile_and_deploy`, `patch_tester_ini`, `install_include`
- Pytest test suite (18 tests covering parsers, paths, server tools)
- GitHub Actions CI + PyPI release workflow

## 0.1.0

- Initial release: `compile`, `run_backtest`, `tail_log`, `deploy_ea`, `list_experts`, `read_tester_report`, `env_info`
