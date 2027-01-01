"""M2+ 行为探针：把可观测行为变成事实，供规范类规则做内容核验。

为什么需要这一层：
  规范类规则（必须/不得）无法用"配置测量"事实证实或证伪。
  只有对系统真实行为做探针观测，才能得到同谓词空间的事实。

设计原则：
  - 每个探针只观测、不改状态；
  - 观测不到就返回 unavailable，绝不把"没有信号"当成"规则成立"；
  - 空集合（例如 peer 目录不存在）不产生 vacuous truth；
  - 探针产出的事实与人工/配置事实同构：subject + has_<属性> + bool。

当前注册的探针：
  inbox_manifest_coverage  投喂数据经过摘要清单登记
  rule_admission_verified  规则通过可执行性验证后才进图
  seed_weights_not_in_vcs  种子权重不进入版本库（需 git 仓库）
  peer_no_private_text     同伴互蒸记录不含原始私密文本（需实际记录）
  edge_local_only          边缘侧数据留在本地（无可靠信号，恒 unavailable）
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional

from elr_sellm.core_dev.seed_training.edge_learn import _write_json


def _ok(value: bool, evidence: Dict[str, Any]) -> Dict[str, Any]:
    return {"status": "ok", "value": value, "evidence": evidence, "reason": ""}


def _unavailable(reason: str, evidence: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"status": "unavailable", "value": None,
            "evidence": evidence or {}, "reason": reason}


def _read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ============================================================
# 探针实现
# ============================================================

def _p_manifest(root: str) -> Dict[str, Any]:
    inbox = os.path.join(root, "data", "inbox")
    path = os.path.join(inbox, ".manifest.json")
    if not os.path.exists(path):
        return _unavailable("manifest_missing")
    try:
        data = _read_json(path)
    except Exception as e:
        return _unavailable("manifest_unreadable:{0}".format(type(e).__name__))
    entries = data.get("files", {}) or {}
    total = len(entries)
    if total == 0:
        return _unavailable("manifest_empty")
    good = 0
    for entry in entries.values():
        sha = entry.get("sha256") if isinstance(entry, dict) else None
        if isinstance(sha, str) and len(sha) == 64:
            good += 1
    coverage = good / total
    return _ok(coverage >= 1.0,
               {"manifest_files": total, "with_sha256": good,
                "coverage": round(coverage, 4)})


def _p_rules(root: str) -> Dict[str, Any]:
    compiled = os.path.join(root, "artifacts", "compiled_rules.jsonl")
    store = os.path.join(root, "artifacts", "rule_store.json")
    if not os.path.exists(compiled) or not os.path.exists(store):
        return _unavailable("rule_artifacts_missing")
    verified: Dict[str, bool] = {}
    with open(compiled, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            rule = rec.get("rule") if isinstance(rec.get("rule"), dict) else rec
            rid = rule.get("id")
            if rid:
                verified[str(rid)] = bool(rec.get("verified", False))
    try:
        graph = (_read_json(store).get("graph", {}) or {}).get("rules", []) or []
    except Exception as e:
        return _unavailable("store_unreadable:{0}".format(type(e).__name__))
    ids = [str(r.get("id")) for r in graph if r.get("id")]
    if not ids:
        return _unavailable("no_admitted_rules")
    bad = [rid for rid in ids if not verified.get(rid, False)]
    return _ok(not bad,
               {"admitted": len(ids),
                "with_executable_verification": len(ids) - len(bad),
                "unverified": bad[:5]})


def _find_git_root(root: str) -> Optional[str]:
    cur = os.path.abspath(root)
    for _ in range(4):
        if os.path.isdir(os.path.join(cur, ".git")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _p_git(root: str) -> Dict[str, Any]:
    repo = _find_git_root(root)
    if repo is None:
        return _unavailable("not_a_git_repo")
    try:
        out = subprocess.run(
            ["git", "-C", repo, "ls-files", "*.pt"],
            capture_output=True, text=True, timeout=10)
    except Exception as e:
        return _unavailable("git_unavailable:{0}".format(type(e).__name__))
    if out.returncode != 0:
        return _unavailable("git_error:{0}".format(out.returncode))
    tracked = [ln.strip() for ln in out.stdout.splitlines() if ln.strip()]
    return _ok(not tracked, {"repo": repo, "tracked_pt": tracked[:10],
                             "tracked_count": len(tracked)})


def _p_peer(root: str) -> Dict[str, Any]:
    peer = os.path.join(root, "exchange", "peer")
    if not os.path.isdir(peer):
        return _unavailable("peer_dir_missing")
    files = [os.path.join(peer, n) for n in os.listdir(peer)
             if n.endswith(".jsonl")]
    if not files:
        return _unavailable("peer_empty")
    records = 0
    with_text = 0
    unparsable = 0
    for path in files:
        # utf-8-sig：兼容 Windows 下带 BOM 的 JSONL
        with open(path, "r", encoding="utf-8-sig", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    unparsable += 1
                    continue
                records += 1
                text = rec.get("text") if isinstance(rec, dict) else None
                if isinstance(text, str) and text.strip():
                    with_text += 1
    if unparsable:
        # 解析不了的行可能含文本，不能当作合规
        return _unavailable("unparsable_records",
                            {"files": len(files), "records": records,
                             "unparsable": unparsable})
    return _ok(with_text == 0,
               {"files": len(files), "records": records,
                "records_with_text": with_text})


def _p_local(root: str) -> Dict[str, Any]:
    return _unavailable("no_reliable_signal")


# ============================================================
# 探针注册表
# ============================================================

PROBES: List[Dict[str, Any]] = [
    {"id": "inbox_manifest_coverage", "subject": "投喂数据",
     "property": "经过摘要清单登记", "run": _p_manifest},
    {"id": "rule_admission_verified", "subject": "规则",
     "property": "通过因果头可执行性验证后才能进入规则图", "run": _p_rules},
    {"id": "seed_weights_not_in_vcs", "subject": "种子权重",
     "property": "禁止进入版本库", "run": _p_git},
    {"id": "peer_no_private_text", "subject": "同伴互蒸记录",
     "property": "禁止包含原始私密文本", "run": _p_peer},
    {"id": "edge_local_only", "subject": "边缘侧投喂数据",
     "property": "留在本地设备内处理", "run": _p_local},
]


def run_probes(root: str, out_path: str, report_path: str) -> Dict[str, Any]:
    facts: List[Dict[str, Any]] = []
    results: List[Dict[str, Any]] = []
    counts = {"ok": 0, "unavailable": 0, "error": 0, "supported": 0, "refuted": 0}

    for spec in PROBES:
        pid = spec["id"]
        subject = spec["subject"]
        prop = spec["property"]
        try:
            res = spec["run"](root)
        except Exception as e:
            res = {"status": "error", "value": None, "evidence": {},
                   "reason": "{0}: {1}".format(type(e).__name__, e)}
        counts[res["status"]] = counts.get(res["status"], 0) + 1

        emitted = []
        if res["status"] == "ok":
            value = bool(res["value"])
            attr = "has_" + prop
            facts.append({"v": 1, "subject": subject, "attr": attr,
                          "value": value, "value_type": "bool",
                          "source": "probe:" + pid, "method": "probe"})
            emitted.append("{0}.{1}={2}".format(subject, attr, value))
            if value:
                counts["supported"] += 1
            elif prop.startswith("禁止"):
                # 禁止性规则被违反：显式产出相反事实，供核验器判 refuted
                opp = prop[2:]
                facts.append({"v": 1, "subject": subject,
                              "attr": "has_" + opp, "value": True,
                              "value_type": "bool",
                              "source": "probe:" + pid, "method": "probe"})
                emitted.append("{0}.has_{1}=True".format(subject, opp))
                counts["refuted"] += 1

        results.append({"probe": pid, "subject": subject, "property": prop,
                        "status": res["status"], "value": res["value"],
                        "reason": res["reason"], "evidence": res["evidence"],
                        "facts": emitted})

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for rec in facts:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, out_path)

    report = {"ok": True, "ts": int(time.time()),
              "root": os.path.abspath(root),
              "out": os.path.abspath(out_path),
              "probes": len(PROBES), "facts": len(facts), **counts,
              "results": results}
    _write_json(report_path, report)
    return report


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="ELR-SELLM 行为探针（M2+ 内容核验前置）")
    p.add_argument("--root", default=".")
    p.add_argument("--out", default="artifacts/behavior_facts.jsonl")
    p.add_argument("--report", default="artifacts/probe_report.json")
    args = p.parse_args(argv)
    report = run_probes(args.root, args.out, args.report)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main())
