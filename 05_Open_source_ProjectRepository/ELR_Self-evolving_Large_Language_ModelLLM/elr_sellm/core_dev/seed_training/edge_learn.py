"""Edge 投喂落料层：把 data/inbox 里的文档增量、幂等地灌入训练语料。

两级账本：
  1) 文件级 sha256 manifest（data/inbox/.manifest.json）——同一文件不重复处理，
     内容变了才重扫；
  2) 行级 SQLite 去重索引（artifacts/ingest_lines.sqlite）——文件被改写时只补
     新增的行。

写入顺序固定为「先语料、后 manifest」：崩溃最多导致同一文件被重扫一次，
行级索引会把重复行挡掉，不会丢数据。所有写盘均为追加 + fsync，manifest 与
报告用 .tmp + os.replace 原子替换。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple

from elr_sellm.core_dev.seed_training.prepare_corpus import (
    _clean_line,
    _doc_to_paragraphs,
)

MANIFEST_NAME = ".manifest.json"
LOCK_NAME = ".learn.lock"
SUPPORTED_EXTS = (".md", ".txt", ".jsonl")
LOCK_STALE_SEC = 6 * 3600


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LineIndex:
    """行级去重索引（SQLite 主键），避免文件改写导致重复灌入。"""

    def __init__(self, db_path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS lines (hash TEXT PRIMARY KEY)")
        self.conn.commit()
        self.pending = 0

    def seen(self, h: str) -> bool:
        cur = self.conn.execute("SELECT 1 FROM lines WHERE hash = ? LIMIT 1", (h,))
        return cur.fetchone() is not None

    def add(self, h: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO lines(hash) VALUES (?)", (h,))
        self.pending += 1
        if self.pending >= 200:
            self.conn.commit()
            self.pending = 0

    def count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM lines").fetchone()[0])

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()


def _load_manifest(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        return {"version": 1, "updated": 0, "files": {}}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"version": 1, "updated": 0, "files": {}}
    data.setdefault("version", 1)
    data.setdefault("updated", 0)
    data.setdefault("files", {})
    return data


def _save_manifest(path: str, manifest: Dict[str, Any]) -> None:
    manifest["updated"] = int(time.time())
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _write_json(path: str, data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _acquire_lock(path: str) -> bool:
    if os.path.exists(path):
        if time.time() - os.path.getmtime(path) > LOCK_STALE_SEC:
            try:
                os.remove(path)
            except OSError:
                return False
        else:
            return False
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode("ascii"))
        os.close(fd)
        return True
    except FileExistsError:
        return False


def _iter_docs(inbox: str) -> List[Tuple[str, str]]:
    """返回 (绝对路径, 相对路径) 列表，跳过隐藏目录/文件。"""
    found: List[Tuple[str, str]] = []
    for root, dirs, files in os.walk(inbox):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for name in files:
            if name.startswith(".") or not name.lower().endswith(SUPPORTED_EXTS):
                continue
            full = os.path.join(root, name)
            found.append((full, os.path.relpath(full, inbox).replace("\\", "/")))
    return sorted(found, key=lambda x: x[1])


def _parse_file(path: str, min_chars: int, max_chars: int) -> List[str]:
    if path.lower().endswith(".jsonl"):
        out: List[str] = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                text = rec.get("text") or rec.get("content") if isinstance(rec, dict) else None
                if not text:
                    continue
                cleaned = _clean_line(str(text))
                if len(cleaned) >= min_chars:
                    out.append(cleaned[:max_chars])
        return out
    return _doc_to_paragraphs(path, min_chars, max_chars)


def _append_corpus(corpus_path: str, lines: List[str]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(corpus_path)), exist_ok=True)
    with open(corpus_path, "a", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())


def run(inbox: str, corpus: str, artifacts: str,
        min_chars: int = 8, max_chars: int = 400,
        limit_files: int = 200, limit_lines: int = 50000,
        trigger_lines: int = 50000, dry_run: bool = False,
        force: bool = False) -> Dict[str, Any]:
    os.makedirs(inbox, exist_ok=True)
    os.makedirs(artifacts, exist_ok=True)
    report: Dict[str, Any] = {
        "ok": False, "reason": "locked", "locked": False,
        "files_new": 0, "files_changed": 0, "files_unchanged": 0,
        "files_missing": 0, "lines_added": 0, "duplicates": 0,
        "failed": 0, "quarantined": 0, "trigger_train": False,
        "corpus": os.path.abspath(corpus), "ts": int(time.time()),
    }
    lock_path = os.path.join(inbox, LOCK_NAME)
    if not dry_run:
        if not _acquire_lock(lock_path):
            if not force:
                return report
            try:
                os.remove(lock_path)
            except OSError:
                return report
            if not _acquire_lock(lock_path):
                return report
    try:
        manifest_path = os.path.join(inbox, MANIFEST_NAME)
        manifest = _load_manifest(manifest_path)
        index = LineIndex(os.path.join(artifacts, "ingest_lines.sqlite"))
        files = _iter_docs(inbox)
        processed = 0
        try:
            for full, rel in files:
                if processed >= limit_files or report["lines_added"] >= limit_lines:
                    break
                st = os.stat(full)
                entry = manifest["files"].get(rel)
                if entry and entry.get("size") == st.st_size and \
                        entry.get("mtime") == int(st.st_mtime) and \
                        entry.get("status") in ("ingested", "failed"):
                    report["files_unchanged"] += 1
                    continue
                sha = sha256_file(full)
                if entry and entry.get("sha256") == sha:
                    entry["mtime"] = int(st.st_mtime)
                    entry["last_seen"] = int(time.time())
                    report["files_unchanged"] += 1
                    continue
                is_new = entry is None
                processed += 1
                try:
                    lines = _parse_file(full, min_chars, max_chars)
                except Exception as e:
                    entry = entry or {"first_seen": int(time.time())}
                    entry.update({"sha256": sha, "status": "failed",
                                  "error": "{0}: {1}".format(type(e).__name__, str(e)[:120]),
                                  "retry": int(entry.get("retry", 0)) + 1,
                                  "last_seen": int(time.time())})
                    if entry["retry"] >= 3:
                        entry["status"] = "quarantined"
                        report["quarantined"] += 1
                    manifest["files"][rel] = entry
                    report["failed"] += 1
                    _save_manifest(manifest_path, manifest)
                    continue
                fresh: List[str] = []
                for line in lines:
                    h = _sha256_text(line)
                    if index.seen(h):
                        report["duplicates"] += 1
                        continue
                    fresh.append(line)
                    if not dry_run:
                        index.add(h)
                if fresh and not dry_run:
                    _append_corpus(corpus, fresh)
                entry = entry or {"first_seen": int(time.time()), "lines_added": 0}
                entry.update({
                    "sha256": sha, "size": st.st_size,
                    "mtime": int(st.st_mtime), "status": "ingested",
                    "lines_added": int(entry.get("lines_added", 0)) + len(fresh),
                    "last_seen": int(time.time()),
                })
                entry.pop("error", None)
                manifest["files"][rel] = entry
                report["lines_added"] += len(fresh)
                report["files_new" if is_new else "files_changed"] += 1
                if not dry_run:
                    _save_manifest(manifest_path, manifest)
        finally:
            index.close()

        changed = False
        for rel, entry in manifest["files"].items():
            if entry.get("status") not in ("ingested", "failed"):
                continue
            if not os.path.exists(os.path.join(inbox, rel)):
                entry["status"] = "missing"
                entry["last_seen"] = int(time.time())
                report["files_missing"] += 1
                changed = True
        if changed and not dry_run:
            _save_manifest(manifest_path, manifest)

        report.update({"ok": True, "reason": "done", "locked": True,
                       "trigger_train": report["lines_added"] >= trigger_lines,
                       "files_total": len(files)})
        _write_json(os.path.join(artifacts, "ingest_report.json"), report)
        return report
    finally:
        if not dry_run:
            try:
                os.remove(lock_path)
            except OSError:
                pass


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="ELR-SELLM Edge 投喂落料（增量入库）")
    p.add_argument("--inbox", default="data/inbox", help="投喂目录（.md/.txt/.jsonl）")
    p.add_argument("--corpus", default="seeds_m4/corpus.edge.txt", help="语料输出文件")
    p.add_argument("--artifacts", default="artifacts", help="账本与报告目录")
    p.add_argument("--min-chars", type=int, default=8)
    p.add_argument("--max-chars", type=int, default=400)
    p.add_argument("--limit-files", type=int, default=200)
    p.add_argument("--limit-lines", type=int, default=50000)
    p.add_argument("--trigger-lines", type=int, default=50000,
                   help="新增行数达到该值则置 trigger_train=true（供 M5 调度）")
    p.add_argument("--dry-run", action="store_true", help="只盘点不写盘")
    p.add_argument("--force", action="store_true", help="强制清理陈旧锁")
    args = p.parse_args(argv)
    report = run(args.inbox, args.corpus, args.artifacts,
                 min_chars=args.min_chars, max_chars=args.max_chars,
                 limit_files=args.limit_files, limit_lines=args.limit_lines,
                 trigger_lines=args.trigger_lines, dry_run=args.dry_run,
                 force=args.force)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main())
