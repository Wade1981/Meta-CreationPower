$loginResponse = Invoke-RestMethod -Uri "http://localhost:8080/auth/login" -Method POST -ContentType "application/json" -Body '{"username":"admin","password":"admin123"}'
$token = $loginResponse.token

$headers = @{
    "Authorization" = "Bearer $token"
}

$fixResponse = Invoke-RestMethod -Uri "http://localhost:8080/auth/fix-creator-data" -Method POST -Headers $headers -ContentType "application/json"
$fixResponse | ConvertTo-Json -Depth 10