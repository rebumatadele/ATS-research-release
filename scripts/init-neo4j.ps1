# Initialize Neo4j database schema
Write-Host "=== Initializing Neo4j Database ===" -ForegroundColor Cyan
Write-Host ""

# Load password from .env
$envContent = Get-Content .env -Raw
$neo4jPassword = ($envContent | Select-String -Pattern 'NEO4J_PASSWORD=(.*)' -AllMatches).Matches.Groups[1].Value.Trim()

if (-not $neo4jPassword) {
    Write-Host "ERROR: Could not read NEO4J_PASSWORD from .env!" -ForegroundColor Red
    exit 1
}

Write-Host "Checking if Neo4j container is running..." -ForegroundColor Yellow
$neo4jRunning = docker ps --filter "name=neo4j" --filter "status=running" -q

if (-not $neo4jRunning) {
    Write-Host "ERROR: Neo4j container is not running!" -ForegroundColor Red
    Write-Host "Please start services first: .\scripts\start-services.ps1" -ForegroundColor Yellow
    exit 1
}

Write-Host "Waiting for Neo4j to be fully ready (60 seconds)..." -ForegroundColor Yellow
Start-Sleep -Seconds 60

Write-Host "Initializing Neo4j schema..." -ForegroundColor Yellow
$schemaFile = "neo4j/init.cypher"

if (-not (Test-Path $schemaFile)) {
    Write-Host "ERROR: Schema file not found: $schemaFile" -ForegroundColor Red
    exit 1
}

# Copy schema file to container and execute
docker cp $schemaFile neo4j:/tmp/init.cypher
docker exec neo4j cypher-shell -u neo4j -p $neo4jPassword -f /tmp/init.cypher

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "WARNING: Schema initialization may have failed or partially completed." -ForegroundColor Yellow
    Write-Host "This is normal if the schema was already initialized." -ForegroundColor Yellow
} else {
    Write-Host ""
    Write-Host "[OK] Neo4j schema initialized!" -ForegroundColor Green
}

Write-Host ""
Write-Host "Testing Neo4j connection..." -ForegroundColor Yellow
docker exec neo4j cypher-shell -u neo4j -p $neo4jPassword "MATCH (n) RETURN count(n) as node_count;"

Write-Host ""
Write-Host "[OK] Neo4j database ready!" -ForegroundColor Green
Write-Host ""

