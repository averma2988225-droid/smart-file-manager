#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Cross-platform Smart File Organizer CLI: scan, serve, organize, and undo."""

import argparse
import csv
import datetime
import hashlib
import http.server
import json
import os
import re
import shutil
import socketserver
import stat as stat_mod
import sys
from collections import defaultdict
from pathlib import Path

DEFAULT_EXCLUDES = {".git", "node_modules", ".agents", ".venv", "venv", "__pycache__"}

EXT_TO_BUCKET = {
    # Documents
    ".pdf": ("Documents", "Documents"),
    ".doc": ("Documents", "Documents"),
    ".docx": ("Documents", "Documents"),
    ".txt": ("Documents", "Documents"),
    ".md": ("Documents", "Documents"),
    ".rtf": ("Documents", "Documents"),
    ".odt": ("Documents", "Documents"),
    ".xls": ("Documents", "Documents"),
    ".xlsx": ("Documents", "Documents"),
    ".csv": ("Documents", "Documents"),
    ".tsv": ("Documents", "Documents"),
    # Presentations
    ".ppt": ("Presentations", "Presentations"),
    ".pptx": ("Presentations", "Presentations"),
    ".key": ("Presentations", "Presentations"),
    ".odp": ("Presentations", "Presentations"),
    # Images
    ".png": ("Images", "Images"),
    ".jpg": ("Images", "Images"),
    ".jpeg": ("Images", "Images"),
    ".jpe": ("Images", "Images"),
    ".gif": ("Images", "Images"),
    ".webp": ("Images", "Images"),
    ".svg": ("Images", "Images"),
    ".bmp": ("Images", "Images"),
    ".ico": ("Images", "Images"),
    ".heic": ("Images", "Images"),
    ".tiff": ("Images", "Images"),
    # Media
    ".mp4": ("Media", "Media"),
    ".mov": ("Media", "Media"),
    ".mkv": ("Media", "Media"),
    ".avi": ("Media", "Media"),
    ".webm": ("Media", "Media"),
    ".mp3": ("Media", "Media"),
    ".wav": ("Media", "Media"),
    ".flac": ("Media", "Media"),
    ".m4a": ("Media", "Media"),
    ".aac": ("Media", "Media"),
    # Installers
    ".exe": ("Installers", "Installers"),
    ".msi": ("Installers", "Installers"),
    ".dmg": ("Installers", "Installers"),
    ".pkg": ("Installers", "Installers"),
    ".deb": ("Installers", "Installers"),
    ".rpm": ("Installers", "Installers"),
    ".appimage": ("Installers", "Installers"),
    ".msix": ("Installers", "Installers"),
    # Archives
    ".zip": ("Archives", "Archives"),
    ".tar": ("Archives", "Archives"),
    ".gz": ("Archives", "Archives"),
    ".tgz": ("Archives", "Archives"),
    ".7z": ("Archives", "Archives"),
    ".rar": ("Archives", "Archives"),
    ".bz2": ("Archives", "Archives"),
    ".xz": ("Archives", "Archives"),
    # Code & Web
    ".py": ("Code & Web", "Code-and-Web"),
    ".js": ("Code & Web", "Code-and-Web"),
    ".ts": ("Code & Web", "Code-and-Web"),
    ".tsx": ("Code & Web", "Code-and-Web"),
    ".jsx": ("Code & Web", "Code-and-Web"),
    ".html": ("Code & Web", "Code-and-Web"),
    ".htm": ("Code & Web", "Code-and-Web"),
    ".css": ("Code & Web", "Code-and-Web"),
    ".scss": ("Code & Web", "Code-and-Web"),
    ".json": ("Code & Web", "Code-and-Web"),
    ".yaml": ("Code & Web", "Code-and-Web"),
    ".yml": ("Code & Web", "Code-and-Web"),
    ".sh": ("Code & Web", "Code-and-Web"),
    ".ps1": ("Code & Web", "Code-and-Web"),
    ".sql": ("Code & Web", "Code-and-Web"),
    ".patch": ("Code & Web", "Code-and-Web"),
    ".diff": ("Code & Web", "Code-and-Web"),
}

