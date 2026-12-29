# ELR 三平台编译矩阵
# 用法: powershell -ExecutionPolicy Bypass -File build_matrix.ps1
# 产物输出到项目根 build/ 目录（该目录已在 .gitignore 中，不会提交）

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$cliDir = Join-Path $root "cli"
$outDir = Join-Path $root "build"

# Go 可执行文件：优先 PATH，其次临时工具链路径
$go = (Get-Command go -ErrorAction SilentlyContinue).Source
if (-not $go) {
    $candidate = Join-Path $env:TEMP "go1.25.0\go\bin\go.exe"
    if (Test-Path $candidate) { $go = $candidate }
}
if (-not $go) { throw "go not found in PATH or $env:TEMP\go1.25.0\go\bin\go.exe" }

$env:GOPROXY = "https://goproxy.cn,direct"
$env:CGO_ENABLED = "0"

if (-not (Test-Path $outDir)) { New-Item -ItemType Directory -Path $outDir | Out-Null }

$targets = @(
    @{ GOOS = "windows"; GOARCH = "amd64"; Output = "elr-windows-amd64.exe" },
    @{ GOOS = "linux";   GOARCH = "amd64"; Output = "elr-linux-amd64" },
    @{ GOOS = "darwin";  GOARCH = "arm64"; Output = "elr-darwin-arm64" }
)

$results = @()
Push-Location $cliDir
try {
    foreach ($t in $targets) {
        $env:GOOS = $t.GOOS
        $env:GOARCH = $t.GOARCH
        $out = Join-Path $outDir $t.Output
        Write-Host "Building $($t.GOOS)/$($t.GOARCH) ..."
        & $go build -p 2 -o $out . 2>&1 | Write-Host
        $ok = ($LASTEXITCODE -eq 0)
        $size = 0
        if ($ok) { $size = (Get-Item $out).Length }
        $results += [PSCustomObject]@{
            Target = "$($t.GOOS)/$($t.GOARCH)"
            Result = $(if ($ok) { "OK" } else { "FAILED" })
            SizeMB = [math]::Round($size / 1MB, 1)
            Output = $out
        }
    }
} finally {
    Pop-Location
    Remove-Item Env:GOOS -ErrorAction SilentlyContinue
    Remove-Item Env:GOARCH -ErrorAction SilentlyContinue
}

Write-Host ""
$results | Format-Table -AutoSize
if ($results.Result -contains "FAILED") { exit 1 }
