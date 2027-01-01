param([string]$Action="")

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$JAR_PATH = Join-Path -Path $ScriptDir -ChildPath "target\elr-gateway-1.0.0.jar"
$JAVA_HOME = "D:\jdk-21.0.10"
$PID_FILE = Join-Path -Path $ScriptDir -ChildPath "logs\gateway.pid"
$PORT = 8080

function Test-Connection {
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:$PORT" -Method GET -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Start-Gateway {
    Write-Host ""
    Write-Host "============================================================"
    Write-Host "  Starting elr-gateway..."
    Write-Host "============================================================"
    Write-Host ""

    Write-Host "[1/4] Checking JAR file..." -NoNewline
    if (-not (Test-Path $JAR_PATH)) {
        Write-Host " FAIL"
        Write-Host "[ERROR] JAR file not found"
        Write-Host "[TIP] Run: mvn clean package -DskipTests"
        return
    }
    Write-Host " OK"

    Write-Host "[2/4] Checking if gateway is running..." -NoNewline
    if (Test-Connection) {
        Write-Host " YES"
        Write-Host ""
        Write-Host "[INFO] Gateway is already running!"
        Write-Host "[INFO] API: http://localhost:$PORT"
        Write-Host ""
        return
    }
    Write-Host " NO"

    Write-Host "[3/4] Checking Java..." -NoNewline
    $env:JAVA_HOME = $JAVA_HOME
    $javaBinPath = "$env:JAVA_HOME\bin"
    $env:PATH = "$javaBinPath;$env:PATH"
    try {
        $null = & java -version 2>&1
        Write-Host " OK"
    } catch {
        Write-Host " FAIL"
        Write-Host "[ERROR] Java not found"
        return
    }

    Write-Host "[4/4] Starting gateway..."
    Write-Host ""
    Write-Host "[INFO] Starting gateway in background..."
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = "java"
        $psi.Arguments = "-Dfile.encoding=UTF-8 -jar `"$JAR_PATH`""
        $psi.WorkingDirectory = $ScriptDir
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
        $process = [System.Diagnostics.Process]::Start($psi)
        if ($process) {
            $process.Id | Out-File -FilePath $PID_FILE -Encoding UTF8
            Write-Host "[INFO] Process started, waiting 8 seconds..."
            Start-Sleep -Seconds 8
            if (Test-Connection) {
                Write-Host ""
                Write-Host "============================================================"
                Write-Host "  [SUCCESS] Gateway started successfully!"
                Write-Host "============================================================"
                Write-Host ""
                Write-Host "  PID:      $($process.Id)"
                Write-Host "  API:      http://localhost:$PORT"
                Write-Host ""
            } else {
                Write-Host ""
                Write-Host "============================================================"
                Write-Host "  [FAILED] Gateway failed to start!"
                Write-Host "============================================================"
                Write-Host ""
                Write-Host "[ERROR] Gateway not responding on port $PORT"
                Write-Host "[TIP] Check logs/elr-gateway.log for more info"
                Write-Host ""
            }
        }
    } catch {
        Write-Host "[ERROR] Failed to start process"
    }
}

function Stop-Gateway {
    Write-Host ""
    Write-Host "============================================================"
    Write-Host "  Stopping elr-gateway..."
    Write-Host "============================================================"
    Write-Host ""

    Write-Host "[1/3] Trying graceful shutdown..."
    try {
        if (Test-Connection) {
            Write-Host "[INFO] Calling /actuator/shutdown..."
            try {
                $response = Invoke-WebRequest -Uri "http://localhost:$PORT/actuator/shutdown" -Method POST -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop -ContentType "application/json" -Body "{}"
                if ($response.StatusCode -eq 200) {
                    Write-Host "[OK] Shutdown via API successful!"
                    Write-Host "[INFO] Waiting 5 seconds..."
                    Start-Sleep -Seconds 5
                }
            } catch {}
        }
    } catch {}

    Write-Host "[2/3] Stopping process..."

    if (Test-Path $PID_FILE) {
        try {
            $savedPid = Get-Content $PID_FILE -ErrorAction SilentlyContinue
            if ($savedPid -and $savedPid -match '^\d+$' -and $savedPid -ne 0) {
                Write-Host "[INFO] Found PID file: $savedPid"
                try {
                    Start-Process -FilePath "taskkill" -ArgumentList "/PID $savedPid /F /T" -NoNewWindow -Wait -ErrorAction Stop | Out-Null
                    Start-Sleep -Seconds 2
                } catch {}
            }
        } catch {}
    }

    $portConn = Get-NetTCPConnection -LocalPort $PORT -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($portConn) {
        $portPid = $portConn.OwningProcess
        if ($portPid -and $portPid -ne 0) {
            Write-Host "[INFO] Port in use: $PORT - $portPid"
            try {
                Start-Process -FilePath "taskkill" -ArgumentList "/PID $portPid /F /T" -NoNewWindow -Wait -ErrorAction Stop | Out-Null
                Start-Sleep -Seconds 2
            } catch {}
        }
    }

    Write-Host "[3/3] Final cleanup..."
    Start-Sleep -Seconds 2

    if (Test-Path $PID_FILE) {
        Remove-Item $PID_FILE -Force -ErrorAction SilentlyContinue
    }

    Write-Host ""
    Write-Host "============================================================"
    Write-Host "  Gateway stopped."
    Write-Host "============================================================"
    Write-Host ""
}

function Get-Status {
    Write-Host ""
    Write-Host "============================================================"
    Write-Host "  Gateway Status"
    Write-Host "============================================================"
    Write-Host ""
    $proc = Get-NetTCPConnection -LocalPort $PORT -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($proc) {
        $procPid = $proc.OwningProcess
        Write-Host "  Status:    Running"
        Write-Host "  PID:       $procPid"
        Write-Host "  PORT:      $PORT"
        Write-Host "  API:       http://localhost:$PORT"
    } else {
        Write-Host "  Status:    Stopped"
    }
    Write-Host ""
}

function Show-Help {
    Write-Host ""
    Write-Host "Usage: .\gateway.ps1 [command]"
    Write-Host ""
    Write-Host "Available commands:"
    Write-Host "  start    - Start gateway"
    Write-Host "  stop     - Stop gateway"
    Write-Host "  status   - Show gateway status"
    Write-Host "  help     - Show this help"
    Write-Host ""
}

switch ($Action) {
    "start" { Start-Gateway }
    "stop" { Stop-Gateway }
    "status" { Get-Status }
    "help" { Show-Help }
    default { Show-Help }
}
