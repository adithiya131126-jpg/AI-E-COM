@echo off
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
  echo Put start.bat inside the ai-ecommerce-personalisation folder.
  pause
  exit /b 1
)
start "Backend" cmd /k "set LOCAL_ADMIN_MODE=true && cd backend && .venv\Scripts\python.exe -m uvicorn app.main:app --reload"
start "Frontend" cmd /k "cd frontend && npm.cmd run dev"
timeout /t 8 >nul
start "" http://localhost:5173
