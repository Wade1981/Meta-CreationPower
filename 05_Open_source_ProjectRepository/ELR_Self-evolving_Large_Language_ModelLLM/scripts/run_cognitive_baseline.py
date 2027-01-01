#!/usr/bin/env python3
"""ELR-SELLM 涌现与认知体系 · P0 统一回归入口。

一条命令运行：
1. PLE-HGRCOP 测试
2. SOIL-ELR 测试（已修外层目录导入路径）
3. 个性涌现运行时测试
4. P0 契约/阈值配置测试
5. core.emergence.runner 三场景演示
6. 三套源码在主项目与档案副本间的一致性校验

用法：
    python -X utf8 scripts/run_cognitive_baseline.py
    python -X utf8 scripts/run_cognitive_baseline.py --json temp_test/cognitive_baseline.json
    python -X utf8 scripts/run_cognitive_baseline.py --with-eval
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = r"C:\ELR\EL-CSCC Archive"
PY = sys.executable

SUITES = [
    ("ple_hgrcop_v1", [PY, "-X", "utf8", "-m", "pytest", "tests", "-q"],
     os.path.join(ROOT, "elr_sellm", "ple_hgrcop_v1")),
    ("soil_elr_v01", [PY, "-X", "utf8", "-m", "pytest", "tests", "-q"],
     os.path.join(ROOT, "elr_sellm", "soil_elr_v01")),
    ("elr-persona-emergence", [PY, "-X", "utf8", "-m", "pytest", "enn_runtime/tests", "-q", "-p", "no:warnings"],
     os.path.join(ROOT, "elr_sellm", "elr-persona-emergence")),
    ("cognitive_contract", [PY, "-X", "utf8", "-m", "pytest", "tests/test_cognitive_contract.py", "-q"], ROOT),
    ("cognitive_loop", [PY, "-X", "utf8", "-m", "pytest", "tests/test_cognitive_loop.py", "-q"], ROOT),
    ("cognitive_p2", [PY, "-X", "utf8", "-m", "pytest", "tests/test_cognitive_p2.py", "-q"], ROOT),
    ("cognitive_p3", [PY, "-X", "utf8", "-m", "pytest", "tests/test_cognitive_p3.py", "-q"], ROOT),
    ("cognitive_p4", [PY, "-X", "utf8", "-m", "pytest", "tests/test_cognitive_p4.py", "-q"], ROOT),
    ("cognitive_p5", [PY, "-X", "utf8", "-m", "pytest", "tests/test_cognitive_p5.py", "-q"], ROOT),
    ("emergence_runner", [PY, "-X", "utf8", "-m", "elr_sellm.core.emergence.runner"], ROOT),
]

COPY_PAIRS = [
    ("ple_hgrcop_v1", os.path.join(ARCHIVE, "ple_hgrcop_v1"), os.path.join(ROOT, "elr_sellm", "ple_hgrcop_v1")),
    ("soil_elr_v01", os.path.join(ARCHIVE, "soil_elr_v01"), os.path.join(ROOT, "elr_sellm", "soil_elr_v01")),
    ("elr-persona-emergence", os.path.join(ARCHIVE, "elr-persona-emergence"), os.path.join(ROOT, "elr_sellm", "elr-persona-emergence")),
]


def _tree_digest(root: str) -> str:
    h = hashlib.sha256()
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".pytest_cache")]
        for name in filenames:
            if name.endswith(".pyc"):
                continue
            files.append(os.path.join(dirpath, name))
    for path in sorted(files):
        rel = os.path.relpath(path, root).replace("\\", "/")
        h.update(rel.encode("utf-8"))
        with open(path, "rb") as f:
            h.update(hashlib.sha256(f.read()).hexdigest().encode("ascii"))
    return h.hexdigest()


def _run_step(name: str, cmd: list, cwd: str) -> dict:
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    tail = (proc.stdout or "").strip().splitlines()[-8:]
    err_tail = (proc.stderr or "").strip().splitlines()[-4:] if proc.stderr else []
    return {
        "name": name,
        "cmd": cmd,
        "cwd": cwd,
        "returncode": proc.returncode,
        "ok": proc.returncode == 0,
        "seconds": round(time.time() - t0, 2),
        "stdout_tail": tail,
        "stderr_tail": err_tail,
    }


def _check_copies() -> list:
    out = []
    for name, arch, repo in COPY_PAIRS:
        if not os.path.isdir(arch):
            out.append({"name": name, "status": "archive_missing", "ok": False})
            continue
        a, b = _tree_digest(arch), _tree_digest(repo)
        out.append({"name": name, "status": "identical" if a == b else "different",
                    "archive_sha256": a, "repo_sha256": b, "ok": a == b})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="ELR-SELLM 认知体系 P0 基线回归")
    parser.add_argument("--json", dest="json_path", default="", help="写入 JSON 报告路径")
    parser.add_argument("--with-eval", action="store_true", help="额外运行 local_lm.eval_behavior（较慢）")
    args = parser.parse_args()

    steps = []
    for name, cmd, cwd in SUITES:
        print(f"[RUN] {name} ...", flush=True)
        res = _run_step(name, cmd, cwd)
        steps.append(res)
        print(f"  -> {'PASS' if res['ok'] else 'FAIL'} ({res['seconds']}s)  " +
              (res["stdout_tail"][-1] if res["stdout_tail"] else ""))
        if not res["ok"]:
            for line in res["stdout_tail"][-6:]:
                print("     " + line)
            for line in res["stderr_tail"]:
                print("     " + line)

    if args.with_eval:
        print("[RUN] local_lm.eval_behavior ...", flush=True)
        eval_cmd = [PY, "-X", "utf8", "-m", "elr_sellm.local_lm.eval_behavior"]
        res = _run_step("local_lm_eval_behavior", eval_cmd, ROOT)
        steps.append(res)
        print(f"  -> {'PASS' if res['ok'] else 'FAIL'} ({res['seconds']}s)")

    copies = _check_copies()
    print("\n[COPY CHECK]")
    for c in copies:
        print(f"  {c['name']}: {c['status']}")

    all_ok = all(s["ok"] for s in steps) and all(c["ok"] for c in copies)
    report = {
        "schema_version": "cog-v1",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "all_ok": all_ok,
        "steps": steps,
        "copy_checks": copies,
    }
    print(f"\n[SUMMARY] {'ALL OK' if all_ok else 'FAILED'}  steps={len(steps)}  copies={len(copies)}")
    if args.json_path:
        path = args.json_path if os.path.isabs(args.json_path) else os.path.join(ROOT, args.json_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"[JSON] {path}")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
