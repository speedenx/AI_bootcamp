@echo off
rem NoteSage launcher: double-click this file to set up (first time only) and start the app.
setlocal
cd /d "%~dp0"
title NoteSage

rem 1. Create the virtual environment the first time
if not exist ".venv\Scripts\python.exe" (
    echo Setting up NoteSage for the first time. This takes a few minutes...
    where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
    if not exist ".venv\Scripts\python.exe" (
        echo.
        echo Could not create the virtual environment. Install Python 3.10 or newer from
        echo https://www.python.org/downloads/ and tick "Add python.exe to PATH", then try again.
        pause
        exit /b 1
    )
)

rem 2. Install or update the libraries whenever requirements.txt changes
fc /b requirements.txt ".venv\requirements.installed" >nul 2>nul
if errorlevel 1 (
    echo Installing the required libraries...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
    if errorlevel 1 (
        echo.
        echo Installing the libraries failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
    copy /y requirements.txt ".venv\requirements.installed" >nul
)

rem 3. Make the .env file for the Groq API key if it is missing
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo.
    echo A .env file was created. Paste your free Groq key from https://console.groq.com/keys
    echo after GROQ_API_KEY= in the Notepad window, save it, and close Notepad to continue.
    notepad ".env"
)

rem 4. Start the app and open it in the browser once it is ready
echo.
echo Starting NoteSage at http://127.0.0.1:7860  (close this window to stop it)
start "" /b cmd /c "ping -n 7 127.0.0.1 >nul & start http://127.0.0.1:7860"
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -W ignore::DeprecationWarning app.py

echo.
echo NoteSage stopped.
pause
