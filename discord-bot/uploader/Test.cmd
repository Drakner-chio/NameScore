@echo off
rem Uploads once and shows the result - to check config.json.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0NameScoreUploader.ps1" -Once
pause
