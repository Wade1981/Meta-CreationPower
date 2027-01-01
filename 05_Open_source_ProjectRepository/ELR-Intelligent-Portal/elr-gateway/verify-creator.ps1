$loginResponse = Invoke-RestMethod -Uri "http://localhost:8080/auth/login" -Method POST -ContentType "application/json" -Body '{"username":"admin","password":"admin123"}'
$token = $loginResponse.token

$headers = @{
    "Authorization" = "Bearer $token"
}

$adminsResponse = Invoke-RestMethod -Uri "http://localhost:8080/auth/admins" -Method GET -Headers $headers -ContentType "application/json"

Write-Host "Admin List with Creator:"
$adminsResponse.admins | ForEach-Object {
    Write-Host "Username: $($_.username), Role: $($_.role), Creator: $($_.creator)"
}