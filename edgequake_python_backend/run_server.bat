@echo off
cd /d "%~dp0"
echo Use run_server.py to auto-pick a free port (8080, 8081, 8765):
echo   python run_server.py
echo.
set PORT=8080
if not "%1"=="" set PORT=%1
echo Starting EdgeQuake API on http://127.0.0.1:%PORT%
echo Open http://127.0.0.1:%PORT%/health or http://127.0.0.1:%PORT%/docs
echo Press Ctrl+C to stop. If port in use, run: run_server.bat 8081  or  python run_server.py
echo.
python -m uvicorn edgequake.api.app:create_app --factory --host 127.0.0.1 --port %PORT%
if errorlevel 1 (
  echo.
  echo Port in use? Run: python run_server.py  (tries 8080, 8081, 8765)
  echo Or: run_server.bat 8081
  echo If "No module named uvicorn", run: pip install -e .
  echo If "No module named edgequake", run from this folder: pip install -e .
  pause
)
