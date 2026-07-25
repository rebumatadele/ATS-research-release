#!/bin/bash

# ============================================================
# Ollama Model Initialization Script
# ============================================================
# This script pulls the required models for the ATS system
# Run this after starting the Ollama service
# ============================================================

set -e

echo "======================================"
echo "ATS - Ollama Model Setup"
echo "======================================"
echo ""

# Wait for Ollama service to be ready
echo "Waiting for Ollama service to start..."
until curl -s http://localhost:11434/api/tags > /dev/null 2>&1; do
    echo "  Waiting for Ollama..."
    sleep 2
done
echo "✓ Ollama service is ready"
echo ""

# Pull Gemma 2 2B model (smallest, most efficient)
echo "Pulling gemma2:2b model..."
echo "This is a 2 billion parameter model optimized for efficiency"
echo "Download size: ~1.6GB"
echo ""

docker exec -it ollama ollama pull gemma2:2b

echo ""
echo "✓ Model pulled successfully"
echo ""

# Verify model is available
echo "Verifying model installation..."
docker exec -it ollama ollama list

echo ""
echo "======================================"
echo "Testing model with a simple prompt..."
echo "======================================"

docker exec -it ollama ollama run gemma2:2b "Extract skills from this resume: Software Engineer with 5 years experience in Python, React, and AWS. Return as JSON."

echo ""
echo "======================================"
echo "✓ Setup Complete!"
echo "======================================"
echo ""
echo "Model Information:"
echo "- Name: gemma2:2b"
echo "- Parameters: 2 billion"
echo "- Quantization: Q4_0 (default)"
echo "- Memory Usage: ~2-3GB RAM"
echo "- Inference Speed: ~20-50 tokens/sec (CPU)"
echo ""
echo "The model is now ready for use by the AI pipeline"
echo "Ollama API endpoint: http://ollama:11434"
echo ""

