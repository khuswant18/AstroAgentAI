#!/bin/bash
set -e

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# Run RAG ingestion if not already done
if [ ! -f "chroma_initialized.flag" ]; then
    echo "Running initial RAG ingestion..."
    python3 ingest.py
fi

# Start the API server
PORT="${PORT:-8000}"
echo "Starting AstroAgent API on port $PORT..."
python3 -m uvicorn api.main:app --host 0.0.0.0 --port "$PORT"
