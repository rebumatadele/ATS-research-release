# Initialize MinIO buckets
Write-Host "=== Initializing MinIO Storage ===" -ForegroundColor Cyan
Write-Host ""

Write-Host "Checking if MinIO is running..." -ForegroundColor Yellow
$minioRunning = docker ps --filter "name=minio" --filter "status=running" -q

if (-not $minioRunning) {
    Write-Host "ERROR: MinIO container is not running!" -ForegroundColor Red
    Write-Host "Please start services first: .\scripts\start-services.ps1" -ForegroundColor Yellow
    exit 1
}

Write-Host "MinIO is running and buckets should be auto-created by minio-client container." -ForegroundColor Green
Write-Host ""

# Load credentials from .env
$envContent = Get-Content .env -Raw
$minioUser = ($envContent | Select-String -Pattern 'MINIO_ROOT_USER=(.*)' -AllMatches).Matches.Groups[1].Value.Trim()
$minioPassword = ($envContent | Select-String -Pattern 'MINIO_ROOT_PASSWORD=(.*)' -AllMatches).Matches.Groups[1].Value.Trim()

Write-Host "MinIO Console Access:" -ForegroundColor Cyan
Write-Host "  URL: http://localhost:9101" -ForegroundColor White
Write-Host "  Username: $minioUser" -ForegroundColor White
Write-Host "  Password: $minioPassword" -ForegroundColor White

Write-Host ""
Write-Host "[OK] MinIO ready!" -ForegroundColor Green
Write-Host ""

