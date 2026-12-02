#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ -x ".venv/bin/python" ]; then
  PYTHON=".venv/bin/python"
else
  PYTHON="python3"
fi

echo "1/4 Generating raw datasets..."
"$PYTHON" -m src.generate_data

echo "2/4 Running cleaning & deduplication pipeline..."
"$PYTHON" -m src.clean

echo "3/4 Building SQLite database and views..."
"$PYTHON" -m src.db

echo "4/4 Launching Streamlit dashboard..."
exec "$PYTHON" -m streamlit run app.py
