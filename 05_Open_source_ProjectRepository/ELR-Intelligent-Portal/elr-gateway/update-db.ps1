Add-Type -Path "target\elr-gateway-1.0.0.jar"
$dbPath = "data\elr-gateway_db.odb"
$conn = New-Object System.Data.SQLite.SQLiteConnection("Data Source=$dbPath;Version=3;")
$conn.Open()

$cmd = $conn.CreateCommand()
$cmd.CommandText = "ALTER TABLE gateway_admin ADD COLUMN creator TEXT"
$cmd.ExecuteNonQuery()

$cmd.Dispose()
$conn.Close()
Write-Host "Column creator added successfully"