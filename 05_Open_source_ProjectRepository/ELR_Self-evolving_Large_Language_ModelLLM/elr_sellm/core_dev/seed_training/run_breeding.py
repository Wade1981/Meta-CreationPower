# -*- coding: utf-8 -*-
"""
Phase E.1 育种 CLI —— prepare / train / validate 三段式离线入口。

用法（项目根下，D:\\Python39\\python.exe）：
  python -m elr_sellm.core_dev.seed_training.run_breeding prepare \
      --workdir seeds --corpus corpus.txt [--cpu-small]
  python -m elr_sellm.core_dev.seed_training.run_breeding train \
      --workdir seeds --corpus corpus.txt [--steps 20] [--cpu-small] [--no-teacher]
  python -m elr_sellm.core_dev.seed_training.run_breeding validate \
      --workdir seeds [--cpu-small]

大文件（种子/语料/checkpoints）不提交开源库。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""

from __future__ import annotations

import argparse
import glob
import os
from typing import Any, Dict, List, Optional

from elr_sellm.core_dev.seed_training.seed_config import (
    DEFAULT_SEED_CONFIG, tiny_test_config, save_config, load_config, CONFIG_VERSION,
)
from elr_sellm.core_dev.seed_training.tokenizer_builder import SeedTokenizer
from elr_sellm.core_dev.seed_training.seed_model import SeedTransformer
from elr_sellm.core_dev.seed_training.data_pipeline import (
    read_corpus, rules_to_examples, corpus_stats, cjk_ratio,
)
from elr_sellm.core_dev.seed_training.distill_trainer import DistillConfig, DistillTrainer
from elr_sellm.core_dev.seed_training.validate_seed import (
    save_seed, validate_seed, save_report, DEFAULT_PROMPTS,
)


def _paths(workdir: str) -> Dict[str, str]:
    return {
        "config": os.path.join(workdir, "seed_config.json"),
        "tokenizer": os.path.join(workdir, "seed_tokenizer.json"),
        "seed": os.path.join(workdir, "seed_base_v1.pt"),
        "report": os.path.join(workdir, "seed_base_v1_report.json"),
        "checkpoints": os.path.join(workdir, "checkpoints"),
        "log": os.path.join(workdir, "train_log.jsonl"),
    }


def _load_corpus(corpus_path: Optional[str], rule_graph_path: Optional[str],
                 cjk_threshold: float = 0.3) -> tuple:
    """读取并合并语料（文本 + 规则例句），保序去重、中文域过滤，返回分域统计。"""
    texts: List[str] = []
    sources = {"corpus": 0, "rules": 0}
    if corpus_path and os.path.exists(corpus_path):
        got = read_corpus(corpus_path)
        sources["corpus"] = len(got)
        texts.extend(got)
    if rule_graph_path:
        try:
            from elr_sellm.core_dev.deep_reasoning_rule_store import RuleStore
            graph = RuleStore().load(rule_graph_path)
            got = rules_to_examples(graph)
            sources["rules"] = len(got)
            texts.extend(got)
        except Exception as e:
            print("[breeding] 规则语料转换失败（跳过）: {0}: {1}".format(
                type(e).__name__, str(e)[:100]))
    seen = set()
    uniq: List[str] = []
    for t in texts:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    merged = len(uniq)
    filtered = 0
    if cjk_threshold and cjk_threshold > 0:
        uniq = [t for t in uniq if cjk_ratio(t) >= cjk_threshold]
        filtered = merged - len(uniq)
    stats = corpus_stats(uniq)
    stats["merged"] = merged
    stats["filtered_non_cjk"] = filtered
    stats["cjk_threshold"] = cjk_threshold
    stats["sources"] = sources
    if uniq:
        print("[breeding][corpus] 合并={0} 去重={1} 中文域过滤掉={2} 保留={3} "
              "中文行占比={4} 长度(p50/p95)={5}/{6} 来源={7}".format(
                  merged, stats["duplicates"], filtered, stats["unique"],
                  stats["cjk_ratio"], stats["p50_len"], stats["p95_len"], sources))
    return uniq, stats


def _apply_weight_lifecycle(paths: Dict[str, str], keep: bool, ok: bool) -> Dict[str, Any]:
    """W1-6 权重生命周期：全量权重只在训练期存在。

    校验通过且未显式 --keep-weights 时，删除 .pt 与 checkpoints，仅保留
    config/tokenizer/report(含 sha256)/train_log，避免 281MB 常驻占用；
    校验未通过则保留文件，便于排查与续训。
    """
    seed_path = paths["seed"]
    seed_mb = (round(os.path.getsize(seed_path) / (1024 * 1024), 2)
               if os.path.exists(seed_path) else None)
    if keep:
        return {"retained": True, "reason": "keep_weights",
                "seed_mb": seed_mb, "deleted": []}
    if not ok:
        return {"retained": True, "reason": "validation_failed_keep_for_debug",
                "seed_mb": seed_mb, "deleted": []}
    deleted: List[str] = []
    targets = [seed_path] + sorted(glob.glob(os.path.join(paths["checkpoints"], "*.pt")))
    for p in targets:
        try:
            if os.path.exists(p):
                os.remove(p)
                deleted.append(os.path.basename(p))
        except OSError as e:
            print("[breeding][lifecycle] 删除失败 {0}: {1}".format(
                os.path.basename(p), type(e).__name__))
    print("[breeding][lifecycle] 全量权重已清理（保留可复现件）: 删除 {0} 个文件".format(
        len(deleted)))
    return {"retained": False, "reason": "deleted_after_validation",
            "seed_mb": seed_mb, "deleted": deleted}


def cmd_prepare(args: argparse.Namespace) -> int:
    paths = _paths(args.workdir)
    os.makedirs(args.workdir, exist_ok=True)
    cfg = tiny_test_config() if args.cpu_small else DEFAULT_SEED_CONFIG
    texts, cstats = _load_corpus(args.corpus, args.rules, args.cjk_threshold)
    if not texts:
        print("[breeding][prepare] 语料为空（--corpus/--rules 未提供或无内容），"
              "仅写入配置；分词器待 train 阶段从语料构建")
    save_config(cfg, paths["config"])
    if texts:
        tok = SeedTokenizer.build_from_corpus(texts, vocab_size=int(cfg["vocab_size"]))
        r = tok.save(paths["tokenizer"])
        print("[breeding][prepare] 分词器: {0} | 词表={1}".format(r["note"], tok.vocab_size))
    print("[breeding][prepare] 配置已写入 {0}（{1}）".format(
        paths["config"], "cpu-small" if args.cpu_small else "full"))
    return 0


def cmd_train(args: argparse.Namespace) -> int:
    paths = _paths(args.workdir)
    cfg, note = load_config(paths["config"])
    if cfg is None:
        cfg = tiny_test_config() if args.cpu_small else DEFAULT_SEED_CONFIG
        save_config(cfg, paths["config"])

    # 运维覆盖（M4 CPU 预算）：改动回写 workdir，保证 validate 阶段指纹一致
    # （max_seq_len 只影响因果掩码 buffer（persistent=False），不改参数形状）
    changed = False
    if args.max_seq_len > 0 and args.max_seq_len != int(cfg["max_seq_len"]):
        cfg["max_seq_len"] = args.max_seq_len
        changed = True
    if args.batch_size > 0 and args.batch_size != int(cfg["training"]["batch_size"]):
        cfg["training"]["batch_size"] = args.batch_size
        changed = True
    if changed:
        r = save_config(cfg, paths["config"])
        print("[breeding][train] 配置覆盖已回写: {0}".format(r["note"]))
    print("[breeding][train] 配置: {0}".format(note))

    texts, cstats = _load_corpus(args.corpus, args.rules, args.cjk_threshold)
    if not texts:
        print("[breeding][train] 无可用语料，终止")
        return 1

    tok, tnote = SeedTokenizer.load(paths["tokenizer"])
    if tok is None:
        tok = SeedTokenizer.build_from_corpus(texts, vocab_size=int(cfg["vocab_size"]))
        tok.save(paths["tokenizer"])
        print("[breeding][train] 分词器新建（词表={0}）".format(tok.vocab_size))
    else:
        print("[breeding][train] 分词器载入: {0}".format(tnote))

    model = SeedTransformer.from_config(cfg)

    teacher_kind = "none" if args.no_teacher else args.teacher
    soft_provider = None
    teacher_preflight: Optional[Dict[str, Any]] = None
    if teacher_kind != "none":
        try:
            from elr_sellm.core_dev.seed_training.data_pipeline import (
                HuggingFaceTeacherProvider, SeedTeacherProvider, PeerTeacherProvider,
            )
            if teacher_kind == "seed":
                soft_provider = SeedTeacherProvider(
                    student_tokenizer=tok, vocab_size=int(cfg["vocab_size"]),
                    ckpt_path=(args.self_teacher_ckpt or
                               os.path.join(args.workdir, "seed_prev.pt")),
                    config_path=os.path.join(args.workdir, "seed_config.json"),
                    student_target=paths["seed"])
            elif teacher_kind == "peer":
                soft_provider = PeerTeacherProvider(
                    student_tokenizer=tok, vocab_size=int(cfg["vocab_size"]),
                    inbox=args.peer_inbox)
            else:
                soft_provider = HuggingFaceTeacherProvider(
                    student_tokenizer=tok, vocab_size=int(cfg["vocab_size"]),
                    model_name=args.teacher_model,
                    allow_download=args.teacher_download)
            teacher_preflight = soft_provider.preflight()
            print("[breeding][train] 教师通道={0} 预检: available={1} reason={2} source={3}".format(
                teacher_kind, teacher_preflight["available"],
                teacher_preflight["reason"], teacher_preflight["model_name"]))
            if not teacher_preflight["available"]:
                print("[breeding][train] 教师提示: {0}".format(teacher_preflight["hint"]))
        except Exception as e:
            print("[breeding][train] 教师提供者初始化失败，纯CE训练: {0}".format(e))
            teacher_preflight = {"available": False, "reason": "init_failed",
                                 "hint": "{0}: {1}".format(type(e).__name__, str(e)[:120]),
                                 "model_name": getattr(args, "teacher_model", "")}

    dcfg = DistillConfig(
        steps=args.steps if args.steps > 0 else (20 if args.cpu_small else 1000),
        batch_size=4 if args.cpu_small else int(cfg["training"]["batch_size"]),
        lr=float(cfg["training"]["max_lr"]),
        warmup_steps=2 if args.cpu_small else int(cfg["training"]["warmup_steps"]),
        log_every=1 if args.cpu_small else 20,
        checkpoint_every=10 if args.cpu_small else 200,
        checkpoint_dir=paths["checkpoints"],
        distill_alpha=float(cfg["training"]["distill_alpha"]),
        distill_temperature=float(cfg["training"]["distill_temperature"]),
    )
    trainer = DistillTrainer(model, tok, train_texts=texts, config=dcfg,
                             model_config=cfg, soft_provider=soft_provider,
                             log_path=paths["log"])
    report = trainer.train(resume=not args.no_resume)
    print("[breeding][train] {0}".format(report))
    if soft_provider is not None and not report["teacher_used"]:
        print("[breeding][train] 教师未生效（降级纯CE）: {0}".format(soft_provider.note))

    ppl = trainer.evaluate_ppl(texts[:200])
    r = save_seed(model, cfg, paths["seed"])
    print("[breeding][train] 种子保存: {0}".format(r))
    val = validate_seed(paths["seed"], tokenizer=tok, model_config=cfg,
                        val_texts=texts[:50], prompts=DEFAULT_PROMPTS[:2],
                        strict_size=not args.cpu_small, gen_tokens=20,
                        ppl_threshold=args.ppl_threshold)
    val["train_ppl"] = round(ppl, 3) if ppl else None
    val["corpus"] = cstats
    val["teacher_preflight"] = teacher_preflight
    # W1-6：校验通过后清理全量权重，报告须在清理之后写，保证 weights 状态可追溯
    val["weights"] = _apply_weight_lifecycle(
        paths, keep=args.keep_weights, ok=bool(val["ok"]))
    save_report(val, paths["report"])
    print("[breeding][train] 校验: ok={0}, notes={1}, ppl={2}, ppl门={3}".format(
        val["ok"], val["notes"], val.get("ppl"), args.ppl_threshold))
    return 0 if (r["ok"] and val["ok"]) else 2


def cmd_validate(args: argparse.Namespace) -> int:
    paths = _paths(args.workdir)
    cfg, _ = load_config(paths["config"])
    tok, _ = SeedTokenizer.load(paths["tokenizer"])
    val = validate_seed(paths["seed"], tokenizer=tok, model_config=cfg,
                        prompts=DEFAULT_PROMPTS, strict_size=not args.cpu_small,
                        ppl_threshold=args.ppl_threshold)
    save_report(val, paths["report"])
    print("[breeding][validate] ok={0} notes={1} sha256={2} size={3}MB params={4} ppl={5} ppl门={6}".format(
        val["ok"], val["notes"], (val["sha256"] or "")[:16],
        val["size_mb"], val["param_count"], val.get("ppl"), args.ppl_threshold))
    return 0 if val["ok"] else 3


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="ELR-SELLM Phase E.1 育种管线")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prepare", help="构建配置与分词器")
    p_prep.add_argument("--workdir", default="seeds")
    p_prep.add_argument("--corpus", default=None)
    p_prep.add_argument("--rules", default=None, help="D.1 RuleStore 规则库 JSON")
    p_prep.add_argument("--cjk-threshold", type=float, default=0.3,
                        help="中文域过滤阈值（0=不过滤，默认 0.3）")
    p_prep.add_argument("--cpu-small", action="store_true")
    p_prep.set_defaults(func=cmd_prepare)

    p_train = sub.add_parser("train", help="蒸馏训练/续训")
    p_train.add_argument("--workdir", default="seeds")
    p_train.add_argument("--corpus", default=None)
    p_train.add_argument("--rules", default=None)
    p_train.add_argument("--cjk-threshold", type=float, default=0.3,
                         help="中文域过滤阈值（0=不过滤，默认 0.3）")
    p_train.add_argument("--steps", type=int, default=0)
    p_train.add_argument("--teacher", choices=["none", "seed", "peer", "hf"],
                         default="none",
                         help="教师通道：seed=Hub下发/上一代冻结种子；peer=同伴互蒸交换箱；"
                              "hf=用户装配第三方模型")
    p_train.add_argument("--self-teacher-ckpt", default=None,
                         help="种子教师检查点（默认 <workdir>/seed_prev.pt）")
    p_train.add_argument("--peer-inbox", default="exchange/peer",
                         help="同伴互蒸交换箱目录（*.jsonl）")
    p_train.add_argument("--teacher-model", default="Qwen/Qwen2-0.5B-Instruct",
                         help="教师模型（HF id 或本地目录路径）")
    p_train.add_argument("--teacher-download", action="store_true",
                         help="允许 HF 教师联网下载（默认只用本地缓存，避免训练被下载阻塞）")
    p_train.add_argument("--max-seq-len", type=int, default=0,
                         help="覆盖训练截断长度（0=用配置值；改动会回写 workdir 配置）")
    p_train.add_argument("--batch-size", type=int, default=0,
                         help="覆盖训练批大小（0=用配置值）")
    p_train.add_argument("--cpu-small", action="store_true")
    p_train.add_argument("--no-teacher", action="store_true")
    p_train.add_argument("--no-resume", action="store_true")
    p_train.add_argument("--ppl-threshold", type=float, default=200.0,
                         help="质量硬门：验证集 PPL 超限即判失败（默认 200）")
    p_train.add_argument("--keep-weights", action="store_true",
                         help="校验通过后保留全量 .pt（默认清理，仅留 config/tokenizer/report）")
    p_train.set_defaults(func=cmd_train)

    p_val = sub.add_parser("validate", help="校验种子")
    p_val.add_argument("--workdir", default="seeds")
    p_val.add_argument("--cpu-small", action="store_true")
    p_val.add_argument("--ppl-threshold", type=float, default=200.0,
                       help="质量硬门：验证集 PPL 超限即判失败（默认 200）")
    p_val.set_defaults(func=cmd_validate)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
