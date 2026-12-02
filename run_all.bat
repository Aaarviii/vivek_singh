@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
  set "PYTHON=.venv\Scripts\python.exe"
) else (
  set "PYTHON=python"
)

echo 1/4 Generating raw datasets...
"%PYTHON%" -m src.generate_data || exit /b 1

echo 2/4 Running cleaning and deduplication pipeline...
"%PYTHON%" -m src.clean || exit /b 1

echo 3/4 Building SQLite database and views...
"%PYTHON%" -m src.db || exit /b 1

echo 4/4 Launching Streamlit dashboard...
"%PYTHON%" -m streamlit run app.py
