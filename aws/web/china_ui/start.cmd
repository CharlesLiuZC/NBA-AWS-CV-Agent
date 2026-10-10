@echo off
cd /d "%~dp0"
where node >nul 2>&1
if errorlevel 1 (
  echo Please install Node.js 18 or later, then run this file again.
  pause
  exit /b 1
)
echo Open http://127.0.0.1:4176/ in your browser.
node serve.cjs
pause
