# -*- coding: utf-8 -*-
"""
Phase E.1-M4 语料准备 —— 把 ELR 项目真语料（docs/*.md 等）转成育种纯文本语料。

职责：
  - 递归收集指定根目录下所有 .md/.txt 文档；
  - 轻量 md 清理：去围栏代码块标记、去表格分隔行、去图片/链接标记、去标题井号；
  - 按空行分段，每段一行写入 corpus.txt（段落过短丢弃，过长截断）；
  - 确定性输出（按文件路径排序），去重行。

用法：
  python -m elr_sellm.core_dev.seed_training.prepare_corpus \
      --docs-root <项目docs目录> --out seeds_m4/corpus.txt [--min-chars 12] [--max-chars 1200]

大文件（语料）不提交开源库。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""

from __future__ import annotations

import argparse
import os
import re
from typing import List, Optional


_RE_FENCE = re.compile(r"^```.*$")
_RE_TABLE_SEP = re.compile(r"^\|?[\s:\-|]+\|?\s*$")
_RE_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_RE_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_RE_HEADING = re.compile(r"^#{1,6}\s+")
_RE_BOLD = re.compile(r"\*\*([^*]+)\*\*")
_RE_ITALIC = re.compile(r"\*([^*]+)\*")
_RE_INLINE_CODE = re.compile(r"`([^`]+)`")
_RE_HTML = re.compile(r"<[^>]+>")
_RE_SPACES = re.compile(r"[ \t]+")


def _clean_line(line: str) -> str:
    """轻量 md 清理，保留正文语义。"""
    line = line.rstrip("\n").rstrip()
    if _RE_FENCE.match(line):
        return ""
    if _RE_TABLE_SEP.match(line):
        return ""
    line = _RE_IMAGE.sub("", line)
    line = _RE_LINK.sub(r"\1", line)
    line = _RE_HEADING.sub("", line)
    line = _RE_BOLD.sub(r"\1", line)
    line = _RE_ITALIC.sub(r"\1", line)
    line = _RE_INLINE_CODE.sub(r"\1", line)
    line = _RE_HTML.sub("", line)
    line = _RE_SPACES.sub(" ", line)
    return line.strip()


def _collect_docs(docs_root: str) -> List[str]:
    """递归收集 .md/.txt 文件路径，按路径排序保证确定性。"""
    paths: List[str] = []
    for root, _dirs, files in os.walk(docs_root):
        for name in files:
            if name.lower().endswith((".md", ".txt")):
                paths.append(os.path.join(root, name))
    return sorted(paths)


def _doc_to_paragraphs(path: str, min_chars: int, max_chars: int) -> List[str]:
    """单个文档 → 段落样本列表（空行分段；过短丢弃、过长按句号再切）。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except (OSError, UnicodeDecodeError):
        return []
    paragraphs: List[str] = []
    buf: List[str] = []
    for line in raw.splitlines():
        cleaned = _clean_line(line)
        if cleaned:
            buf.append(cleaned)
        else:
            if buf:
                paragraphs.append(" ".join(buf))
                buf = []
    if buf:
        paragraphs.append(" ".join(buf))

    out: List[str] = []
    for para in paragraphs:
        if len(para) < min_chars:
            continue
        if len(para) <= max_chars:
            out.append(para)
            continue
        # 过长段落按中文句号切分再重组
        piece = ""
        for sent in re.split(r"(?<=[。！？；])", para):
            if not sent:
                continue
            if len(piece) + len(sent) > max_chars and piece:
                out.append(piece)
                piece = sent
            else:
                piece += sent
        if piece and len(piece) >= min_chars:
            out.append(piece)
    return out


def build_corpus(docs_root: str, out_path: str,
                 min_chars: int = 12, max_chars: int = 1200) -> dict:
    """
    构建育种语料：docs_root 下全部 .md/.txt → out_path（每行一段）。
    Returns: {"ok", "out", "docs", "lines", "chars", "note"}
    """
    if not os.path.isdir(docs_root):
        return {"ok": False, "out": out_path, "docs": 0, "lines": 0, "chars": 0,
                "note": "docs_root_missing"}
    docs = _collect_docs(docs_root)
    seen = set()
    lines: List[str] = []
    for path in docs:
        for para in _doc_to_paragraphs(path, min_chars, max_chars):
            if para not in seen:
                seen.add(para)
                lines.append(para)
    directory = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(directory, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")
    chars = sum(len(l) for l in lines)
    return {"ok": True, "out": out_path, "docs": len(docs), "lines": len(lines),
            "chars": chars, "note": "corpus_built"}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Phase E.1-M4 育种语料准备")
    parser.add_argument("--docs-root", required=True, help="项目文档根目录")
    parser.add_argument("--out", required=True, help="输出 corpus.txt 路径")
    parser.add_argument("--min-chars", type=int, default=12)
    parser.add_argument("--max-chars", type=int, default=1200)
    args = parser.parse_args(argv)
    r = build_corpus(args.docs_root, args.out,
                     min_chars=args.min_chars, max_chars=args.max_chars)
    print("[corpus] ok={0} docs={1} lines={2} chars={3} out={4} note={5}".format(
        r["ok"], r["docs"], r["lines"], r["chars"], r["out"], r["note"]))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
