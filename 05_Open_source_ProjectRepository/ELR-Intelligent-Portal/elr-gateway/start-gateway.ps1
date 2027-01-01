# ELRAPI网关启动脚本

# 设置编码为UTF-8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host "正在准备网关启动环境..."

# 设置Java环境变量
$env:JAVA_HOME = 'D:\jdk-21.0.10'
$env:PATH = "D:\jdk-21.0.10\bin;$env:PATH"

# 获取当前目录作为网关部署路径
$gatewayDir = Get-Location
$logsDir = Join-Path $gatewayDir "logs"
$cspDir = Join-Path $logsDir "csp"

# 创建日志目录结构
if (-not (Test-Path $logsDir)) {
    New-Item -ItemType Directory -Path $logsDir -Force
    Write-Host "创建日志目录成功: $logsDir"
}

if (-not (Test-Path $cspDir)) {
    New-Item -ItemType Directory -Path $cspDir -Force
    Write-Host "创建CSP日志目录成功: $cspDir"
}

Write-Host "启动ELRAPI网关..."

# 直接启动网关
java -Dcsp.sentinel.log.dir=logs/csp -jar target\elr-gateway-1.0.0.jar
