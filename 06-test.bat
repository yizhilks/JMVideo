@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" (echo Extract the Windows x64 package first. & pause & exit /b 1)
runtime\python.exe -B scripts\get_ffmpeg.py
if errorlevel 1 (pause & exit /b 1)
runtime\python.exe -B -m unittest discover -s tests -v
set "code=%errorlevel%"
pause
exit /b %code%
