# Elr Gateway - Direct Start Script
# Encoding: UTF-8

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:JAVA_HOME = 'D:\jdk-21.0.10'
$env:PATH = "$env:JAVA_HOME\bin;$env:PATH"
$JAR_FILE = "target\elr-gateway-1.0.0.jar"

# Check if gateway is already running
$runningPort = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
$runningPid = $runningPort.OwningProcess | Select-Object -First 1

if ($runningPid) {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  Gateway Already Running!" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "  PID: $runningPid" -ForegroundColor Green
    Write-Host "  API: http://localhost:8080" -ForegroundColor Green
    Write-Host ""
    Read-Host "Press Enter to exit"
    exit 0
}

# Start gateway
Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Starting Elr Gateway..." -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# Use ProcessStartInfo to correctly handle Java arguments
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = "java.exe"
$psi.Arguments = "-Dfile.encoding=UTF-8 -jar `"$JAR_FILE`""
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $false
$psi.RedirectStandardError = $false
$psi.WorkingDirectory = (Get-Location).Path

$process = New-Object System.Diagnostics.Process
$process.StartInfo = $psi
$process.Start() | Out-Null
$process.WaitForExit()

# When gateway exits
Write-Host ""
Write-Host "============================================================" -ForegroundColor Yellow
Write-Host "  Gateway Stopped" -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor Yellow
Write-Host ""
Read-Host "Press Enter to exit"
