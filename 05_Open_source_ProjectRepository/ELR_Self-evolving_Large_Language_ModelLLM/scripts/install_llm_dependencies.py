#!/usr/bin/env python3
"""
ELR-SELLM LLM依赖安装脚本

自动安装神经网络深度推理所需的依赖
"""

import subprocess
import sys
import os


def run_command(command, description):
    """运行命令并显示进度"""
    print(f"\n{'='*60}")
    print(f"{description}")
    print(f"{'='*60}")
    print(f"执行: {command}\n")
    
    result = subprocess.run(
        command,
        shell=True,
        capture_output=True,
        text=True
    )
    
    if result.returncode == 0:
        print(f"✅ {description} - 成功!")
        if result.stdout:
            print(result.stdout[:500])  # 显示前500字符
        return True
    else:
        print(f"❌ {description} - 失败!")
        if result.stderr:
            print(f"错误: {result.stderr[:500]}")
        return False


def check_python_version():
    """检查Python版本"""
    version = sys.version_info
    print(f"Python版本: {version.major}.{version.minor}.{version.micro}")
    
    if version.major < 3 or (version.major == 3 and version.minor < 8):
        print("❌ 需要Python 3.8或更高版本")
        return False
    
    print("✅ Python版本符合要求")
    return True


def check_existing_packages():
    """检查已安装的包"""
    print(f"\n{'='*60}")
    print("检查已安装的包")
    print(f"{'='*60}")
    
    packages = ['torch', 'transformers', 'bitsandbytes', 'optimum', 'accelerate']
    
    for package in packages:
        try:
            module = __import__(package.replace('-', '_'))
            version = getattr(module, '__version__', 'unknown')
            print(f"  ✅ {package}: {version}")
        except ImportError:
            print(f"  ❌ {package}: 未安装")


def install_dependencies():
    """安装所有依赖"""
    print(f"\n{'='*60}")
    print("开始安装依赖")
    print(f"{'='*60}")
    
    commands = [
        ("pip install --upgrade pip", "升级pip"),
        
        # PyTorch CPU版本
        ("pip install torch==2.0.1 torchvision==0.15.2 torchaudio==2.0.2 --index-url https://download.pytorch.org/whl/cpu", 
         "安装PyTorch CPU版本"),
        
        # 核心依赖
        ("pip install transformers>=4.30.0", "安装Transformers"),
        ("pip install accelerate>=0.20.0", "安装Accelerate"),
        ("pip install bitsandbytes>=0.41.0", "安装Bitsandbytes量化工具"),
        ("pip install optimum>=1.14.0", "安装Optimum优化库"),
        
        # 其他依赖
        ("pip install scipy>=1.10.0 scikit-learn>=1.2.0 pandas>=2.0.0", 
         "安装数据分析依赖"),
        ("pip install psutil", "安装系统监控工具"),
    ]
    
    failed = []
    
    for command, description in commands:
        if not run_command(command, description):
            failed.append(description)
    
    return failed


def create_env_file():
    """创建环境变量配置文件"""
    env_content = """# ELR-SELLM LLM配置

# HuggingFace镜像（解决访问问题）
HF_ENDPOINT=https://hf-mirror.com

# 模型配置
MODEL_PATH=./models/deepseek-moe-16b-int4
DEVICE=cpu
QUANTIZATION=4bit

# 推理配置
MAX_LENGTH=512
TEMPERATURE=0.7
TOP_P=0.9

# 置信度阈值（低于此值触发学习）
CONFIDENCE_THRESHOLD=0.7
"""
    
    env_file = ".env.llm"
    with open(env_file, 'w', encoding='utf-8') as f:
        f.write(env_content)
    
    print(f"\n✅ 已创建配置文件: {env_file}")


