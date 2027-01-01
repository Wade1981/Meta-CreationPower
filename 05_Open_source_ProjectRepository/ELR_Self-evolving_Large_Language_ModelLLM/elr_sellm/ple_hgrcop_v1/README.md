# PLE ↔ HGRCOP 闭环原型 v1.0

**ELR工程化社会学 · 碳硅协同工具链的最小闭环实现**

把碳基的非形式化感知反馈（"太武断了""数据不对""没考虑风向"）
→ 经 PLE 编码器变成结构化引导信号
→ 交给 HGRCOP 引擎做推理链局部修正 + 置信度传播 + 正逆双链校验
→ 输出修正后推理链 + 差异报告（五分类）。

## 目录

```
ple_hgrcop_v1/
├── README.md
├── run_pilot.py                    # 试点模拟（社区垃圾站议事会）
├── pilot_audit.json                # 运行后自动生成
├── docs/PLE-HGRCOP对接技术规范.md
├── ple_hgrcop/
│   ├── __init__.py
│   ├── types.py                    # 数据结构
│   ├── graph.py                    # DAG：传播 / 修正 / 双链校验 / diff
│   ├── engine.py                   # HGRCOPEngine
│   ├── ple.py                      # PLE 编码器 v0.2
│   └── demo_chain.py               # 试点场景链
└── tests/test_closed_loop.py
```

## 快速开始

```bash
python -m pytest tests -v          # 跑闭环单元测试
python run_pilot.py                # 跑社区议事会试点，生成 pilot_audit.json
python -c "import ple_hgrcop; print('ok')"
```

## 设计红线

- `fact_error` 只冻结标记，不自动改写事实（判断权留碳基）
- `direction_wrong` 只打标，不自动重构
- 逆向校验是启发式（结构级），不是语义证明
- 所有性能/效果指标均【待实测】，不把设计目标当效果

## 已知限制 / 后续

1. 单进程内存 DAG，未接持久化版本库与 LLM —— 属闭环逻辑验证，非生产级
2. 节点定位短反馈仍弱 → v0.3 做**按意图分段定位**
3. 置信度传播用"短板效应"线性公式 → 待真实场景校准 α

---

认知锚点：身份=思维转化架构师 / 场域=内部工作台 / 场景=深度论证+架构推理设计
ELR-META：PLE-HGRCOP-closed-loop-v1
