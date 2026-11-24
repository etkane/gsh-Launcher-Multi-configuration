@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 goto :usropy
where python >nul 2>nul
if not errorlevel 1 goto :usepython
echo Python not found. Please install Python 3 and add it to PATH.
pause
exit /b 1

:usropy
py -3 "%~dp0dsh_web_launcher.py"
goto :done

:usepython
python "%~dp0dsh_web_launcher.py"

:done
if errorlevel 1 pause
