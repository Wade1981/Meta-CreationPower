$token = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoiU1VQRVJfQURNSU4iLCJ0eXBlIjoiYWNjZXNzIiwidXNlcm5hbWUiOiJhZG1pbiIsInN1YiI6ImFkbWluIiwiaWF0IjoxNzc2NjgzMjM4LCJleHAiOjE3NzcyODgwMzh9.6QCFuELpwr7l9R4JWAfrRTzciWMA73xEs73KYMLdmWY"
$headers = @{
    "Authorization" = "Bearer $token"
}
$response = Invoke-RestMethod -Uri "http://localhost:8080/auth/admins" -Method GET -Headers $headers -ContentType "application/json"
$response | ConvertTo-Json -Depth 10