Write-Host "============================================"
Write-Host "ELR-SELLM Python 3.9 统一环境启动脚本"
Write-Host "模型栈: Qwen2-0.5B-Instruct + LoRA(r=8, alpha=32)"
Write-Host "============================================"
Write-Host ""

$pythonPath = "D:\Python39"
$env:PATH = "$pythonPath;$pythonPath\Scripts;$env:PATH"
Set-Location $PSScriptRoot

Write-Host "Python路径: $pythonPath"
python --version
Write-Host ""

Write-Host "启动 ELR-SELLM（开发版入口）..."
python start_elr_sellm_enhanced_dev.py
