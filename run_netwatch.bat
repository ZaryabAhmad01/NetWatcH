@echo off
rem Double-click to set up (first time) and start NetWatch on Windows.
cd /d "%~dp0"
if not exist .venv (
    echo Creating virtual environment...
    py -3 -m venv .venv || python -m venv .venv
)
if not exist .venv\Scripts\python.exe (
    echo Python 3.10 or newer was not found. Install it from https://www.python.org/downloads/
    pause
    exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements.txt || (pause & exit /b 1)
.venv\Scripts\python.exe -m streamlit run app.py
pause
