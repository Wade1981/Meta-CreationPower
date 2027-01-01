# Elr Gateway - Smart Start Script (Background Mode)
# Encoding: UTF-8

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:JAVA_HOME = 'D:\jdk-21.0.10'
$env:PATH = "$env:JAVA_HOME\bin;$env:PATH"
$JAR_FILE = "target\elr-gateway-1.0.0.jar"

# Check Java
try {
    $null = & java -version 2>&1
} catch {
    Write-Host "[ERROR] Java not found" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

# Check JAR file
if (-not (Test-Path $JAR_FILE)) {
    Write-Host "[ERROR] JAR file not found: $JAR_FILE" -ForegroundColor Red
    Write-Host "Please run: mvn clean package -DskipTests" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}

# Check if gateway is already running
$runningPort = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
$runningPid = $runningPort.OwningProcess | Select-Object -First 1

if ($runningPid) {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  Gateway Running - Management Options" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "[INFO] Gateway is running (PID: $runningPid)" -ForegroundColor Green
    Write-Host ""
    Write-Host "Options:" -ForegroundColor Yellow
    Write-Host "  1 - Show gateway window"
    Write-Host "  2 - View gateway status"
    Write-Host "  3 - View logs"
    Write-Host "  4 - Exit"
    Write-Host ""
    $choice = Read-Host "Select (1-4)"

    switch ($choice) {
        "1" {
            $process = Get-Process -Id $runningPid -ErrorAction SilentlyContinue
            if ($process) {
                # Bring the window to front
                $signature = @'
[DllImport("user32.dll")]
public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
[DllImport("user32.dll")]
public static extern bool SetForegroundWindow(IntPtr hWnd);
'@
                $type = Add-Type -MemberDefinition $signature -Name Win32Window -Namespace ShowWindow -PassThru
                $null = $type::ShowWindow($process.MainWindowHandle, 9)
                $null = $type::SetForegroundWindow($process.MainWindowHandle)
            } else {
                cmd /c "start `"Elr Gateway`" cmd /k `"title Elr Gateway && chcp 65001 >nul && java -Dfile.encoding=UTF-8 -jar `"$JAR_FILE`"`""
            }
        }
        "2" {
            Write-Host ""
            Write-Host "============================================================" -ForegroundColor Cyan
            Write-Host "  Gateway Status" -ForegroundColor Cyan
            Write-Host "============================================================" -ForegroundColor Cyan
            Write-Host "  PID:   $runningPid"
            Write-Host "  Port:  8080"
            Write-Host "  Status: Running"
            Write-Host "============================================================" -ForegroundColor Cyan
            Write-Host ""
            Read-Host "Press Enter to exit"
        }
        "3" {
            Write-Host ""
            Write-Host "============================================================" -ForegroundColor Cyan
            Write-Host "  Recent Logs (Last 30 Lines)" -ForegroundColor Cyan
            Write-Host "============================================================" -ForegroundColor Cyan
            if (Test-Path "logs\elr-gateway.log") {
                Get-Content "logs\elr-gateway.log" -Tail 30
            } else {
                Write-Host "  Log file not found" -ForegroundColor Yellow
            }
            Write-Host ""
            Read-Host "Press Enter to exit"
        }
        "4" {
            exit 0
        }
    }
    exit 0
}

# Start new gateway - COMPLETELY IN BACKGROUND (NO WINDOW!
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Elr Gateway - Starting in Background..." -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "[INFO] Starting gateway service in background..." -ForegroundColor Yellow
Write-Host "[INFO] NO window will be shown - gateway runs completely hidden!" -ForegroundColor Yellow
Write-Host ""

# Start gateway completely hidden (no window at all)
$workDir = (Get-Location).Path
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = "java.exe"
$psi.Arguments = "-Dfile.encoding=UTF-8 -jar `"$JAR_FILE`""
$psi.WorkingDirectory = $workDir
$psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
$psi.CreateNoWindow = $true
$psi.UseShellExecute = $false
[System.Diagnostics.Process]::Start($psi) | Out-Null

Write-Host "[INFO] Waiting for gateway to start (5 seconds)..." -ForegroundColor Yellow
Start-Sleep -Seconds 5

# Check if started successfully
$newPort = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
$newPid = $newPort.OwningProcess | Select-Object -First 1

if ($newPid) {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host "  [SUCCESS] Gateway started!" -ForegroundColor Green
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "  PID:      $newPid"
    Write-Host "  API:      http://localhost:8080"
    Write-Host ""
    Write-Host "  Gateway is running completely in background!" -ForegroundColor Yellow
    Write-Host "  Re-run this script to manage the gateway" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Press Enter to exit..." -ForegroundColor Cyan
    Read-Host
} else {
    Write-Host "[ERROR] Gateway failed to start, check logs" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}
