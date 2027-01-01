# ELR-SELLM 文档索引

## 概述

本文档目录包含了 ELR-SELLM 项目的所有文档。

## 快速开始

### 快速上手
- [CLI使用指南](CLI使用指南.md) - 快速学习命令行工具的使用方法
- [原生+高级协同方案](原生高级协同方案.md) - 了解如何同时使用原生和高级模式，智能选择最优
- [原生模式指南](NATIVE_MODE_GUIDE.md) - 了解如何使用纯Python的原生模式，无需外部AI依赖
- [修复与更新总结](FINAL_SUMMARY.md) - 查看最近的修复和更新内容
- [镜像源修复总结](MIRROR_FIX_SUMMARY.md) - 了解镜像源的修复方案

### 快速参考
- [API文档](API文档.md) - 完整的API接口文档
- [CLI使用说明](CLI使用说明.md) - 命令行工具使用指南
- [部署指南](部署指南.md) - 完整的部署说明

## 文档分类

### 核心功能
| 文档 | 说明 |
|------|------|
| [NATIVE_MODE_GUIDE.md](NATIVE_MODE_GUIDE.md) | 原生模式使用指南 |
| [FINAL_SUMMARY.md](FINAL_SUMMARY.md) | 修复与更新总结 |
| [API文档.md](API文档.md) | API接口文档 |
| [CLI使用说明.md](CLI使用说明.md) | 命令行工具说明 |

### 问题与修复
| 文档 | 说明 |
|------|------|
| [MIRROR_FIX_SUMMARY.md](MIRROR_FIX_SUMMARY.md) | 镜像源修复总结 |
| [MIRROR_ISSUE_ANALYSIS.md](MIRROR_ISSUE_ANALYSIS.md) | 镜像源问题分析 |
| [STATUS_REPORT.md](STATUS_REPORT.md) | 模型加载问题状态报告 |

### 部署与配置
| 文档 | 说明 |
|------|------|
| [部署指南.md](部署指南.md) | 完整部署说明 |
| [技术架构设计.md](技术架构设计.md) | 系统架构设计 |
| [安全与隐私设计.md](安全与隐私设计.md) | 安全设计说明 |
| [碳硅协同设计.md](碳硅协同设计.md) | 碳硅协同开发模式 |
| [ELR-SELLM部署报告.md](ELR-SELLM部署报告.md) | 部署报告 |
| [ELR-SELLM容器部署状态报告.md](ELR-SELLM容器部署状态报告.md) | 容器部署状态 |
| [ELR容器部署指南.md](ELR容器部署指南.md) | 容器部署指南 |

### 迭代与优化
| 文档 | 说明 |
|------|------|
| [开发迭代方案.md](开发迭代方案.md) | 迭代开发计划 |
| [项目状态评估报告.md](项目状态评估报告.md) | 项目状态报告 |
| [iterations/phase1-基础架构搭建-20260519.md](iterations/phase1-基础架构搭建-20260519.md) | 第一阶段迭代报告 |
| [iterations/phase2-核心功能实现-20260519.md](iterations/phase2-核心功能实现-20260519.md) | 第二阶段迭代报告 |
| [iterations/phase3-自迭代机制-20260519.md](iterations/phase3-自迭代机制-20260519.md) | 第三阶段迭代报告 |

## 两种运行模式

### 原生模式 (Native Mode)
- 纯Python实现
- 无需外部AI依赖
- 完全离线运行
- 适合开发和原型阶段

### 高级模式 (Advanced Mode)
- 使用HuggingFace生态
- 高性能模型
- 需要外部依赖
- 适合生产环境

详细说明请参考：[NATIVE_MODE_GUIDE.md](NATIVE_MODE_GUIDE.md)

## 常见问题

### Q: 如何选择运行模式？
A:
- **开发阶段** - 使用原生模式，无需配置外部依赖
- **生产环境** - 使用高级模式，获得更好的性能
- **离线环境** - 必须使用原生模式

### Q: 模型加载很慢怎么办？
A:
- 首次加载会比较慢（模型下载）
- 使用HF镜像源加速下载
- 后续加载会使用本地缓存

### Q: 如何获取帮助？
A:
- 查看本文档目录下的相关文档
- 检查项目根目录的测试脚本
- 参考 [API文档.md](API文档.md) 了解API用法

## 文件结构

```
docs/
├── API文档.md
├── CLI使用说明.md
├── ELR-SELLM容器部署状态报告.md
├── ELR-SELLM部署报告.md
├── ELR容器部署指南.md
├── FINAL_SUMMARY.md
├── MIRROR_FIX_SUMMARY.md
├── MIRROR_ISSUE_ANALYSIS.md
├── NATIVE_MODE_GUIDE.md
├── README.md
├── STATUS_REPORT.md
├── CLI状态.md
├── 使用说明.md
├── 原生高级协同方案.md
├── 安全与隐私设计.md
├── 开发迭代方案.md
├── 技术架构设计.md
├── 碳硅协同设计.md
├── 部署指南.md
├── 项目状态评估报告.md
└── iterations/
    ├── phase1-基础架构搭建-20260519.md
    ├── phase2-核心功能实现-20260519.md
    └── phase3-自迭代机制-20260519.md
```

## 更新历史

| 日期 | 变更 |
|------|------|
| 2026-05-21 | 添加原生+高级协同模式，完善混合路由器 |
| 2026-05-21 | 文档整理到独立目录，添加原生模式支持 |
| 2026-05-19 | 初始文档创建 |