def download_model_guide():
    """下载模型指南"""
    guide = """
{'='*60}
模型下载指南
{'='*60}

安装完成后，请按以下步骤下载模型：

{'='*60}
方法1: 使用HuggingFace镜像（推荐）
{'='*60}

# 设置镜像环境变量
set HF_ENDPOINT=https://hf-mirror.com

# 在Windows PowerShell中：
$env:HF_ENDPOINT="https://hf-mirror.com"

# 下载模型
git lfs install
git clone https://hf-mirror.com/deepseek-ai/deepseek-moe-16b-int4

{'='*60}
方法2: 使用ModelScope
{'='*60}

pip install modelscope

python -c "
from modelscope.hub.snapshot_download import snapshot_download
snapshot_download('deepseek-ai/deepseek-moe-16b-int4', cache_dir='./models')
"

{'='*60}
方法3: 使用更小的模型（内存有限时）
{'='*60}

如果8GB内存不够，可以使用更小的模型：

# Qwen-1.8B-INT4 (~2GB内存)
git clone https://huggingface.co/Qwen/Qwen-1_8B-Chat-Int4

# Phi-2-INT4 (~1.5GB内存)
git clone https://huggingface.co/microsoft/phi-2

{'='*60}
验证模型加载
{'='*60}

python -c "
from elr_sellm.core.llm_engine import create_llm_engine
engine = create_llm_engine()
result = engine.load_model('你的模型路径')
print(result)
"
"""
    
    print(guide)
    
    # 保存到文件
    guide_file = "MODEL_DOWNLOAD_GUIDE.txt"
    with open(guide_file, 'w', encoding='utf-8') as f:
        f.write(guide)
    
    print(f"\n✅ 指南已保存到: {guide_file}")


def test_installation():
    """测试安装"""
    print(f"\n{'='*60}")
    print("测试安装")
    print(f"{'='*60}")
    
    try:
        import torch
        print(f"  ✅ PyTorch: {torch.__version__}")
        print(f"     设备: {'CUDA' if torch.cuda.is_available() else 'CPU'}")
    except ImportError as e:
        print(f"  ❌ PyTorch导入失败: {e}")
    
    try:
        import transformers
        print(f"  ✅ Transformers: {transformers.__version__}")
    except ImportError as e:
        print(f"  ❌ Transformers导入失败: {e}")
    
    try:
        import bitsandbytes
        print(f"  ✅ Bitsandbytes: 已安装")
    except ImportError as e:
        print(f"  ❌ Bitsandbytes导入失败: {e}")
    
    try:
        import optimum
        print(f"  ✅ Optimum: 已安装")
    except ImportError as e:
        print(f"  ❌ Optimum导入失败: {e}")


def main():
    """主函数"""
    print("=" * 60)
    print("ELR-SELLM LLM依赖安装脚本")
    print("=" * 60)
    print("\n本脚本将安装神经网络深度推理所需的所有依赖")
    print("预计需要10-20分钟完成安装\n")
    
    # 检查Python版本
    if not check_python_version():
        sys.exit(1)
    
    # 检查已安装的包
    check_existing_packages()
    
    # 安装依赖
    print("\n开始安装依赖...")
    failed = install_dependencies()
    
    # 测试安装
    test_installation()
    
    # 创建配置文件
    create_env_file()
    
    # 下载指南
    download_model_guide()
    
    # 总结
    print("\n" + "=" * 60)
    print("安装完成总结")
    print("=" * 60)
    
    if failed:
        print(f"❌ 以下步骤失败，需要手动处理:")
        for f in failed:
            print(f"  - {f}")
    else:
        print("✅ 所有依赖安装成功!")
    
    print("\n下一步:")
    print("1. 下载模型（参见 MODEL_DOWNLOAD_GUIDE.txt）")
    print("2. 测试模型加载")
    print("3. 在ELR-SELLM中使用神经网络推理")
    
    print("\n" + "=" * 60)
    print("安装脚本执行完成")
    print("=" * 60)


if __name__ == "__main__":
    main()
