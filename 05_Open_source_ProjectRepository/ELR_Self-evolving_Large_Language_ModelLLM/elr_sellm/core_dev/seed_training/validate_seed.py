# -*- coding: utf-8 -*-
"""
Phase E.1 种子校验 —— 结构严格加载、sha256、体积门、困惑度、生成抽样。

产出校验报告 JSON（原子写）：结构（config 等形构建 + strict 加载）、
sha256（1MB 分块）、体积门（默认 200-500MB；CPU 小规模验证可 strict_size=False
跳过体积硬门）、验证集 PPL、固定提示词贪心生成抽样。任一环节失败返回
ok=False + 显式 note（D-01），绝不编造。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from typing import Any, Dict, List, Optional

import torch

from elr_sellm.core_dev.seed_training.seed_config import (
    validate_config, CONFIG_VERSION,
)
from elr_sellm.core_dev.seed_training.seed_model import SeedTransformer

SEED_VERSION = "e1-seed-v1"

DEFAULT_PROMPTS = [
    "深度推理的本质是",
    "规则与直觉的关系",
    "碳硅协同的意义在于",
    "学习的第一步是",
    "复杂系统的核心是",
]


def save_seed(model: torch.nn.Module, model_config: Dict[str, Any],
              path: str) -> Dict[str, Any]:
    """原子写种子文件（含 config 与结构指纹，供端侧等形校验）。"""
    payload = {
        "version": SEED_VERSION,
        "config": model_config,
        "model_state": model.state_dict(),
    }
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".seed_", suffix=".tmp", dir=directory)
        os.close(fd)
        try:
            torch.save(payload, tmp)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        return {"ok": True, "path": path, "note": "seed_saved"}
    except Exception as e:
        return {"ok": False, "path": path,
                "note": "seed_save_failed: {0}: {1}".format(type(e).__name__, str(e)[:120])}


def _sha256_file(path: str, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def validate_seed(seed_path: str, tokenizer: Any = None,
                  model_config: Optional[Dict[str, Any]] = None,
                  val_texts: Optional[List[str]] = None,
                  prompts: Optional[List[str]] = None,
                  strict_size: bool = True,
                  min_mb: float = 200.0, max_mb: float = 500.0,
                  gen_tokens: int = 30,
                  ppl_threshold: Optional[float] = None) -> Dict[str, Any]:
    """全量校验种子文件，返回报告 dict（不抛异常出边界）。

    ppl_threshold：质量硬门（W1-5）。>0 时 PPL 超限即判 ok=False，
    0/None 表示关闭该门。
    """
    report: Dict[str, Any] = {
        "ok": False, "path": seed_path, "notes": [], "sha256": None,
        "size_bytes": None, "size_mb": None, "param_count": None,
        "config_version": None, "ppl": None, "generations": None,
        "ppl_threshold": ppl_threshold,
    }

    if not os.path.exists(seed_path):
        report["notes"].append("file_missing")
        return report

    size_bytes = os.path.getsize(seed_path)
    report["size_bytes"] = size_bytes
    report["size_mb"] = round(size_bytes / (1024 * 1024), 2)
    report["sha256"] = _sha256_file(seed_path)

    # 体积硬门
    if strict_size:
        if not (min_mb <= report["size_mb"] <= max_mb):
            report["notes"].append(
                "size_out_of_range: {0}MB 不在 [{1},{2}]".format(
                    report["size_mb"], min_mb, max_mb))
            return report

    # 加载
    try:
        payload = torch.load(seed_path, map_location="cpu", weights_only=False)
    except Exception as e:
        report["notes"].append("corrupt: {0}".format(type(e).__name__))
        return report
    if not isinstance(payload, dict) or payload.get("version") != SEED_VERSION:
        report["notes"].append("version_unsupported")
        return report

    cfg = model_config or payload.get("config")
    ok, note = validate_config(cfg)
    if not ok:
        report["notes"].append(note)
        return report
    report["config_version"] = cfg.get("version")

    # 等形构建 + strict 加载（缺失/多余键即失败）
    try:
        model = SeedTransformer.from_config(cfg)
        model.load_state_dict(payload["model_state"], strict=True)
        model.eval()
    except Exception as e:
        report["notes"].append("structure_mismatch: {0}: {1}".format(
            type(e).__name__, str(e)[:160]))
        return report
    report["param_count"] = model.count_parameters()

    # 困惑度（可选）+ 质量硬门
    if tokenizer is not None and val_texts:
        try:
            from elr_sellm.core_dev.seed_training.distill_trainer import (
                DistillConfig, DistillTrainer)
            dcfg = DistillConfig(checkpoint_dir=tempfile.mkdtemp(prefix=".seedval_"))
            trainer = DistillTrainer(model, tokenizer, train_texts=["占位"],
                                     config=dcfg, model_config=cfg)
            report["ppl"] = round(trainer.evaluate_ppl(val_texts), 3)
            if ppl_threshold is not None and ppl_threshold > 0 and \
                    report["ppl"] > ppl_threshold:
                report["notes"].append(
                    "ppl_above_threshold: {0} > {1}".format(report["ppl"], ppl_threshold))
        except Exception as e:
            report["notes"].append("ppl_failed: {0}".format(type(e).__name__))

    # 生成抽样（可选）
    if tokenizer is not None and prompts:
        gens = []
        try:
            for prompt in prompts:
                ids = tokenizer.encode(prompt, add_special=True)
                out = model.generate(ids, max_new_tokens=gen_tokens, temperature=0.0,
                                     eos_id=2)
                text = tokenizer.decode(out[0].tolist(), skip_special_tokens=True)
                gens.append({"prompt": prompt, "text": text})
            report["generations"] = gens
        except Exception as e:
            report["notes"].append("generation_failed: {0}".format(type(e).__name__))

    report["ok"] = len(report["notes"]) == 0
    if report["ok"]:
        report["notes"].append("validated")
    return report


def save_report(report: Dict[str, Any], path: str) -> Dict[str, Any]:
    """校验报告原子写 JSON。"""
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".seedrep_", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        return {"ok": True, "path": path}
    except Exception as e:
        return {"ok": False, "note": "report_save_failed: {0}".format(type(e).__name__)}
