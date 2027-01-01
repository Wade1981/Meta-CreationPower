$token = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoiU1VQRVJfQURNSU4iLCJ0eXBlIjoiYWNjZXNzIiwidXNlcm5hbWUiOiJhZG1pbiIsInN1YiI6ImFkbWluIiwiaWF0IjoxNzc2NjgzMjM4LCJleHAiOjE3NzcyODgwMzh9.6QCFuELpwr7l9R4JWAfrRTzciWMA73xEs73KYMLdmWY"
$headers = @{
    "Authorization" = "Bearer $token"
    "Content-Type" = "application/json"
}

# Update admin's creator to "system"
$body1 = '{"username":"admin","creator":"system"}'
$null

# Update x54sir's creator to "admin"
$body2 = '{"username":"x54sir","creator":"admin"}'
$null

# Update x54sirtest's creator to "x54sir"
$body3 = '{"username":"x54sirtest","creator":"x54sir"}'
$null

# Update x54sirtest12's creator to "x54sir"
$body4 = '{"username":"x54sirtest12","creator":"x54sir"}'
$null

Write-Host "Data update commands prepared"
Write-Host "Note: These updates need to be done via database directly"
Write-Host ""
Write-Host "Please update the database manually with:"
Write-Host "  UPDATE gateway_admin SET creator = 'system' WHERE username = 'admin'"
Write-Host "  UPDATE gateway_admin SET creator = 'admin' WHERE username = 'x54sir'"
Write-Host "  UPDATE gateway_admin SET creator = 'x54sir' WHERE username = 'x54sirtest'"
Write-Host "  UPDATE gateway_admin SET creator = 'x54sir' WHERE username = 'x54sirtest12'"