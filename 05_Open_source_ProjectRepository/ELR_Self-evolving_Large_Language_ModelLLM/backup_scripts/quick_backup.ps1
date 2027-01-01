# ELR-SELLM 快速备份脚本（简化版）
# 功能: 快速备份核心文件，保持原目录结构

$SourceDir = Split-Path $PSScriptRoot -Parent
$BackupDir = Join-Path $SourceDir "backup\quick_backup_$(Get-Date -Format 'yyyyMMdd_HHmmss')"

Write-Host "开始备份 ELR-SELLM 核心代码..." -ForegroundColor Cyan

# 创建目录结构
New-Item -ItemType Directory -Force -Path "$BackupDir\elr_sellm\core" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\elr_sellm\infra" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\elr_sellm\services" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\model" | Out-Null

# 备份核心模块（直接复制文件，不复制目录本身）
if (Test-Path "$SourceDir\elr_sellm\core") {
    Copy-Item "$SourceDir\elr_sellm\core\*" -Destination "$BackupDir\elr_sellm\core\" -Force -Recurse
    Write-Host "  [OK] elr_sellm/core/" -ForegroundColor Green
}

# 备份基础设施
if (Test-Path "$SourceDir\elr_sellm\infra") {
    Copy-Item "$SourceDir\elr_sellm\infra\*" -Destination "$BackupDir\elr_sellm\infra\" -Force -Recurse
    Write-Host "  [OK] elr_sellm/infra/" -ForegroundColor Green
}

# 备份服务模块
if (Test-Path "$SourceDir\elr_sellm\services") {
    Copy-Item "$SourceDir\elr_sellm\services\*" -Destination "$BackupDir\elr_sellm\services\" -Force -Recurse
    Write-Host "  [OK] elr_sellm/services/" -ForegroundColor Green
}

# 备份模型模块
if (Test-Path "$SourceDir\model") {
    Copy-Item "$SourceDir\model\*" -Destination "$BackupDir\model\" -Force -Recurse
    Write-Host "  [OK] model/" -ForegroundColor Green
}

# 备份启动文件
if (Test-Path "$SourceDir\start_elr_sellm_enhanced.py") {
    Copy-Item "$SourceDir\start_elr_sellm_enhanced.py" -Destination "$BackupDir\" -Force
    Write-Host "  [OK] start_elr_sellm_enhanced.py" -ForegroundColor Green
}

Write-Host ""
Write-Host "备份完成！位置: $BackupDir" -ForegroundColor Green
Write-Host "总文件数: $(Get-ChildItem $BackupDir -Recurse -File | Measure-Object).Count" -ForegroundColor Cyan
