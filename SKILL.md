---
name: smart-file-organizer
description: >-
  Cross-platform intelligent file organizer with SHA-256 duplicate detection,
  a real-time auto-syncing SaaS visual dashboard (Waterfall & Sankey flow maps),
  conservative logged execution, and CSV rollback. Dynamically scans any user's
  directories with zero hardcoded paths or personal data.
license: MIT
---

# Smart File Organizer

## Overview

`smart-file-organizer` turns messy directories (Downloads, Desktop, Documents, or custom folders) into a clean, structured layout while giving the user a live, interactive visual preview before any file is moved. Every move preserves modification timestamps, avoids filename overwrites, and writes a reversible CSV audit log.

## Dependencies

This skill builds on and references the following installed skills rather than reimplementing their design systems or scoping conventions:

- **`file-organizer`**: Base scoping questions, conservative vs. comprehensive guidelines, naming best practices, and ongoing maintenance cadence.
- **`ui-ux-pro-max`**: Data-Dense Dashboard layout, Waterfall/Sankey visualization principles, typography (`Fira Sans` / `Fira Code`), accessible contrast, and reduced-motion standards used by `assets/dashboard_template.html`.
- **`generative_ui`** *(optional)*: Use only if the user asks for an inline/side-pane static HTML artifact instead of the local live-syncing HTTP server.

## Quick Start

Run the bundled Python 3 stdlib CLI (no third-party packages required) from the skill directory using `uv run` (or `python3` / `python`):

```bash
# 1. Scan default OS user directories (Downloads, Desktop, Documents) and build a plan
uv run scripts/organizer_cli.py scan --limit 5000 --output scan_plan.json

# 2. Launch the real-time visual dashboard (auto-syncs every 3 seconds)
uv run scripts/organizer_cli.py serve --plan scan_plan.json --port 8765

# 3. Preview moves safely without changing any files
uv run scripts/organizer_cli.py organize --plan scan_plan.json --log move_log.csv --dry-run

# 4. Execute conservative organization (duplicates & empty folders staged in To-Review/)
uv run scripts/organizer_cli.py organize --plan scan_plan.json --log move_log.csv

# 5. Roll back moves if needed using the CSV log
uv run scripts/organizer_cli.py undo --log move_log.csv
```

## Utility Scripts

### `scripts/organizer_cli.py`

A cross-platform (Windows, macOS, Linux) stdlib-only CLI with four subcommands:

1. **`scan`** — Inspects target directories, classifies files by type/purpose, detects exact SHA-256 duplicates, identifies 0-item empty folders and partial downloads (`.crdownload`, `.part`, `.tmp`), and writes a structured JSON plan.
   - `--paths <dir1> <dir2> ...` *(optional)*: Explicit directories to scan. Defaults to OS-detected `Downloads`, `Desktop`, `OneDrive/Desktop` (if present), and `Documents`.
   - `--limit <int>` *(required)*: Maximum top-level/bucket entries to scan per root (prevents accidental hangs on massive trees).
   - `--exclude <name1> ...` *(optional)*: Folder names to skip (default skips `.git`, `node_modules`, `.agents`, `.venv`, `__pycache__`).
   - `--output <file>` *(required)*: Path to write the JSON scan plan.

2. **`serve`** — Starts a local HTTP server (`127.0.0.1`) serving `assets/dashboard_template.html` populated dynamically from `--plan`, plus `/api/live-state` for automatic 3-second filesystem synchronization.
   - `--plan <file>` *(required)*: Path to the JSON plan produced by `scan`.
   - `--port <int>` *(optional, default `8765`)*: Local loopback port.
   - `--log <file>` *(optional)*: CSV log path to display execution progress in the dashboard.

3. **`organize`** — Executes the organization plan conservatively.
   - `--plan <file>` *(required)*: Path to `scan_plan.json`.
   - `--log <file>` *(required)*: CSV file path recording every `MOVED` / `SKIPPED` / `ERROR` row for rollback.
   - `--dry-run` *(optional flag)*: Prints planned operations without modifying disk.
   - `--delete-duplicates` *(optional flag, default `False`)*: **Only use after explicit user confirmation.** By default, redundant duplicate files and empty folders are safely moved to `To-Review/Duplicates/` and `To-Review/Empty-Folders/`.

4. **`undo`** — Reverts moves recorded in `--log` in reverse order.
   - `--log <file>` *(required)*: CSV log created by `organize`.
   - `--dry-run` *(optional flag)*: Preview rollback steps without moving files.

## Workflow

1. **Clarify Scope** (following `file-organizer`): Confirm target folders, exclusions (active git repos, sensitive files), and conservative vs. deletion preferences.
2. **Scan & Deduplicate**: Run `scan --limit <N> --output scan_plan.json`.
3. **Preview Visually**: Run `serve --plan scan_plan.json` (on Windows sandboxes, run the server outside the sandbox so the user's browser can reach `127.0.0.1`). Let the user inspect the Waterfall/Sankey flows, Before/After trees, Migration Map, and Duplicate Sets.
4. **Confirm & Execute**: Never delete without explicit confirmation. Run `organize --dry-run` first if unsure, then `organize --plan scan_plan.json --log move_log.csv`.
5. **Verify Live**: The running `serve` instance automatically picks up all filesystem changes within 3 seconds and updates KPIs, charts, and tables.

## Common Mistakes

- **Running `serve` inside a restricted sandbox**: On Windows/sandboxed environments, a local server started inside a network-isolated sandbox cannot be reached by the user's browser—start `serve` with host/network access enabled.
- **Deleting duplicates automatically**: Never pass `--delete-duplicates` unless the user explicitly asks to permanently delete them; conservative staging in `To-Review/` prevents accidental data loss.
- **Omitting `--limit` during `scan`**: `--limit` is intentionally required so the agent explicitly bounds scans on huge directories.
