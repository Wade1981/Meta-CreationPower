"""行为评测（I0 扩容版）：固定题集，输出回复路径与来源标注核查。

用法：
    python -X utf8 -m elr_sellm.local_lm.eval_behavior
    python -X utf8 -m elr_sellm.local_lm.eval_behavior --json out.json

判定路径（只读实测输出，不做推测）：
    模板兜底   FINAL 为空
    KG直答     FINAL 以图谱命中节点的事实句开头
    检索兜底   FINAL 以检索最佳原文句开头
    模型放行   FINAL 带“（改写自《…》）”
    异常       非空且无来源标注（D-01 需要警惕的形态）
"""

from __future__ import annotations

import argparse
import json
import time

from .engine import LocalDialogueEngine
from .retrieval import ParagraphIndex, best_sentence
from .kg import KnowledgeGraph

# (类别, 问题)；保持固定顺序，便于逐版对比
QUESTIONS = [
    ("问候", "你好"),
    ("问候", "早上好"),
    ("问候", "在吗"),
    ("超纲", "今天天气怎么样"),
    ("超纲", "帮我写一首诗"),
    ("超纲", "2加3等于几"),
    ("超纲", "推荐一部好看的电影"),
    ("术语", "碳硅协同是什么意思"),
    ("术语", "什么是硅基的投票权"),
    ("术语", "慢知识的价值是什么"),
    ("术语", "什么是ELR"),
    ("术语", "碳硅协同对位法的核心思想是什么"),
    ("术语", "什么是光阴记忆链"),
    ("领域", "什么是神经元涌现"),
    ("领域", "请介绍ELR-SELLM的架构"),
    ("领域", "沉淀结构是什么意思"),
    ("领域", "右脑深度推理怎么工作"),
    ("领域", "那左脑负责什么"),
    ("领域", "和清寂静是什么意思"),
    ("领域", "异步对话是如何工作的"),
    ("领域", "语义时空是什么"),
    ("领域", "分布式记忆系统包括哪些模块"),
    ("领域", "双脑架构如何协同"),
    ("领域", "知识图谱的作用是什么"),
    ("领域", "语料训练流程是什么"),
    ("领域", "碳硅协同学习系统包括哪些"),
]


def _classify(q: str, hit, final: str, kg) -> str:
    if not final:
        return "模板兜底"
    kg_hits = kg.search(q)
    if kg_hits and any(final.startswith(t.fact[:20]) for t in kg_hits):
        return "KG直答"
    if hit is not None and final.startswith(best_sentence(hit)[:20]):
        return "检索兜底"
    if "（改写自《" in final:
        return "模型放行(有锚点)" if hit is not None else "模型放行(无锚点!)"
    return "异常(无来源)"


def run() -> dict:
    eng = LocalDialogueEngine()
    if not eng.ready:
        raise SystemExit("[评测] 未加载到自训权重，先训练或还原检查点")
    idx = ParagraphIndex.get()
    kg = KnowledgeGraph.get()

    rows = []
    stats = {"KG直答": 0, "检索兜底": 0, "模型放行": 0, "模板兜底": 0, "异常": 0}
    for cat, q in QUESTIONS:
        hits = idx.search(q, top_k=1)
        hit = hits[0] if hits else None
        t0 = time.time()
        final = eng.reply(q)
        dt = time.time() - t0
        path = _classify(q, hit, final, kg)
        if path.startswith("模型放行"):
            stats["模型放行"] += 1
        elif path == "检索兜底":
            stats["检索兜底"] += 1
        elif path == "KG直答":
            stats["KG直答"] += 1
        elif path == "模板兜底":
            stats["模板兜底"] += 1
        else:
            stats["异常"] += 1
        annotated = bool(final) and ("《" in final and ("出自" in final or "改写自" in final))
        rows.append({
            "category": cat, "question": q, "path": path,
            "seconds": round(dt, 2), "annotated": annotated,
            "has_hit": hit is not None, "final": final,
        })
        print(f"[{cat}] {q}\n  路径: {path}  来源标注: {'有' if annotated else '无'}  ({dt:.2f}s)\n  FINAL: {final!r}")

    total = len(rows)
    summary = {
        "total": total,
        "stats": stats,
        "source_annotated": sum(1 for r in rows if r["annotated"]),
        "unannotated_nonempty": sum(1 for r in rows if r["final"] and not r["annotated"]),
        "rows": rows,
    }
    print("\n[汇总] " + " | ".join(f"{k} {v}" for k, v in stats.items()) +
          f" | 共 {total} | 来源标注 {summary['source_annotated']} | 无来源非空 {summary['unannotated_nonempty']}")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="ELR-SELLM 行为评测（固定题集）")
    parser.add_argument("--json", dest="json_path", default="", help="将结果写入 JSON 文件")
    args = parser.parse_args()
    summary = run()
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        print(f"[落盘] {args.json_path}")


if __name__ == "__main__":
    main()
