@echo off
cd /d "%~dp0"
if exist "StockRadar.exe" (
  "StockRadar.exe" configure
  if errorlevel 1 pause
) else (
  call Start.cmd configure
)
