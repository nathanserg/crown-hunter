@echo off
rem Starts the backend API and the frontend dev server, then opens the app.
cd /d "%~dp0"
start "CrownHunter API" cmd /k "cd backend && uv run fastapi dev app/main.py"
start "CrownHunter web" cmd /k "cd frontend && npm run dev"
timeout /t 5 >nul
start http://localhost:5173
