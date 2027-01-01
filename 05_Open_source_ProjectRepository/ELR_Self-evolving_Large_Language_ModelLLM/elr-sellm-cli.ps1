# ELR-SELLM CLI - 简化版本
# 使用方法: powershell -ExecutionPolicy Bypass -File elr-sellm-cli.ps1 [命令]

param(
    [Parameter(Position=0)]
    [string]$Command = "help"
)

# API 配置
$baseUrl = "http://localhost:8083/api/v1"

Write-Host ""
Write-Host "============================================="
Write-Host "ELR-SELLM CLI"
Write-Host "============================================="
Write-Host ""

switch ($Command.ToLower()) {
    "help" {
        Write-Host "用法:"
        Write-Host "  .\elr-sellm-cli.ps1 help         - 显示帮助"
        Write-Host "  .\elr-sellm-cli.ps1 status       - 检查服务状态"
        Write-Host "  .\elr-sellm-cli.ps1 model-status - 检查模型状态"
        Write-Host "  .\elr-sellm-cli.ps1 load-model   - 加载模型"
        Write-Host "  .\elr-sellm-cli.ps1 generate     - 生成文本"
        Write-Host "  .\elr-sellm-cli.ps1 chat         - 对话交互"
        Write-Host ""
    }
    
    "status" {
        Write-Host "[检查服务状态...]"
        try {
            $response = Invoke-RestMethod -Uri "$baseUrl/health" -Method GET -ErrorAction Stop
            $response | ConvertTo-Json -Depth 3
        }
        catch {
            Write-Host "错误: " $_.Exception.Message
        }
        Write-Host ""
    }
    
    "model-status" {
        Write-Host "[检查模型状态...]"
        try {
            $response = Invoke-RestMethod -Uri "$baseUrl/model/status" -Method GET -ErrorAction Stop
            $response | ConvertTo-Json -Depth 3
        }
        catch {
            Write-Host "错误: " $_.Exception.Message
        }
        Write-Host ""
    }
    
    "load-model" {
        Write-Host "[加载模型...]"
        Write-Host "注意: 这可能需要一些时间"
        Write-Host ""
        try {
            $url1 = "$baseUrl/model/load?model_name=distilgpt2"
            $url2 = 'load_in_8bit=True'
            $url = $url1 + '&' + $url2
            $response = Invoke-RestMethod -Uri $url -Method POST -ErrorAction Stop
            $response | ConvertTo-Json -Depth 3
        }
        catch {
            Write-Host "错误: " $_.Exception.Message
        }
        Write-Host ""
    }
    
    "generate" {
        Write-Host "[文本生成]"
        $prompt = Read-Host "请输入提示词"
        Write-Host ""
        
        $body = @{
            prompt = $prompt
            max_length = 100
            temperature = 0.7
            top_p = 0.9
        } | ConvertTo-Json
        
        try {
            $response = Invoke-RestMethod -Uri "$baseUrl/generate" -Method POST -Body $body -ContentType "application/json" -ErrorAction Stop
            Write-Host "生成结果:"
            Write-Host $response.generated_text
        }
        catch {
            Write-Host "错误: " $_.Exception.Message
        }
        Write-Host ""
    }
    
    "chat" {
        Write-Host "[对话交互]"
        $message = Read-Host "请输入消息"
        Write-Host ""
        
        $body = @{
            message = $message
        } | ConvertTo-Json
        
        try {
            $response = Invoke-RestMethod -Uri "$baseUrl/chat" -Method POST -Body $body -ContentType "application/json" -ErrorAction Stop
            Write-Host "回复:"
            Write-Host $response.response
        }
        catch {
            Write-Host "错误: " $_.Exception.Message
        }
        Write-Host ""
    }
    
    default {
        Write-Host "未知命令: $Command"
        Write-Host ""
        Write-Host "运行 '.\elr-sellm-cli.ps1 help' 查看帮助"
        Write-Host ""
    }
}
