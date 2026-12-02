@echo off
setlocal
set "HUB_DIR=%~dp0"
set "PY="

if exist "%HUB_DIR%runtime\pythonw.exe" (
  set "PY=%HUB_DIR%runtime\pythonw.exe"
)

if not defined PY if exist "%ProgramFiles%\Blender Foundation\Blender 4.5\4.5\python\bin\pythonw.exe" (
  set "PY=%ProgramFiles%\Blender Foundation\Blender 4.5\4.5\python\bin\pythonw.exe"
)
if not defined PY if exist "%ProgramFiles%\Blender Foundation\Blender 4.5\4.5\python\bin\python.exe" (
  set "PY=%ProgramFiles%\Blender Foundation\Blender 4.5\4.5\python\bin\python.exe"
)

if defined PY (
  start "" "%PY%" "%HUB_DIR%hub.py"
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Could not find the Hub runtime or Python.
    echo Please keep the runtime folder next to hub.py.
    pause
    exit /b 1
  )
  start "" python "%HUB_DIR%hub.py"
)

timeout /t 3 >nul
start "" "http://127.0.0.1:8790/"
exit /b 0
