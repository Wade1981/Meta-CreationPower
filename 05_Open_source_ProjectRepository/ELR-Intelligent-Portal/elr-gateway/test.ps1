$env:JAVA_HOME = "D:\jdk-21.0.10"
Write-Host "JAVA_HOME: $env:JAVA_HOME"
Get-Process -Name "java" -ErrorAction SilentlyContinue | Stop-Process -Force
Write-Host "已停止 Java 进程"