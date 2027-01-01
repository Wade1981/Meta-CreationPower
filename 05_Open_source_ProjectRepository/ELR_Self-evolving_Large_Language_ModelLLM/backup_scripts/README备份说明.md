# ELR-SELLM 备份脚本使用说明

## 📁 备份文件位置

所有备份脚本已创建在以下目录：
```
d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\backup_scripts\
```

## 🚀 如何使用备份脚本

### 方法1: 完整备份（推荐）

1. 打开文件资源管理器
2. 导航到 `d:\ELR\ELR_Self-evolving_Large_Language_ModelLLM\backup_scripts\`
3. 右键点击 `backup_elr_sellm_core.ps1`
4. 选择 "使用 PowerShell 运行"
5. 等待备份完成

### 方法2: 快速备份

1. 右键点击 `quick_backup.ps1`
2. 选择 "使用 PowerShell 运行"
3. 等待完成（约10秒）

### 方法3: 恢复备份

1. 右键点击 `restore_backup.ps1`
2. 选择 "使用 PowerShell 运行"
3. 按提示输入备份目录路径
4. 等待恢复完成

## 📊 备份内容（保持原目录结构）

### 完整备份 (backup_elr_sellm_core.ps1) 包含：

备份目录结构与源代码完全一致：

```
backup_YYYY-MM-DD_HH-MM-SS\
├── elr_sellm/
│   ├── core/              ← 核心模块（左右脑、Token等）
│   ├── infra/             ← 基础设施（知识库、知识图谱）
│   └── services/          ← 服务模块
├── model/                 ← 模型模块（神经网络、Transformer）
├── silicon_partner/        ← 硅基伙伴模块
│   ├── core/
│   ├── services/
│   └── apps/
├── iteration/             ← 迭代模块
├── training/               ← 训练模块
├── database/               ← 数据库模块
├── config/                ← 配置模块
├── adapter/               ← 适配器模块
├── api/                   ← API模块
├── start_elr_sellm_enhanced.py  ← 启动文件
├── start_elr_sellm.py
├── start.py
└── backup_manifest.txt    ← 备份清单
```

### 快速备份 (quick_backup.ps1) 包含：

```
quick_backup_YYYYMMDD_HHMMSS\
├── elr_sellm/
│   ├── core/              ← 核心模块
│   ├── infra/             ← 基础设施
│   └── services/          ← 服务模块
├── model/                 ← 模型模块
├── start_elr_sellm_enhanced.py  ← 启动文件
```

## ⚠️ 重要提示

1. **备份前**：
   - 确保系统未运行
   - 关闭所有相关文件

2. **恢复前**：
   - 当前版本会自动备份到 `backup/restore_backup_YYYYMMDD_HHMMSS/`
   - 可以随时回滚

3. **备份位置**：
   - 默认备份到 `backup/backup_YYYY-MM-DD_HH-MM-SS/`
   - 每次完整备份创建新目录

## 🔄 恢复流程

```
1. 运行 restore_backup.ps1
2. 输入备份目录（如：backup\backup_2026-05-30_10-30-00）
3. 确认恢复
4. 等待完成
5. 测试系统
```

## 📝 备份清单

每次备份完成后，会在备份目录生成 `backup_manifest.txt`，包含：
- 备份时间
- 备份文件列表
- 文件统计信息

## 🆘 故障排除

**问题: 无法运行 .ps1 文件**
- 右键文件 → 属性 → 解除锁定
- 或使用 PowerShell 命令：`Set-ExecutionPolicy -ExecutionPolicy RemoteSigned`

**问题: 备份失败**
- 检查源目录是否存在
- 检查磁盘空间是否充足
- 检查文件是否被其他程序占用

**问题: 恢复失败**
- 检查备份目录路径是否正确
- 检查备份文件是否完整
- 查看恢复日志获取详细错误信息

## 📞 技术支持

如有问题，请检查：
1. PowerShell 版本（建议 5.1+）
2. 磁盘空间（建议至少 1GB 可用空间）
3. 文件权限

## 🔍 备份的核心模块说明

| 目录 | 说明 | 核心文件数 |
|------|------|-----------|
| elr_sellm/core/ | 左右脑、Token、记忆系统等核心模块 | 25+ |
| elr_sellm/infra/ | 知识库、知识图谱等基础设施 | 5+ |
| elr_sellm/services/ | 服务模块 | 5+ |
| model/ | 神经网络、Transformer等模型模块 | 7+ |
| silicon_partner/ | 硅基伙伴模块 | 10+ |
| iteration/ | 迭代优化模块 | 5+ |
| training/ | 训练模块 | 5+ |

**总计**: 约 60+ 个核心源代码文件
