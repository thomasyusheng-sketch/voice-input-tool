@echo off
rem Double-click to (re)create the desktop shortcut for the voice tool.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_make_shortcut.ps1"
pause
