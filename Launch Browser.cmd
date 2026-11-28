@echo off
cd /d "%~dp0"
python native.py run
if errorlevel 1 pause
