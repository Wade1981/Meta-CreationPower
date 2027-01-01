# ELR-SELLM 超简单CLI

Write-Host ""
Write-Host "============================================="
Write-Host "ELR-SELLM CLI"
Write-Host "============================================="
Write-Host ""

$baseUrl = "http://localhost:8083/api/v1"

# 检查服务状态
Write-Host "1. 检查服务状态..."
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/health" -Method GET
    Write-Host "   状态: " $response.status
}
catch {
    Write-Host "   错误: " $_.Exception.Message
}
Write-Host ""

# 检查模型状态
Write-Host "2. 检查模型状态..."
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/model/status" -Method GET
    Write-Host "   已加载: " $response.is_loaded
    if ($response.is_loaded -eq $false) {
        Write-Host "   提示: 模型未加载，请加载模型后才能使用生成/对话功能"
    }
}
catch {
    Write-Host "   错误: " $_.Exception.Message
}
Write-Host ""

Write-Host "============================================="
Write-Host "可用命令:"
Write-Host "  status        - 检查状态"
Write-Host "  model       - 模型操作"
Write-Host "  generate   - 生成文本"
Write-Host "  chat       - 对话"
Write-Host "============================================="
Write-Host ""
