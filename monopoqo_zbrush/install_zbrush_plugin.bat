@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_zbrush_plugin.ps1" %*
echo.
pause
