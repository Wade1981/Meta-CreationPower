"""模式 C（S3）：Hub 桥接训练、许可证元数据、只读种子发布测试。

范围说明（D-01 如实标注）：
- 训练不在本仓库执行——本文件用 Mock Hub 验证桥接协议与失败路径；
- 真实 Hub 端到端训练由 `C:\\ELR\\ELR_SELLM_Hub\\tests\\test_hub_service.py` 覆盖；
- 这里只使用合成夹具（PPM/WAV + 占位产物），不代表真实模型效果；
- 真实 MoE 结构评测同样由 Hub 侧覆盖，本文件只验证评测报告的桥接与发布门禁。
"""

import json
import math
import os
import struct
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from elr_sellm.training_modes import (  # noqa: E402
    EvalReport, ModeError, ModeNotReady, SeedCandidate, create_default_registry,
    load_seed_package,
)
from elr_sellm.training_modes.hub_client import (  # noqa: E402
    HubClientError, build_payload, build_teacher_spec, resolve_endpoint,
)
from elr_sellm.training_modes.mode_c_external_distill import (  # noqa: E402
    AUDIO_DIM, IMAGE_DIM, ModeCAdapter,
)
from elr_sellm.local_lm.tokenizer import CharTokenizer  # noqa: E402

D_MODEL = 32
NHEAD = 4
LAYERS = 1
EXPERTS = 2
MAX_LEN = 32


