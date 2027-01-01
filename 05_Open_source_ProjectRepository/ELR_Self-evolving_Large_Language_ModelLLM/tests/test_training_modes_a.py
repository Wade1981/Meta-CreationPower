"""模式 A（S1）：prepare_data 与 train 逻辑测试（小夹具，CPU）。"""

import json
import os
import sys

import pytest
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from elr_sellm.training_modes import (  # noqa: E402
    EvalReport, ModeError, ModeNotReady, SeedCandidate, create_default_registry,
    load_seed_package,
)
from elr_sellm.training_modes.mode_a_cpu_dialogue import ModeAAdapter  # noqa: E402


def _profile(tmp_path, **over):
    p = {
        "profile_version": "1.0",
        "unit_group_id": "ug-mode-a",
        "selected_mode": "A",
        "fallback_policy": "none",
        "hardware": {"accelerator": "cpu", "gpu_count": 0, "distributed": False,
                     "cpu_cores": 12, "ram_gb": 32},
        "data_policy": {"allowed_sources": ["fixture_docs"],
                        "exclude_generated_docs": True, "dialog_capture_enabled": True},
        "external_distill": {"enabled": False, "license_approved": False,
                             "teacher_model": None, "license_ref": None},
        "approvals": {"carbon_approver": None, "approved_at": None},
        "output_dir": str(tmp_path / "outA"),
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
        "数据燃料打分从可回查、结构完整、主题命中、重复惩罚和噪声扣分五个方面评估样本，低分样本被拒收而不进入训练。",
        "对话同频训练采用周期离线增量的方式，会话期间只采集经验证的反馈样本，训练完成并通过评测之后才允许晋升。",
        "模式甲适用于没有图形处理器但允许长周期运行的碳基机器，它把训练限制在单机中央处理器上，并在独立目录保存产物。",
    ]
    (docs_dir / "fixture_a.md").write_text("\n\n".join(paras[:4]) + "\n", encoding="utf-8")
    (docs_dir / "fixture_b.md").write_text("\n\n".join(paras[4:]) + "\n", encoding="utf-8")


def _write_dialogue(path):
    rows = [
        {"question": "什么是硅基伙伴？",
         "answer": "硅基伙伴是在与碳基伙伴长期对话中形成可识别稳定倾向的协作者。",
         "verified": True, "score": 0.9, "source": "carbon_feedback", "turn_id": "t1"},
        {"question": "碳基保留项是什么？",
         "answer": "碳基保留项是由碳基伙伴最终确认、硅基不得自行改写的边界事项。",
         "carbon_verified": True, "weight": 1.2, "source": "carbon_correction", "turn_id": "t2"},
        {"question": "未核验问题？",
         "answer": "未核验回答内容绝对不应进入训练文本。",
         "verified": False},
        {"question": "禁止训练问题？",
         "answer": "禁止训练内容不应进入训练文本。",
         "verified": True, "include_training": False},
        {"question": "什么是硅基伙伴？",
         "answer": "硅基伙伴是在与碳基伙伴长期对话中形成可识别稳定倾向的协作者。",
         "verified": True},
    ]
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.write("{bad json\n")


