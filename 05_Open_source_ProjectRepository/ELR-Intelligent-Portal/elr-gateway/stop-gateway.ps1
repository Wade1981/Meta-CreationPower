# ============================================
# elr-gateway 停止脚本
# ============================================

function Write-Info($message) {
    Write-Host "[*] $message" -ForegroundColor Cyan
}

function Write-Success($message) {
    Write-Host "[✓] $message" -ForegroundColor Green
}

Write-Host ""
Write-Host "停止 elr-gateway 相关服务..." -ForegroundColor Yellow
Write-Host ""

# 停止 Java 进程
Write-Info "停止 Java 进程..."
Get-Process -Name "java" -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
Write-Success "Java 进程已停�?

# 可选：停止 Redis
$stopRedis = Read-Host "是否停止 Redis 服务? (y/N)"
if ($stopRedis -eq "y" -or $stopRedis -eq "Y") {
    Write-Info "停止 Redis 服务..."
    Stop-Service Redis -ErrorAction SilentlyContinue
    Write-Success "Redis 服务已停�?
}

# 可选：停止 Nacos
$stopNacos = Read-Host "是否停止 Nacos? (y/N)"
if ($stopNacos -eq "y" -or $stopNacos -eq "Y") {
    Write-Info "停止 Nacos..."
    # Nacos 通常通过 Java 进程运行，已被上面停�?
    Write-Success "Nacos 已停�?
}

Write-Host ""
Write-Success "所有服务已停止!"
Write-Host ""
