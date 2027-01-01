# -*- coding: utf-8 -*-
"""
ELR-SELLM 右脑深度推理架构 · Phase N1
内源神经网络（Endogenous Neural Network, ENN）—— MoE 五专家骨架

职责：构建 ELR 自有的内源神经网络，不依赖任何外部能力模型（Qwen2 等）。
五专家与 B.2 内源演化模拟器五域（数学/物理/社会/经济/逻辑）严格对齐，
门控网络按问题域路由，每次仅激活 top-k 个专家（MoE 稀疏）。
N1 阶段交付骨架：MoE 结构 + 符号 Tokenizer + 规则图邻接注意力偏置 +
torch 延迟导入降级 + 右脑支撑组件挂载；前向推理跑通（路由/嵌入/形状），
蒸馏训练（N3）与 CoT 生成（N5）在后续阶段接入。

设计要点（对齐支撑组件 skill 纪律）：
  - 模块顶层 try-import torch（HAS_TORCH 标志），无 torch 环境模块仍可导入，
    ENNManager 以 torch_unavailable 降级，右脑行为回退 v1.4.0 符号链路（零差异）；
  - 规模与架构解耦：SCALE_CONFIGS 提供 tiny（测试，<1M）/ G0~G4（生长档位），
    测试一律 tiny，生产挂载 G0（~105M 参数，fp32≈420MB，CPU 可承受）；
  - 符号 Tokenizer 纯标准库：七表达式/逻辑连接词/五域为保留 token，
    标识符/中文块/数字用确定性哈希桶（h*131+ord，跨会话稳定，不用内置 hash）；
  - 规则图邻接矩阵 → Transformer 加性注意力偏置（相关规则段互相增强）；
  - ENNManager 无参构造（scale 可注入），reason() 永不抛异常出边界，
    note 词表：loaded/torch_unavailable/init_failed/empty_query/forward_failed。

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-07
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Tuple

# ============================================================
# torch 延迟导入（顶层 try，无 torch 时模块仍可导入）
# ============================================================
try:
    import torch
    import torch.nn as _nn
    HAS_TORCH = True
except Exception:  # ImportError 或 torch 依赖链异常
    torch = None
    _nn = None
    HAS_TORCH = False

# ============================================================
# 常量：五域 / 七表达式 / 特殊 token
# ============================================================

# 五专家域（与 B.2 模拟器五域严格对齐）
DOMAINS = ["math", "physics", "social", "economy", "logic"]
DOMAIN_ZH = {
    "math": "数学", "physics": "物理", "social": "社会",
    "economy": "经济", "logic": "逻辑",
}
DOMAIN_ZH2EN = {v: k for k, v in DOMAIN_ZH.items()}

# 七表达式头（B.1 因果头）+ 逻辑连接词
EXPR_HEADS = ["op", "imp", "eq", "prop", "def", "forall", "exists"]
LOGIC_HEADS = ["and", "or", "not"]

# 特殊 token 保留区 [0, RESERVED_END)
PAD, UNK, BOS, EOS, SEP = 0, 1, 2, 3, 4
DOMAIN_TOKENS = {
    "math": 5, "physics": 6, "social": 7, "economy": 8, "logic": 9,
}
EXPR_TOKENS = {
    "op": 10, "imp": 11, "eq": 12, "prop": 13, "def": 14,
    "forall": 15, "exists": 16, "and": 20, "or": 21, "not": 22,
}
LPAREN, RPAREN, COMMA, ARROW = 17, 18, 19, 23
RESERVED_END = 64  # [RESERVED_END, vocab_size) 为标识符/中文/数字哈希桶

# 规模配置（架构与规模解耦；单层 Transformer ≈ 12·d² 参数）
SCALE_CONFIGS: Dict[str, Dict[str, Any]] = {
    # 测试用：<1M 参数，CPU 毫秒级
    "tiny": dict(d_model=64, nhead=4, ffn=256, shared_layers=1,
                 expert_layers=1, vocab_size=2000, n_experts=5,
                 top_k=2, max_len=128),
    # 生长档位（N4 校准）：G0 骨架 ~105M（fp32≈420MB）
    "G0": dict(d_model=1024, nhead=16, ffn=4096, shared_layers=2,
               expert_layers=1, vocab_size=8192, n_experts=5,
               top_k=2, max_len=512),
    "G1": dict(d_model=1280, nhead=16, ffn=5120, shared_layers=2,
               expert_layers=2, vocab_size=8192, n_experts=5,
               top_k=2, max_len=512),
    "G2": dict(d_model=1536, nhead=16, ffn=6144, shared_layers=3,
               expert_layers=3, vocab_size=16384, n_experts=5,
               top_k=2, max_len=768),
    "G3": dict(d_model=1792, nhead=16, ffn=7168, shared_layers=3,
               expert_layers=4, vocab_size=16384, n_experts=5,
               top_k=2, max_len=768),
    "G4": dict(d_model=2048, nhead=16, ffn=8192, shared_layers=3,
               expert_layers=5, vocab_size=32768, n_experts=5,
               top_k=2, max_len=1024),
}


# ============================================================
# 确定性哈希（跨会话稳定；禁用内置 hash，其受 PYTHONHASHSEED 随机化）
# ============================================================
def _stable_hash(s: str) -> int:
    h = 0
    for ch in s:
        h = (h * 131 + ord(ch)) & 0xFFFFFFFF
    return h


# ============================================================
# 符号 Tokenizer（纯标准库）
# ============================================================
# 分词单元：标识符 | 中文连续块 | 数字 | 单字符（结构符/兜底）
_TOKEN_RE = re.compile(
    r'([A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]+|\d+(?:\.\d+)?|.)'
)


class SymbolicTokenizer:
    """
    符号 Tokenizer：七表达式/逻辑词/五域为保留 token；
    标识符、中文块、数字串经确定性哈希映射到 [RESERVED_END, vocab_size) 桶。

    用法：
        tok = SymbolicTokenizer(vocab_size=2000)
        ids = tok.encode("prop(semword_加, semop_add)", domain="logic")
        toks = tok.decode(ids)   # 保留 token 可逆，哈希桶显示 <hN>
    """

    def __init__(self, vocab_size: int = 2000):
        self.vocab_size = max(vocab_size, RESERVED_END + 8)
        self._bucket_count = self.vocab_size - RESERVED_END
        # 逆向表（保留 token 解码用）
        self._inv: Dict[int, str] = {
            PAD: "<pad>", UNK: "<unk>", BOS: "<bos>", EOS: "<eos>", SEP: "<sep>",
            LPAREN: "(", RPAREN: ")", COMMA: ",", ARROW: "→",
        }
        for name, tid in DOMAIN_TOKENS.items():
            self._inv[tid] = f"<dom:{name}>"
        for name, tid in EXPR_TOKENS.items():
            self._inv[tid] = f"<{name}>"

    def _unit_to_id(self, unit: str) -> Optional[int]:
        u = unit.strip()
        if not u:
            return None
        # 空白/换行由正则外处理，这里防御
        if u in (" ", "\t", "\n", "\r"):
            return None
        # 结构符
        if u in ("(",):
            return LPAREN
        if u in (")",):
            return RPAREN
        if u in (",",):
            return COMMA
        if u in ("→",):
            return ARROW
        if u == "->":
            return ARROW
        # 关键字（七表达式/逻辑/五域），大小写不敏感
        low = u.lower()
        if low in EXPR_TOKENS:
            return EXPR_TOKENS[low]
        if low in DOMAIN_TOKENS:
            return DOMAIN_TOKENS[low]
        if u in DOMAIN_ZH2EN:  # 中文域名：数学/物理/...（DOMAIN_ZH2EN 键为中文）
            return DOMAIN_TOKENS[DOMAIN_ZH2EN[u]]
        # 哈希桶（标识符/中文块/数字/未知字符）
        return RESERVED_END + (_stable_hash(u) % self._bucket_count)

    def encode(self, text: str, domain: Optional[str] = None) -> List[int]:
        """文本 → token id 列表（BOS 前缀、EOS 结尾，可选域 token）。"""
        text = (text or "").replace("->", "→")
        ids: List[int] = []
        dom = self._normalize_domain(domain)
        if dom is not None:
            ids.append(DOMAIN_TOKENS[dom])
        ids.append(BOS)
        for m in _TOKEN_RE.finditer(text):
            unit = m.group(1)
            tid = self._unit_to_id(unit)
            if tid is not None:
                ids.append(tid)
        ids.append(EOS)
        return ids

    def encode_body(self, text: str) -> List[int]:
        """编码文本主体（不含 BOS/EOS），用于拼接 query+规则。"""
        text = (text or "").replace("->", "→")
        ids: List[int] = []
        for m in _TOKEN_RE.finditer(text):
            unit = m.group(1)
            tid = self._unit_to_id(unit)
            if tid is not None:
                ids.append(tid)
        return ids

    def decode(self, ids: List[int]) -> List[str]:
        """token id → 可读 token（保留 token 可逆，哈希桶显示 <hN>）。"""
        return [self._inv.get(int(i), f"<h{int(i)}>") for i in ids]

    @staticmethod
    def _normalize_domain(domain: Optional[str]) -> Optional[str]:
        if not domain:
            return None
        d = str(domain).strip().lower()
        if d in DOMAINS:
            return d
        if d in DOMAIN_ZH2EN:  # 中文域名（DOMAIN_ZH2EN 键为中文）
            return DOMAIN_ZH2EN[d]
        return None


# ============================================================
# 规则图邻接矩阵 → 注意力偏置
# ============================================================
def build_adjacency_bias(rule_spans: List[Tuple[int, int]],
                         edges: List[Tuple[int, int]],
                         seq_len: int,
                         bias_value: float = 2.0) -> List[List[float]]:
    """
    构造规则间邻接注意力偏置矩阵（加性，L×L）。

    Args:
        rule_spans: 每条规则在拼接 token 序列中的 [start, end) 跨度
        edges: 规则索引对列表 [(i, j), ...]（双向增强）
        seq_len: 序列总长度
        bias_value: 相关规则交叉块的加性偏置（正值增强注意力）

    Returns:
        L×L 加性偏置矩阵（list[list[float]]），无边时返回全 0 矩阵
    """
    bias = [[0.0] * seq_len for _ in range(seq_len)]
    n_spans = len(rule_spans)
    for (i, j) in edges:
        if not (isinstance(i, int) and isinstance(j, int)):
            continue
        if i < 0 or j < 0 or i >= n_spans or j >= n_spans:
            continue
        si, ei = rule_spans[i]
        sj, ej = rule_spans[j]
        for a in range(si, ei):
            if a >= seq_len:
                break
            for b in range(sj, ej):
                if b >= seq_len:
                    break
                bias[a][b] = bias_value
                bias[b][a] = bias_value
    return bias


# ============================================================
# ENN 网络本体（仅 HAS_TORCH 时定义为 nn.Module）
# ============================================================
if HAS_TORCH:

    class EndogenousNeuralNetwork(_nn.Module):
        """
        MoE 五专家内源神经网络。

        结构：
            token ids → Embedding + 位置编码
                     → 共享主干 Transformer（shared_layers 层）
                     → 门控（均值池化 → Linear → softmax → top-k）
                     → top-k 专家 Transformer 稀疏加权（各 expert_layers 层）
                     → 输出头 Linear(d, vocab) → logits

        邻接偏置：规则图相关规则段在专家自注意力中互相增强（加性 mask）。
        """

        def __init__(self, scale: str = "tiny", config: Optional[Dict] = None):
            super().__init__()
            base = dict(SCALE_CONFIGS.get(scale, SCALE_CONFIGS["tiny"]))
            if config:
                base.update(config)
            self.cfg = base
            self.scale_name = scale
            d = base["d_model"]
            V = base["vocab_size"]
            n_exp = base["n_experts"]
            self.n_experts = n_exp
            self.top_k = min(base["top_k"], n_exp)

            self.embed = _nn.Embedding(V, d, padding_idx=PAD)
            self.pos = _nn.Embedding(base["max_len"], d)

            def _make_layer():
                return _nn.TransformerEncoderLayer(
                    d_model=d, nhead=base["nhead"],
                    dim_feedforward=base["ffn"], batch_first=True,
                    dropout=0.1, activation="relu",
                )

            self.shared = _nn.TransformerEncoder(
                _make_layer(), base["shared_layers"])
            self.experts = _nn.ModuleList([
                _nn.TransformerEncoder(_make_layer(), base["expert_layers"])
                for _ in range(n_exp)
            ])
            self.gate = _nn.Linear(d, n_exp)
            self.head = _nn.Linear(d, V)

        def forward(self, token_ids, adjacency=None):
            """
            Args:
                token_ids: LongTensor (1, L)
                adjacency: 可选 FloatTensor (L, L) 加性注意力偏置
            Returns:
                dict: logits (1,L,V) / pooled (d,) / gate_probs (E,) / experts_used
            """
            L = token_ids.size(1)
            device = token_ids.device
            x = self.embed(token_ids)
            positions = torch.arange(L, device=device).clamp(
                max=self.cfg["max_len"] - 1)
            x = x + self.pos(positions).unsqueeze(0)

            pad_mask = (token_ids == PAD)
            # 全 padding 保护（至少有 BOS，不会触发，防御）
            if pad_mask.all():
                pad_mask = None

            x = self.shared(x, src_key_padding_mask=pad_mask)
            pooled = x.mean(dim=1)  # (1, d)
            gate_logits = self.gate(pooled)  # (1, E)
            gate_probs = torch.softmax(gate_logits, dim=-1)[0]  # (E,)

            k = self.top_k
            topv, topi = torch.topk(gate_probs, k)

            # 专家层统一用加性 mask（合并邻接偏置 + PAD 列 -inf），
            # 避免 float mask 与 bool src_key_padding_mask 混用的类型告警
            expert_mask = adjacency
            if pad_mask is not None:
                pad_add = torch.zeros(L, device=device)
                pad_add[pad_mask[0]] = float("-inf")
                pad_bias = pad_add.unsqueeze(0).expand(L, L).contiguous()
                expert_mask = pad_bias if expert_mask is None else expert_mask + pad_bias

            out = torch.zeros_like(x)
            experts_used = []
            for rank in range(k):
                eidx = int(topi[rank].item())
                w = float(topv[rank].item())
                ye = self.experts[eidx](x, mask=expert_mask)
                out = out + w * ye
                experts_used.append((eidx, w))

            logits = self.head(out)  # (1, L, V)
            pooled_out = out.mean(dim=1)[0]  # (d,)
            return {
                "logits": logits,
                "pooled": pooled_out,
                "gate_probs": gate_probs.detach().cpu().tolist(),
                "experts_used": experts_used,
            }

        def param_count(self) -> int:
            return sum(p.numel() for p in self.parameters())

else:  # 无 torch：占位，禁止实例化
    class EndogenousNeuralNetwork:  # type: ignore
        def __init__(self, *a, **k):
            raise RuntimeError("torch 不可用，EndogenousNeuralNetwork 无法实例化")


# ============================================================
# ENN 管理器（支撑组件外壳：无 torch 可实例化，无缝降级）
# ============================================================
class ENNManager:
    """
    内源神经网络管理器（右脑支撑组件，非五槽位引擎）。

    - 无参构造友好：ENNManager(scale="G0")，scale 可注入便于测试（tiny）；
    - 无 torch / 初始化失败：self.nn=None，note 显式，reason() 返回降级 dict；
    - reason() 永不抛异常出边界；
    - N1 仅前向（路由/嵌入/形状），N3 接蒸馏训练，N5 接 CoT 生成。
    """

    def __init__(self, scale: Optional[str] = None,
                 weight_path: Optional[str] = None):
        env_scale = os.environ.get("ELR_ENN_SCALE", "").strip()
        self.scale = scale or env_scale or "G0"
        self.weight_path = weight_path  # N3 权重持久化占位
        self.nn = None
        self.note = "lazy_not_loaded"
        self._loaded = False  # 懒加载：首次 reason/is_ready 才构建网络
        self.domain_usage: Dict[str, int] = {d: 0 for d in DOMAINS}
        self.turn_count = 0
        # 注意：不在 __init__ 构建网络（G0 ~105M 参数 fp32≈420MB），
        # 避免右脑挂载/批量测试时承担初始化成本；真正推理时才分配。

    def _ensure_loaded(self) -> bool:
        """懒加载：首次调用时构建网络（幂等）。"""
        if not self._loaded:
            self._loaded = True
            self._load()
        return self.nn is not None

    def _load(self) -> None:
        if not HAS_TORCH:
            self.note = "torch_unavailable"
            return
        try:
            self.nn = EndogenousNeuralNetwork(scale=self.scale)
            self.nn.eval()
            self.note = "loaded"
        except Exception as e:
            self.nn = None
            self.note = "init_failed:{0}".format(type(e).__name__)

    def is_ready(self) -> bool:
        return self._ensure_loaded()

    def get_scale(self) -> str:
        return self.scale

    def rebuild(self, scale: str) -> None:
        """重建 ENN（改变 scale）。用于 load_weights scale 不匹配时切换。"""
        self.scale = scale
        self.nn = None
        self.note = "rebuild_pending"
        self._loaded = False
        self._ensure_loaded()

    def hidden_size(self) -> int:
        """返回当前 ENN 的 hidden dim（未加载时返回 tiny 的 d_model）。"""
        cfg = SCALE_CONFIGS.get(self.scale) or SCALE_CONFIGS["tiny"]
        return cfg["d_model"]

    def status(self) -> Dict[str, Any]:
        return {
            "ready": self.nn is not None,  # 不触发懒加载
            "note": self.note,
            "scale": self.scale,
            "has_torch": HAS_TORCH,
            "param_count": (self.nn.param_count() if self.nn is not None else 0),
            "turn_count": self.turn_count,
            "domain_usage": dict(self.domain_usage),
        }

    @staticmethod
    def _rule_formal(rule: Any) -> Optional[str]:
        if isinstance(rule, dict):
            return rule.get("formal_expression") or rule.get("formal_expr")
        return getattr(rule, "formal_expression", None)

    def reason(self, query: str,
               rules: Optional[List[Any]] = None,
               edges: Optional[List[Tuple[int, int]]] = None,
               domain: Optional[str] = None,
               max_len: Optional[int] = None) -> Dict[str, Any]:
        """
        内源神经前向推理（N1 骨架：路由 + 嵌入 + 形状，不生成文本）。

        Args:
            query: 查询文本
            rules: 相关规则列表（dict 含 formal_expression 或 Rule 对象）
            edges: 规则邻接边 [(规则索引i, 规则索引j), ...]
            domain: 域提示（英文 math/physics/... 或中文 数学/物理/...）
            max_len: 序列截断长度
        Returns:
            dict: ok/note/domain_routed/gate_probs/experts_used/embedding_dim/...
        """
        if not self._ensure_loaded():
            return {"ok": False, "note": self.note, "ready": False}
        if not (query or "").strip():
            return {"ok": False, "note": "empty_query", "ready": True}
        try:
            V = self.nn.cfg["vocab_size"]
            tok = SymbolicTokenizer(V)
            dom = SymbolicTokenizer._normalize_domain(domain)
            cap = max_len or self.nn.cfg["max_len"]

            # 拼接：[域token] BOS <query body> [SEP <rule body>]* EOS
            ids: List[int] = []
            if dom is not None:
                ids.append(DOMAIN_TOKENS[dom])
            ids.append(BOS)
            ids.extend(tok.encode_body(query))

            rule_spans: List[Tuple[int, int]] = []
            rule_count = 0
            for rule in (rules or []):
                formal = self._rule_formal(rule)
                if not formal:
                    continue
                start = len(ids)
                ids.append(SEP)
                ids.extend(tok.encode_body(formal))
                rule_spans.append((start, len(ids)))
                rule_count += 1

            ids.append(EOS)
            if len(ids) > cap:
                ids = ids[:cap - 1] + [EOS]
            seq_len = len(ids)

            tids = torch.tensor([ids], dtype=torch.long)
            adj = None
            edge_count = 0
            if edges and rule_spans:
                edge_count = len(edges)
                bias = build_adjacency_bias(
                    rule_spans, edges, seq_len, bias_value=2.0)
                adj = torch.tensor(bias, dtype=torch.float32)

            with torch.no_grad():
                res = self.nn(tids, adjacency=adj)

            gate_probs = res["gate_probs"]
            routed_idx = max(range(len(gate_probs)),
                             key=lambda i: gate_probs[i])
            routed = DOMAINS[routed_idx] if routed_idx < len(DOMAINS) else "logic"
            self.domain_usage[routed] = self.domain_usage.get(routed, 0) + 1
            self.turn_count += 1

            return {
                "ok": True,
                "note": "ok",
                "ready": True,
                "scale": self.scale,
                "tokens": seq_len,
                "domain_routed": routed,
                "domain_hint": dom,
                "gate_probs": [round(float(p), 4) for p in gate_probs],
                "experts_used": [(DOMAINS[i] if i < len(DOMAINS) else str(i),
                                  round(float(w), 4))
                                 for i, w in res["experts_used"]],
                "embedding_dim": int(res["pooled"].shape[0]),
                "logits_dim": int(res["logits"].shape[-1]),
                "rules_used": rule_count,
                "edges_used": edge_count,
                "adjacency_applied": adj is not None,
            }
        except Exception as e:
            return {
                "ok": False,
                "note": "forward_failed:{0}:{1}".format(type(e).__name__, e),
                "ready": True,
            }

    # ----------------------------------------------------------
    # P0-1: 神经 CoT autoregressive 生成（greedy decoding）
    # ----------------------------------------------------------
    def generate(self, query: str,
                 domain: Optional[str] = None,
                 max_new_tokens: int = 64,
                 temperature: float = 1.0,
                 eos_on: bool = True) -> Dict[str, Any]:
        """
        神经独立 CoT 推理：ENN autoregressive greedy decoding，
        从零开始逐 token 生成序列直到 EOS 或 max_new_tokens。

        与 reason() 的区别：reason 是编码-池化（predict next token 语义），
        generate 是自回归循环（真正让 ENN "说话"）。

        Args:
            query: 输入 query 文本
            domain: 域提示（自动映射 DOMAIN_TOKENS 注入）
            max_new_tokens: 最多生成 token 数（不含 BOS/EOS）
            temperature: 采样温度（1.0=greedy 等价；<1 更保守；>1 更随机）
            eos_on: 是否 EOS 早停
        Returns:
            dict: ok / note / tokens / generated_ids / generated_text /
                  eos_hit / gate_probs / experts_used / domain_routed
        """
        if not self._ensure_loaded():
            return {"ok": False, "note": self.note, "ready": False}
        if not (query or "").strip():
            return {"ok": False, "note": "empty_query", "ready": True}

        try:
            V = self.nn.cfg["vocab_size"]
            tok = SymbolicTokenizer(V)
            dom = SymbolicTokenizer._normalize_domain(domain)
            cap = self.nn.cfg["max_len"]

            # 起始序列：[域token?] BOS <query body>
            ids: List[int] = []
            if dom is not None:
                ids.append(DOMAIN_TOKENS[dom])
            ids.append(BOS)
            ids.extend(tok.encode_body(query))

            generated: List[int] = []
            gate_probs_final: Optional[List[float]] = None
            experts_used_final: Optional[List[Tuple[int, float]]] = None
            eos_hit = False

            with torch.no_grad():
                for _ in range(max_new_tokens):
                    # 截断保护
                    cur_ids = ids[-cap:]
                    tids = torch.tensor([cur_ids], dtype=torch.long)

                    res = self.nn(tids)
                    gate_probs_final = res["gate_probs"]
                    experts_used_final = res["experts_used"]

                    last_logits = res["logits"][0, -1, :]  # (V,)

                    if temperature != 1.0 and temperature > 0:
                        last_logits = last_logits / temperature

                    next_id = int(torch.argmax(last_logits).item())

                    if eos_on and next_id == EOS:
                        eos_hit = True
                        break

                    # 不要重复 BOS/PAD 做无意义输出
                    if next_id in (BOS, PAD):
                        break

                    generated.append(next_id)
                    ids.append(next_id)

            # 域路由
            if gate_probs_final:
                routed_idx = max(range(len(gate_probs_final)),
                                 key=lambda i: gate_probs_final[i])
                routed = DOMAINS[routed_idx] if routed_idx < len(DOMAINS) else "logic"
            else:
                routed = "logic"

            self.domain_usage[routed] = self.domain_usage.get(routed, 0) + 1
            self.turn_count += 1

            # 解码为文本（符号 token 名 或 哈希桶占位）
            text = self.decode_text(generated)

            return {
                "ok": True,
                "note": "ok",
                "ready": True,
                "scale": self.scale,
                "tokens_in": len(ids) - len(generated),
                "tokens_out": len(generated),
                "generated_ids": generated,
                "generated_text": text,
                "eos_hit": eos_hit,
                "domain_routed": routed,
                "gate_probs": [round(float(p), 4)
                               for p in (gate_probs_final or [])],
                "experts_used": [
                    (DOMAINS[i] if isinstance(i, int) and i < len(DOMAINS)
                     else str(i), round(float(w), 4))
                    for i, w in (experts_used_final or [])
                ],
                "embedding_dim": int(res["pooled"].shape[0]) if 'res' in dir() else 0,
            }
        except Exception as e:
            return {
                "ok": False,
                "note": "generate_failed:{0}:{1}".format(type(e).__name__, e),
                "ready": True,
            }

    def decode_text(self, token_ids: List[int]) -> str:
        """
        token id 序列 → 可读文本（符号 token 名 + 哈希桶占位）。
        无 torch 依赖（纯 Python），供外部消费 generated_ids。
        """
        if self.nn is None:
            V = RESERVED_END + 8
        else:
            V = self.nn.cfg.get("vocab_size", RESERVED_END + 8)
        tok = SymbolicTokenizer(V)
        return " ".join(tok.decode(token_ids))


# ============================================================
# 全局工厂（懒单例，与其他支撑组件同模式）
# ============================================================
_GLOBAL_ENN: Optional[ENNManager] = None


def get_global_enn(scale: Optional[str] = None) -> Optional[ENNManager]:
    """获取全局 ENN 管理器（懒初始化）；torch 不可用时返回 None 友好实例。"""
    global _GLOBAL_ENN
    if _GLOBAL_ENN is None:
        _GLOBAL_ENN = ENNManager(scale=scale)
    return _GLOBAL_ENN


# ============================================================
# 自测段（N1 骨架验证，tiny 规模，不污染 data 目录）
# ============================================================
if __name__ == "__main__":
    import sys
    project_root = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", ".."))
    sys.path.insert(0, project_root)

    print("=" * 60)
    print("ENN N1 骨架自测（tiny 规模）")
    print("=" * 60)
    print("HAS_TORCH =", HAS_TORCH)

    if not HAS_TORCH:
        mgr = ENNManager(scale="tiny")
        print("降级状态:", mgr.status())
        r = mgr.reason("测试")
        print("无 torch reason 降级:", r)
        sys.exit(0)

    # Tokenizer 验证
    tok = SymbolicTokenizer(vocab_size=2000)
    ids = tok.encode("prop(semword_加, semop_add)", domain="logic")
    toks = tok.decode(ids)
    print("encode prop(...):", ids[:12], "...")
    print("decode 前几个 token:", toks[:8])
    assert toks[1] == "<bos>"
    assert "<prop>" in toks and "(" in toks and ")" in toks
    # 确定性
    assert tok.encode("加法交换律") == tok.encode("加法交换律"), "编码必须确定性"

    # 网络规模
    net = EndogenousNeuralNetwork(scale="tiny")
    print("tiny 参数数:", net.param_count())
    assert net.param_count() < 2_000_000, "tiny 应 <2M 参数"

    # Manager 推理
    mgr = ENNManager(scale="tiny")
    print("状态:", mgr.status())
    assert mgr.is_ready()

    rules = [
        {"formal_expression": "op(a, b, c, '+')"},
        {"formal_expression": "eq(c, a_plus_b)"},
        {"formal_expression": "imp(gt(x, 0), positive(x))"},
    ]
    edges = [(0, 1), (1, 2)]
    r = mgr.reason("为什么加法满足交换律？请给出因果推理。",
                   rules=rules, edges=edges, domain="math")
    print("reason 结果:")
    for k, v in r.items():
        print("  ", k, "=", v)
    assert r["ok"] is True
    assert r["domain_routed"] in DOMAINS
    assert len(r["gate_probs"]) == 5
    assert abs(sum(r["gate_probs"]) - 1.0) < 0.01, "门控概率和应为 1"
    assert len(r["experts_used"]) == 2, "top_k=2 应激活 2 专家"
    assert r["rules_used"] == 3
    assert r["edges_used"] == 2
    assert r["adjacency_applied"] is True
    assert r["embedding_dim"] == 64

    # 空查询 / 无 torch 降级路径
    r_empty = mgr.reason("   ")
    assert r_empty["ok"] is False and r_empty["note"] == "empty_query"

    # 中文域提示
    r_zh = mgr.reason("物体下落的因果分析", domain="物理")
    assert r_zh["ok"] is True and r_zh["domain_hint"] == "physics"

    print()
    print("=" * 60)
    print("[OK] ENN N1 骨架自测全部通过")
    print("=" * 60)
