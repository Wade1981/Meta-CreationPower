# elr-gateway Management Script
param([string]$Action="")

# 确保PowerShell使用UTF-8编码
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$JAR_PATH = Join-Path -Path $ScriptDir -ChildPath "target\elr-gateway-1.0.0.jar"
$JAVA_HOME = "D:\jdk-21.0.10"
$PID_FILE = Join-Path -Path $ScriptDir -ChildPath "logs\gateway.pid"
$PORT = 8080
$GATEWAY_BASE = "http://localhost:$PORT/gateway"
$SESSION_FILE = Join-Path -Path $ScriptDir -ChildPath "session.json"

# 登录状态变量
$Global:LoginSession = $null

# 加载登录状态
function Load-LoginSession {
    if (Test-Path $SESSION_FILE) {
        try {
            $content = Get-Content $SESSION_FILE -Raw
            $session = $content | ConvertFrom-Json
            # 检查会话是否过期
            if ($session.expiresAt -gt (Get-Date).ToUniversalTime()) {
                $Global:LoginSession = $session
                Write-Host "[INFO] 已加载保存的登录状态" -ForegroundColor Green
            } else {
                # 会话已过期，删除会话文件
                Remove-Item $SESSION_FILE -Force -ErrorAction SilentlyContinue
                $Global:LoginSession = $null
                Write-Host "[INFO] 登录会话已过期" -ForegroundColor Yellow
            }
        } catch {
            # 会话文件损坏，删除
            Remove-Item $SESSION_FILE -Force -ErrorAction SilentlyContinue
            $Global:LoginSession = $null
        }
    }
}

# 保存登录状态
function Save-LoginSession {
    param([object]$session)
    if ($session) {
        try {
            # 计算过期时间
            $expiresAt = (Get-Date).ToUniversalTime().AddSeconds($session.expiresIn)
            $sessionObject = @{
                username = $session.username
                role = $session.role
                token = $session.token
                expiresIn = $session.expiresIn
                expiresAt = $expiresAt
            }
            $sessionObject | ConvertTo-Json | Set-Content $SESSION_FILE -Encoding UTF8
            Write-Host "[INFO] 登录状态已保存" -ForegroundColor Green
        } catch {
            Write-Host "[ERROR] 保存登录状态失败: $($_.Exception.Message)" -ForegroundColor Red
        }
    }
}

# 清除登录状态
function Clear-LoginSession {
    if (Test-Path $SESSION_FILE) {
        Remove-Item $SESSION_FILE -Force -ErrorAction SilentlyContinue
    }
    $Global:LoginSession = $null
    Write-Host "[INFO] 登录状态已清除" -ForegroundColor Green
}

# 加载登录状态
Load-LoginSession

function Get-Config {
    try {
        $configPath = Join-Path -Path $ScriptDir -ChildPath "scripts\messages_zh_CN.json"
        if (Test-Path $configPath) {
            $content = [System.IO.File]::ReadAllText($configPath, [System.Text.Encoding]::UTF8)
            return ConvertFrom-Json $content
        }
    } catch {
    }
    return $null
}

$cfg = Get-Config

function Get-Message {
    param([string]$Key, [string]$Default="")
    if ($null -eq $cfg) {
        return $Default
    }
    $parts = $Key -split '\.'
    $val = $cfg
    foreach ($p in $parts) {
        if ($null -ne $val -and $val.PSObject.Properties[$p]) {
            $val = $val.$p
        } else {
            return $Default
        }
    }
    return $val
}

