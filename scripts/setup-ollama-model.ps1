# Setup custom Ollama model with template
Write-Host "Setting up ATS Ollama model..." -ForegroundColor Cyan

# Pull base model if not present (Modelfile uses gemma2:2b)
Write-Host ""
Write-Host "Pulling base model (gemma2:2b)..." -ForegroundColor Yellow
docker exec ollama ollama pull gemma2:2b

# Create custom model from Modelfile
Write-Host ""
Write-Host "Creating custom ATS model with template..." -ForegroundColor Yellow
# Ensure Modelfile is available in container (docker cp is one way, or volume mount)
docker cp ollama/Modelfile ollama:/tmp/Modelfile
docker exec ollama ollama create ats-parser -f /tmp/Modelfile

# Verify
Write-Host ""
Write-Host "Verifying models:" -ForegroundColor Yellow
docker exec ollama ollama list

Write-Host ""
Write-Host "ATS model ready: ats-parser" -ForegroundColor Green
Write-Host ""
