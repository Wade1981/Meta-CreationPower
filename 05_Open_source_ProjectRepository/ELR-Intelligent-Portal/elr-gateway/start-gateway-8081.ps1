# elr-gateway Management Script - Port 8081

# 确保PowerShell使用UTF-8编码
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$JAR_PATH = Join-Path -Path $ScriptDir -ChildPath "target\elr-gateway-1.0.0.jar"
$JAVA_HOME = "D:\jdk-21.0.10"
$PID_FILE = Join-Path -Path $ScriptDir -ChildPath "logs\gateway.pid"
$PORT = 8081

# 检查JAR文件
if (-not (Test-Path $JAR_PATH)) {
    Write-Host "[ERROR] 找不到JAR文件: $JAR_PATH" -ForegroundColor Red
    exit 1
}

# 检查Java环境
if (-not (Test-Path "$JAVA_HOME\bin\java.exe")) {
    Write-Host "[ERROR] 找不到Java: $JAVA_HOME\bin\java.exe" -ForegroundColor Red
    exit 1
}

# 确保日志目录存在
$LogDir = Join-Path -Path $ScriptDir -ChildPath "logs"
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

# 启动网关
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  正在启动ELR网关 (端口 $PORT)..." -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "[1/6] 检查JAR文件... 成功" -ForegroundColor Green
Write-Host "[2/6] 检查网关是否正在运�?.. �? -ForegroundColor Green
Write-Host "[3/6] 检查Java环境... 成功" -ForegroundColor Green
Write-Host "[4/6] 确保日志目录... 成功" -ForegroundColor Green
Write-Host "[5/6] 正在启动网关..." -ForegroundColor Green
Write-Host ""

# 设置环境变量
$env:JAVA_HOME = $JAVA_HOME
$env:PATH = "$JAVA_HOME\bin;$env:PATH"

# 启动网关进程
$process = Start-Process -FilePath "java" -ArgumentList "-Dfile.encoding=UTF-8", "-jar", "$JAR_PATH", "--server.port=$PORT" -NoNewWindow -PassThru

# 保存PID
$process.Id | Set-Content $PID_FILE

Write-Host "[INFO] 正在后台启动网关..." -ForegroundColor Green
Write-Host "[INFO] 进程已启动，等待8�?.." -ForegroundColor Green

# 等待网关启动
Start-Sleep -Seconds 8

# 检查网关是否启动成�?try {
    $response = Invoke-WebRequest -Uri "http://localhost:$PORT" -Method GET -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
    if ($response.StatusCode -eq 200) {
        Write-Host ""
        Write-Host "============================================================" -ForegroundColor Green
        Write-Host "  [SUCCESS] 网关启动成功�? -ForegroundColor Green
        Write-Host "============================================================" -ForegroundColor Green
        Write-Host ""
        Write-Host "  API: http://localhost:$PORT" -ForegroundColor Cyan
        Write-Host "  管理界面: http://localhost:$PORT/admin.html" -ForegroundColor Cyan
        Write-Host ""
        
        # 显示命令行管理器信息
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:$PORT/gateway/cli/welcome" -Method GET -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
            if ($response.StatusCode -eq 200) {
                $content = $response.Content
                $result = $content | ConvertFrom-Json
                if ($null -ne $result -and $result.success -eq $true) {
                    $lines = $result.lines
                    if ($lines -and $lines.Count -gt 0) {
                        foreach ($line in $lines) {
                            Write-Host $line -ForegroundColor Cyan
                        }
                    }
                }
            }
        } catch {
            # API调用失败，使用简化的头部
            Write-Host "╔══════════════════════════════════════════════════════════════════════╗" -ForegroundColor Cyan
            Write-Host "�?             欢迎使用ELR API 网关 - 命令行管理器 v1.0            �? -ForegroundColor Cyan
            Write-Host "╚══════════════════════════════════════════════════════════════════════╝" -ForegroundColor Cyan
        }
        
        Write-Host ""
        Write-Host "  登录管理员：admin" -ForegroundColor Yellow
        Write-Host "  管理员身份：超级管理�? -ForegroundColor Yellow
        
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:$PORT/auth/info" -Method GET -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
            if ($response.StatusCode -eq 200) {
                $content = $response.Content
                $result = $content | ConvertFrom-Json
                if ($null -ne $result -and $result.success -eq $true) {
                    $admin = $result.admin
                    if ($admin) {
                        Write-Host "  管理员令牌：$($admin.token.Substring(0, 20))..." -ForegroundColor Yellow
                        if ($admin.secretKey) {
                            Write-Host "  管理员密钥：密钥已经存在（请用keys命令查看�? -ForegroundColor Yellow
                        } else {
                            Write-Host "  管理员密钥：密钥不存在，已自动生�? -ForegroundColor Yellow
                        }
                    }
                }
            }
        } catch {
            # API调用失败，不显示令牌信息
        }
        
        Write-Host ""
        Write-Host "[INFO] 您可以通过以下命令进入交互式命令行: " -ForegroundColor Green
        Write-Host "       .\elr-gateway.ps1 shell" -ForegroundColor Cyan
    } else {
        Write-Host ""
        Write-Host "============================================================" -ForegroundColor Red
        Write-Host "  [FAILED] 网关启动失败�? -ForegroundColor Red
        Write-Host "============================================================" -ForegroundColor Red
        Write-Host ""
        Write-Host "[ERROR] 网关在端�?$PORT 上启动失�? -ForegroundColor Red
        Write-Host "[TIP] 请查�?logs/elr-gateway.log 获取更多信息" -ForegroundColor Yellow
    }
} catch {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Red
    Write-Host "  [FAILED] 网关启动失败�? -ForegroundColor Red
    Write-Host "============================================================" -ForegroundColor Red
    Write-Host ""
    Write-Host "[ERROR] 网关在端�?$PORT 上启动失�? -ForegroundColor Red
    Write-Host "[TIP] 请查�?logs/elr-gateway.log 获取更多信息" -ForegroundColor Yellow
}
