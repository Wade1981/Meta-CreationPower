Add-Type -AssemblyName System.Data.SQLite

$dbPath = "data\elr-gateway_db.odb"

if (Test-Path $dbPath) {
    Write-Host "Database file found: $dbPath"
    Write-Host ""

    $conn = New-Object System.Data.SQLite.SQLiteConnection("Data Source=$dbPath;Version=3;")
    $conn.Open()

    # Check if creator column exists
    $cmd = $conn.CreateCommand()
    $cmd.CommandText = "PRAGMA table_info(gateway_admin)"
    $reader = $cmd.ExecuteReader()

    Write-Host "gateway_admin table structure:"
    $columns = @()
    while ($reader.Read()) {
        $colName = $reader["name"]
        $colType = $reader["type"]
        $columns += $colName
        Write-Host "  $($reader['cid']): $($colName) ($($colType))"
    }
    $reader.Close()

    Write-Host ""

    # Check if creator column exists in the columns list
    if ($columns -contains "creator") {
        Write-Host "Column 'creator' EXISTS"
    } else {
        Write-Host "Column 'creator' DOES NOT EXIST"
    }

    Write-Host ""

    # Query all admins
    $cmd2 = $conn.CreateCommand()
    $cmd2.CommandText = "SELECT id, username, role, creator FROM gateway_admin"
    $reader2 = $cmd2.ExecuteReader()

    Write-Host "Admin accounts:"
    while ($reader2.Read()) {
        Write-Host "  ID: $($reader2['id']), Username: $($reader2['username']), Role: $($reader2['role']), Creator: $($reader2['creator'])"
    }
    $reader2.Close()

    $conn.Close()
} else {
    Write-Host "Database file NOT found: $dbPath"
}