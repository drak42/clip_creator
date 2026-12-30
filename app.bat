@echo off
rem Double-click to open the app on Windows.
cd /d "%~dp0"
if exist .venv\Scripts\pythonw.exe (
  start "" .venv\Scripts\pythonw.exe app.py
) else (
  start "" pyw app.py
)
