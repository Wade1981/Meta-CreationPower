# ELR-SELLM CLI Tool
# Usage: powershell -ExecutionPolicy Bypass -File elr-sellm.ps1 <command>

# Set UTF-8 encoding
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$Command = $args[0]
if (-not $Command) { $Command = "help" }

$Global:apiBase = "http://localhost:8085/api/v1"
$Global:serverProcess = $null

# Chinese messages stored in variables to avoid encoding issues
$msg_help_title = "ELR-SELLM CLI Tool"
$msg_help_usage = "Usage"
$msg_help_commands = "Available commands"
$msg_help_examples = "Examples"
$msg_checking = "Checking..."
$msg_starting = "Starting server..."
$msg_stopping = "Stopping server..."
$msg_loading = "Loading model..."
$msg_unloading = "Unloading model..."
$msg_generating = "Text Generation"
$msg_chatting = "Chat"
$msg_error = "Error"
$msg_success = "Success"
$msg_model_loaded = "Model loaded"
$msg_model_unloaded = "Model unloaded"
$msg_model_not_loaded = "Model not loaded"
$msg_please_load_first = "Please run: load-model command first"
$msg_enter_prompt = "Enter prompt"
$msg_enter_message = "Enter message"
$msg_generated = "Generated text"
$msg_response = "Response"
$msg_service_status = "Service Status"
$msg_model_status = "Model Status"
$msg_loaded = "Loaded"
$msg_not_loaded = "Not Loaded"
$msg_memory_usage = "Memory Usage"
$msg_hint = "Hint"
$msg_please_load_model = "Please load model first"
$msg_note = "Note"
$msg_takes_time = "This may take some time, please wait"
$msg_unknown = "Unknown command"
$msg_server_running = "Server is running in background"
$msg_server_started = "Server started successfully"
$msg_server_stopped = "Server stopped"
$msg_server_not_running = "Server is not running"
$msg_server_already_running = "Server is already running"

function Show-Help {
    Write-Host ""
    Write-Host "============================================="
    Write-Host $msg_help_title
    Write-Host "============================================="
    Write-Host ""
    Write-Host "$msg_help_usage : .\$($MyInvocation.MyCommand.Name) <command>"
    Write-Host ""
    Write-Host "$msg_help_commands :"
    Write-Host "  start-server  - Start ELR-SELLM server in background"
    Write-Host "  stop-server   - Stop running ELR-SELLM server"
    Write-Host "  status        - $msg_service_status"
    Write-Host "  model-status  - $msg_model_status"
    Write-Host "  load-model    - Load model"
    Write-Host "  unload-model  - Unload model"
    Write-Host "  generate      - $msg_generating"
    Write-Host "  chat          - $msg_chatting"
    Write-Host "  help          - Show help"
    Write-Host ""
    Write-Host "$msg_help_examples :"
    Write-Host "  .\$($MyInvocation.MyCommand.Name) start-server"
    Write-Host "  .\$($MyInvocation.MyCommand.Name) status"
    Write-Host "  .\$($MyInvocation.MyCommand.Name) load-model"
    Write-Host "  .\$($MyInvocation.MyCommand.Name) chat"
    Write-Host ""
}

function Get-Status {
    Write-Host "[$msg_checking $msg_service_status...]" -ForegroundColor Cyan
    try {
        $result = Invoke-RestMethod -Uri "$Global:apiBase/health" -Method GET
        Write-Host ""
        Write-Host "$msg_service_status : $($result.status)" -ForegroundColor Green
        Write-Host "Service Name    : $($result.service)"
        Write-Host "Version         : $($result.version)"
        if ($result.modes) {
            Write-Host "Native Mode     : $($result.modes.native)"
            Write-Host "Advanced Mode   : $($result.modes.advanced)"
        }
        Write-Host ""
    }
    catch {
        Write-Host "$msg_error : " $_.Exception.Message -ForegroundColor Red
    }
}

