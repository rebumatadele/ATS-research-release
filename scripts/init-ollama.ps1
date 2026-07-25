# Initialize Ollama with Gemma2:2b model
Write-Host "=== Initializing Ollama ===" -ForegroundColor Cyan
Write-Host ""

Write-Host "Checking if Ollama container is running..." -ForegroundColor Yellow
$ollamaRunning = docker ps --filter "name=ollama" --filter "status=running" -q

if (-not $ollamaRunning) {
    Write-Host "ERROR: Ollama container is not running!" -ForegroundColor Red
    Write-Host "Please start services first: .\scripts\start-services.ps1" -ForegroundColor Yellow
    exit 1
}

Write-Host "Pulling Gemma2:2b model (this may take 5-10 minutes)..." -ForegroundColor Yellow
docker exec ollama ollama pull gemma2:2b

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "ERROR: Failed to pull Ollama model!" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Verifying model installation..." -ForegroundColor Yellow
docker exec ollama ollama list

Write-Host ""
Write-Host "[OK] Ollama initialized with Gemma2:2b!" -ForegroundColor Green
Write-Host ""

