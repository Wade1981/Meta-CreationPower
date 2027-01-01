# ELR-SELLM 核心源代码备份脚本
# 功能: 备份ELR-SELLM项目的核心源代码文件，保持原目录结构

$ErrorActionPreference = "Continue"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "ELR-SELLM 核心源代码备份脚本" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 定义源目录和备份目录
$SourceDir = Split-Path $PSScriptRoot -Parent
$BackupRootDir = Join-Path $SourceDir "backup"
$BackupDate = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$BackupDir = "$BackupRootDir\backup_$BackupDate"

Write-Host "[1/3] 创建备份目录..." -ForegroundColor Yellow

# 创建与源代码一致的目录结构
New-Item -ItemType Directory -Force -Path "$BackupDir\elr_sellm\core" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\elr_sellm\infra" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\elr_sellm\services" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\model" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\silicon_partner" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\iteration" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\training" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\database" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\config" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\adapter" | Out-Null
New-Item -ItemType Directory -Force -Path "$BackupDir\api" | Out-Null

Write-Host "备份目录: $BackupDir" -ForegroundColor Green

Write-Host ""
Write-Host "[2/3] 备份核心文件..." -ForegroundColor Yellow

# 备份 elr_sellm/core/
if (Test-Path "$SourceDir\elr_sellm\core") {
    Copy-Item "$SourceDir\elr_sellm\core\*" -Destination "$BackupDir\elr_sellm\core\" -Force -Recurse
    Write-Host "  [OK] elr_sellm/core/" -ForegroundColor Green
}

# 备份 elr_sellm/infra/
if (Test-Path "$SourceDir\elr_sellm\infra") {
    Copy-Item "$SourceDir\elr_sellm\infra\*" -Destination "$BackupDir\elr_sellm\infra\" -Force -Recurse
    Write-Host "  [OK] elr_sellm/infra/" -ForegroundColor Green
}

# 备份 elr_sellm/services/
if (Test-Path "$SourceDir\elr_sellm\services") {
    Copy-Item "$SourceDir\elr_sellm\services\*" -Destination "$BackupDir\elr_sellm\services\" -Force -Recurse
    Write-Host "  [OK] elr_sellm/services/" -ForegroundColor Green
}

# 备份 model/
if (Test-Path "$SourceDir\model") {
    Copy-Item "$SourceDir\model\*" -Destination "$BackupDir\model\" -Force -Recurse
    Write-Host "  [OK] model/" -ForegroundColor Green
}

# 备份 silicon_partner/
if (Test-Path "$SourceDir\silicon_partner") {
    Copy-Item "$SourceDir\silicon_partner\*" -Destination "$BackupDir\silicon_partner\" -Force -Recurse
    Write-Host "  [OK] silicon_partner/" -ForegroundColor Green
}

# 备份 iteration/
if (Test-Path "$SourceDir\iteration") {
    Copy-Item "$SourceDir\iteration\*" -Destination "$BackupDir\iteration\" -Force -Recurse
    Write-Host "  [OK] iteration/" -ForegroundColor Green
}

# 备份 training/
if (Test-Path "$SourceDir\training") {
    Copy-Item "$SourceDir\training\*" -Destination "$BackupDir\training\" -Force -Recurse
    Write-Host "  [OK] training/" -ForegroundColor Green
}

# 备份启动文件
$EntryFiles = @(
    "start_elr_sellm_enhanced.py",
    "start_elr_sellm.py",
    "start.py"
)

foreach ($File in $EntryFiles) {
    if (Test-Path "$SourceDir\$File") {
        Copy-Item "$SourceDir\$File" -Destination "$BackupDir\$File" -Force
        Write-Host "  [OK] $File" -ForegroundColor Green
    }
}

Write-Host ""
Write-Host "[3/3] 生成备份清单..." -ForegroundColor Yellow

# 生成备份清单
$BackupListPath = "$BackupDir\backup_manifest.txt"
$FileCount = (Get-ChildItem $BackupDir -Recurse -File | Measure-Object).Count
$DirCount = (Get-ChildItem $BackupDir -Directory -Recurse | Measure-Object).Count

$Manifest = @"
ELR-SELLM 核心源代码备份清单
========================================
备份时间: $(Get-Date -Format "yyyy-MM-dd HH:mm:ss")
备份目录: $BackupDir
源目录: $SourceDir

文件统计:
  总计: $FileCount 个文件
  目录: $DirCount 个子目录

备份的目录结构（与源代码一致）:
  - elr_sellm/core/
  - elr_sellm/infra/
  - elr_sellm/services/
  - model/
  - silicon_partner/
  - iteration/
  - training/
"@

$Manifest | Out-File -FilePath $BackupListPath -Encoding UTF8

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "备份完成！" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "备份位置: $BackupDir" -ForegroundColor Cyan
Write-Host "备份清单: $BackupListPath" -ForegroundColor Cyan
Write-Host ""
Write-Host "总文件数: $FileCount" -ForegroundColor Green
Write-Host "总目录数: $DirCount" -ForegroundColor Green
