"""ELR-SELLM Hub 桥接客户端：把模式 C 训练任务提交给算智中心（Hub）执行。

边界（依据《Hub×Edge 双版本技术方案》与碳基 2026-12-24 指示）：
- MoE 与多模态训练只在 Hub 执行，本项目（主项目 / Edge 侧）不再本地训练模式 C；
- 只传路径引用与超参，不传张量、不传教师 Python 对象；教师由 Hub 按 `teacher_spec` 构建；
- 依赖 Hub 与客户端共享同一文件系统（Hub 返回的产物为 Hub 侧绝对路径）；
- 未配置地址、服务不可达、模式未就绪、任务失败一律结构化报错，不静默降级、不伪造产物。

协议：见 `C:\\ELR\\ELR_SELLM_Hub\\elr_sellm\\training_modes\\hub_service.py`
（GET /v1/health、GET /v1/modes、POST /v1/jobs、GET /v1/jobs/{id}）
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from .base import ModeError

DEFAULT_TIMEOUT = 30.0
DEFAULT_JOB_TIMEOUT = 3600.0
DEFAULT_POLL_INTERVAL = 1.0

# 服务端 CONTEXT_ALLOWED_KEYS 的本地副本：只挑这些字段上行，避免传对象/张量
UPLOAD_CONTEXT_KEYS = frozenset({
    "corpus_roots", "multimodal_path", "data_dir", "output_dir",
    "min_score", "val_ratio", "seed", "seed_version",
    "block", "batch_size", "epochs", "lr", "max_steps_per_epoch",
    "d_model", "nhead", "num_layers", "num_experts", "mm_repeat",
    "kd_alpha", "kd_temperature", "moe_aux_weight", "include_text_samples",
    "distill_route", "teacher_max_new_tokens", "max_teacher_calls",
    "teacher_prompts", "teacher_prompt_chars", "teacher_distill_weight",
    "probe_enabled", "probe_max_new_tokens", "min_freq", "max_vocab",
    "expert_epochs", "expert_num_layers", "expert_d_model", "expert_nhead",
    "expert_max_steps_per_epoch", "num_experts_per_task", "fallback_from",
})


class HubClientError(ModeError):
    """Hub 桥接失败（不可达 / 拒绝 / 任务失败）。"""


def resolve_endpoint(context: dict, profile: dict) -> str:
    """解析 Hub 地址：context['hub_endpoint'] 优先，其次 profile.hub.endpoint。"""
    raw = context.get("hub_endpoint")
    if not raw:
        hub_cfg = (profile or {}).get("hub") or {}
        if isinstance(hub_cfg, dict):
            raw = hub_cfg.get("endpoint")
    endpoint = str(raw or "").strip().rstrip("/")
    if not endpoint:
        raise HubClientError(
            "模式 C 训练须由 ELR_SELLM_Hub 承接，但未配置 Hub 地址："
            "请在 context['hub_endpoint'] 或 profile.hub.endpoint 填写，"
            "例如 http://127.0.0.1:8765")
    if not (endpoint.startswith("http://") or endpoint.startswith("https://")):
        raise HubClientError(f"Hub 地址必须以 http:// 或 https:// 开头: {endpoint}")
    return endpoint


def build_teacher_spec(context: dict) -> Optional[dict]:
    """把本地教师配置转成可上行的 teacher_spec；教师对象不可序列化，明确拒绝。"""
    explicit = context.get("teacher_spec")
    if explicit is not None:
        if not isinstance(explicit, dict):
            raise HubClientError("context['teacher_spec'] 必须为对象")
        return explicit
    weights = context.get("teacher_weights")
    vocab = context.get("teacher_vocab")
    if weights or vocab:
        if not (weights and vocab):
            raise HubClientError("teacher_weights 与 teacher_vocab 必须同时提供")
        return {"kind": "local_char_lm", "weights": str(weights), "vocab": str(vocab)}
    if context.get("teacher_backend") is not None:
        raise HubClientError(
            "teacher_backend 是进程内对象，无法跨进程提交；"
            "请改传 teacher_spec，或 teacher_weights + teacher_vocab 由 Hub 侧构建教师")
    return None


def build_payload(mode: str, profile: dict, context: dict,
                  teacher_spec: Optional[dict] = None,
                  env: Optional[dict] = None,
                  prepare: bool = True) -> dict:
    """组装上行 payload：只保留白名单内的路径与超参，剔除对象型字段。"""
    ctx: Dict[str, Any] = {}
    for k, v in (context or {}).items():
        if k in UPLOAD_CONTEXT_KEYS:
            ctx[k] = v
    payload: Dict[str, Any] = {
        "mode": mode,
        "profile": profile,
        "context": ctx,
        "prepare": bool(prepare),
    }
    if teacher_spec is not None:
        payload["teacher_spec"] = teacher_spec
    if env:
        payload["env"] = {k: v for k, v in env.items()
                          if isinstance(v, (str, int, float, bool))}
    return payload


class HubClient:
    def __init__(self, endpoint: str, timeout: float = DEFAULT_TIMEOUT):
        self.endpoint = str(endpoint).rstrip("/")
        self.timeout = float(timeout)

    # ---------------- HTTP ----------------
    def _request(self, method: str, path: str, payload: Optional[dict] = None) -> dict:
        url = self.endpoint + path
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(raw).get("error") or raw
            except Exception:
                detail = raw
            raise HubClientError(f"Hub 拒绝了请求（HTTP {e.code}）: {detail}") from e
        except urllib.error.URLError as e:
            raise HubClientError(
                f"Hub 不可达: {url}（{e.reason}）；请确认 Hub 训练服务已启动") from e
        except Exception as e:  # noqa: BLE001 - 网络边界统一转结构化错误
            raise HubClientError(f"Hub 请求失败: {type(e).__name__}: {e}") from e

    def health(self) -> dict:
        return self._request("GET", "/v1/health")

    def modes(self) -> dict:
        return self._request("GET", "/v1/modes")

    def submit(self, payload: dict) -> dict:
        return self._request("POST", "/v1/jobs", payload)

    def job(self, job_id: str) -> dict:
        return self._request("GET", f"/v1/jobs/{job_id}")

    def evaluate(self, candidate, suite: str = "model_sanity") -> dict:
        """把候选的只读元数据交给 Hub 评测；不传输权重内容，只传共享文件系统路径。"""
        payload = {
            "suite": suite,
            "candidate": {
                "mode_id": candidate.mode_id,
                "seed_type": candidate.seed_type,
                "weights_path": candidate.weights_path,
                "vocab_path": candidate.vocab_path,
                "config": candidate.config,
                "training_meta": candidate.training_meta,
                "unit_group_id": candidate.unit_group_id,
                "profile_hash": candidate.profile_hash,
                "fallback_from": candidate.fallback_from,
                "external_teacher": candidate.external_teacher,
                "approvals": candidate.approvals,
                "seed_version": candidate.seed_version,
            },
        }
        body = self._request("POST", "/v1/evaluations", payload)
        report = body.get("report")
        if not isinstance(report, dict):
            raise HubClientError("Hub 评测响应缺少 report")
        return report

    # ---------------- 任务编排 ----------------
    def wait(self, job_id: str, timeout: float = DEFAULT_JOB_TIMEOUT,
             interval: float = DEFAULT_POLL_INTERVAL) -> dict:
        """轮询直到任务结束；超时抛 HubClientError，不返回半成品。"""
        deadline = time.time() + float(timeout)
        last: dict = {}
        while time.time() < deadline:
            last = self.job(job_id)
            status = str(last.get("status") or "")
            if status in ("succeeded", "failed", "interrupted"):
                return last
            time.sleep(max(0.05, float(interval)))
        raise HubClientError(
            f"Hub 任务 {job_id} 超时未完成（等待 {timeout}s，最后状态 "
            f"{last.get('status') or 'unknown'}）")

    def run_job(self, payload: dict, timeout: float = DEFAULT_JOB_TIMEOUT,
                interval: float = DEFAULT_POLL_INTERVAL) -> dict:
        """提交并等待；返回 succeeded 的 result，失败抛 HubClientError。"""
        submitted = self.submit(payload)
        job_id = str(submitted.get("job_id") or "").strip()
        if not job_id:
            raise HubClientError(f"Hub 未返回 job_id: {submitted}")
        final = self.wait(job_id, timeout=timeout, interval=interval)
        if final.get("status") != "succeeded":
            detail = final.get("error") or final.get("status")
            raise HubClientError(f"Hub 任务 {job_id} 失败: {detail}")
        result = final.get("result")
        if not isinstance(result, dict):
            raise HubClientError(f"Hub 任务 {job_id} 缺少 result")
        for key in ("weights_path", "vocab_path"):
            path = str(result.get(key) or "")
            if not path or not os.path.isfile(path):
                raise HubClientError(
                    f"Hub 产物 {key} 不可用: {path or '(空)'}；"
                    "v1 要求 Hub 与客户端共享同一文件系统")
        result["job_id"] = job_id
        return result


__all__ = [
    "DEFAULT_JOB_TIMEOUT", "DEFAULT_POLL_INTERVAL", "DEFAULT_TIMEOUT",
    "HubClient", "HubClientError", "UPLOAD_CONTEXT_KEYS",
    "build_payload", "build_teacher_spec", "resolve_endpoint",
]