def test_mode_a_prepare_data_and_train(tmp_path):
    docs_dir = tmp_path / "docs"
    _write_fixture_corpus(docs_dir)
    dlg_path = tmp_path / "dialogue_samples.jsonl"
    _write_dialogue(dlg_path)
    prof = _profile(tmp_path)
    adapter = create_default_registry().get("A")
    assert isinstance(adapter, ModeAAdapter)

    ctx = {
        "profile": prof,
        "corpus_roots": [str(docs_dir)],
        "dialogue_path": str(dlg_path),
        "min_score": 0.70,
        "val_ratio": 0.2,
        "seed": 42,
    }
    bundle = adapter.prepare_data(ctx)
    assert bundle.train_text and bundle.val_text
    assert len(bundle.train_text) == len(bundle.train_weights)
    assert "用户：什么是硅基伙伴？" in bundle.train_text
    assert "用户：碳基保留项是什么？" in bundle.train_text
    # 未核验 / 策略排除 / 重复 / 坏行均不得进入训练文本
    assert "未核验回答内容" not in bundle.train_text
    assert "禁止训练内容" not in bundle.train_text
    stats = bundle.metadata["dialogue_stats"]
    assert stats["total_lines"] == 6
    assert stats["accepted"] == 2
    assert stats["rejected"] == 4
    assert stats["reject_reasons"]["malformed_json"] == 1
    assert stats["reject_reasons"]["unverified"] == 1
    assert stats["reject_reasons"]["policy_excluded"] == 1
    assert stats["reject_reasons"]["duplicate"] == 1
    assert [s["question"] for s in bundle.samples] == ["什么是硅基伙伴？", "碳基保留项是什么？"]
    assert bundle.metadata["data_fingerprint"]
    assert bundle.metadata["corpus_summary"]

    out_dir = tmp_path / "mode_a_run"
    train_ctx = {
        "profile": prof,
        "data_bundle": bundle,
        "output_dir": str(out_dir),
        "block": 16,
        "batch_size": 2,
        "epochs": 1,
        "lr": 1e-3,
        "d_model": 32,
        "nhead": 4,
        "num_layers": 1,
        "max_steps_per_epoch": 2,
        "seed": 7,
        "seed_version": "0.1.0-modeA-smoke",
    }
    cand = adapter.train(train_ctx)
    assert cand.mode_id == "A" and cand.seed_type == "self_trained"
    assert cand.seed_version == "0.1.0-modeA-smoke"
    assert cand.external_teacher is None
    assert os.path.isfile(cand.weights_path) and os.path.isfile(cand.vocab_path)
    assert cand.config["vocab_size"] > 4
    assert cand.config["d_model"] == 32 and cand.config["num_layers"] == 1
    assert cand.config["nhead"] == 4 and cand.config["max_len"] == 20
    ckpt = torch.load(cand.weights_path, map_location="cpu", weights_only=False)
    assert ckpt["config"] == cand.config
    assert ckpt["state_dict"]
    hist = cand.training_meta["history"]
    assert len(hist) == 1 and hist[0]["steps"] == 1
    assert hist[0]["ppl"] > 0
    assert cand.training_meta["resumed_from"] is None
    assert cand.training_meta["online_training"] is False
    assert cand.training_meta["data_summary"]["dialogue_stats"]["accepted"] == 2
    assert os.path.isfile(os.path.join(out_dir, "train_meta.json"))

    # evaluate（结构冒烟）→ publish（统一 SeedPackage）
    report = adapter.evaluate(cand, "model_sanity")
    assert report.suite == "model_sanity"
    assert report.passed is True, report.metrics
    assert report.metrics["sanity"]["loadable"] is True
    assert report.metrics["sanity"]["forward_finite"] is True
    assert report.metrics["sanity"]["config_match"] is True
    assert report.metrics["sanity"]["vocab_match"] is True
    pkg_dir = tmp_path / "seed_pkg_a"
    pkg = adapter.publish(cand, report, str(pkg_dir))
    assert pkg.manifest.source_mode == "A"
    assert pkg.manifest.seed_type == "self_trained"
    assert pkg.manifest.external_teacher is None
    assert pkg.manifest.unit_group_id == "ug-mode-a"
    assert pkg.manifest.seed_version == "0.1.0-modeA-smoke"
    assert pkg.manifest.eval_report["passed"] is True
    loaded = load_seed_package(str(pkg_dir))
    assert loaded.manifest.to_dict() == pkg.manifest.to_dict()

    # 评测未通过禁止发布；损坏候选评测必须失败
    with pytest.raises(ModeError):
        adapter.publish(cand, EvalReport(suite="s", passed=False),
                        str(tmp_path / "seed_pkg_fail"))
    with pytest.raises(ModeError):
        adapter.publish(
            SeedCandidate(mode_id="B", seed_type="internal_distilled",
                          weights_path=cand.weights_path,
                          vocab_path=cand.vocab_path, config=cand.config),
            report, str(tmp_path / "seed_pkg_wrongmode"))
    bad_cand = SeedCandidate(
        mode_id="A", seed_type="self_trained",
        weights_path=str(tmp_path / "missing.pt"),
        vocab_path=cand.vocab_path, config=cand.config,
        seed_version="0.1.0-bad",
    )
    bad_report = adapter.evaluate(bad_cand, "model_sanity")
    assert bad_report.passed is False and bad_report.metrics["sanity"]["error"]
    with pytest.raises(ModeError):
        adapter.publish(bad_cand, bad_report, str(tmp_path / "seed_pkg_bad"))
    with pytest.raises(ModeError):
        adapter.evaluate(cand, "unknown_suite")

    # 增量续训：从刚生成的权重/词表继续（周期离线增量），配置保持一致
    resume_dir = tmp_path / "mode_a_resume"
    cand2 = adapter.train({
        "profile": prof, "data_bundle": bundle, "output_dir": str(resume_dir),
        "init_weights": cand.weights_path, "init_vocab": cand.vocab_path,
        "block": 16, "batch_size": 2, "epochs": 1, "lr": 1e-4,
        "max_steps_per_epoch": 1, "seed": 8, "seed_version": "0.1.1-modeA-inc",
    })
    assert cand2.config == cand.config
    assert cand2.training_meta["resumed_from"] == os.path.basename(cand.weights_path)
    assert len(cand2.training_meta["history"]) == 1


def test_mode_a_train_can_prepare_data_itself_and_blocks_unready(tmp_path):
    docs_dir = tmp_path / "docs"
    _write_fixture_corpus(docs_dir)
    dlg_path = tmp_path / "dialogue_samples.jsonl"
    _write_dialogue(dlg_path)
    prof = _profile(tmp_path)
    adapter = create_default_registry().get("A")
    out_dir = tmp_path / "auto_run"
    cand = adapter.train({
        "profile": prof,
        "corpus_roots": [str(docs_dir)],
        "dialogue_path": str(dlg_path),
        "min_score": 0.70,
        "val_ratio": 0.2,
        "seed": 42,
        "output_dir": str(out_dir),
        "block": 16, "batch_size": 2, "epochs": 1, "lr": 1e-3,
        "d_model": 32, "nhead": 4, "num_layers": 1,
        "max_steps_per_epoch": 1, "seed_version": "0.1.0-auto",
    })
    assert cand.mode_id == "A"
    assert os.path.isfile(cand.weights_path)
    assert cand.training_meta["data_summary"]["dialogue_stats"]["accepted"] == 2

    bad_prof = _profile(tmp_path)
    bad_prof["output_dir"] = ""
    with pytest.raises(ModeNotReady):
        adapter.prepare_data({"profile": bad_prof})
    with pytest.raises(ModeNotReady):
        adapter.train({"profile": bad_prof, "data_bundle": object()})
