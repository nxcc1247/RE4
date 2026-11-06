@echo off
setlocal
pushd "%~dp0" || exit /b 1
where py.exe >nul 2>nul
if errorlevel 1 goto use_python
py.exe -3 -B "handoff\start_windows.py"
goto finished
:use_python
where python.exe >nul 2>nul
if errorlevel 1 goto missing
python.exe -B "handoff\start_windows.py"
goto finished
:missing
echo Please install 64-bit Python 3.12, then run this file again.
popd
pause
exit /b 1
:finished
set "RE4_SETUP_RESULT=%ERRORLEVEL%"
popd
pause
exit /b %RE4_SETUP_RESULT%
