"""模式 C：第三方可调整语言大模型自监督蒸馏 + 多模态/混合专家（MoE）叠加。

S2/S3 范围：实现 prepare_data 与 train：
- 保留原 C 定义与门禁：默认关闭、许可证审批、碳基批准、教师后端、D-01 事实网关；
  教师只作为语言软标签来源，产物标记 external_assisted，不冒充纯自训。
- 叠加多模态/MoE：
  * 文本语料 → 数据燃料打分；
  * 图像（PPM/P6、PGM/P5，纯标准库解码 → 16x16 灰度 256 维特征）
  * 语音（WAV 单/多声道 16-bit 或 8-bit PCM，标准库 wave + torch FFT → 32 维特征）
  * 多模态 JSONL 样本：text + 可选 image_path/audio_path；无效/受策略排除样本拒收并计数；
  * 学生模型 MultimodalMoE（文本 + 图像/语音前缀投影 + MoE FFN）；
  * 联合损失：学生加权 CE + 外部教师软标签 KL(T) + MoE 负载均衡辅助损失。
- evaluate / publish 留待后续阶段接入统一评测/发布。
"""

from __future__ import annotations

import json
import os
import time
import wave
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import torch
import torch.nn.functional as F

from ..local_lm.scoring import build_fuel_dataset
from .base import (
    DataBundle, EvalReport, ModeCapabilities, ModeError, ModeNotReady, ModeReadiness,
    SeedCandidate,
)
from .hub_client import (
    HubClient, build_payload, build_teacher_spec, resolve_endpoint,
)
from .seed_contract import build_seed_package
from .utils import profile_hash, sha256_text

IMAGE_DIM = 256
AUDIO_DIM = 32
_IMG_SIZE = 16


# ---------------- multimodal decoders ----------------
def _parse_pnm(path: str) -> Tuple[str, int, int, int, bytes, int]:
    data = open(path, "rb").read()
    idx = 0
    n = len(data)

    def token() -> bytes:
        nonlocal idx
        while idx < n:
            if data[idx:idx + 1] == b"#":
                while idx < n and data[idx:idx + 1] not in (b"\n", b"\r"):
                    idx += 1
            elif data[idx:idx + 1] in b" \t\r\n":
                idx += 1
            else:
                break
        start = idx
        while idx < n and data[idx:idx + 1] not in b" \t\r\n#":
            idx += 1
        return data[start:idx]

    magic = token().decode("ascii", errors="ignore")
    if magic not in ("P5", "P6"):
        raise ValueError(f"不支持的图像格式（仅 P5/P6）: {magic or 'unknown'}")
    w = int(token())
    h = int(token())
    maxval = int(token())
    if w <= 0 or h <= 0 or maxval <= 0:
        raise ValueError("图像头非法")
    while idx < n and data[idx:idx + 1] in b" \t\r\n":
        idx += 1
    if magic == "P6":
        expected = w * h * 3
    else:
        expected = w * h
    payload = data[idx:idx + expected]
    if len(payload) < expected:
        raise ValueError("图像数据长度不足")
    return magic, w, h, maxval, payload, expected


