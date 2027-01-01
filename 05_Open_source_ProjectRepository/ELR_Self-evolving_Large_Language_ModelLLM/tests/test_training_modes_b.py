"""模式 B（S2）：prepare_data 与 train（专家→学生内部蒸馏）测试，CPU 小规模模拟。"""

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
from elr_sellm.training_modes.mode_b_distributed_kd import ModeBAdapter  # noqa: E402


def _profile(tmp_path, **over):
    p = {
        "profile_version": "1.0",
        "unit_group_id": "ug-mode-b",
        "selected_mode": "B",
        "fallback_policy": "none",
        "hardware": {"accelerator": "gpu", "gpu_count": 1, "distributed": True,
                     "cpu_cores": 12, "ram_gb": 32},
        "data_policy": {"allowed_sources": ["fixture_docs"],
                        "exclude_generated_docs": True},
        "external_distill": {"enabled": False, "license_approved": False,
                             "teacher_model": None, "license_ref": None},
        "approvals": {"carbon_approver": None, "approved_at": None},
        "output_dir": str(tmp_path / "outB"),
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
        "内部蒸馏把多个自有领域专家的输出分布汇聚给学生模型，学生只需要学习软标签与原始语料的联合目标。",
        "模式乙面向具备图形处理器或多机条件的单元组，所有教师均为自有专家，学生最终可发布为只读种子供其他实例装载。",
    ]
    (docs_dir / "fixture_a.md").write_text("\n\n".join(paras[:4]) + "\n", encoding="utf-8")
    (docs_dir / "fixture_b.md").write_text("\n\n".join(paras[4:]) + "\n", encoding="utf-8")


def test_mode_b_prepare_data_and_train_cpu_sim(tmp_path):
    docs_dir = tmp_path / "docs"
    _write_fixture_corpus(docs_dir)
    prof = _profile(tmp_path)
    adapter = create_default_registry().get("B")
    assert isinstance(adapter, ModeBAdapter)

    env = {"distributed_backend": "cpu_sim"}
    ctx = {
        "profile": prof,
        "env": env,
        "corpus_roots": [str(docs_dir)],
        "min_score": 0.70,
        "val_ratio": 0.2,
        "seed": 42,
        "num_experts": 2,
    }
    bundle = adapter.prepare_data(ctx)
    assert bundle.train_text and bundle.val_text
    assert len(bundle.train_text) == len(bundle.train_weights)
    meta = bundle.metadata
    assert meta["mode"] == "B"
    assert meta["num_experts"] == 2
    assert len(meta["experts"]) == 2
    assert meta["expert_partition"] == "contiguous_char_shards"
    assert all(e["chars"] > 0 for e in meta["experts"])
    assert meta["external_teacher"] is None
    assert meta["online_training"] is False
    assert meta["data_fingerprint"]

    out_dir = tmp_path / "runB"
    train_ctx = {
        **ctx,
        "output_dir": str(out_dir),
        "block": 16,
        "batch_size": 2,
        "epochs": 1,
        "expert_epochs": 1,
        "lr": 1e-3,
        "d_model": 32,
        "nhead": 4,
        "num_layers": 1,
        "expert_d_model": 32,
        "expert_nhead": 4,
        "expert_num_layers": 1,
        "max_steps_per_epoch": 2,
        "expert_max_steps_per_epoch": 1,
        "kd_alpha": 0.5,
        "kd_temperature": 2.0,
        "seed_version": "0.1.0-modeB-smoke",
    }
    cand = adapter.train(train_ctx)
    assert cand.mode_id == "B"
    assert cand.seed_type == "internal_distilled"
    assert cand.external_teacher is None
    assert cand.seed_version == "0.1.0-modeB-smoke"
    assert os.path.isfile(cand.weights_path)
    assert os.path.isfile(cand.vocab_path)
    ckpt = torch.load(cand.weights_path, map_location="cpu", weights_only=False)
    assert ckpt["config"] == cand.config
    assert ckpt["state_dict"]
    assert cand.config["d_model"] == 32
    assert cand.config["num_layers"] == 1
    assert cand.config["max_len"] == 20
    tm = cand.training_meta
    assert tm["source_mode"] == "B"
    assert tm["seed_type"] == "internal_distilled"
    assert tm["external_teacher"] is None
    assert tm["kd"]["num_experts"] == 2
    assert tm["kd"]["alpha"] == 0.5
    assert tm["kd"]["temperature"] == 2.0
    assert tm["distributed"]["backend"] == "cpu_sim"
    assert tm["distributed"]["simulated"] is True
    assert len(tm["experts"]) == 2
    for info in tm["experts"]:
        assert os.path.isfile(info["saved_path"])
        assert info["params"] > 0
    assert len(tm["history"]) == 1
    assert tm["history"][0]["ppl"] > 0
    assert os.path.isfile(os.path.join(out_dir, "train_meta.json"))
    assert os.path.isfile(os.path.join(out_dir, "experts", "expert-1.pt"))
    assert os.path.isfile(os.path.join(out_dir, "experts", "expert-2.pt"))

    # evaluate（结构冒烟）→ publish（统一 SeedPackage，internal_distilled）
    report = adapter.evaluate(cand, "model_sanity")
    assert report.suite == "model_sanity"
    assert report.passed is True, report.metrics
    assert report.metrics["teacher_origin"] == "internal_experts"
    assert report.metrics["sanity"]["loadable"] is True
    assert report.metrics["sanity"]["forward_finite"] is True
    assert report.metrics["sanity"]["config_match"] is True
    assert report.metrics["sanity"]["vocab_match"] is True
    pkg_dir = tmp_path / "seed_pkg_b"
    pkg = adapter.publish(cand, report, str(pkg_dir))
    assert pkg.manifest.source_mode == "B"
    assert pkg.manifest.seed_type == "internal_distilled"
    assert pkg.manifest.external_teacher is None
    assert pkg.manifest.unit_group_id == "ug-mode-b"
    assert pkg.manifest.seed_version == "0.1.0-modeB-smoke"
    assert pkg.manifest.eval_report["passed"] is True
    loaded = load_seed_package(str(pkg_dir))
    assert loaded.manifest.to_dict() == pkg.manifest.to_dict()

    # 反例：评测未过 / 模式不匹配 / B 携带外部教师 / 损坏候选 / 未知套件
    with pytest.raises(ModeError):
        adapter.publish(cand, EvalReport(suite="s", passed=False),
                        str(tmp_path / "seed_pkg_b_fail"))
    wrong = SeedCandidate(
        mode_id="A", seed_type="self_trained",
        weights_path=cand.weights_path, vocab_path=cand.vocab_path,
        config=cand.config, seed_version="x",
    )
    with pytest.raises(ModeError):
        adapter.publish(wrong, report, str(tmp_path / "seed_pkg_b_wrongmode"))
    ext_cand = SeedCandidate(
        mode_id="B", seed_type="internal_distilled",
        weights_path=cand.weights_path, vocab_path=cand.vocab_path,
        config=cand.config, seed_version="x",
        external_teacher={"model_name": "should-not-exist", "version": "0",
                          "license_ref": "x", "approver": "x"},
    )
    with pytest.raises(ModeError):
        adapter.publish(ext_cand, report, str(tmp_path / "seed_pkg_b_ext"))
    bad_cand = SeedCandidate(
        mode_id="B", seed_type="internal_distilled",
        weights_path=str(tmp_path / "missing.pt"),
        vocab_path=cand.vocab_path, config=cand.config, seed_version="0.1.0-bad",
    )
    bad_report = adapter.evaluate(bad_cand, "model_sanity")
    assert bad_report.passed is False and bad_report.metrics["sanity"]["error"]
    with pytest.raises(ModeError):
        adapter.publish(bad_cand, bad_report, str(tmp_path / "seed_pkg_b_bad"))
    with pytest.raises(ModeError):
        adapter.evaluate(cand, "unknown_suite")

    # 不传 data_bundle / prepared_data 时，train 可自行准备数据
    auto_out = tmp_path / "autoB"
    cand2 = adapter.train({
        **ctx,
        "output_dir": str(auto_out),
        "block": 16, "batch_size": 2, "epochs": 1, "expert_epochs": 1,
        "lr": 1e-3, "d_model": 32, "nhead": 4, "num_layers": 1,
        "expert_d_model": 32, "expert_nhead": 4, "expert_num_layers": 1,
        "max_steps_per_epoch": 1, "expert_max_steps_per_epoch": 1,
        "seed_version": "0.1.0-modeB-auto",
    })
    assert cand2.mode_id == "B"
    assert os.path.isfile(cand2.weights_path)
    assert cand2.training_meta["kd"]["num_experts"] == 2


