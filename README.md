# Smart File Organizer

A cross-platform, open-source AI agent skill and Python CLI that scans messy directories (`Downloads`, `Desktop`, `Documents`, or custom paths), detects exact SHA-256 duplicates, launches a **real-time auto-syncing visual dashboard**, executes conservative timestamp-preserving moves, and supports full CSV rollback.

## Features

- **Cross-Platform & Zero Dependencies:** Pure Python 3 standard library (`scan`, `serve`, `organize`, `undo`) works on Windows, macOS, and Linux.
- **Live SaaS Analytics Dashboard:**
  - **Waterfall Breakdown & Interactive Sankey Flow Map** showing where every file goes (`# Count` or `MB Size`).
  - **Before / After Folder Trees**, searchable **Migration Explorer**, and **SHA-256 Duplicate Sets** inspector.
  - **Real-Time Auto-Sync:** Polls `/api/live-state` every 3 seconds so additions, moves, and deletions appear automatically.
  - **100% Data-Driven:** Populated strictly from your own local scan—no hardcoded paths or external tracking.
- **Safe by Default:**
  - Never deletes files without explicit confirmation (duplicates & empty folders are staged in `To-Review/`).
  - Never overwrites collisions (automatically suffixes `_1`, `_2`).
  - Preserves file modification timestamps and logs every move to CSV for one-command `undo`.

## Visual Dashboard Preview

### Launch Video Demo (58s · 1080p 60fps)

[![FileOrg Launch Video Preview](assets/fileorg-demo-preview.gif)](https://github.com/averma2988225-droid/smart-file-manager/blob/main/assets/fileorg-launch-58s-60fps.mp4)

> **[Watch Full 1080p 60fps Video with Audio](https://github.com/averma2988225-droid/smart-file-manager/blob/main/assets/fileorg-launch-58s-60fps.mp4)**

### Waterfall Breakdown & Live KPIs
![Overview Waterfall Dashboard](assets/screenshots/overview-waterfall.png)

### Interactive Sankey Flow Map
![Sankey Flow Map](assets/screenshots/sankey-flow-map.png)

### Searchable File Migration Explorer
![File Migration Explorer](assets/screenshots/migration-explorer.png)

### SHA-256 Duplicates & Decision Queue
![Duplicates and Decisions](assets/screenshots/duplicates-decisions.png)

## Installation

Install directly into Antigravity, Claude Code, Codex, Cursor, or OpenCode using `npx skills`:

```bash
npx skills add https://github.com/averma2988225-droid/smart-file-manager --skill smart-file-organizer
```

Or clone manually into your agent's skills directory (e.g., `.agents/skills/smart-file-organizer/` or `~/.gemini/config/skills/smart-file-organizer/`).

## Quick CLI Usage

```bash
# 1. Scan your directories and generate a conservative organization plan
uv run scripts/organizer_cli.py scan --limit 5000 --output scan_plan.json

# 2. Launch the live auto-syncing dashboard at http://127.0.0.1:8765
uv run scripts/organizer_cli.py serve --plan scan_plan.json --port 8765

# 3. Dry-run preview of all planned moves
uv run scripts/organizer_cli.py organize --plan scan_plan.json --log move_log.csv --dry-run

# 4. Execute moves (stages duplicates & empty folders safely in To-Review/)
uv run scripts/organizer_cli.py organize --plan scan_plan.json --log move_log.csv

# 5. Roll back moves from the CSV audit log
uv run scripts/organizer_cli.py undo --log move_log.csv
```

*(If you don't use `uv`, substitute `python3` or `python`.)*

## License

[MIT](./LICENSE)
