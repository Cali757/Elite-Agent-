@echo off
setlocal
cd /d C:\VyEliteAgent
powershell -NoExit -ExecutionPolicy Bypass -File .\setup_and_build.ps1
