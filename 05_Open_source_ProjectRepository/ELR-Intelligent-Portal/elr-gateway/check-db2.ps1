$env:JAVA_HOME = "D:\jdk-21.0.10"
$env:PATH = "$env:JAVA_HOME\bin;$env:PATH"

# Get the SQLite JDBC driver path from the JAR
$jarPath = "target\elr-gateway-1.0.0.jar"

# List of JDBC driver classes
$sqliteDriverClass = "org.sqlite.JDBC"

# Copy JDBC driver to temp location
$tempDir = [System.IO.Path]::GetTempPath()
$driverPath = "$tempDir\sqlite-jdbc.jar"

# Extract sqlite-jdbc from the Spring Boot JAR
Write-Host "Extracting SQLite JDBC driver..."
$process = Start-Process -FilePath "java" -ArgumentList "-xvf", $jarPath, "-C", $tempDir -NoNewWindow -Wait -PassThru

# Find the sqlite-jdbc jar
Get-ChildItem -Path $tempDir -Filter "sqlite*.jar" -Recurse | ForEach-Object {
    if ($_.Name -match "sqlite-jdbc") {
        $driverPath = $_.FullName
        break
    }
}

Write-Host "SQLite JDBC driver: $driverPath"

# Add the JDBC driver to PowerShell
Add-Type -Path $driverPath

$dbPath = "data\elr-gateway_db.odb"

if (Test-Path $dbPath) {
    Write-Host ""
    Write-Host "Database file found: $dbPath"
    Write-Host ""

    $conn = New-Object $sqliteDriverClass("jdbc:sqlite:$dbPath")
    $conn.Open()

    # Check if creator column exists
    $cmd = $conn.CreateCommand()
    $cmd.CommandText = "PRAGMA table_info(gateway_admin)"
    $reader = $cmd.ExecuteReader()

    Write-Host "gateway_admin table structure:"
    $columns = @()
    while ($reader.Read()) {
        $colName = $reader.GetString(1)
        $colType = $reader.GetString(2)
        $columns += $colName
        Write-Host "  $colName ($colType)"
    }
    $reader.Close()

    Write-Host ""

    if ($columns -contains "creator") {
        Write-Host "Column 'creator' EXISTS" -ForegroundColor Green
    } else {
        Write-Host "Column 'creator' DOES NOT EXIST" -ForegroundColor Red
    }

    Write-Host ""

    # Query all admins
    $cmd2 = $conn.CreateCommand()
    $cmd2.CommandText = "SELECT id, username, role, creator FROM gateway_admin"
    $reader2 = $cmd2.ExecuteReader()

    Write-Host "Admin accounts:"
    while ($reader2.Read()) {
        $id = $reader2.GetInt32(0)
        $username = $reader2.GetString(1)
        $role = $reader2.GetString(2)
        $creator = if ($reader2.IsDBNull(3)) { "NULL" } else { $reader2.GetString(3) }
        Write-Host "  ID: $id, Username: $username, Role: $role, Creator: $creator"
    }
    $reader2.Close()

    $conn.Close()
} else {
    Write-Host "Database file NOT found: $dbPath" -ForegroundColor Red
}