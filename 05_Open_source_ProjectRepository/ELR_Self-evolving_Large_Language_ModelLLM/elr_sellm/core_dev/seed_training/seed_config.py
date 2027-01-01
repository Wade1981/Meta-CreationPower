# -*- coding: utf-8 -*-
"""
Phase E.1 种子结构配置 —— 育种侧与端侧的唯一架构事实源。

设计要点：
  - DEFAULT_SEED_CONFIG 为代码内置规范配置（768d/6层/12头GQA4组/vocab~21k）；
  - 育种产出目录（seeds/）保存 seed_config.json 副本，端侧加载种子时从同目录
    读取构建等形网络，禁止端侧硬编码维度；
  - validate_config 做结构一致性校验（维度整除/GQA分组/词表规模）；
  - 配置加载容错三态（file_missing/corrupt/invalid_format/version_unsupported），
    失败回退 None + 显式 note（D-01 缺失可见）。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""

from __future__ import annotations

import copy
import json
import os
import tempfile
from typing import Any, Dict, Optional, Tuple

CONFIG_VERSION = "e1-seed-v1"

# 种子冻结配置（Phase E 方案 §二：~70-85M 参数，fp32 280-340MB，落在 200-500MB）
DEFAULT_SEED_CONFIG: Dict[str, Any] = {
    "version": CONFIG_VERSION,
    "model_type": "decoder_only_causal_lm",
    "hidden_dim": 768,
    "num_layers": 6,
    "num_heads": 12,
    "kv_groups": 4,          # GQA：12 查询头 / 4 KV 组
    "head_dim": 64,          # 注意：768/12=64，hidden_dim = num_heads * head_dim
    "intermediate_multiplier": 3,  # SwiGLU FFN 宽度倍数（≈LLaMA 2.7 惯例取整）
    "norm": "rmsnorm",
    "activation": "swiglu",
    "vocab_size": 21128,
    "max_seq_len": 512,
    "tie_embeddings": False,
    "lora": {
        "rank": 8,
        "alpha": 16,
        "target_modules": ["q_proj", "v_proj"],
        "dropout": 0.0,
        "trainable_only": True,
    },
    "training": {
        "max_lr": 3e-4,
        "warmup_steps": 200,
        "weight_decay": 0.01,
        "grad_clip": 1.0,
        "batch_size": 8,
        "accum_steps": 4,
        "distill_alpha": 0.4,      # KL 蒸馏权重（对齐 qwen_lora_trainer）
        "distill_temperature": 4.0,
    },
    "notes": "~70-85M params (fp32 ~280-340MB); LoRA rank=8 q/v only, <5MB trainable",
}

_REQUIRED_KEYS = (
    "version", "hidden_dim", "num_layers", "num_heads", "kv_groups",
    "vocab_size", "max_seq_len",
)


def tiny_test_config(**overrides: Any) -> Dict[str, Any]:
    """极小配置（CPU 秒级测试用）：64d/2层/4头GQA2组/vocab256。"""
    cfg = copy.deepcopy(DEFAULT_SEED_CONFIG)
    cfg.update({
        "hidden_dim": 64,
        "num_layers": 2,
        "num_heads": 4,
        "kv_groups": 2,
        "head_dim": 16,
        "vocab_size": 256,
        "max_seq_len": 64,
    })
    cfg["lora"] = copy.deepcopy(DEFAULT_SEED_CONFIG["lora"])
    cfg["training"] = copy.deepcopy(DEFAULT_SEED_CONFIG["training"])
    cfg.update(overrides)
    return cfg


def validate_config(config: Optional[Dict[str, Any]]) -> Tuple[bool, str]:
    """结构一致性校验。返回 (ok, note)。"""
    if not isinstance(config, dict):
        return False, "invalid_format: config 不是 dict"
    for key in _REQUIRED_KEYS:
        if key not in config:
            return False, "invalid_format: 缺少必需键 {0}".format(key)
    if config.get("version") != CONFIG_VERSION:
        return False, "version_unsupported: {0!r} != {1!r}".format(
            config.get("version"), CONFIG_VERSION)
    hidden_dim = config["hidden_dim"]
    num_heads = config["num_heads"]
    kv_groups = config["kv_groups"]
    head_dim = config.get("head_dim", hidden_dim // num_heads)
    if not isinstance(hidden_dim, int) or hidden_dim <= 0:
        return False, "invalid_format: hidden_dim 必须为正整数"
    if hidden_dim != num_heads * head_dim:
        return False, "invalid_format: hidden_dim({0}) != num_heads({1})*head_dim({2})".format(
            hidden_dim, num_heads, head_dim)
    if num_heads % kv_groups != 0:
        return False, "invalid_format: num_heads({0}) 不能被 kv_groups({1}) 整除".format(
            num_heads, kv_groups)
    if kv_groups > num_heads:
        return False, "invalid_format: kv_groups({0}) > num_heads({1})".format(
            kv_groups, num_heads)
    if not isinstance(config["num_layers"], int) or config["num_layers"] <= 0:
        return False, "invalid_format: num_layers 必须为正整数"
    if not isinstance(config["vocab_size"], int) or config["vocab_size"] < 100:
        return False, "invalid_format: vocab_size 必须 >=100"
    if not isinstance(config["max_seq_len"], int) or config["max_seq_len"] <= 0:
        return False, "invalid_format: max_seq_len 必须为正整数"
    lora = config.get("lora")
    if lora is not None:
        if not isinstance(lora.get("rank"), int) or lora["rank"] <= 0:
            return False, "invalid_format: lora.rank 必须为正整数"
        if not lora.get("target_modules"):
            return False, "invalid_format: lora.target_modules 不能为空"
    return True, "ok"


def save_config(config: Dict[str, Any], path: str) -> Dict[str, Any]:
    """原子写配置 json 到种子目录。返回 {ok, path, note}，不抛异常出边界。"""
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".seedcfg_", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        return {"ok": True, "path": path, "note": "saved"}
    except Exception as e:
        return {"ok": False, "path": path,
                "note": "save_failed: {0}: {1}".format(type(e).__name__, e)}


def load_config(path: Optional[str] = None) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    加载种子配置。
      - path 为 None：返回内置 DEFAULT_SEED_CONFIG（note=default）
      - 文件不存在：(None, "file_missing")
      - JSON 损坏/结构非法/版本不符：(None, 显式 note)
    """
    if path is None:
        return copy.deepcopy(DEFAULT_SEED_CONFIG), "default"
    if not os.path.exists(path):
        return None, "file_missing: {0}".format(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return None, "corrupt: {0}".format(type(e).__name__)
    except OSError as e:
        return None, "corrupt: {0}: {1}".format(type(e).__name__, e)
    ok, note = validate_config(config)
    if not ok:
        return None, note
    return config, "loaded"
