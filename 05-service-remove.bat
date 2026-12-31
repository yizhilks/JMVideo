@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" (echo Extract the Windows x64 package first. & pause & exit /b 1)
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "deploy\windows\service.ps1" -Action remove
set "code=%errorlevel%"
pause
exit /b %code%
