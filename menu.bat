@echo off
rem Double-click to open the menu on Windows.
cd /d "%~dp0"
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe menu.py
) else (
  py menu.py
)
pause
