"""自训模型命令行：体检 / 单句生成。

用法：
    python -m elr_sellm.local_lm.cli status
    python -m elr_sellm.local_lm.cli ask "涌现是什么"
"""

from __future__ import annotations

import sys

from .engine import LocalDialogueEngine


def main() -> None:
    eng = LocalDialogueEngine()
    print(f"[自训模型] {eng.status()}")
    if len(sys.argv) < 2 or sys.argv[1] != "ask":
        return
    prompt = sys.argv[2] if len(sys.argv) > 2 else "用户：你好\n回复："
    if prompt.startswith("用户：") :
        text = eng.generate(prompt)
    else:
        text = eng.reply(prompt)
    print("[生成]", text if text else "(空，需要继续训练或补充语料)")


if __name__ == "__main__":
    main()
