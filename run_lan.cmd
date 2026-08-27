@echo off
setlocal

set "ROOT=%~dp0"

echo Starting backend on 127.0.0.1:8010...
start "OpenTerminalUI Backend" cmd /k "cd /d %ROOT% && python -m uvicorn backend.main:app --host 127.0.0.1 --port 8010"

echo Starting frontend on 127.0.0.1:5173...
start "OpenTerminalUI Frontend" cmd /k "cd /d %ROOT%frontend && set VITE_PROXY_TARGET=http://127.0.0.1:8010 && npm run dev -- --host 127.0.0.1 --port 5173 --strictPort"

echo.
echo Open: http://127.0.0.1:5173

endlocal
