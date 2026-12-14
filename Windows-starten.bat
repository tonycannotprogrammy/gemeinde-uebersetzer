@echo off
rem Gemeinde-Übersetzer unter Windows starten (Doppelklick). Braucht Python 3 von python.org.
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw starten.py %* & exit /b)
where pythonw >nul 2>nul && (start "" pythonw starten.py %* & exit /b)
where py >nul 2>nul && (py starten.py %* & exit /b)
echo Python fehlt. Bitte von python.org installieren - beim Installieren "Add python.exe to PATH" anhaken.
start https://www.python.org/downloads/
pause