function Test-Connection {
    try {
        # 检测网关的根路径，而不是健康检查端点
        $response = Invoke-WebRequest -Uri "http://localhost:$PORT" -Method GET -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Invoke-GatewayApi {
    param([string]$Method="GET", [string]$Endpoint="", [string]$Body="")
    try {
        $url = "$GATEWAY_BASE$Endpoint"
        $webClient = New-Object System.Net.WebClient
        $webClient.Headers.Add("Accept", "application/json")
        
        # 如果有登录会话，添加Authorization头
        if ($Global:LoginSession -ne $null) {
            $webClient.Headers.Add("Authorization", "Bearer $($Global:LoginSession.token)")
        }

        $content = $null
        if ($Method -eq "GET") {
            $bytes = $webClient.DownloadData($url)
            $utf8 = New-Object System.Text.UTF8Encoding
            $content = $utf8.GetString($bytes)
        } elseif ($Method -eq "POST") {
            $webClient.Headers.Add("Content-Type", "application/json; charset=utf-8")
            if ($Body) {
                $bytes = $webClient.UploadData($url, "POST", [System.Text.Encoding]::UTF8.GetBytes($Body))
                $utf8 = New-Object System.Text.UTF8Encoding
                $content = $utf8.GetString($bytes)
            } else {
                $bytes = $webClient.UploadData($url, "POST", [System.Text.Encoding]::UTF8.GetBytes("{}"))
                $utf8 = New-Object System.Text.UTF8Encoding
                $content = $utf8.GetString($bytes)
            }
        } elseif ($Method -eq "PUT") {
            $webClient.Headers.Add("Content-Type", "application/json; charset=utf-8")
            if ($Body) {
                $bytes = $webClient.UploadData($url, "PUT", [System.Text.Encoding]::UTF8.GetBytes($Body))
                $utf8 = New-Object System.Text.UTF8Encoding
                $content = $utf8.GetString($bytes)
            } else {
                $bytes = $webClient.UploadData($url, "PUT", [System.Text.Encoding]::UTF8.GetBytes("{}"))
                $utf8 = New-Object System.Text.UTF8Encoding
                $content = $utf8.GetString($bytes)
            }
        } elseif ($Method -eq "DELETE") {
            $bytes = $webClient.UploadData($url, "DELETE", [System.Text.Encoding]::UTF8.GetBytes("{}"))
            $utf8 = New-Object System.Text.UTF8Encoding
            $content = $utf8.GetString($bytes)
        } else {
            return $null
        }

        if ($content -ne $null) {
            $result = $content | ConvertFrom-Json
            return $result
        }
        return $null
    } catch {
        Write-Host "[ERROR] API request failed: $($_.Exception.Message)" -ForegroundColor Red
        return $null
    }
}

function Get-CliHeader {
    Write-Host ""

    # 通过API获取CLI欢迎消息
    try {
        $url = "http://localhost:$PORT/gateway/cli/welcome"
        # 确保使用UTF-8编码获取响应
        $response = Invoke-WebRequest -Uri $url -Method GET -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop -ContentType "application/json; charset=utf-8"
        if ($response.StatusCode -eq 200) {
            # 明确指定UTF-8编码解析内容
            $content = [System.Text.Encoding]::UTF8.GetString($response.RawContentStream.ToArray())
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
        # API调用失败，不显示任何硬编码内容
    }
}

function Show-Welcome {
    Write-Host ""

    # 尝试通过API获取CLI欢迎消息
    try {
        $url = "http://localhost:$PORT/gateway/cli/welcome"
        # 确保使用UTF-8编码获取响应
        $response = Invoke-WebRequest -Uri $url -Method GET -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop -ContentType "application/json; charset=utf-8"
        if ($response.StatusCode -eq 200) {
            # 明确指定UTF-8编码解析内容
            $content = [System.Text.Encoding]::UTF8.GetString($response.RawContentStream.ToArray())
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
        # API调用失败，不显示任何硬编码内容
    }

    # 显示管理员信息
    try {
        $url = "http://localhost:$PORT/auth/info"
        # 确保使用UTF-8编码获取响应
        $response = Invoke-WebRequest -Uri $url -Method GET -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop -ContentType "application/json; charset=utf-8"
        if ($response.StatusCode -eq 200) {
            # 明确指定UTF-8编码解析内容
            $content = [System.Text.Encoding]::UTF8.GetString($response.RawContentStream.ToArray())
            $result = $content | ConvertFrom-Json
            if ($null -ne $result -and $result.success -eq $true) {
                $admin = $result.admin
                if ($admin) {
                    Write-Host ""
                    Write-Host "登录管理员：$($admin.username)" -ForegroundColor Yellow
                    if ($admin.role -eq 'SUPER_ADMIN') {
                        Write-Host "管理员身份：超级管理员" -ForegroundColor Yellow
                    } else {
                        Write-Host "管理员身份：$($admin.role)" -ForegroundColor Yellow
                    }
                    Write-Host "管理员令牌：$($admin.token)" -ForegroundColor Yellow
                    if ($admin.secretKey -and $admin.secretKey -ne '') {
                        Write-Host "管理员密钥：密钥已经存在（请用keys命令查看）" -ForegroundColor Yellow
                    } else {
                        Write-Host "管理员密钥：密钥不存在，已自动生成" -ForegroundColor Yellow
                    }
                }
            }
        }
    } catch {
        # API调用失败，不显示任何硬编码内容
    }

    # 不显示硬编码的提示信息
    Write-Host ""
} 

function Show-Help {
    Write-Host ""
    $ut = Get-Message "usage.title" "Usage"
    Write-Host "$ut`: .\elr-gateway.ps1 [command]" -ForegroundColor Cyan
    Write-Host ""
    $ua = Get-Message "usage.actions" "Available actions"
    Write-Host "$ua`:" -ForegroundColor Yellow
    $u1 = Get-Message "usage.start" "Start gateway"
    Write-Host "  start    - $u1" -ForegroundColor White
    $u2 = Get-Message "usage.stop" "Stop gateway"
    Write-Host "  stop     - $u2" -ForegroundColor White
    $u3 = Get-Message "usage.restart" "Restart gateway"
    Write-Host "  restart  - $u3" -ForegroundColor White
    $u4 = Get-Message "usage.status" "Show gateway status"
    Write-Host "  status   - $u4" -ForegroundColor White
    $u5 = Get-Message "usage.log" "Show recent logs"
    Write-Host "  log      - $u5" -ForegroundColor White
    $u6 = Get-Message "usage.shell" "Start interactive shell (default)"
    Write-Host "  shell    - $u6" -ForegroundColor White
    $u7 = Get-Message "usage.help" "Show this help"
    Write-Host "  help     - $u7" -ForegroundColor White
    Write-Host ""
}

function Start-Gateway {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    $t1 = Get-Message "start.title" "Starting elr-gateway..."
    Write-Host "  $t1" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host ""

    $step1 = "[1/6] "
    $step1Msg = Get-Message "start.check_jar" "Checking JAR..."
    Write-Host $step1$step1Msg -NoNewline
    if (-not (Test-Path $JAR_PATH)) {
        $failMsg = Get-Message "start.jar_fail" "FAIL"
        Write-Host " $failMsg" -ForegroundColor Red
        $errMsg = Get-Message "start.jar_notfound" "JAR file not found"
        Write-Host "[ERROR] $errMsg" -ForegroundColor Red
        $tipMsg = Get-Message "start.jar_tip" "Run: mvn clean package -DskipTests"
        Write-Host "[TIP] $tipMsg" -ForegroundColor Yellow
        return
    }
    $okMsg = Get-Message "start.jar_ok" "OK"
    Write-Host " $okMsg" -ForegroundColor Green

    $step2 = "[2/6] "
    $step2Msg = Get-Message "start.check_running" "Checking if gateway is running..."
    Write-Host $step2$step2Msg -NoNewline
    if (Test-Connection) {
        $yesMsg = Get-Message "start.yes" "YES"
        Write-Host " $yesMsg" -ForegroundColor Yellow
        Write-Host ""
        $alreadyMsg = Get-Message "start.already_running" "Gateway is already running!"
        Write-Host "[INFO] $alreadyMsg" -ForegroundColor Green
        Write-Host "[INFO] API: http://localhost:$PORT" -ForegroundColor Green
        Show-Welcome
        $enterShellMsg = Get-Message "welcome.enter_shell" "您可以通过以下命令进入交互式命令行:"
        $shellCmd1 = Get-Message "welcome.shell_cmd1" ".\elr-gateway.ps1"
        $shellCmd2 = Get-Message "welcome.shell_cmd2" ".\elr-gateway.ps1 shell"
        $orMsg = Get-Message "welcome.or" "或"
        Write-Host "[INFO] $enterShellMsg" -ForegroundColor Yellow
        Write-Host "  $shellCmd1" -ForegroundColor Cyan
        Write-Host "  $orMsg" -ForegroundColor White
        Write-Host "  $shellCmd2" -ForegroundColor Cyan
        Write-Host ""
        return
    }
    $noMsg = Get-Message "start.no" "NO"
    Write-Host " $noMsg" -ForegroundColor Green

    $step3 = "[3/6] "
    $step3Msg = Get-Message "start.check_java" "Checking Java..."
    Write-Host $step3$step3Msg -NoNewline
    $env:JAVA_HOME = $JAVA_HOME
    $env:JAVA_TOOL_OPTIONS = ""
    $javaBinPath = "$env:JAVA_HOME\bin"
    $env:PATH = "$javaBinPath;$env:PATH"
    try {
        $null = & java -version 2>&1
        $okMsg2 = Get-Message "start.jar_ok" "OK"
        Write-Host " $okMsg2" -ForegroundColor Green
    } catch {
        $failMsg2 = Get-Message "start.jar_fail" "FAIL"
        Write-Host " $failMsg2" -ForegroundColor Red
        $javaErrMsg = Get-Message "start.java_notfound" "Java not found"
        Write-Host "[ERROR] $javaErrMsg" -ForegroundColor Red
        return
    }

    $step4 = "[4/6] "
    $step4Msg = Get-Message "start.ensure_logs" "Ensuring logs directory..."
    Write-Host $step4$step4Msg -NoNewline
    $logsDir = Join-Path -Path $ScriptDir -ChildPath "logs"
    if (-not (Test-Path $logsDir)) {
        New-Item -ItemType Directory -Path $logsDir -Force | Out-Null
    }
    $okMsg3 = Get-Message "start.jar_ok" "OK"
    Write-Host " $okMsg3" -ForegroundColor Green

    $step5 = "[5/6] "
    $step5Msg = Get-Message "start.starting" "Starting gateway..."
    Write-Host $step5$step5Msg
    Write-Host ""
    $bgMsg = Get-Message "start.background" "Starting gateway in background..."
    Write-Host "[INFO] $bgMsg" -ForegroundColor Yellow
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
            $waitingMsg = Get-Message "start.waiting" "Process started, waiting 8 seconds..."
            Write-Host "[INFO] $waitingMsg" -ForegroundColor Yellow
            Start-Sleep -Seconds 8
            if (Test-Connection) {
                Write-Host ""
                Write-Host "============================================================" -ForegroundColor Green
                $succMsg = Get-Message "start.success" "Gateway started successfully!"
                Write-Host "  [SUCCESS] $succMsg" -ForegroundColor Green
                Write-Host "============================================================" -ForegroundColor Green
                Write-Host ""
                Write-Host "  PID:      $($process.Id)" -ForegroundColor Cyan
                Write-Host "  API:      http://localhost:$PORT" -ForegroundColor Cyan
                Write-Host ""
                $runningMsg = Get-Message "welcome.running" "Gateway is running in background!"
                Write-Host "  $runningMsg" -ForegroundColor Yellow
                Write-Host ""
                Show-Welcome
                $enterShellMsg2 = Get-Message "welcome.enter_shell" "您可以通过以下命令进入交互式命令行:"
                $shellCmd1 = Get-Message "welcome.shell_cmd1" ".\elr-gateway.ps1"
                $shellCmd2 = Get-Message "welcome.shell_cmd2" ".\elr-gateway.ps1 shell"
                $orMsg2 = Get-Message "welcome.or" "或"
                Write-Host "[INFO] $enterShellMsg2" -ForegroundColor Yellow
                Write-Host "  $shellCmd1" -ForegroundColor Cyan
                Write-Host "  $orMsg2" -ForegroundColor White
                Write-Host "  $shellCmd2" -ForegroundColor Cyan
                Write-Host ""
            } else {
                Write-Host ""
                Write-Host "============================================================" -ForegroundColor Red
                $failMsg3 = Get-Message "start.failed" "Gateway failed to start!"
                Write-Host "  [FAILED] $failMsg3" -ForegroundColor Red
                Write-Host "============================================================" -ForegroundColor Red
                Write-Host ""
                $nrMsg = Get-Message "start.not_responding" "Gateway not responding on port"
                Write-Host "[ERROR] $nrMsg $PORT" -ForegroundColor Red
                $checkLogsMsg = Get-Message "start.check_logs" "Check logs/elr-gateway.log for more info"
                Write-Host "[TIP] $checkLogsMsg" -ForegroundColor Yellow
                Write-Host ""
            }
        }
    } catch {
        $failProcMsg = Get-Message "start.failed_process" "Failed to start process"
        Write-Host "[ERROR] $failProcMsg" -ForegroundColor Red
    }
}

function Stop-Gateway {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    $t2 = Get-Message "stop.title" "Stopping elr-gateway..."
    Write-Host "  $t2" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host ""

    $s1Msg = Get-Message "stop.graceful" "Trying graceful shutdown via HTTP API..."
    Write-Host "[1/3] $s1Msg" -ForegroundColor Yellow
    try {
        if (Test-Connection) {
            $cs1Msg = Get-Message "stop.calling_shutdown" "Calling /actuator/shutdown..."
            Write-Host "[INFO] $cs1Msg" -ForegroundColor Yellow
            try {
                $response = Invoke-WebRequest -Uri "http://localhost:$PORT/actuator/shutdown" -Method POST -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop -ContentType "application/json" -Body "{}"
                if ($response.StatusCode -eq 200) {
                    $ok1Msg = Get-Message "stop.shutdown_ok" "Shutdown via API successful!"
                    Write-Host "[OK] $ok1Msg" -ForegroundColor Green
                    $ws1Msg = Get-Message "stop.waiting_stop" "Waiting 5 seconds..."
                    Write-Host "[INFO] $ws1Msg" -ForegroundColor Yellow
                    Start-Sleep -Seconds 5
                }
            } catch {}
        }
    } catch {}

    $stoppingProcMsg = Get-Message "stop.stopping_process" "Stopping process..."
    Write-Host "[2/3] $stoppingProcMsg" -ForegroundColor Yellow

    if (Test-Path $PID_FILE) {
        try {
            $savedPid = Get-Content $PID_FILE -ErrorAction SilentlyContinue
            if ($savedPid -and $savedPid -match '^\d+$' -and $savedPid -ne 0) {
                $pfTxt = Get-Message "stop.pid_found" "Found PID file"
                Write-Host "[INFO] " -NoNewline
                Write-Host $pfTxt -NoNewline -ForegroundColor Yellow
                Write-Host ": $savedPid"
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
            $piTxt = Get-Message "stop.port_in_use" "Port in use"
            Write-Host "[INFO] " -NoNewline
            Write-Host $piTxt -NoNewline -ForegroundColor Yellow
            Write-Host ": $PORT - $portPid"
            try {
                Start-Process -FilePath "taskkill" -ArgumentList "/PID $portPid /F /T" -NoNewWindow -Wait -ErrorAction Stop | Out-Null
                Start-Sleep -Seconds 2
            } catch {}
        }
    }

    $finalCleanupMsg = Get-Message "stop.final_cleanup" "Final cleanup..."
    Write-Host "[3/3] $finalCleanupMsg" -ForegroundColor Yellow
    Start-Sleep -Seconds 2

    if (Test-Path $PID_FILE) {
        Remove-Item $PID_FILE -Force -ErrorAction SilentlyContinue
    }

    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Green
    $d1Msg = Get-Message "stop.stopped" "Gateway stopped."
    Write-Host "  $d1Msg" -ForegroundColor Green
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host ""
}

function Get-Status {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    $t3 = Get-Message "status.title" "Gateway Status"
    Write-Host "  $t3" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host ""
    $proc = Get-NetTCPConnection -LocalPort $PORT -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($proc) {
        $procPid = $proc.OwningProcess
        $statusLabel = Get-Message "status.status_label" "Status"
        $ru1 = Get-Message "status.running" "Running"
        Write-Host "  " -NoNewline
        Write-Host $statusLabel -NoNewline
        Write-Host ":      " -NoNewline
        Write-Host $ru1 -ForegroundColor Green
        $pidLabel = Get-Message "status.pid" "PID"
        Write-Host "  " -NoNewline
        Write-Host $pidLabel -NoNewline
        Write-Host ":       " -NoNewline
        Write-Host $procPid -ForegroundColor Cyan
        $portLabel = Get-Message "status.port" "PORT"
        Write-Host "  " -NoNewline
        Write-Host $portLabel -NoNewline
        Write-Host ":      " -NoNewline
        Write-Host $PORT -ForegroundColor Cyan
        $apiLabel = Get-Message "status.api" "API"
        Write-Host "  " -NoNewline
        Write-Host $apiLabel -NoNewline
        Write-Host ":       " -NoNewline
        Write-Host "http://localhost:$PORT" -ForegroundColor Cyan
    } else {
        $statusLabel = Get-Message "status.status_label" "Status"
        $st1 = Get-Message "status.stopped" "Stopped"
        Write-Host "  " -NoNewline
        Write-Host $statusLabel -NoNewline
        Write-Host ":      " -NoNewline
        Write-Host $st1 -ForegroundColor Red
    }
    Write-Host ""
}

function Get-Logs {
    $logPath = Join-Path -Path $ScriptDir -ChildPath "logs\elr-gateway.log"
    if (Test-Path $logPath) {
        Write-Host ""
        Write-Host "============================================================" -ForegroundColor Cyan
        $lt1 = Get-Message "log.title" "Recent Logs"
        Write-Host "  $lt1 (last 30 lines)" -ForegroundColor Cyan
        Write-Host "============================================================" -ForegroundColor Cyan
        Write-Host ""
        Get-Content $logPath -Tail 30
        Write-Host ""
    } else {
        $lnTxt = Get-Message "log.notfound" "Log file not found"
        Write-Host "[WARN] $lnTxt" -ForegroundColor Yellow
    }
}

function Get-Routes {
    param([string]$RouteId="")
    try {
        if ($RouteId) {
            $response = Invoke-GatewayApi -Method "GET" -Endpoint "/routes/$RouteId"
            if ($null -ne $response) {
                if ($response.success -eq $true) {
                    Write-Host ""
                    Write-Host "============================================================" -ForegroundColor Cyan
                    $dtTitle = Get-Message "routes.detail_title" "Route Detail"
                    Write-Host "  $dtTitle" -ForegroundColor Cyan
                    Write-Host "============================================================" -ForegroundColor Cyan
                    Write-Host ""
                    $route = $response.route
                    if ($route) {
                        $idLabel = Get-Message "routes.id" "Route ID"
                        $svcLabel = Get-Message "routes.service" "Service"
                        $ptnLabel = Get-Message "routes.pattern" "Path Pattern"
                        Write-Host "  $idLabel`:     $($route.routeId)" -ForegroundColor White
                        Write-Host "  $svcLabel`:    $($route.serviceName)" -ForegroundColor White
                        Write-Host "  $ptnLabel`:   $($route.pathPattern)" -ForegroundColor White
                    }
                    Write-Host ""
                } else {
                    Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                    Write-Host $response.message
                }
            } else {
                Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                $ukTxt = Get-Message "api.error" "API request failed"
                Write-Host $ukTxt
            }
        } else {
            $response = Invoke-GatewayApi -Method "GET" -Endpoint "/routes"
            if ($null -ne $response) {
                if ($response.success -eq $true) {
                    Write-Host ""
                    Write-Host "============================================================" -ForegroundColor Cyan
                    $rtTitle = Get-Message "routes.title" "Route List"
                    Write-Host "  $rtTitle" -ForegroundColor Cyan
                    Write-Host "============================================================" -ForegroundColor Cyan
                    Write-Host ""
                    $countLabel = Get-Message "routes.count" "Total"
                    Write-Host "  $countLabel`: $($response.count)" -ForegroundColor Yellow
                    Write-Host ""
                    $routes = $response.routes
                    if ($routes -and $routes.Count -gt 0) {
                        foreach ($route in $routes) {
                            $routeId = $route.routeId
                            $detailResp = Invoke-GatewayApi -Method "GET" -Endpoint "/routes/$routeId"
                            if ($null -ne $detailResp -and $detailResp.success -eq $true) {
                                $detail = $detailResp.route
                                if ($detail) {
                                    Write-Host "============================================================" -ForegroundColor Green
                                    $idLabel = Get-Message "routes.id" "Route ID"
                                    $nameLabel = "名称"
                                    $svcLabel = Get-Message "routes.service" "Service"
                                    $ptnLabel = Get-Message "routes.pattern" "Pattern"
                                    $methodLabel = "方法"
                                    $authLabel = "需要认证"
                                    $wlLabel = "白名单"
                                    $prioLabel = "优先级"
                                    $descLabel = "描述"
                                    Write-Host "  $idLabel`:     " -NoNewline -ForegroundColor Cyan
                                    Write-Host $detail.routeId -ForegroundColor White
                                    if ($detail.routeName) {
                                        Write-Host "  $nameLabel`:     " -NoNewline -ForegroundColor Cyan
                                        Write-Host $detail.routeName -ForegroundColor White
                                    }
                                    Write-Host "  $svcLabel`:    " -NoNewline -ForegroundColor Cyan
                                    Write-Host $detail.serviceName -ForegroundColor White
                                    Write-Host "  $ptnLabel`:   " -NoNewline -ForegroundColor Cyan
                                    Write-Host $detail.pathPattern -ForegroundColor White
                                    if ($detail.methodPattern) {
                                        Write-Host "  $methodLabel`:    " -NoNewline -ForegroundColor Cyan
                                        Write-Host $detail.methodPattern -ForegroundColor White
                                    }
                                    Write-Host "  $authLabel`: " -NoNewline -ForegroundColor Cyan
                                    Write-Host $detail.requireAuth -ForegroundColor White
                                    Write-Host "  $wlLabel`:    " -NoNewline -ForegroundColor Cyan
                                    Write-Host $detail.whitelist -ForegroundColor White
                                    if ($detail.priority) {
                                        Write-Host "  $prioLabel`:   " -NoNewline -ForegroundColor Cyan
                                        Write-Host $detail.priority -ForegroundColor White
                                    }
                                    if ($detail.description) {
                                        Write-Host "  $descLabel`:    " -NoNewline -ForegroundColor Cyan
                                        Write-Host $detail.description -ForegroundColor White
                                    }
                                    Write-Host "============================================================" -ForegroundColor Green
                                    Write-Host ""
                                }
                            }
                        }
                    }
                } else {
                    Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                    Write-Host $response.message
                }
            } else {
                Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                $ukTxt = Get-Message "api.error" "API request failed"
                Write-Host $ukTxt
            }
        }
    } catch {
        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
        Write-Host $_.Exception.Message
    }
}

function Reload-Routes {
    try {
        $response = Invoke-GatewayApi -Method "POST" -Endpoint "/routes/reload"
        if ($null -ne $response -and $response.success -eq $true) {
            Write-Host "[OK] " -NoNewline -ForegroundColor Green
            Write-Host $response.message
        } else {
            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
        }
    } catch {
        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
        Write-Host $_.Exception.Message
    }
}

function Get-Config {
    try {
        $response = Invoke-GatewayApi -Method "GET" -Endpoint "/config"
        if ($null -ne $response -and $response.success -eq $true) {
            Write-Host ""
            Write-Host "============================================================" -ForegroundColor Cyan
            $cfgTitle = Get-Message "config.title" "Current Configuration"
            Write-Host "  $cfgTitle" -ForegroundColor Cyan
            Write-Host "============================================================" -ForegroundColor Cyan
            Write-Host ""
            $cfg = $response.config
            if ($cfg) {
                $appNameLabel = Get-Message "config.app_name" "App Name"
                $portLabel = Get-Message "config.port" "Port"
                $dsLabel = Get-Message "config.datasource" "DataSource"
                Write-Host "  $appNameLabel`: " -NoNewline -ForegroundColor Cyan
                Write-Host $cfg.appName
                Write-Host "  $portLabel`:      " -NoNewline -ForegroundColor Cyan
                Write-Host $cfg.port
                Write-Host "  $dsLabel`:     " -NoNewline -ForegroundColor Cyan
                Write-Host $cfg.dataSource
            }
            Write-Host ""
        } else {
            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
        }
    } catch {
        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
        Write-Host $_.Exception.Message
    }
}

function Get-DbConfig {
    try {
        $response = Invoke-GatewayApi -Method "GET" -Endpoint "/db"
        if ($null -ne $response -and $response.success -eq $true) {
            Write-Host ""
            Write-Host "============================================================" -ForegroundColor Cyan
            $dbTitle = Get-Message "db.title" "Database Configuration"
            Write-Host "  $dbTitle" -ForegroundColor Cyan
            Write-Host "============================================================" -ForegroundColor Cyan
            Write-Host ""
            $db = $response.config
            if ($db) {
                $statusLabel = Get-Message "db.status" "Status"
                $hostLabel = Get-Message "db.host" "Host"
                $dbportLabel = Get-Message "db.dbport" "Port"
                $dbnameLabel = Get-Message "db.database" "Database"
                Write-Host "  $statusLabel`:    " -NoNewline -ForegroundColor Cyan
                if ($db.enabled -eq $true) {
                    $enMsg = Get-Message "db.enabled" "Enabled"
                    Write-Host $enMsg -ForegroundColor Green
                } else {
                    $disMsg = Get-Message "db.disabled" "Disabled"
                    Write-Host $disMsg -ForegroundColor Red
                }
                Write-Host "  $hostLabel`:     " -NoNewline -ForegroundColor Cyan
                Write-Host $db.host
                Write-Host "  $dbportLabel`:     " -NoNewline -ForegroundColor Cyan
                Write-Host $db.port
                Write-Host "  $dbnameLabel`:   " -NoNewline -ForegroundColor Cyan
                Write-Host $db.database
            }
            Write-Host ""
        } else {
            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
        }
    } catch {
        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
        Write-Host $_.Exception.Message
    }
}

function Sync-Routes {
    try {
        $response = Invoke-GatewayApi -Method "POST" -Endpoint "/sync"
        if ($null -ne $response -and $response.success -eq $true) {
            Write-Host "[OK] " -NoNewline -ForegroundColor Green
            Write-Host $response.message
        } else {
            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
        }
    } catch {
        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
        Write-Host $_.Exception.Message
    }
}

function Get-ApiLogs {
    param([string]$Type="recent")
    try {
        $endpoint = if ($Type -eq "error") { "/logs/error" } else { "/logs" }
        $response = Invoke-GatewayApi -Method "GET" -Endpoint $endpoint
        if ($null -ne $response -and $response.success -eq $true) {
            Write-Host ""
            Write-Host "============================================================" -ForegroundColor Cyan
            if ($Type -eq "error") {
                $logTitle = Get-Message "log.error_title" "Error Logs"
            } else {
                $logTitle = Get-Message "log.title" "Recent Logs"
            }
            Write-Host "  $logTitle" -ForegroundColor Cyan
            Write-Host "============================================================" -ForegroundColor Cyan
            Write-Host ""
            $countLabel = Get-Message "log.count" "Count"
            Write-Host "  $countLabel`: $($response.count)" -ForegroundColor Yellow
            Write-Host ""
            $logs = $response.logs
            if ($logs -and $logs.Count -gt 0) {
                foreach ($log in $logs) {
                    if ($Type -eq "error") {
                        Write-Host $log -ForegroundColor Red
                    } else {
                        Write-Host $log
                    }
                }
            }
            Write-Host ""
        } else {
            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
        }
    } catch {
        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
        Write-Host $_.Exception.Message
    }
}

function Search-Logs {
    param([string]$Keyword="")
    if (-not $Keyword) {
        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
        $kwLabel = Get-Message "log.keyword" "Keyword"
        Write-Host "$kwLabel is required"
        return
    }
    try {
        $response = Invoke-GatewayApi -Method "GET" -Endpoint "/logs/search?keyword=$([Uri]::EscapeDataString($Keyword))"
        if ($null -ne $response -and $response.success -eq $true) {
            Write-Host ""
            Write-Host "============================================================" -ForegroundColor Cyan
            $searchTitle = Get-Message "log.search_title" "Search Results"
            Write-Host "  $searchTitle" -ForegroundColor Cyan
            Write-Host "============================================================" -ForegroundColor Cyan
            Write-Host ""
            $kwLabel = Get-Message "log.keyword" "Keyword"
            $countLabel = Get-Message "log.count" "Count"
            Write-Host "  $kwLabel`: $Keyword" -ForegroundColor Yellow
            Write-Host "  $countLabel`: $($response.count)" -ForegroundColor Yellow
            Write-Host ""
            $logs = $response.logs
            if ($logs -and $logs.Count -gt 0) {
                foreach ($log in $logs) {
                    Write-Host $log
                }
            }
            Write-Host ""
        } else {
            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
        }
    } catch {
        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
        Write-Host $_.Exception.Message
    }
}

function Start-Shell {
    Write-Host ""
    if (-not (Test-Connection)) {
        $ecTxt = Get-Message "api.cannot_connect" "Cannot connect to gateway"
        Write-Host "[ERROR] $ecTxt" -ForegroundColor Red
        $psTxt = Get-Message "cmd.please_start_shell" "Please start gateway first"
        Write-Host "[TIP] " -NoNewline
        Write-Host $psTxt -NoNewline -ForegroundColor Yellow
        Write-Host ": .\elr-gateway.ps1 start"
        return
    }
    Show-Welcome
    $running = $true
    while ($running) {
        $pr1 = Get-Message "cmd.prompt" "[elr-gateway] $ "
        $inputLine = Read-Host -Prompt $pr1
        if ([string]::IsNullOrWhiteSpace($inputLine)) {
            continue
        }
        $parts = $inputLine.Trim() -split '\s+', 2
        $cmd = $parts[0].ToLower()
        $arg = if ($parts.Count -gt 1) { $parts[1] } else { "" }

        switch ($cmd) {
            "help" { Show-Welcome }
            "?" { Show-Welcome }
            "status" { Get-Status; Get-CliHeader }
            "routes" {
                if ($arg) {
                    Get-Routes -RouteId $arg
                } else {
                    Get-Routes
                }
                Get-CliHeader
            }
            "reload" { Reload-Routes; Get-CliHeader }
            "config" { Get-Config; Get-CliHeader }
            "db" {
                if ($arg -eq "enable") {
                    try {
                        $response = Invoke-GatewayApi -Method "POST" -Endpoint "/db/enable"
                        if ($null -ne $response -and $response.success -eq $true) {
                            Write-Host "[OK] " -NoNewline -ForegroundColor Green
                            Write-Host $response.message
                        } else {
                            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
                        }
                    } catch {
                        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                        Write-Host $_.Exception.Message
                    }
                } elseif ($arg -eq "disable") {
                    try {
                        $response = Invoke-GatewayApi -Method "POST" -Endpoint "/db/disable"
                        if ($null -ne $response -and $response.success -eq $true) {
                            Write-Host "[OK] " -NoNewline -ForegroundColor Green
                            Write-Host $response.message
                        } else {
                            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
                        }
                    } catch {
                        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                        Write-Host $_.Exception.Message
                    }
                } elseif ($arg -eq "test") {
                    try {
                        $response = Invoke-GatewayApi -Method "POST" -Endpoint "/db/test"
                        if ($null -ne $response -and $response.success -eq $true) {
                            Write-Host "[OK] " -NoNewline -ForegroundColor Green
                            Write-Host $response.message
                        } else {
                            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
                        }
                    } catch {
                        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                        Write-Host $_.Exception.Message
                    }
                } elseif ($arg -eq "schema") {
                    try {
                        $response = Invoke-GatewayApi -Method "GET" -Endpoint "/db/schema"
                        if ($null -ne $response -and $response.success -eq $true) {
                            Write-Host ""
                            Write-Host "============================================================" -ForegroundColor Cyan
                            Write-Host "  数据库表结构" -ForegroundColor Cyan
                            Write-Host "============================================================" -ForegroundColor Cyan
                            Write-Host ""
                            $schemas = $response.schemas
                            if ($schemas -and $schemas.Count -gt 0) {
                                foreach ($schema in $schemas) {
                                    Write-Host "表名: $($schema.table)" -ForegroundColor Yellow
                                    Write-Host "描述: $($schema.description)" -ForegroundColor White
                                    Write-Host "字段:"
                                    foreach ($column in $schema.columns) {
                                        Write-Host "  - $($column.name) ($($column.type)) $($column.description)"
                                    }
                                    Write-Host ""
                                }
                            }
                        } else {
                            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
                        }
                    } catch {
                        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                        Write-Host $_.Exception.Message
                    }
                } else {
                    Get-DbConfig
                }
                Get-CliHeader
            }
            "sync" {
                if ($arg -eq "data") {
                    try {
                        $response = Invoke-GatewayApi -Method "POST" -Endpoint "/sync/data"
                        if ($null -ne $response -and $response.success -eq $true) {
                            Write-Host "[OK] " -NoNewline -ForegroundColor Green
                            Write-Host $response.message
                        } else {
                            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                            if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
                        }
                    } catch {
                        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                        Write-Host $_.Exception.Message
                    }
                } else {
                    Sync-Routes
                }
                Get-CliHeader
            }
            "keys" {
                try {
                    $response = Invoke-GatewayApi -Method "GET" -Endpoint "/admin/keys"
                    if ($null -ne $response -and $response.success -eq $true) {
                        Write-Host ""
                        Write-Host "============================================================" -ForegroundColor Cyan
                        Write-Host "  管理员密钥" -ForegroundColor Cyan
                        Write-Host "============================================================" -ForegroundColor Cyan
                        Write-Host ""
                        $admins = $response.admins
                        if ($admins -and $admins.Count -gt 0) {
                            foreach ($admin in $admins) {
                                Write-Host "用户名: $($admin.username)" -ForegroundColor Yellow
                                Write-Host "角色: $($admin.role)" -ForegroundColor White
                                Write-Host "密钥: $($admin.secretKey)" -ForegroundColor White
                                Write-Host ""
                            }
                        }
                    } else {
                        Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                        if ($response) { Write-Host $response.message } else { Write-Host "Failed" }
                    }
                } catch {
                    Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                    Write-Host $_.Exception.Message
                }
                Get-CliHeader
            }
            "login" {
                $parts = $arg -split '\s+'
                if ($parts.Count -lt 2) {
                    Write-Host "  用法: login <用户名> <密码> [令牌]" -ForegroundColor Yellow
                    continue
                }
                $username = $parts[0]
                $password = $parts[1]
                $token = if ($parts.Count -gt 2) { $parts[2] } else { $null }
                
                try {
                    $body = @{
                        username = $username
                        password = $password
                    }
                    if ($token) {
                        $body.token = $token
                    }
                    $jsonBody = $body | ConvertTo-Json
                    $response = Invoke-WebRequest -Uri "http://localhost:$PORT/auth/login" -Method POST -Body $jsonBody -ContentType "application/json" -UseBasicParsing -TimeoutSec 5
                    if ($response.StatusCode -eq 200) {
                        $content = $response.Content
                        $result = $content | ConvertFrom-Json
                        if ($result.success -eq $true) {
                            Write-Host ""
                            Write-Host "登录成功！" -ForegroundColor Green
                            Write-Host "会话令牌：$($result.token)" -ForegroundColor Cyan
                            Write-Host "过期时间：$($result.expiresIn)秒" -ForegroundColor Cyan
                            Write-Host ""
                            Write-Host "登录管理员：$($result.username)" -ForegroundColor Yellow
                            if ($result.role -eq 'SUPER_ADMIN') {
                                Write-Host "管理员身份：超级管理员" -ForegroundColor Yellow
                            } else {
                                Write-Host "管理员身份：$($result.role)" -ForegroundColor Yellow
                            }
                            Write-Host "管理员令牌：$($result.token)" -ForegroundColor Yellow
                            Write-Host ""
                            
                            # 保存登录状态
                            Save-LoginSession -session $result
                            $Global:LoginSession = $result
                        } else {
                            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                            Write-Host $result.message
                        }
                    } else {
                        Write-Host "[ERROR] 登录失败，状态码: $($response.StatusCode)" -ForegroundColor Red
                    }
                } catch {
                    Write-Host "[ERROR] 登录失败: $($_.Exception.Message)" -ForegroundColor Red
                }
            }
            "logout" {
                try {
                    $response = Invoke-WebRequest -Uri "http://localhost:$PORT/auth/logout" -Method POST -Body "{}" -ContentType "application/json" -UseBasicParsing -TimeoutSec 5
                    if ($response.StatusCode -eq 200) {
                        $content = $response.Content
                        $result = $content | ConvertFrom-Json
                        if ($result.success -eq $true) {
                            Write-Host "[OK] " -NoNewline -ForegroundColor Green
                            Write-Host $result.message
                        } else {
                            Write-Host "[ERROR] " -NoNewline -ForegroundColor Red
                            Write-Host $result.message
                        }
                    } else {
                        Write-Host "[ERROR] 登出失败，状态码: $($response.StatusCode)" -ForegroundColor Red
                    }
                } catch {
                    Write-Host "[ERROR] 登出失败: $($_.Exception.Message)" -ForegroundColor Red
                } finally {
                    # 清除本地登录状态
                    Clear-LoginSession
                }
            }
            "log" {
                if ($arg -eq "error") {
                    Get-ApiLogs -Type "error"
                } elseif ($arg) {
                    Search-Logs -Keyword $arg
                } else {
                    Get-ApiLogs -Type "recent"
                }
                Get-CliHeader
            }
            "clear" { Clear-Host; Show-Welcome }
            "quit" {
                $gb2Msg = Get-Message "welcome.goodbye" "Goodbye!"
                Write-Host "[INFO] $gb2Msg" -ForegroundColor Cyan
                $running = $false
            }
            default {
                $ukTxt = Get-Message "cmd.unknown" "Unknown command"
                Write-Host "[ERROR] " -NoNewline
                Write-Host $ukTxt -NoNewline -ForegroundColor Red
                Write-Host ": $cmd"
                $htTxt = Get-Message "cmd.help_tip" "Type help for available commands"
                Write-Host "[TIP] $htTxt" -ForegroundColor Yellow
            }
        }
    }
}

if (-not $Action) {
    $Action = "shell"
}

switch ($Action.ToLower()) {
    "start" { Start-Gateway }
    "stop" { Stop-Gateway }
    "restart" { Stop-Gateway; Start-Sleep -Seconds 2; Start-Gateway }
    "status" { Get-Status }
    "log" { Get-Logs }
    "shell" { Start-Shell }
    "help" { Show-Help }
    default { Show-Help }
}