# ---------------- mock hub ----------------
class MockHub:
    """按脚本返回：POST 接受任务，GET 前 N 次 running，之后 succeeded/failed。"""

    def __init__(self, result=None, error=None, polls=1, evaluation_report=None):
        self.result = result
        self.error = error
        self.polls = max(1, int(polls))
        self.evaluation_report = evaluation_report
        self.hits = 0
        self.payloads = []
        self.evaluation_payloads = []
        self._server = None
        self._thread = None

    def start(self):
        outer = self

        class _H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                return

            def _send(self, code, obj):
                body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):  # noqa: N802
                n = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(n).decode("utf-8"))
                if self.path == "/v1/evaluations":
                    outer.evaluation_payloads.append(payload)
                    suite = str(payload.get("suite") or "")
                    if suite not in ("model_sanity", "sanity", "contract"):
                        self._send(400, {"error": f"未知评测套件: {suite}"})
                        return
                    self._send(200, {"report": outer.evaluation_report})
                    return
                outer.payloads.append(payload)
                self._send(202, {"job_id": "job-1", "status": "queued", "mode": "C"})

            def do_GET(self):  # noqa: N802
                if self.path == "/v1/health":
                    self._send(200, {"status": "ok", "service": "elr-sellm-hub"})
                    return
                outer.hits += 1
                if outer.hits <= outer.polls:
                    self._send(200, {"job_id": "job-1", "status": "running"})
                    return
                if outer.error:
                    self._send(200, {"job_id": "job-1", "status": "failed",
                                     "error": outer.error})
                    return
                self._send(200, {"job_id": "job-1", "status": "succeeded",
                                 "result": outer.result})

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _H)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def stop(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()


# ---------------- fixtures ----------------
def _profile(tmp_path, **over):
    p = {
        "profile_version": "1.0",
        "unit_group_id": "ug-mode-c",
        "selected_mode": "C",
        "fallback_policy": "none",
        "hardware": {"accelerator": "cpu", "gpu_count": 0, "distributed": False,
                     "cpu_cores": 12, "ram_gb": 32},
        "data_policy": {"allowed_sources": ["fixture_docs", "fixture_multimodal"],
                        "exclude_generated_docs": True},
        "external_distill": {
            "enabled": True, "license_approved": True,
            "teacher_model": "third-party-demo-llm", "teacher_version": "1.2",
            "license_ref": "LICENSE-DEMO-ALLOW-DISTILL",
            "license_spdx": "Apache-2.0",
            "license_source_url": "https://example.invalid/LICENSE",
            "license_text_hash": "sha256:demo-license-hash",
            "modification_scope": "inference_only",
            "output_training_allowed": True,
            "commercial_use": True,
            "redistribution_allowed": True,
            "teacher_source_url": "https://example.invalid/model",
            "teacher_backend": "dummy_backend",
        },
        "approvals": {"carbon_approver": "X54先生", "approved_at": "2026-12-23"},
        "output_dir": str(tmp_path / "outC"),
    }
    p.update(over)
    return p


def _write_fixture_corpus(docs_dir):
    docs_dir.mkdir(parents=True, exist_ok=True)
    paras = [
        "硅基伙伴在与碳基伙伴的日常对话中形成自己的表达倾向，这种倾向会在多次互动里逐渐稳定下来，并保留可追溯的审计记录。",
        "碳硅协同对位法强调思维锚点与代码实现的分工，碳基伙伴负责价值方向与边界确认，硅基伙伴负责工程实现与逻辑闭环。",
        "知识图谱把可溯源的事实句保存为三元组，每条事实都附带来源文件名，回答时可以直接引用原文并标注出处。",
        "检索层会优先寻找与问题二元组重叠的段落，再把命中的原文句子交给表达层；没有锚点时不会放行模型自由生成。",
        "多模态样本把图像特征与语音特征作为前缀注入语言模型，图像和语音各自经过投影器后再进入混合专家网络。",
        "模式丙在第三方可调整模型自监督蒸馏的基础上叠加混合专家，所有外部教师调用都必须经过许可证审批与事实核验网关。",
        "程序在单机中央处理器上也能执行小规模冒烟验证，但真实图形处理器分布式训练与规模效果仍需具备条件后实测。",
    ]
    (docs_dir / "fixture_a.md").write_text("\n\n".join(paras[:4]) + "\n", encoding="utf-8")
    (docs_dir / "fixture_b.md").write_text("\n\n".join(paras[4:]) + "\n", encoding="utf-8")


def _write_ppm(path, w=4, h=4):
    header = f"P6\n{w} {h}\n255\n".encode("ascii")
    body = bytes((i * 17) % 256 for i in range(w * h * 3))
    path.write_bytes(header + body)


def _write_wav(path, n=400, framerate=8000):
    frames = bytearray()
    for i in range(n):
        val = int(12000 * math.sin(2 * math.pi * 440 * i / framerate))
        frames += struct.pack("<h", max(-32768, min(32767, val)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(framerate)
        w.writeframes(bytes(frames))


def _write_multimodal_jsonl(tmp_path):
    img = tmp_path / "img.ppm"
    aud = tmp_path / "aud.wav"
    _write_ppm(img)
    _write_wav(aud)
    rows = [
        {"text": "多模态样本展示硅基伙伴识别图像与语音并形成稳定理解。",
         "image_path": "img.ppm", "audio_path": "aud.wav", "weight": 1.2},
        {"text": "图像样本描述碳基机器上的检索与事实核对流程。", "image_path": "img.ppm"},
        {"text": "语音样本描述周期离线训练与种子发布门禁。", "audio_path": "aud.wav"},
        {"text": "受策略排除的样本不应进入训练。", "include_training": False},
        {"text": "缺失图像文件的样本应被拒收。", "image_path": "missing.ppm"},
        {"text": "缺失音频文件的样本应被拒收。", "audio_path": "missing.wav"},
        {"text": ""},
    ]
    p = tmp_path / "multimodal_samples.jsonl"
    with open(p, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.write("{bad json\n")
    return p


def _make_mm_candidate(tmp_path, name="hub_out"):
    """构造 Hub 占位产物；主项目测试不得加载或实例化 MultimodalMoE。"""
    text = "硅基伙伴与碳基伙伴协同工作，回答需要保留来源标注与可追溯记录。"
    tok = CharTokenizer.from_text(text, min_freq=1, max_vocab=6000)
    out_dir = tmp_path / name
    out_dir.mkdir(parents=True, exist_ok=True)
    w_path = out_dir / "weights.pt"
    v_path = out_dir / "vocab.json"
    w_path.write_bytes(b"hub-artifact-placeholder")
    tok.save(str(v_path))
    config = {
        "model_type": "multimodal_moe", "vocab_size": tok.vocab_size,
        "d_model": D_MODEL, "nhead": NHEAD, "num_layers": LAYERS,
        "max_len": MAX_LEN, "num_experts": EXPERTS,
        "image_dim": IMAGE_DIM, "audio_dim": AUDIO_DIM,
    }
    return str(w_path), str(v_path), config


def _evaluation_report(passed=True, error=None):
    return {
        "suite": "model_sanity", "passed": bool(passed),
        "metrics": {
            "sanity": {
                "loadable": not error, "model_type_ok": True,
                "config_match": True, "vocab_match": True,
                "forward_finite": True, "multimodal_forward_finite": True,
                "aux_finite": True, "params": 12345, "error": error,
            },
            "admission": {"passed": True, "current": True},
            "distill_gate": {"passed": bool(passed),
                             "status": "passed" if passed else "regressed"},
            "teacher_origin": "external_assisted", "distill_route": "logits",
            "license_ref": "LICENSE-DEMO-ALLOW-DISTILL",
        },
        "notes": "Hub 返回的结构/准入/发布门报告",
        "evaluated_at": 1798048000.0,
    }


def _hub_result(tmp_path, weights, vocab, config):
    return {
        "mode_id": "C",
        "seed_type": "external_assisted",
        "weights_path": weights,
        "vocab_path": vocab,
        "config": config,
        "training_meta": {
            "mode": "C", "source_mode": "C", "seed_type": "external_assisted",
            "kd": {"route": "logits", "teacher_calls": 5},
            "moe": {"num_experts": EXPERTS},
            "data_summary": {"mm_samples": 3, "mm_windows": 3},
            "history": [{"epoch": 1, "ppl": 12.5, "steps": 4}],
        },
        "unit_group_id": "ug-mode-c",
        "profile_hash": "f" * 64,
        "fallback_from": None,
        "external_teacher": {
            "model_name": "third-party-demo-llm", "version": "1.2",
            "license_ref": "LICENSE-DEMO-ALLOW-DISTILL", "approver": "X54先生",
            "backend": "hub_local_char_lm", "distill_route": "logits",
            "license_metadata": {"license_spdx": "Apache-2.0",
                                 "license_text_hash": "sha256:demo-license-hash",
                                 "output_training_allowed": True},
        },
        "approvals": {"carbon_approver": "X54先生", "approved_at": "2026-12-23"},
        "seed_version": "0.1.0-modeC-hub",
    }


# ---------------- prepare_data ----------------
def test_mode_c_prepare_data_multimodal_and_license(tmp_path):
    docs_dir = tmp_path / "docs"
    _write_fixture_corpus(docs_dir)
    mm_path = _write_multimodal_jsonl(tmp_path)
    prof = _profile(tmp_path)
    adapter = create_default_registry().get("C")
    assert isinstance(adapter, ModeCAdapter)

    ctx = {
        "profile": prof,
        "env": {"teacher_backend_available": True, "fact_guard_available": True},
        "corpus_roots": [str(docs_dir)], "multimodal_path": str(mm_path),
        "min_score": 0.70, "val_ratio": 0.2, "seed": 42,
    }
    bundle = adapter.prepare_data(ctx)
    stats = bundle.metadata["multimodal_stats"]
    assert stats["total_lines"] == 8
    assert stats["accepted"] == 3
    assert stats["rejected"] == 5
    assert stats["reject_reasons"]["malformed_json"] == 1
    assert stats["reject_reasons"]["empty_text"] == 1
    assert stats["reject_reasons"]["policy_excluded"] == 1
    assert stats["reject_reasons"]["image_load_error"] == 1
    assert stats["reject_reasons"]["audio_load_error"] == 1
    assert stats["modalities"] == {"both": 1, "image_only": 1, "audio_only": 1,
                                   "text_only": 0}
    for s in bundle.samples:
        if s["modality"] in ("both", "image_only"):
            assert s["image_feat"].shape == (IMAGE_DIM,)
        if s["modality"] in ("both", "audio_only"):
            assert s["audio_feat"].shape == (AUDIO_DIM,)
    assert len(bundle.train_text) == len(bundle.train_weights)
    assert bundle.metadata["license_metadata"]["license_spdx"] == "Apache-2.0"


def test_mode_c_blocks_unready_and_license_gaps(tmp_path):
    docs_dir = tmp_path / "docs"
    _write_fixture_corpus(docs_dir)
    mm_path = _write_multimodal_jsonl(tmp_path)
    adapter = create_default_registry().get("C")
    env = {"teacher_backend_available": True, "fact_guard_available": True}
    base = {"corpus_roots": [str(docs_dir)], "multimodal_path": str(mm_path)}

    prof_off = _profile(tmp_path)
    prof_off["external_distill"]["enabled"] = False
    with pytest.raises(ModeNotReady) as exc:
        adapter.prepare_data({"profile": prof_off, "env": env, **base})
    assert any("external_distill.enabled=true" in m for m in exc.value.missing)

    with pytest.raises(ModeNotReady) as exc2:
        adapter.prepare_data({"profile": _profile(tmp_path),
                              "env": {"teacher_backend_available": True}, **base})
    assert any("fact_guard_available" in m for m in exc2.value.missing)

    # check_ready 只给警告，prepare_data 严格阻断
    prof_no_spdx = _profile(tmp_path)
    del prof_no_spdx["external_distill"]["license_spdx"]
    ready = adapter.check_ready(prof_no_spdx, env)
    assert ready.ready
    assert any("license_spdx" in w for w in ready.warnings)
    with pytest.raises(ModeError):
        adapter.prepare_data({"profile": prof_no_spdx, "env": env, **base})

    prof_no_out = _profile(tmp_path)
    prof_no_out["external_distill"]["output_training_allowed"] = False
    with pytest.raises(ModeError):
        adapter.prepare_data({"profile": prof_no_out, "env": env, **base})

    with pytest.raises(ModeError):
        adapter.prepare_data({"profile": _profile(tmp_path), "env": env,
                              "multimodal_path": str(tmp_path / "missing.jsonl")})


# ---------------- bridge helpers ----------------
def test_bridge_endpoint_and_teacher_spec_rules(tmp_path):
    prof = _profile(tmp_path)
    with pytest.raises(HubClientError):
        resolve_endpoint({}, prof)                     # 未配置地址
    with pytest.raises(HubClientError):
        resolve_endpoint({"hub_endpoint": "127.0.0.1:8765"}, prof)  # 缺协议
    assert resolve_endpoint({}, {"hub": {"endpoint": "http://h:1/"}}) == "http://h:1"
    assert resolve_endpoint({"hub_endpoint": "http://x:2/"}, prof) == "http://x:2"

    with pytest.raises(HubClientError):
        build_teacher_spec({"teacher_weights": "a.pt"})   # 缺 vocab
    with pytest.raises(HubClientError):
        build_teacher_spec({"teacher_backend": object()})  # 进程内对象不可提交
    spec = build_teacher_spec({"teacher_weights": "a.pt", "teacher_vocab": "v.json"})
    assert spec == {"kind": "local_char_lm", "weights": "a.pt", "vocab": "v.json"}

    payload = build_payload("C", prof, {
        "corpus_roots": ["d"], "block": 8,
        "data_bundle": object(), "teacher_backend": object(),
    }, teacher_spec=spec, env={"fact_guard_available": True, "obj": object()})
    assert payload["mode"] == "C" and payload["prepare"] is True
    assert payload["context"] == {"corpus_roots": ["d"], "block": 8}
    assert payload["teacher_spec"] == spec
    assert payload["env"] == {"fact_guard_available": True}


def test_mode_c_train_bridges_to_hub(tmp_path):
    docs_dir = tmp_path / "docs"
    _write_fixture_corpus(docs_dir)
    mm_path = _write_multimodal_jsonl(tmp_path)
    w_path, v_path, cfg = _make_mm_candidate(tmp_path)
    hub = MockHub(result=_hub_result(tmp_path, w_path, v_path, cfg), polls=2)
    endpoint = hub.start()
    try:
        prof = _profile(tmp_path)
        adapter = create_default_registry().get("C")
        cand = adapter.train({
            "profile": prof,
            "env": {"teacher_backend_available": True, "fact_guard_available": True},
            "corpus_roots": [str(docs_dir)], "multimodal_path": str(mm_path),
            "hub_endpoint": endpoint, "teacher_spec": {"kind": "local_char_lm",
                                                       "weights": "t.pt", "vocab": "t.json"},
            "hub_poll_interval": 0.05, "block": 8,
            "seed_version": "0.1.0-bridge-smoke",
        })
        assert cand.mode_id == "C" and cand.seed_type == "external_assisted"
        assert cand.seed_version == "0.1.0-bridge-smoke"
        assert cand.weights_path == w_path and cand.vocab_path == v_path
        assert cand.config["model_type"] == "multimodal_moe"
        assert cand.training_meta["hub"]["executed_on"] == "hub"
        assert cand.training_meta["hub"]["job_id"] == "job-1"
        assert cand.training_meta["bridge"]["protocol"] == "elr.hub.v1"
        assert cand.training_meta["kd"]["route"] == "logits"
        assert cand.external_teacher["license_ref"] == "LICENSE-DEMO-ALLOW-DISTILL"
        assert cand.approvals["carbon_approver"] == "X54先生"
        assert hub.hits >= 2, "应至少轮询两次（running → succeeded）"
        sent = hub.payloads[0]
        assert sent["mode"] == "C"
        assert "data_bundle" not in sent["context"]
        assert sent["teacher_spec"]["kind"] == "local_char_lm"
        assert sent["context"]["output_dir"] == prof["output_dir"]
    finally:
        hub.stop()


def test_mode_c_train_bridge_failures(tmp_path):
    docs_dir = tmp_path / "docs"
    _write_fixture_corpus(docs_dir)
    mm_path = _write_multimodal_jsonl(tmp_path)
    prof = _profile(tmp_path)
    adapter = create_default_registry().get("C")
    ctx = {
        "profile": prof,
        "env": {"teacher_backend_available": True, "fact_guard_available": True},
        "corpus_roots": [str(docs_dir)], "multimodal_path": str(mm_path),
        "teacher_spec": {"kind": "local_char_lm", "weights": "t.pt", "vocab": "t.json"},
    }

    # 未配置 Hub 地址：不得本地静默训练
    with pytest.raises(HubClientError) as exc:
        adapter.train(dict(ctx))
    assert "ELR_SELLM_Hub" in str(exc.value)

    # 未提供 teacher_spec / 教师对象
    with pytest.raises(ModeError):
        adapter.train({**ctx, "hub_endpoint": "http://127.0.0.1:9", "teacher_spec": None})
    with pytest.raises(HubClientError):
        adapter.train({**ctx, "hub_endpoint": "http://127.0.0.1:9",
                       "teacher_spec": None, "teacher_backend": object()})

    # Hub 不可达
    with pytest.raises(HubClientError) as exc2:
        adapter.train({**ctx, "hub_endpoint": "http://127.0.0.1:9",
                       "hub_timeout": 1.0})
    assert "不可达" in str(exc2.value) or "请求失败" in str(exc2.value)

    # Hub 任务失败
    hub = MockHub(error="ModeError: 教师词表与学生词表大小不一致")
    endpoint = hub.start()
    try:
        with pytest.raises(HubClientError) as exc3:
            adapter.train({**ctx, "hub_endpoint": endpoint, "hub_poll_interval": 0.05})
        assert "词表" in str(exc3.value)
    finally:
        hub.stop()

    # Hub 返回的产物路径不存在：不得伪造候选
    w_path, v_path, cfg = _make_mm_candidate(tmp_path)
    broken = _hub_result(tmp_path, str(tmp_path / "missing.pt"), v_path, cfg)
    hub2 = MockHub(result=broken)
    endpoint2 = hub2.start()
    try:
        with pytest.raises(HubClientError) as exc4:
            adapter.train({**ctx, "hub_endpoint": endpoint2, "hub_poll_interval": 0.05})
        assert "共享同一文件系统" in str(exc4.value)
    finally:
        hub2.stop()


# ---------------- evaluate / publish ----------------
def test_mode_c_evaluate_and_publish_seed_package(tmp_path):
    w_path, v_path, cfg = _make_mm_candidate(tmp_path)
    prof = _profile(tmp_path)
    adapter = create_default_registry().get("C")
    hub = MockHub(evaluation_report=_evaluation_report())
    endpoint = hub.start()
    try:
        result = _hub_result(tmp_path, w_path, v_path, cfg)
        meta = dict(result["training_meta"], hub={"endpoint": endpoint})
        cand = SeedCandidate(
            mode_id="C", seed_type="external_assisted",
            weights_path=w_path, vocab_path=v_path, config=cfg,
            training_meta=meta, unit_group_id=prof["unit_group_id"],
            profile_hash="f" * 64, external_teacher=result["external_teacher"],
            approvals=dict(prof["approvals"]), seed_version="0.1.0-modeC-publish",
        )

        report = adapter.evaluate(cand, "model_sanity")
        assert report.suite == "model_sanity" and report.passed is True, report.metrics
        assert report.metrics["teacher_origin"] == "external_assisted"
        sanity = report.metrics["sanity"]
        assert sanity["model_type_ok"] and sanity["config_match"] and sanity["vocab_match"]
        assert sanity["forward_finite"] and sanity["multimodal_forward_finite"]
        assert sanity["aux_finite"] and sanity["params"] > 0
        sent = hub.evaluation_payloads[0]
        assert sent["candidate"]["weights_path"] == w_path
        assert sent["candidate"]["config"]["model_type"] == "multimodal_moe"
        assert "state_dict" not in sent["candidate"]

        pkg = adapter.publish(cand, report, str(tmp_path / "seed_pkg_c"))
        assert pkg.manifest.source_mode == "C"
        assert pkg.manifest.seed_type == "external_assisted"
        assert pkg.manifest.config["model_type"] == "multimodal_moe"
        assert pkg.manifest.external_teacher["license_ref"] == "LICENSE-DEMO-ALLOW-DISTILL"
        assert pkg.manifest.approvals["carbon_approver"] == "X54先生"
        assert pkg.manifest.read_only is True
        loaded = load_seed_package(pkg.package_dir)
        assert loaded.manifest.to_dict() == pkg.manifest.to_dict()

        # 反例
        with pytest.raises(ModeError):
            adapter.publish(cand, EvalReport(suite="s", passed=False),
                            str(tmp_path / "pkg_fail"))
        wrong = SeedCandidate(mode_id="A", seed_type="self_trained",
                              weights_path=w_path, vocab_path=v_path,
                              config=cfg, seed_version="x")
        with pytest.raises(ModeError):
            adapter.publish(wrong, report, str(tmp_path / "pkg_wrong"))
        no_teacher = SeedCandidate(mode_id="C", seed_type="external_assisted",
                                   weights_path=w_path, vocab_path=v_path,
                                   config=cfg, seed_version="x",
                                   approvals=dict(prof["approvals"]))
        with pytest.raises(ModeError):
            adapter.publish(no_teacher, report, str(tmp_path / "pkg_noteacher"))
        no_license = SeedCandidate(
            mode_id="C", seed_type="external_assisted",
            weights_path=w_path, vocab_path=v_path, config=cfg, seed_version="x",
            approvals=dict(prof["approvals"]),
            external_teacher={
                **cand.external_teacher,
                "license_metadata": {**cand.external_teacher["license_metadata"],
                                     "output_training_allowed": False},
            })
        with pytest.raises(ModeError):
            adapter.publish(no_license, report, str(tmp_path / "pkg_nolic"))
        no_approval = SeedCandidate(
            mode_id="C", seed_type="external_assisted",
            weights_path=w_path, vocab_path=v_path, config=cfg, seed_version="x",
            approvals={}, external_teacher=cand.external_teacher)
        with pytest.raises(ModeError):
            adapter.publish(no_approval, report, str(tmp_path / "pkg_noapproval"))

        bad_cand = SeedCandidate(
            mode_id="C", seed_type="external_assisted",
            weights_path=str(tmp_path / "missing.pt"), vocab_path=v_path,
            config=cfg, seed_version="bad", training_meta=meta)
        hub.evaluation_report = _evaluation_report(False, "FileNotFoundError: missing.pt")
        bad_report = adapter.evaluate(bad_cand, "model_sanity")
        assert bad_report.passed is False and bad_report.metrics["sanity"]["error"]
        with pytest.raises(ModeError):
            adapter.publish(bad_cand, bad_report, str(tmp_path / "pkg_bad"))
        with pytest.raises(ModeError):
            adapter.evaluate(wrong, "model_sanity")
        with pytest.raises(ModeError):
            adapter.evaluate(cand, "unknown_suite")
        with pytest.raises(ModeError):
            adapter.evaluate(cand, "behavior26")
        no_endpoint = SeedCandidate(
            mode_id="C", seed_type="external_assisted", weights_path=w_path,
            vocab_path=v_path, config=cfg, seed_version="x", training_meta={})
        with pytest.raises(ModeError):
            adapter.evaluate(no_endpoint, "model_sanity")
    finally:
        hub.stop()
