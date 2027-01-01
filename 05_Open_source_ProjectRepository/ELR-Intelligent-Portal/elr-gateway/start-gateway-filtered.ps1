# ELRAPI网关启动脚本（过滤错误信息）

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

# 启动网关并过滤Sentinel错误信息
java -Dcsp.sentinel.log.dir="$cspDir" -jar target\elr-gateway-1.0.0.jar 2>&1 | Where-Object {
    # 过滤掉Sentinel的错误信�?    $_ -notmatch 'sentinel-datafile-log-executor-thread'
} | Where-Object {
    # 过滤掉Sentinel的空指针错误
    $_ -notmatch 'NullPointerException.*FileHandler'
} | Where-Object {
    # 过滤掉Sentinel的权限错�?    $_ -notmatch 'AccessDeniedException.*sentinel-record.log'
}
