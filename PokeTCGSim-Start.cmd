@echo off
setlocal
cd /d "%~dp0"
set "SIM_PYTHON=%~dp0.venv\Scripts\python.exe"
if exist "%SIM_PYTHON%" goto launch
if exist "%~dp0.wrangler\sim-python.local" set /p SIM_PYTHON=<"%~dp0.wrangler\sim-python.local"
if exist "%SIM_PYTHON%" goto launch
for /f "delims=" %%n in ('where node 2^>nul') do (
    for %%p in ("%%~dpn..\..\python\python.exe") do (
        if exist "%%~fp" (
            set "SIM_PYTHON=%%~fp"
            goto launch
        )
    )
)
echo Python 3.12 not found. See PokeTCGSim README for setup.
pause
exit /b 1
:launch
set "PYTHONPATH=%~dp0PokeTCGSim\src;%~dp0.python-deps"
set "PYTHONIOENCODING=utf-8"
"%SIM_PYTHON%" -m poketcgsim.cli play
if errorlevel 1 pause
