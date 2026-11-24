@echo off
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Build-Portable.ps1" -ToOneDrive
if errorlevel 1 (
  pause
  exit /b 1
)
pause