function Get-ModelStatus {
    Write-Host "[$msg_checking $msg_model_status...]" -ForegroundColor Cyan
    try {
        $result = Invoke-RestMethod -Uri "$Global:apiBase/model/status" -Method GET
        Write-Host ""
        if ($result.is_loaded -eq $true) {
            Write-Host "$msg_model_status : $msg_loaded" -ForegroundColor Green
        } else {
            Write-Host "$msg_model_status : $msg_not_loaded" -ForegroundColor Yellow
        }
        if ($result.mode) {
            Write-Host "Model Mode      : $($result.mode)"
        }
        Write-Host "$msg_memory_usage : $($result.memory_usage)"
        Write-Host ""
        if ($result.is_loaded -eq $false) {
            Write-Host "$msg_hint : $msg_please_load_model" -ForegroundColor Yellow
        }
        Write-Host ""
    }
    catch {
        Write-Host "$msg_error : " $_.Exception.Message -ForegroundColor Red
    }
}

function Start-Server {
    Write-Host "[$msg_starting]" -ForegroundColor Green
    
    # Check if already running
    try {
        $null = Invoke-RestMethod -Uri "$Global:apiBase/health" -Method GET -TimeoutSec 2
        Write-Host ""
        Write-Host "$msg_error : $msg_server_already_running" -ForegroundColor Yellow
        return
    }
    catch {
        # Server not running, proceed
    }
    
    # Get script directory - try different methods
    $scriptDir = $PSScriptRoot
    if (-not $scriptDir) {
        $scriptDir = Get-Location
    }
    if (-not $scriptDir) {
        $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path -ErrorAction SilentlyContinue
    }
    
    if (-not $scriptDir) {
        Write-Host "$msg_error : Cannot determine script directory" -ForegroundColor Red
        return
    }
    
    $apiScript = Join-Path $scriptDir "api\main.py"
    
    if (-not (Test-Path $apiScript)) {
        Write-Host "$msg_error : API file not found: $apiScript" -ForegroundColor Red
        return
    }
    
    try {
        # Start uvicorn in background
        $process = Start-Process python -ArgumentList "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8085" `
            -WindowStyle Hidden -WorkingDirectory $scriptDir -PassThru
        
        $Global:serverProcess = $process
        
        Write-Host ""
        Write-Host "$msg_success : $msg_server_started!" -ForegroundColor Green
        Write-Host "$msg_service_status : http://localhost:8085"
        Write-Host "$msg_note : Server is running in background, you can continue using this terminal"
        Write-Host ""
        Write-Host "Waiting for server to be ready..." -ForegroundColor Yellow
        Start-Sleep -Seconds 3
        
        # Verify server started
        try {
            $null = Invoke-RestMethod -Uri "$Global:apiBase/health" -Method GET -TimeoutSec 10
            Write-Host "$msg_success : Server is ready!" -ForegroundColor Green
            Write-Host ""
        }
        catch {
            Write-Host "$msg_hint : Server may still be starting up, check status with: .\elr-sellm.ps1 status" -ForegroundColor Yellow
        }
    }
    catch {
        Write-Host "$msg_error : " $_.Exception.Message -ForegroundColor Red
    }
}

function Stop-Server {
    Write-Host "[$msg_stopping]" -ForegroundColor Cyan
    
    # Try to find and kill all python processes running uvicorn
    try {
        $pythonProcesses = Get-Process python -ErrorAction SilentlyContinue
        $killed = $false
        foreach ($proc in $pythonProcesses) {
            try {
                if ($proc.MainWindowTitle -like "*uvicorn*" -or $proc.CommandLine -like "*uvicorn*" -or $proc.CommandLine -like "*api.main*") {
                    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
                    $killed = $true
                }
            }
            catch {
                continue
            }
        }
        
        if ($Global:serverProcess) {
            try {
                Stop-Process -Id $Global:serverProcess.Id -Force -ErrorAction SilentlyContinue
                $Global:serverProcess = $null
                $killed = $true
            }
            catch {
                continue
            }
        }
        
        Write-Host ""
        Write-Host "$msg_success : $msg_server_stopped!" -ForegroundColor Green
        Write-Host ""
    }
    catch {
        Write-Host "$msg_error : " $_.Exception.Message -ForegroundColor Red
    }
}

function Load-Model {
    Write-Host "[$msg_loading]" -ForegroundColor Yellow
    Write-Host "$msg_note : $msg_takes_time"
    Write-Host ""
    try {
        $url = $Global:apiBase + "/model/load"
        $result = Invoke-RestMethod -Uri $url -Method POST
        Write-Host ""
        Write-Host "$msg_success : $msg_model_loaded!" -ForegroundColor Green
        Write-Host "Message : $($result.message)"
        if ($result.progress_endpoint) {
            Write-Host "Status  : Check progress at $($result.progress_endpoint)"
        }
        Write-Host ""
    }
    catch {
        Write-Host "$msg_error : " $_.Exception.Message -ForegroundColor Red
    }
}

function Unload-Model {
    Write-Host "[$msg_unloading]" -ForegroundColor Cyan
    try {
        $result = Invoke-RestMethod -Uri "$Global:apiBase/model/unload" -Method POST
        Write-Host ""
        Write-Host "$msg_success : $msg_model_unloaded!" -ForegroundColor Green
        Write-Host ""
    }
    catch {
        Write-Host "$msg_error : " $_.Exception.Message -ForegroundColor Red
    }
}

function Invoke-Generate {
    # Check model status first
    try {
        $status = Invoke-RestMethod -Uri "$Global:apiBase/model/status" -Method GET
        if ($status.is_loaded -eq $false) {
            Write-Host "$msg_error : $msg_model_not_loaded!" -ForegroundColor Red
            Write-Host "$msg_hint : $msg_please_load_first" -ForegroundColor Yellow
            return
        }
    }
    catch {
        Write-Host "$msg_error : Cannot check model status" -ForegroundColor Red
        return
    }
    
    Write-Host "[$msg_generating]" -ForegroundColor Cyan
    $prompt = Read-Host "$msg_enter_prompt"
    
    try {
        $body = @{
            prompt = $prompt
            max_length = 100
            temperature = 0.7
            top_p = 0.9
        }
        
        $jsonBody = $body | ConvertTo-Json
        $result = Invoke-RestMethod -Uri "$Global:apiBase/generate" -Method POST -Body $jsonBody -ContentType "application/json"
        
        Write-Host ""
        Write-Host "$msg_generated :" -ForegroundColor Green
        if ($result.results) {
            Write-Host $result.results[0]
        }
        else {
            Write-Host $result.generated_text
        }
        Write-Host ""
    }
    catch {
        Write-Host "$msg_error : " $_.Exception.Message -ForegroundColor Red
    }
}

function Invoke-Chat {
    # Check model status first
    try {
        $status = Invoke-RestMethod -Uri "$Global:apiBase/model/status" -Method GET
        if ($status.is_loaded -eq $false) {
            Write-Host "$msg_error : $msg_model_not_loaded!" -ForegroundColor Red
            Write-Host "$msg_hint : $msg_please_load_first" -ForegroundColor Yellow
            return
        }
    }
    catch {
        Write-Host "$msg_error : Cannot check model status" -ForegroundColor Red
        return
    }
    
    Write-Host "[$msg_chatting]" -ForegroundColor Cyan
    $message = Read-Host "$msg_enter_message"
    
    try {
        $body = @{
            message = $message
            conversation_id = "cli-session"
        }
        
        $jsonBody = $body | ConvertTo-Json
        $result = Invoke-RestMethod -Uri "$Global:apiBase/chat" -Method POST -Body $jsonBody -ContentType "application/json"
        
        Write-Host ""
        Write-Host "$msg_response :" -ForegroundColor Green
        Write-Host $result.response
        Write-Host ""
    }
    catch {
        Write-Host "$msg_error : " $_.Exception.Message -ForegroundColor Red
    }
}

# Execute command
switch ($Command.ToLower()) {
    "help" { Show-Help }
    "start-server" { Start-Server }
    "stop-server" { Stop-Server }
    "status" { Get-Status }
    "model-status" { Get-ModelStatus }
    "load-model" { Load-Model }
    "unload-model" { Unload-Model }
    "generate" { Invoke-Generate }
    "chat" { Invoke-Chat }
    default {
        Write-Host "$msg_error : $msg_unknown : $Command" -ForegroundColor Red
        Write-Host ""
        Show-Help
    }
}