def test_mode_b_blocks_unready_and_redlines(tmp_path):
    docs_dir = tmp_path / "docs"
    _write_fixture_corpus(docs_dir)
    adapter = create_default_registry().get("B")

    # 缺少分布式声明 → 明确阻断
    prof_bad = _profile(tmp_path)
    prof_bad["hardware"]["distributed"] = False
    with pytest.raises(ModeNotReady) as exc:
        adapter.prepare_data({"profile": prof_bad, "env": {"distributed_backend": "cpu_sim"},
                              "corpus_roots": [str(docs_dir)]})
    assert any("hardware.distributed=true" in m for m in exc.value.missing)

    # 外部蒸馏开关开启时 B 模式拒绝（红线：B 只用自有专家）
    prof_ext = _profile(tmp_path)
    prof_ext["external_distill"]["enabled"] = True
    with pytest.raises(ModeError):
        adapter.prepare_data({"profile": prof_ext, "env": {"distributed_backend": "cpu_sim"},
                              "corpus_roots": [str(docs_dir)]})

    # 未知后端 / 未初始化的 DDP 后端拒绝
    prof = _profile(tmp_path)
    base = {"profile": prof, "corpus_roots": [str(docs_dir)],
            "block": 16, "batch_size": 2, "epochs": 1, "expert_epochs": 1,
            "d_model": 32, "nhead": 4, "num_layers": 1,
            "expert_d_model": 32, "expert_nhead": 4, "expert_num_layers": 1,
            "max_steps_per_epoch": 1, "expert_max_steps_per_epoch": 1}
    with pytest.raises(ModeError):
        adapter.train({**base, "env": {"distributed_backend": "unknown_backend"},
                       "output_dir": str(tmp_path / "bad1")})
    with pytest.raises(ModeError):
        adapter.train({**base, "env": {"distributed_backend": "torch.ddp"},
                       "output_dir": str(tmp_path / "bad2")})
