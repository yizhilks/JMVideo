@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" (echo Extract the Windows x64 package first. & pause & exit /b 1)
runtime\python.exe -B manage.py stop
set "code=%errorlevel%"
pause
exit /b %code%
