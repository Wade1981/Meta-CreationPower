"""ELR 自训语言模型包：不依赖任何第三方预训练权重，语料 → 词表 → 小模型 → 对话。

模块：
    corpus    语料采集与清洗
    tokenizer 字级词表
    model     小型 decoder-only Transformer
    trainer   next-token 训练与权重存取
    engine    推理与对话兜底
"""

from .tokenizer import CharTokenizer
from .model import TinyGPT

__all__ = ["CharTokenizer", "TinyGPT", "LocalDialogueEngine"]


def __getattr__(name: str):
    """延迟导入推理引擎，避免 `python -m` 时提前加载 trainer 造成重复导入告警。"""
    if name == "LocalDialogueEngine":
        from .engine import LocalDialogueEngine
        return LocalDialogueEngine
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
