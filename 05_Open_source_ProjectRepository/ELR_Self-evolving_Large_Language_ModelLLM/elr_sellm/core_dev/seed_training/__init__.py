# -*- coding: utf-8 -*-
"""
ELR-SELLM Phase E.1 离线育种管线（开发期资产，不进右脑运行主链路）

模块：
  - seed_config       种子结构配置（育种侧/端侧唯一架构事实源）
  - seed_model        Decoder-only 因果 GQA 种子 Transformer + LoRA 注入
  - tokenizer_builder 字级+BPE 中文词表构建器（纯标准库）

作者：清源（硅基代码工程师）· EL-CSCC-TEAM-ELRTEST-001 · 2026-09-05
"""
