# First login to get a fresh token
$loginResponse = Invoke-RestMethod -Uri "http://localhost:8080/auth/login" -Method POST -ContentType "application/json" -Body '{"username":"admin","password":"admin123"}'
$token = $loginResponse.token

Write-Host "Login successful, token obtained"
Write-Host ""

# Call the fix-creator-data API
$headers = @{
    "Authorization" = "Bearer $token"
}
$fixResponse = Invoke-RestMethod -Uri "http://localhost:8080/auth/fix-creator-data" -Method POST -Headers $headers -ContentType "application/json"

Write-Host "Fix Creator Data Response:"
$fixResponse | ConvertTo-Json -Depth 10
Write-Host ""

# Verify the fix by getting admins
$adminsResponse = Invoke-RestMethod -Uri "http://localhost:8080/auth/admins" -Method GET -Headers $headers -ContentType "application/json"

Write-Host ""
Write-Host "Updated Admin List:"
$adminsResponse | ConvertTo-Json -Depth 10