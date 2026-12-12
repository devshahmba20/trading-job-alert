@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
if not exist .venv\Scripts\python.exe (
 echo Install Python 3.12 with the Python launcher from python.org then try again.
 pause
 exit /b 1
)
.venv\Scripts\python.exe -m pip install -q -r requirements.txt && .venv\Scripts\python.exe instant.py
pause
