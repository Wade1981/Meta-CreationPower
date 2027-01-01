# ELR-SELLM 镜像源问题分析

## 问题描述

API服务中的模型加载无法使用镜像源。

### 问题分析

1. **环境变量设置时机问题**
   - HF_ENDPOINT在API启动时和load方法中被设置
   - 但transformers库在某些情况下会忽略HF_ENDPOINT
   - 特别是在异步线程中，环境变量可能未被正确传递

2. **线程隔离问题**
   - API的模型加载在单独线程中执行
   - 该线程可能未继承父进程的环境变量
   - transformers库缓存了原始配置

### 测试结果

- ✅ ModelScope 网站可访问
- ✅ HF Mirror 网站可访问
- ✅ 直接Python脚本可使用HF Mirror（test_hf_mirror.py成功）
- ❌ API服务中镜像配置未生效

## 解决方案

### 方案1：使用ModelScope（推荐）

ModelScope已验证可正常工作，修改API和模型代码优先使用ModelScope。

```python
# 在model.py中，优先使用ModelScope
if self.mirror_config and self.mirror_config.get("source") == "modelscope":
    # 使用ModelScope下载
```

### 方案2：使用预下载的模型

如果网络不稳定，建议：
1. 预先下载模型到本地
2. 使用本地模型路径加载

### 方案3：修改启动命令

在启动API前，设置系统环境变量：

```powershell
# PowerShell
$env:HF_ENDPOINT="https://hf-mirror.com"
python -m uvicorn api.main:app --host 0.0.0.0 --port 8085
```

## 当前状态

- ✅ bitsandbytes已安装
- ✅ torch已升级到2.8.0
- ✅ 所有依赖已安装
- ✅ ModelScope支持已添加
- ⏳ API镜像源问题待解决

## 下一步

建议使用ModelScope作为主要镜像源，因为：
1. 已验证可访问
2. 国内速度更快
3. 模型覆盖完整

需要进一步测试ModelScope在API中的实际效果。
