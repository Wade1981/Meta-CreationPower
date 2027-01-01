# ELR-SELLM · 对话碰撞·个性涌现 运行时（P1 骨架 v0.1-draft）

把《ELR-SELLM 硅基伙伴通过对话碰撞个性涌现的推理架构 v10》落成可跑的 Python 骨架。

## 跑起来

```bash
pip install pytest
python -m pytest enn_runtime/tests -p no:warnings -v
```

模型侧目前是 `_StubExpert`（不加载权重），只验证协议、护栏、账本、审计链与涌现验收。

## 目录

| 路径                              | 对应架构文档                         | 状态    |
| ------------------------------- | ------------------------------ | ----- |
| `arena/dialogue_protocol.py`    | §二/§3 碰撞场、DialogueTurn、串行追问    | P1 可跑 |
| `ledger/persona_store.py`       | §四 个性账本、漂移门                    | P2 可跑 |
| `fence/persona_safety_fence.py` | §五 不可自议/碳基保留/沙箱隔离              | P3 可跑 |
| `trainer/t7_collision.py`       | §3.3 T7 + style-consistency 损失 | 骨架    |
| `audit/merkle_chain.py`         | 审计链 + 快照挂钩                     | 可跑    |
| `eval_emergence.py`             | §6.3 安全涌现三条件                   | 可跑    |
| `tests/test_p1_smoke.py`        | P1 微循环验收                       | 9 条   |

## 已知边界（不是 bug，是待填的坑）

1. 脆弱前提检测是关键词桩，生产版接符号侧 B.1。
2. T7 的向量后端是 Callable 桩；`style_consistency` 要挂共享主干的隐向量。
3. 护栏正则需按语料回归扩充，并加 adversarial 用例。
4. 漂移度量已修正：纯余弦会把「同比例缩放」判成 0 距离，现改为 shape+mag。阈值 0.15 待真实碰撞数据标定。
5. `SnapshotHandle.rollback` 需接 CubeCoW / NeuralStore 实现。

效力：draft，未经碳基锚点（X54 先生）终审，不进入生产。
