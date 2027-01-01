# ELR-SELLM 恢复备份脚本
# 功能: 从备份恢复核心文件，保持原目录结构

Write-Host "========================================" -ForegroundColor Yellow
Write-Host "ELR-SELLM 恢复备份脚本" -ForegroundColor Yellow
Write-Host "========================================" -ForegroundColor Yellow
Write-Host ""

$BackupDir = Read-Host "请输入备份目录路径（例如: backup\backup_2026-05-30_10-30-00）"
$SourceDir = Split-Path $PSScriptRoot -Parent

if (-not (Test-Path $BackupDir)) {
    Write-Host "错误: 备份目录不存在！" -ForegroundColor Red
    Write-Host "示例路径: $(Join-Path $SourceDir 'backup\backup_2026-05-30_10-30-00')" -ForegroundColor Yellow
    pause
    exit 1
}

Write-Host ""
Write-Host "[1/4] 备份当前版本到 restore_backup..." -ForegroundColor Cyan

# 创建恢复前备份
$RestoreBackupDir = Join-Path $SourceDir "backup\restore_backup_$(Get-Date -Format 'yyyyMMdd_HHmmss')"
New-Item -ItemType Directory -Force -Path $RestoreBackupDir | Out-Null

# 备份当前核心模块
if (Test-Path "$SourceDir\elr_sellm\core") {
    Copy-Item "$SourceDir\elr_sellm\core\*" -Destination "$RestoreBackupDir\elr_sellm\core\" -Force -Recurse
    Write-Host "  [OK] 已备份当前 elr_sellm/core/" -ForegroundColor Green
}

# 备份当前基础设施
if (Test-Path "$SourceDir\elr_sellm\infra") {
    Copy-Item "$SourceDir\elr_sellm\infra\*" -Destination "$RestoreBackupDir\elr_sellm\infra\" -Force -Recurse
    Write-Host "  [OK] 已备份当前 elr_sellm/infra/" -ForegroundColor Green
}

# 备份当前模型模块
if (Test-Path "$SourceDir\model") {
    Copy-Item "$SourceDir\model\*" -Destination "$RestoreBackupDir\model\" -Force -Recurse
    Write-Host "  [OK] 已备份当前 model/" -ForegroundColor Green
}

Write-Host ""
Write-Host "[2/4] 从备份恢复核心模块..." -ForegroundColor Cyan

# 恢复 elr_sellm/core/
if (Test-Path "$BackupDir\elr_sellm\core") {
    # 先删除当前版本的内容
    Remove-Item "$SourceDir\elr_sellm\core\*" -Recurse -Force -ErrorAction SilentlyContinue
    # 从备份恢复（复制文件内容，不复制目录本身）
    Copy-Item "$BackupDir\elr_sellm\core\*" -Destination "$SourceDir\elr_sellm\core\" -Force -Recurse
    Write-Host "  [OK] 已恢复 elr_sellm/core/" -ForegroundColor Green
} else {
    Write-Host "  [X] 备份中未找到 elr_sellm/core/" -ForegroundColor Red
}

# 恢复 elr_sellm/infra/
if (Test-Path "$BackupDir\elr_sellm\infra") {
    Remove-Item "$SourceDir\elr_sellm\infra\*" -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item "$BackupDir\elr_sellm\infra\*" -Destination "$SourceDir\elr_sellm\infra\" -Force -Recurse
    Write-Host "  [OK] 已恢复 elr_sellm/infra/" -ForegroundColor Green
} else {
    Write-Host "  [X] 备份中未找到 elr_sellm/infra/" -ForegroundColor Red
}

Write-Host ""
Write-Host "[3/4] 从备份恢复其他模块..." -ForegroundColor Cyan

# 恢复 model/
if (Test-Path "$BackupDir\model") {
    Remove-Item "$SourceDir\model\*" -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item "$BackupDir\model\*" -Destination "$SourceDir\model\" -Force -Recurse
    Write-Host "  [OK] 已恢复 model/" -ForegroundColor Green
} else {
    Write-Host "  [X] 备份中未找到 model/" -ForegroundColor Red
}

# 恢复 elr_sellm/services/
if (Test-Path "$BackupDir\elr_sellm\services") {
    Remove-Item "$SourceDir\elr_sellm\services\*" -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item "$BackupDir\elr_sellm\services\*" -Destination "$SourceDir\elr_sellm\services\" -Force -Recurse
    Write-Host "  [OK] 已恢复 elr_sellm/services/" -ForegroundColor Green
}

# 恢复 silicon_partner/
if (Test-Path "$BackupDir\silicon_partner") {
    Remove-Item "$SourceDir\silicon_partner\*" -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item "$BackupDir\silicon_partner\*" -Destination "$SourceDir\silicon_partner\" -Force -Recurse
    Write-Host "  [OK] 已恢复 silicon_partner/" -ForegroundColor Green
}

# 恢复 iteration/
if (Test-Path "$BackupDir\iteration") {
    Remove-Item "$SourceDir\iteration\*" -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item "$BackupDir\iteration\*" -Destination "$SourceDir\iteration\" -Force -Recurse
    Write-Host "  [OK] 已恢复 iteration/" -ForegroundColor Green
}

# 恢复 training/
if (Test-Path "$BackupDir\training") {
    Remove-Item "$SourceDir\training\*" -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item "$BackupDir\training\*" -Destination "$SourceDir\training\" -Force -Recurse
    Write-Host "  [OK] 已恢复 training/" -ForegroundColor Green
}

Write-Host ""
Write-Host "[4/4] 恢复启动文件..." -ForegroundColor Cyan

# 恢复启动文件
$EntryFiles = @(
    "start_elr_sellm_enhanced.py",
    "start_elr_sellm.py",
    "start.py"
)

foreach ($File in $EntryFiles) {
    if (Test-Path "$BackupDir\$File") {
        Copy-Item "$BackupDir\$File" -Destination "$SourceDir\$File" -Force
        Write-Host "  [OK] 已恢复 $File" -ForegroundColor Green
    }
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "恢复完成！" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "恢复的目录结构:" -ForegroundColor Yellow
Write-Host "  $SourceDir\elr_sellm\core\" -ForegroundColor White
Write-Host "  $SourceDir\elr_sellm\infra\" -ForegroundColor White
Write-Host "  $SourceDir\elr_sellm\services\" -ForegroundColor White
Write-Host "  $SourceDir\model\" -ForegroundColor White
Write-Host "  $SourceDir\silicon_partner\" -ForegroundColor White
Write-Host ""
Write-Host "原版本已备份到: $RestoreBackupDir" -ForegroundColor Cyan
Write-Host ""
Write-Host "如需回滚，可手动从以下目录恢复:" -ForegroundColor Yellow
Write-Host "  $RestoreBackupDir" -ForegroundColor White