def load_image_features(path: str) -> torch.Tensor:
    """PPM/PGM → 16x16 灰度归一化 → 256 维 tensor。"""
    magic, w, h, maxval, payload, _ = _parse_pnm(path)
    if magic == "P6":
        arr = torch.frombuffer(bytearray(payload), dtype=torch.uint8).float()
        arr = arr.reshape(h, w, 3).mean(dim=-1)
    else:
        arr = torch.frombuffer(bytearray(payload), dtype=torch.uint8).float().reshape(h, w)
    gray = (arr / float(maxval)).clamp(0.0, 1.0)
    y_idx = (torch.arange(_IMG_SIZE) * h // _IMG_SIZE).clamp(0, h - 1)
    x_idx = (torch.arange(_IMG_SIZE) * w // _IMG_SIZE).clamp(0, w - 1)
    small = gray[y_idx][:, x_idx]
    return small.reshape(-1).float()


def load_audio_features(path: str) -> torch.Tensor:
    """WAV → 4 段 × 8 频带对数幅度（32 维）tensor。"""
    with wave.open(path, "rb") as w:
        channels = w.getnchannels()
        sampwidth = w.getsampwidth()
        nframes = w.getnframes()
        raw = w.readframes(nframes)
    if nframes <= 0:
        raise ValueError("音频为空")
    if sampwidth == 2:
        samples = torch.frombuffer(bytearray(raw), dtype=torch.int16).float() / 32768.0
    elif sampwidth == 1:
        u = torch.frombuffer(bytearray(raw), dtype=torch.uint8).float()
        samples = (u - 128.0) / 128.0
    else:
        raise ValueError(f"不支持采样宽度: {sampwidth}（仅 8/16-bit PCM）")
    if channels > 1:
        use = (samples.numel() // channels) * channels
        samples = samples[:use].reshape(-1, channels).mean(dim=1)
    if samples.numel() == 0:
        raise ValueError("音频无有效采样")
    nfft = 128
    feats = []
    seg_n = 4
    bins = 8
    for s in range(seg_n):
        st = int(samples.numel() * s / seg_n)
        en = int(samples.numel() * (s + 1) / seg_n)
        seg = samples[st:en]
        if seg.numel() == 0:
            seg = torch.zeros(nfft)
        if seg.numel() < nfft:
            seg = torch.cat([seg, torch.zeros(nfft - seg.numel())])
        else:
            seg = seg[:nfft]
        spec = torch.fft.rfft(seg, n=nfft).abs()  # 65 维
        binned = F.adaptive_avg_pool1d(spec.view(1, 1, -1), bins).view(-1)
        feats.append(torch.log1p(binned))
    return torch.cat(feats).float()  # 32 维


def _resolve_path(base_jsonl: str, p: str) -> str:
    if os.path.isabs(p):
        return p
    return os.path.join(os.path.dirname(os.path.abspath(base_jsonl)), p)


def _load_multimodal_samples(path: str) -> Tuple[List[dict], dict]:
    stats: Dict[str, Any] = {
        "path": os.path.basename(path),
        "total_lines": 0,
        "accepted": 0,
        "rejected": 0,
        "reject_reasons": {},
        "modalities": {"both": 0, "image_only": 0, "audio_only": 0, "text_only": 0},
        "image_loaded": 0,
        "audio_loaded": 0,
    }
    reasons: Counter = Counter()
    samples: List[dict] = []
    seen = set()
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            stats["total_lines"] += 1
            try:
                rec = json.loads(line)
            except Exception:
                reasons["malformed_json"] += 1
                continue
            if not isinstance(rec, dict):
                reasons["not_object"] += 1
                continue
            if rec.get("include_training") is False or rec.get("blocked") is True:
                reasons["policy_excluded"] += 1
                continue
            text = str(rec.get("text") or rec.get("caption") or "").strip()
            if len(text) < 2:
                reasons["empty_text"] += 1
                continue
            img_feat = None
            aud_feat = None
            img_rel = rec.get("image_path")
            aud_rel = rec.get("audio_path")
            try:
                if img_rel:
                    img_feat = load_image_features(_resolve_path(path, str(img_rel)))
                    stats["image_loaded"] += 1
                if aud_rel:
                    aud_feat = load_audio_features(_resolve_path(path, str(aud_rel)))
                    stats["audio_loaded"] += 1
            except Exception as e:
                if img_rel and img_feat is None:
                    reasons["image_load_error"] += 1
                else:
                    reasons["audio_load_error"] += 1
                continue
            if img_feat is not None and aud_feat is not None:
                mod = "both"
            elif img_feat is not None:
                mod = "image_only"
            elif aud_feat is not None:
                mod = "audio_only"
            else:
                mod = "text_only"
            key = f"{text}\x00{img_rel or ''}\x00{aud_rel or ''}"
            if key in seen:
                reasons["duplicate"] += 1
                continue
            seen.add(key)
            raw_w = rec.get("score", rec.get("weight", 1.0))
            try:
                w = float(raw_w)
            except (TypeError, ValueError):
                w = 1.0
            w = max(0.1, min(1.5, w))
            samples.append({
                "text": text, "image_feat": img_feat, "audio_feat": aud_feat,
                "weight": w, "modality": mod,
                "image_path": os.path.basename(str(img_rel)) if img_rel else None,
                "audio_path": os.path.basename(str(aud_rel)) if aud_rel else None,
            })
            stats["modalities"][mod] += 1
    stats["accepted"] = len(samples)
    stats["rejected"] = stats["total_lines"] - len(samples)
    stats["reject_reasons"] = dict(reasons)
    return samples, stats


class ModeCAdapter:
    mode_id = "C"
    seed_type = "external_assisted"

    def capabilities(self) -> ModeCapabilities:
        return ModeCapabilities(
            mode_id="C",
            mode_name="第三方可调整模型自监督蒸馏 + 多模态/混合专家（默认关闭）",
            seed_type="external_assisted",
            description="经许可证审批与碳基批准后，外部教师提供语言软标签；叠加文本/图像/语音 MoE",
            hardware_requirements=[
                "teacher_backend", "fact_guard", "license_approval", "multimodal_data",
            ],
            distributed_required=False,
            external_required=True,
            online_training_allowed=False,
        )

    def check_ready(self, profile: dict, env: Optional[dict] = None) -> ModeReadiness:
        env = env or {}
        ext = profile.get("external_distill") or {}
        approvals = profile.get("approvals") or {}
        missing = []
        warnings = []
        if ext.get("enabled") is not True:
            missing.append("external_distill.enabled=true（默认关闭，需显式开启）")
        if ext.get("license_approved") is not True:
            missing.append("external_distill.license_approved=true（许可证未经审批）")
        if not str(ext.get("teacher_model") or "").strip():
            missing.append("external_distill.teacher_model")
        if not str(ext.get("license_ref") or "").strip():
            missing.append("external_distill.license_ref")
        if not str(approvals.get("carbon_approver") or "").strip():
            missing.append("approvals.carbon_approver（C 模式须碳基批准）")
        teacher_backend = env.get("teacher_backend_available") or ext.get("teacher_backend")
        if not teacher_backend:
            missing.append("teacher_backend_available（教师推理/蒸馏后端未就绪）")
        if env.get("fact_guard_available") is not True:
            missing.append("fact_guard_available=true（D-01 事实核验网关未就绪）")
        if not str(profile.get("output_dir") or "").strip():
            missing.append("output_dir")
        # 许可证元数据不阻断旧版 S0 就绪声明，但 prepare_data/train 会强制校验
        if not str(ext.get("license_spdx") or "").strip():
            warnings.append("缺少许可证元数据 external_distill.license_spdx（prepare_data/train 将阻断）")
        if not str(ext.get("license_text_hash") or "").strip():
            warnings.append("缺少许可证元数据 external_distill.license_text_hash（prepare_data/train 将阻断）")
        return ModeReadiness(
            mode_id="C", ready=not missing,
            missing_requirements=missing, warnings=warnings,
        )

    @staticmethod
    def _license_metadata(profile: dict) -> dict:
        """收集并校验 C 模式许可证元数据；缺失/禁止训练输出时阻断。"""
        ext = profile.get("external_distill") or {}
        approvals = profile.get("approvals") or {}
        missing = []
        if not str(ext.get("license_spdx") or "").strip():
            missing.append("external_distill.license_spdx")
        if not str(ext.get("license_text_hash") or "").strip():
            missing.append("external_distill.license_text_hash")
        if not str(ext.get("license_ref") or "").strip():
            missing.append("external_distill.license_ref")
        if missing:
            raise ModeError("模式 C 缺少许可证元数据: " + ", ".join(missing))
        if ext.get("output_training_allowed") is False:
            raise ModeError(
                "许可证元数据 output_training_allowed=false：禁止用教师输出训练/蒸馏其他模型")
        meta = {
            "license_spdx": str(ext.get("license_spdx")).strip(),
            "license_ref": str(ext.get("license_ref")).strip(),
            "license_source_url": (str(ext.get("license_source_url")).strip()
                                   if ext.get("license_source_url") else None),
            "license_text_hash": str(ext.get("license_text_hash")).strip(),
            "modification_scope": str(ext.get("modification_scope") or "inference_only"),
            "output_training_allowed": ext.get("output_training_allowed"),
            "commercial_use": ext.get("commercial_use"),
            "redistribution_allowed": ext.get("redistribution_allowed"),
            "teacher_model": str(ext.get("teacher_model") or ""),
            "teacher_version": str(ext.get("teacher_version") or "unspecified"),
            "teacher_source_url": (str(ext.get("teacher_source_url") or ext.get("source_url")).strip()
                                   if (ext.get("teacher_source_url") or ext.get("source_url")) else None),
            "approved_by": str(approvals.get("carbon_approver") or ""),
            "approved_at": approvals.get("approved_at"),
        }
        return meta

    # ---------------- data ----------------
    def prepare_data(self, context: dict) -> DataBundle:
        context = context or {}
        profile = context.get("profile")
        if not isinstance(profile, dict):
            raise ModeError("模式 C prepare_data 需要 context['profile']")
        readiness = self.check_ready(profile, context.get("env") or {})
        if not readiness.ready:
            raise ModeNotReady("C", readiness.missing_requirements)
        license_meta = self._license_metadata(profile)
        min_score = float(context.get("min_score", 0.70))
        val_ratio = float(context.get("val_ratio", 0.05))
        seed = int(context.get("seed", 20261030))
        roots = context.get("corpus_roots")
        roots_list = list(roots) if roots else None
        fuel = build_fuel_dataset(
            min_score=min_score, val_ratio=val_ratio, seed=seed,
            write_artifacts=False, roots=roots_list,
        )
        mm_path = context.get("multimodal_path")
        if mm_path:
            if not os.path.isfile(mm_path):
                raise ModeError(f"多模态样本文件不存在: {mm_path}")
        else:
            data_dir = context.get("data_dir")
            if data_dir:
                cand = os.path.join(data_dir, "multimodal_samples.jsonl")
                if os.path.isfile(cand):
                    mm_path = cand
            if not mm_path:
                cand = os.path.join(str(profile.get("output_dir", "")),
                                    "multimodal_samples.jsonl")
                if os.path.isfile(cand):
                    mm_path = cand
        mm_samples: List[dict] = []
        mm_stats: Dict[str, Any] = {
            "path": None, "total_lines": 0, "accepted": 0, "rejected": 0,
            "reject_reasons": {},
            "modalities": {"both": 0, "image_only": 0, "audio_only": 0, "text_only": 0},
            "image_loaded": 0, "audio_loaded": 0,
        }
        if mm_path:
            mm_samples, mm_stats = _load_multimodal_samples(mm_path)
        meta = {
            "mode": "C",
            "profile_hash": profile_hash(profile),
            "unit_group_id": profile.get("unit_group_id"),
            "min_score": min_score,
            "val_ratio": val_ratio,
            "seed": seed,
            "corpus_roots": roots_list,
            "corpus_summary": fuel["stats"].get("summary"),
            "fuel_stats": fuel["stats"],
            "multimodal_stats": mm_stats,
            "image_dim": IMAGE_DIM,
            "audio_dim": AUDIO_DIM,
            "multimodal_count": len(mm_samples),
            "data_fingerprint": sha256_text(
                f"C|{len(fuel['train_text'])}|{len(mm_samples)}|{mm_stats.get('accepted')}"),
            "online_training": False,
            "external_teacher": None,
            "license_metadata": license_meta,
        }
        return DataBundle(
            samples=mm_samples, metadata=meta,
            train_text=fuel["train_text"], val_text=fuel["val_text"],
            train_weights=list(fuel["train_weights"]),
        )

    def train(self, context: dict) -> SeedCandidate:
        """模式 C 训练交由 ELR-SELLM Hub（算智中心）执行，本适配器只做校验与产物回收。

        MoE 与多模态训练不在本仓库运行：本方法把 profile、路径与超参提交给 Hub 训练服务，
        轮询任务直至结束，再把 Hub 产出的权重、词表与元数据装配成 external_assisted 候选。
        产物路径沿用 Hub 侧绝对路径，因此要求两侧共享同一文件系统（v1 限制）。
        """
        context = context or {}
        profile = context.get("profile")
        if not isinstance(profile, dict):
            raise ModeError("模式 C train 需要 context['profile']")
        readiness = self.check_ready(profile, context.get("env") or {})
        if not readiness.ready:
            raise ModeNotReady("C", readiness.missing_requirements)
        self._license_metadata(profile)  # 本地先校验许可证元数据，缺失即阻断

        endpoint = resolve_endpoint(context, profile)
        teacher_spec = build_teacher_spec(context)
        if teacher_spec is None:
            raise ModeError(
                "模式 C 桥接需要 teacher_spec（或 teacher_weights + teacher_vocab）；"
                "教师对象无法跨进程提交，请交由 Hub 侧构建")
        # 产物落点确定化：context 未显式指定时沿用 profile.output_dir，避免 Hub 自行选路径
        upload_ctx = dict(context)
        if not upload_ctx.get("output_dir"):
            upload_ctx["output_dir"] = profile.get("output_dir")
        payload = build_payload(
            "C", profile, upload_ctx, teacher_spec=teacher_spec,
            env=context.get("env") or {},
            prepare=bool(context.get("hub_prepare", True)),
        )
        client = HubClient(endpoint, timeout=float(context.get("hub_timeout", 30.0)))
        result = client.run_job(
            payload,
            timeout=float(context.get("hub_job_timeout", 3600.0)),
            interval=float(context.get("hub_poll_interval", 1.0)),
        )

        weights_path = str(result["weights_path"])
        vocab_path = str(result["vocab_path"])
        config = dict(result.get("config") or {})
        meta = dict(result.get("training_meta") or {})
        meta["hub"] = {
            "endpoint": endpoint,
            "job_id": result.get("job_id"),
            "executed_on": "hub",
            "note": "模式 C 的 MoE/多模态训练在 ELR-SELLM Hub 执行，本仓库只负责提交与回收",
        }
        meta["bridge"] = {"protocol": "elr.hub.v1", "client": "mode_c_bridge"}
        seed_version = (context.get("seed_version")
                        or result.get("seed_version")
                        or f"0.1.0-modeC-hub-{time.strftime('%Y%m%d%H%M%S')}")
        return SeedCandidate(
            mode_id="C",
            seed_type="external_assisted",
            weights_path=weights_path,
            vocab_path=vocab_path,
            config=config,
            training_meta=meta,
            unit_group_id=str(result.get("unit_group_id")
                              or profile.get("unit_group_id") or ""),
            profile_hash=result.get("profile_hash") or profile_hash(profile),
            fallback_from=context.get("fallback_from") or result.get("fallback_from"),
            external_teacher=result.get("external_teacher"),
            approvals=dict(result.get("approvals") or profile.get("approvals") or {}),
            seed_version=seed_version,
        )

    # ---------------- evaluate ----------------
    def evaluate(self, candidate: SeedCandidate, suite: str = "model_sanity") -> EvalReport:
        """由 Hub 执行模式 C 评测；主项目不加载 MultimodalMoE 权重。

        地址沿用候选的 training_meta.hub.endpoint。报告由 Hub 原样返回，包括结构冒烟、
        准入复核与 H.3 蒸馏发布门；本方法不把失败报告改写为通过。
        """
        if not isinstance(candidate, SeedCandidate):
            raise ModeError("evaluate 需要 SeedCandidate")
        if candidate.mode_id != "C":
            raise ModeError(f"模式 C 适配器不能评测 mode_id={candidate.mode_id}")
        meta = candidate.training_meta or {}
        hub = meta.get("hub") or {}
        raw_endpoint = hub.get("endpoint") or meta.get("hub_endpoint")
        if not str(raw_endpoint or "").strip():
            raise ModeError(
                "模式 C 评测须由 Hub 执行，但候选缺少 training_meta.hub.endpoint；"
                "请使用经 Hub 桥接训练生成的候选，或补充 Hub 地址")
        endpoint = resolve_endpoint({"hub_endpoint": raw_endpoint}, {})
        timeout = float(hub.get("timeout", 30.0))
        data = HubClient(endpoint, timeout=timeout).evaluate(candidate, suite)
        return EvalReport(
            suite=str(data.get("suite") or suite),
            passed=bool(data.get("passed")),
            metrics=dict(data.get("metrics") or {}),
            notes=str(data.get("notes") or ""),
            evaluated_at=float(data.get("evaluated_at") or time.time()),
        )

    def publish(self, candidate: SeedCandidate, report: EvalReport, package_dir: str):
        """把已通过评测的模式 C 候选接入统一 seed_contract，生成只读 SeedPackage。"""
        if not isinstance(candidate, SeedCandidate):
            raise ModeError("publish 需要 SeedCandidate")
        if not isinstance(report, EvalReport):
            raise ModeError("publish 需要 EvalReport")
        if candidate.mode_id != "C" or candidate.seed_type != "external_assisted":
            raise ModeError("模式 C publish 只接受 mode_id=C / seed_type=external_assisted")
        if report.passed is not True:
            raise ModeError("评测未通过（passed!=True），禁止发布种子")
        teacher = candidate.external_teacher
        if not isinstance(teacher, dict):
            raise ModeError("模式 C 发布必须携带 external_teacher（教师/许可证/审批信息）")
        missing = [k for k in ("model_name", "version", "license_ref", "approver")
                   if not str(teacher.get(k) or "").strip()]
        if missing:
            raise ModeError("模式 C external_teacher 缺少字段: " + ", ".join(missing))
        lm = teacher.get("license_metadata") or {}
        if lm.get("output_training_allowed") is False:
            raise ModeError("许可证 output_training_allowed=false，禁止发布外部蒸馏种子")
        if not str((candidate.approvals or {}).get("carbon_approver") or "").strip():
            raise ModeError("模式 C 发布缺少 approvals.carbon_approver（碳基批准）")
        return build_seed_package(package_dir, candidate, report)
