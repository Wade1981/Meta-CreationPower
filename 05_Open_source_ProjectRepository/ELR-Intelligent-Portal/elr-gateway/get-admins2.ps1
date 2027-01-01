$token = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoiU1VQRVJfQURNSU4iLCJ0eXBlIjoiYWNjZXNzIiwidXNlcm5hbWUiOiJhZG1pbiIsInN1YiI6ImFkbWluIiwiaWF0IjoxNzc2NjgzNTMxLCJleHAiOjE3NzcyODgzMzF9.88c0O8PfXhd_NNmTPRE8CDbBdoelv7Tu7Iy88MbcRHM"
$headers = @{
    "Authorization" = "Bearer $token"
}
$response = Invoke-RestMethod -Uri "http://localhost:8080/auth/admins" -Method GET -Headers $headers -ContentType "application/json"
$response | ConvertTo-Json -Depth 10