PARTIAL_EXTS = {".crdownload", ".part", ".tmp"}
KEEP_EXTS = {".lnk", ".url", ".desktop", ".webloc"}
KEEP_SYSTEM_FILES = {"desktop.ini", ".ds_store", "thumbs.db", ".localized"}
KEEP_SPECIAL_FOLDERS = {
    "my music",
    "my pictures",
    "my videos",
    "onenote notebooks",
    "telegram desktop",
}

KNOWN_BUCKET_DIRS = {
    "documents": "Documents",
    "docs-and-pdfs": "Documents",
    "study-materials": "Documents",
    "private": "Documents",
    "presentations": "Presentations",
    "images": "Images",
    "media": "Media",
    "installers": "Installers",
    "archives": "Archives",
    "code-and-web": "Code & Web",
    "projects": "Projects",
    "apps": "Apps & Kept",
    "to-review": "To-Review",
}

COPY_SUFFIX_RE = re.compile(r"\s*\(\d+\)(?=\.[^.]+$|$)")


HASH_CHUNK = 1048576  # 1 MiB buffered hashing for speed
FAST_PROBE_BYTES = 65536


def fmt_date(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def is_symlink_or_reparse(entry: os.DirEntry) -> bool:
    try:
        if entry.is_symlink():
            return True
        st = entry.stat(follow_symlinks=False)
        if stat_mod.S_ISLNK(st.st_mode):
            return True
        attrs = getattr(st, "st_file_attributes", 0)
        if attrs & getattr(stat_mod, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400):
            return True
    except OSError:
        return True
    return False


def fast_fingerprint(path: str, size_bytes: int) -> str:
    """Quickly hash head + tail of files >128 KiB to avoid full-reading unique large files."""
    if size_bytes <= FAST_PROBE_BYTES * 2:
        return sha256_file(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(FAST_PROBE_BYTES))
        f.seek(size_bytes - FAST_PROBE_BYTES)
        h.update(f.read(FAST_PROBE_BYTES))
    return h.hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(HASH_CHUNK)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def is_subpath(child: str, parent: str) -> bool:
    try:
        Path(child).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


def safe_json_for_html(obj: object) -> str:
    """Serialize JSON safely for inline <script> injection (prevents script breakout)."""
    return (
        json.dumps(obj)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def discover_default_paths() -> list[tuple[str, str]]:
    home = Path.home()
    candidates = [
        ("Downloads", home / "Downloads"),
        ("Desktop", home / "Desktop"),
        ("Documents", home / "Documents"),
    ]
    if os.name == "nt":
        od = home / "OneDrive"
        if od.exists():
            candidates.extend([
                ("OneDrive\\Desktop", od / "Desktop"),
                ("OneDrive\\Documents", od / "Documents"),
            ])
    seen_real = set()
    resolved = []
    for label, p in candidates:
        if not p.exists() or not p.is_dir():
            continue
        real = os.path.realpath(str(p))
        if real in seen_real:
            continue
        seen_real.add(real)
        resolved.append((label, str(p)))
    return resolved


def resolve_target_paths(raw_paths: list[str] | None) -> list[tuple[str, str]]:
    if not raw_paths:
        return discover_default_paths()
    result = []
    seen = set()
    for raw in raw_paths:
        p = Path(raw).expanduser().resolve()
        if not p.exists() or not p.is_dir():
            print(f"Warning: skipping missing or non-directory path: {raw}", file=sys.stderr)
            continue
        s = str(p)
        if s in seen:
            continue
        seen.add(s)
        result.append((p.name or s, s))
    return result


def is_empty_dir(path: str) -> bool:
    try:
        with os.scandir(path) as it:
            return next(it, None) is None
    except OSError:
        return False


def scan_paths(
    targets: list[tuple[str, str]],
    limit: int,
    excludes: set[str],
    detect_duplicates: bool = True,
) -> dict:
    items: list[dict] = []
    skipped: list[dict] = []
    root_summaries: dict[str, dict] = {}
    candidate_files: list[dict] = []

    for label, root_path in targets:
        try:
            with os.scandir(root_path) as it:
                entries = list(it)
        except OSError as exc:
            print(f"Warning: cannot scan {root_path}: {exc}", file=sys.stderr)
            skipped.append({"path": root_path, "reason": str(exc)})
            continue

        root_folders = 0
        root_files = 0
        scanned_here = 0

        for entry in entries:
            if scanned_here >= limit:
                print(
                    f"Warning: reached --limit {limit} in {root_path}; remaining entries omitted.",
                    file=sys.stderr,
                )
                break

            name = entry.name
            low = name.lower()
            if name in excludes or is_symlink_or_reparse(entry):
                continue

            try:
                is_dir = entry.is_dir(follow_symlinks=False)
                st = entry.stat(follow_symlinks=False)
                mtime = fmt_date(st.st_mtime)
                size_b = st.st_size if not is_dir else 0
            except OSError as exc:
                skipped.append({"path": entry.path, "reason": str(exc)})
                continue

            if is_dir:
                root_folders += 1
            else:
                root_files += 1

            # Inspect already-organized bucket folders (1 level deep, plus To-Review subfolders)
            if is_dir and low in KNOWN_BUCKET_DIRS:
                dest_cat = KNOWN_BUCKET_DIRS[low]
                try:
                    with os.scandir(entry.path) as sub_it:
                        sub_entries = list(sub_it)
                except OSError as exc:
                    skipped.append({"path": entry.path, "reason": str(exc)})
                    continue

                for sub in sub_entries:
                    if scanned_here >= limit:
                        break
                    if sub.name in excludes or is_symlink_or_reparse(sub):
                        continue
                    try:
                        s_dir = sub.is_dir(follow_symlinks=False)
                        s_st = sub.stat(follow_symlinks=False)
                        s_dt = fmt_date(s_st.st_mtime)
                        s_sz = s_st.st_size if not s_dir else 0
                    except OSError as exc:
                        skipped.append({"path": sub.path, "reason": str(exc)})
                        continue

                    s_low = sub.name.lower()
                    if low == "to-review" and s_dir and s_low in ("duplicates", "empty-folders"):
                        sub_act = "Duplicate" if s_low == "duplicates" else "Empty"
                        try:
                            with os.scandir(sub.path) as tr_it:
                                for tr in tr_it:
                                    if scanned_here >= limit:
                                        break
                                    try:
                                        tr_dir = tr.is_dir(follow_symlinks=False)
                                        tr_st = tr.stat(follow_symlinks=False)
                                        tr_dt = fmt_date(tr_st.st_mtime)
                                        tr_sz = tr_st.st_size if not tr_dir else 0
                                    except OSError:
                                        continue
                                    scanned_here += 1
                                    items.append({
                                        "name": tr.name,
                                        "type": "Folder" if tr_dir else "File",
                                        "source": label,
                                        "sourcePath": tr.path,
                                        "destCat": "To-Review",
                                        "destDir": sub.path,
                                        "destPath": tr.path,
                                        "sizeBytes": tr_sz,
                                        "date": tr_dt,
                                        "action": sub_act,
                                        "note": f"Already staged in {name}/{sub.name}",
                                    })
                        except OSError:
                            pass
                        continue

                    scanned_here += 1
                    act = "Review" if low == "to-review" else "Keep"
                    item_obj = {
                        "name": sub.name,
                        "type": "Folder" if s_dir else "File",
                        "source": label,
                        "sourcePath": sub.path,
                        "destCat": dest_cat,
                        "destDir": entry.path,
                        "destPath": sub.path,
                        "sizeBytes": s_sz,
                        "date": s_dt,
                        "action": act,
                        "note": f"Organized in {name}/",
                    }
                    items.append(item_obj)
                    if not s_dir and s_sz > 0 and low != "to-review":
                        candidate_files.append(item_obj)
                continue

            scanned_here += 1

            # Classify loose root folders
            if is_dir:
                if low in KEEP_SPECIAL_FOLDERS:
                    items.append({
                        "name": name,
                        "type": "Folder",
                        "source": label,
                        "sourcePath": entry.path,
                        "destCat": "Apps & Kept",
                        "destDir": root_path,
                        "destPath": entry.path,
                        "sizeBytes": 0,
                        "date": mtime,
                        "action": "Keep",
                        "note": "Protected OS/app folder",
                    })
                elif is_empty_dir(entry.path):
                    dest_dir = os.path.join(root_path, "To-Review", "Empty-Folders")
                    items.append({
                        "name": name,
                        "type": "Folder",
                        "source": label,
                        "sourcePath": entry.path,
                        "destCat": "To-Review",
                        "destDir": dest_dir,
                        "destPath": os.path.join(dest_dir, name),
                        "sizeBytes": 0,
                        "date": mtime,
                        "action": "Empty",
                        "note": "0 items inside",
                    })
                else:
                    dest_dir = os.path.join(root_path, "Projects")
                    items.append({
                        "name": name,
                        "type": "Folder",
                        "source": label,
                        "sourcePath": entry.path,
                        "destCat": "Projects",
                        "destDir": dest_dir,
                        "destPath": os.path.join(dest_dir, name),
                        "sizeBytes": 0,
                        "date": mtime,
                        "action": "Move",
                        "note": "Project/folder -> Projects/",
                    })
                continue

            # Classify loose root files
            ext = Path(name).suffix.lower()
            if ext in KEEP_EXTS or low in KEEP_SYSTEM_FILES:
                items.append({
                    "name": name,
                    "type": "File",
                    "source": label,
                    "sourcePath": entry.path,
                    "destCat": "Apps & Kept",
                    "destDir": root_path,
                    "destPath": entry.path,
                    "sizeBytes": size_b,
                    "date": mtime,
                    "action": "Keep",
                    "note": "Shortcut or system file",
                })
            elif ext in PARTIAL_EXTS:
                dest_dir = os.path.join(root_path, "To-Review")
                items.append({
                    "name": name,
                    "type": "File",
                    "source": label,
                    "sourcePath": entry.path,
                    "destCat": "To-Review",
                    "destDir": dest_dir,
                    "destPath": os.path.join(dest_dir, name),
                    "sizeBytes": size_b,
                    "date": mtime,
                    "action": "Review",
                    "note": "Incomplete download",
                })
            else:
                dest_cat, folder_name = EXT_TO_BUCKET.get(ext, ("To-Review", "To-Review"))
                dest_dir = os.path.join(root_path, folder_name)
                act = "Review" if dest_cat == "To-Review" else "Move"
                item_obj = {
                    "name": name,
                    "type": "File",
                    "source": label,
                    "sourcePath": entry.path,
                    "destCat": dest_cat,
                    "destDir": dest_dir,
                    "destPath": os.path.join(dest_dir, name),
                    "sizeBytes": size_b,
                    "date": mtime,
                    "action": act,
                    "note": f"Route to {folder_name}/",
                }
                items.append(item_obj)
                if size_b > 0:
                    candidate_files.append(item_obj)

        root_summaries[label] = {
            "path": root_path,
            "rootFolders": root_folders,
            "rootFiles": root_files,
        }

    # Exact SHA-256 Duplicate Detection
    duplicate_sets: list[dict] = []
    if detect_duplicates and candidate_files:
        by_size: dict[int, list[dict]] = defaultdict(list)
        for item in candidate_files:
            by_size[item["sizeBytes"]].append(item)

        by_hash: dict[str, list[dict]] = defaultdict(list)
        for size_b, group in by_size.items():
            if len(group) < 2:
                continue
            by_fp: dict[str, list[dict]] = defaultdict(list)
            for item in group:
                try:
                    fp = fast_fingerprint(item["sourcePath"], size_b)
                    by_fp[fp].append(item)
                except OSError as exc:
                    skipped.append({"path": item["sourcePath"], "reason": str(exc)})
            for fp_group in by_fp.values():
                if len(fp_group) < 2:
                    continue
                for item in fp_group:
                    try:
                        digest = sha256_file(item["sourcePath"])
                        by_hash[digest].append(item)
                    except OSError as exc:
                        skipped.append({"path": item["sourcePath"], "reason": str(exc)})

        dup_idx = 1
        for digest, group in by_hash.items():
            if len(group) < 2:
                continue
            # Prefer clean filename (without " (1)" / " (2)"), then shortest name, then newest date
            sorted_group = sorted(
                group,
                key=lambda x: (
                    1 if COPY_SUFFIX_RE.search(x["name"]) else 0,
                    len(x["name"]),
                    x["date"],
                ),
            )
            keeper = sorted_group[0]
            redundant = sorted_group[1:]
            for r in redundant:
                root_dir = root_summaries[r["source"]]["path"]
                dup_dir = os.path.join(root_dir, "To-Review", "Duplicates")
                r["destCat"] = "To-Review"
                r["destDir"] = dup_dir
                r["destPath"] = os.path.join(dup_dir, r["name"])
                r["action"] = "Duplicate"
                r["note"] = f"Exact SHA-256 duplicate of {keeper['source']}\\{keeper['name']}"

            duplicate_sets.append({
                "id": dup_idx,
                "sha256": digest[:12],
                "title": keeper["name"],
                "sizeBytes": keeper["sizeBytes"],
                "keep": f"{keeper['sourcePath']} ({keeper['date']})",
                "remove": [f"{r['sourcePath']} ({r['date']})" for r in redundant],
            })
            dup_idx += 1

    return {
        "generatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
        "targets": [{"label": lbl, "path": p} for lbl, p in targets],
        "rootSummaries": root_summaries,
        "items": items,
        "duplicateSets": duplicate_sets,
        "skipped": skipped,
    }


def cmd_scan(args: argparse.Namespace) -> int:
    targets = resolve_target_paths(args.paths)
    if not targets:
        print("Error: no valid target directories found to scan.", file=sys.stderr)
        return 1

    excludes = set(DEFAULT_EXCLUDES)
    if args.exclude:
        excludes.update(args.exclude)

    plan = scan_paths(targets, limit=args.limit, excludes=excludes, detect_duplicates=True)
    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)

    print(
        f"Success! Scanned {len(plan['items'])} items across {len(targets)} roots "
        f"({len(plan['duplicateSets'])} duplicate sets). Plan written to: {out_path}"
    )
    return 0


def unique_dest_path(dest_dir: str, name: str, is_dir: bool) -> str:
    candidate = os.path.join(dest_dir, name)
    if not os.path.exists(candidate):
        return candidate
    stem = name if is_dir else Path(name).stem
    suffix = "" if is_dir else Path(name).suffix
    i = 1
    while True:
        alt = os.path.join(dest_dir, f"{stem}_{i}{suffix}")
        if not os.path.exists(alt):
            return alt
        i += 1


def cmd_organize(args: argparse.Namespace) -> int:
    plan_path = Path(args.plan).expanduser().resolve()
    if not plan_path.exists():
        print(f"Error: plan file not found: {plan_path}", file=sys.stderr)
        return 1

    with open(plan_path, "r", encoding="utf-8") as f:
        plan = json.load(f)

    items = plan.get("items", [])
    actionable = [i for i in items if i.get("action") in ("Move", "Duplicate", "Empty", "Review")]
    if not actionable:
        print("Nothing to move — all items are already organized or kept in place.")
        return 0

    log_path = Path(args.log).expanduser().resolve()
    if not args.dry_run:
        log_path.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    moved_cnt = 0
    deleted_cnt = 0
    error_cnt = 0

    for item in actionable:
        src = item["sourcePath"]
        action = item["action"]
        dest_dir = item["destDir"]
        is_dir = item["type"] == "Folder"

        if not os.path.exists(src) or os.path.islink(src):
            rows.append([datetime.datetime.now().isoformat(), action, src, dest_dir, "MISSING", "Source missing or symlink"])
            continue

        if action == "Duplicate" and args.delete_duplicates:
            if args.dry_run:
                print(f"[DRY-RUN DELETE] {src}")
                deleted_cnt += 1
                continue
            try:
                os.remove(src)
                rows.append([datetime.datetime.now().isoformat(), "DeleteDuplicate", src, "", "DELETED", ""])
                deleted_cnt += 1
            except OSError as exc:
                rows.append([datetime.datetime.now().isoformat(), "DeleteDuplicate", src, "", "ERROR", str(exc)])
                error_cnt += 1
            continue

        target = unique_dest_path(dest_dir, item["name"], is_dir)
        if is_dir and is_subpath(target, src):
            rows.append([datetime.datetime.now().isoformat(), action, src, target, "ERROR", "Refused self-nested move"])
            error_cnt += 1
            continue
        if args.dry_run:
            print(f"[DRY-RUN {action.upper()}] {src} -> {target}")
            moved_cnt += 1
            continue

        try:
            os.makedirs(dest_dir, exist_ok=True)
            shutil.move(src, target)
            rows.append([datetime.datetime.now().isoformat(), action, src, target, "MOVED", ""])
            moved_cnt += 1
        except OSError as exc:
            print(f"Warning: failed to move {src}: {exc}", file=sys.stderr)
            rows.append([datetime.datetime.now().isoformat(), action, src, target, "ERROR", str(exc)])
            error_cnt += 1

    if args.dry_run:
        print(f"Dry-run complete: {moved_cnt} planned moves, {deleted_cnt} planned deletions.")
        return 0

    write_header = not log_path.exists()
    with open(log_path, "a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(["Timestamp", "Category", "Source", "Destination", "Status", "Error"])
        writer.writerows(rows)

    print(
        f"Success! Moved: {moved_cnt}, Deleted duplicates: {deleted_cnt}, Errors: {error_cnt}. "
        f"Audit log written to: {log_path}"
    )
    return 0 if error_cnt == 0 else 1


def cmd_undo(args: argparse.Namespace) -> int:
    log_path = Path(args.log).expanduser().resolve()
    if not log_path.exists():
        print(f"Error: log file not found: {log_path}", file=sys.stderr)
        return 1

    with open(log_path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    to_revert = [r for r in reversed(rows) if r.get("Status") == "MOVED"]
    if not to_revert:
        print("No MOVED entries found to revert in log.")
        return 0

    reverted = 0
    errors = 0
    for row in to_revert:
        src = (row.get("Source") or "").strip()
        dst = (row.get("Destination") or "").strip()
        if not src or not dst or src == dst:
            continue
        if not os.path.exists(dst) or os.path.islink(dst):
            print(f"Warning: moved destination missing or symlink, skipping: {dst}", file=sys.stderr)
            continue
        is_dir = os.path.isdir(dst)
        restore_path = unique_dest_path(os.path.dirname(src), os.path.basename(src), is_dir)
        if is_dir and is_subpath(restore_path, dst):
            print(f"Warning: refused unsafe self-nested rollback for {dst}", file=sys.stderr)
            errors += 1
            continue
        if args.dry_run:
            print(f"[DRY-RUN UNDO] {dst} -> {restore_path}")
            reverted += 1
            continue
        try:
            os.makedirs(os.path.dirname(restore_path), exist_ok=True)
            shutil.move(dst, restore_path)
            reverted += 1
        except OSError as exc:
            print(f"Warning: failed to revert {dst}: {exc}", file=sys.stderr)
            errors += 1

    prefix = "Dry-run undo complete" if args.dry_run else "Success! Rollback complete"
    print(f"{prefix}: {reverted} items restored, {errors} errors.")
    return 0 if errors == 0 else 1


def cmd_serve(args: argparse.Namespace) -> int:
    plan_path = Path(args.plan).expanduser().resolve()
    if not plan_path.exists():
        print(f"Error: plan file not found: {plan_path}", file=sys.stderr)
        return 1

    with open(plan_path, "r", encoding="utf-8") as f:
        initial_plan = json.load(f)

    template_path = Path(__file__).resolve().parent.parent / "assets" / "dashboard_template.html"
    if not template_path.exists():
        print(f"Error: dashboard template not found: {template_path}", file=sys.stderr)
        return 1

    template_html = template_path.read_text(encoding="utf-8")
    targets = [(t["label"], t["path"]) for t in initial_plan.get("targets", []) if os.path.exists(t["path"])]
    log_path = str(Path(args.log).expanduser().resolve()) if args.log else None

    log_cache = {"mtime": None, "size": None, "stats": {"moved": 0, "errors": 0}}

    CSP_HEADER = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://www.gstatic.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'"
    )

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send_security_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP_HEADER)

        def do_GET(self):
            req = self.path.split("?")[0]
            if req in ("/", "/index.html"):
                payload_json = safe_json_for_html(initial_plan)
                rendered = template_html.replace("__INITIAL_PLAN_JSON__", payload_json, 1)
                body = rendered.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self._send_security_headers()
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if req == "/api/live-state":
                live_data = scan_paths(targets, limit=5000, excludes=DEFAULT_EXCLUDES, detect_duplicates=False)
                dup_lookup = {
                    it["sourcePath"]: it
                    for it in initial_plan.get("items", [])
                    if it.get("action") == "Duplicate"
                }
                for it in live_data["items"]:
                    if it["sourcePath"] in dup_lookup and it.get("action") == "Move":
                        prev = dup_lookup[it["sourcePath"]]
                        it["destCat"] = prev["destCat"]
                        it["destDir"] = prev["destDir"]
                        it["destPath"] = prev["destPath"]
                        it["action"] = "Duplicate"
                        it["note"] = prev.get("note", it.get("note", ""))
                live_data["duplicateSets"] = initial_plan.get("duplicateSets", [])
                if log_path and os.path.exists(log_path):
                    try:
                        st = os.stat(log_path)
                        if st.st_mtime != log_cache["mtime"] or st.st_size != log_cache["size"]:
                            with open(log_path, "r", encoding="utf-8-sig", newline="") as lf:
                                lrows = list(csv.DictReader(lf))
                            log_cache["stats"] = {
                                "moved": sum(1 for r in lrows if r.get("Status") == "MOVED"),
                                "errors": sum(1 for r in lrows if r.get("Status") == "ERROR"),
                            }
                            log_cache["mtime"] = st.st_mtime
                            log_cache["size"] = st.st_size
                        live_data["logStats"] = log_cache["stats"]
                    except OSError:
                        pass
                body = json.dumps(live_data).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self._send_security_headers()
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if req == "/favicon.ico":
                self.send_response(204)
                self._send_security_headers()
                self.end_headers()
                return

            self.send_error(404, "Not Found")

        def do_POST(self):
            self.send_error(405, "Method Not Allowed")

        def log_message(self, format, *args):
            pass

    class ReusableServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
        allow_reuse_address = True
        daemon_threads = True

    try:
        with ReusableServer(("127.0.0.1", args.port), Handler) as httpd:
            print(f"Live dashboard running at http://127.0.0.1:{args.port}/ (Ctrl+C to stop)", flush=True)
            httpd.serve_forever()
    except OSError as exc:
        print(f"Error: could not bind port {args.port}: {exc}. Try --port <other_port>.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nServer stopped.")
        return 0
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="organizer_cli",
        description="Cross-platform Smart File Organizer CLI with live visual dashboard and CSV rollback.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Scan directories, detect SHA-256 duplicates, and save JSON plan.")
    p_scan.add_argument("--paths", nargs="*", help="Directories to scan (defaults to OS Downloads/Desktop/Documents).")
    p_scan.add_argument("--limit", type=int, required=True, help="Maximum entries to scan per root directory.")
    p_scan.add_argument("--exclude", nargs="*", help="Folder names to exclude.")
    p_scan.add_argument("--output", required=True, help="Output JSON plan path.")
    p_scan.set_defaults(func=cmd_scan)

    p_serve = sub.add_parser("serve", help="Serve the live auto-syncing visual dashboard.")
    p_serve.add_argument("--plan", required=True, help="Path to JSON plan produced by scan.")
    p_serve.add_argument("--port", type=int, default=8765, help="Local HTTP port (default: 8765).")
    p_serve.add_argument("--log", help="Optional CSV move log path to include execution counts.")
    p_serve.set_defaults(func=cmd_serve)

    p_org = sub.add_parser("organize", help="Execute organization plan safely with CSV audit log.")
    p_org.add_argument("--plan", required=True, help="Path to JSON plan produced by scan.")
    p_org.add_argument("--log", required=True, help="Output CSV audit/undo log path.")
    p_org.add_argument("--dry-run", action="store_true", help="Preview moves without modifying files.")
    p_org.add_argument(
        "--delete-duplicates",
        action="store_true",
        help="Permanently delete redundant duplicates instead of staging in To-Review/Duplicates/.",
    )
    p_org.set_defaults(func=cmd_organize)

    p_undo = sub.add_parser("undo", help="Rollback moves recorded in a CSV log.")
    p_undo.add_argument("--log", required=True, help="Path to CSV move log.")
    p_undo.add_argument("--dry-run", action="store_true", help="Preview rollback without modifying files.")
    p_undo.set_defaults(func=cmd_undo)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
