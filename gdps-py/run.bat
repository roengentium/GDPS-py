@echo off
rem Portable launcher: uses .\python\python.exe (Python 3.11 embeddable zip) if present, else system Python.
cd /d "%~dp0"
if exist "%~dp0python\python.exe" (
  "%~dp0python\python.exe" main.py --host 0.0.0.0 %*
) else (
  py -3.11 main.py --host 0.0.0.0 %* 2>nul || python main.py --host 0.0.0.0 %*
)
pause
