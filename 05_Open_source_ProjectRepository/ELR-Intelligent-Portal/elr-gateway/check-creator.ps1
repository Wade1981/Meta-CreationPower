# Login first
$loginResponse = Invoke-RestMethod -Uri "http://localhost:8080/auth/login" -Method POST -ContentType "application/json" -Body '{"username":"admin","password":"admin123"}'
$token = $loginResponse.token

$headers = @{
    "Authorization" = "Bearer $token"
}

# Get admins
$adminsResponse = Invoke-RestMethod -Uri "http://localhost:8080/auth/admins" -Method GET -Headers $headers -ContentType "application/json"

Write-Host "Admin List:"
$adminsResponse.admins | ForEach-Object {
    Write-Host "  Username: $($_.username)"
    Write-Host "  Role: $($_.role)"
    Write-Host "  Creator: $($_.creator)"
    Write-Host "  Creator is null: $($_.creator -eq $null)"
    Write-Host "  Creator is empty: [TODO]"
    Write-Host ""
}