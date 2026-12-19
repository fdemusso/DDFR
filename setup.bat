@echo off
REM Creates .venv and installs the requirements matching the detected hardware.
setlocal

set PYTHON_CMD=
for %%v in (3.12 3.11 3.10) do (
    if not defined PYTHON_CMD (
        py -%%v --version >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=py -%%v"
    )
)
if not defined PYTHON_CMD (
    echo ERROR: Python 3.10+ not found. Install it with: winget install Python.Python.3.12
    exit /b 1
)

if not exist ".venv" %PYTHON_CMD% -m venv .venv
if errorlevel 1 exit /b 1
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul

nvidia-smi >nul 2>&1
if errorlevel 1 (
    echo No NVIDIA GPU detected: installing DirectML/CPU requirements.
    pip install -r requirements\universal.txt
) else (
    echo NVIDIA GPU detected: installing CUDA requirements.
    pip install -r requirements\nvidia.txt
)
if errorlevel 1 (
    echo ERROR: dependency installation failed.
    exit /b 1
)

echo.
echo Done. Next steps:
echo   .venv\Scripts\activate
echo   copy .env.example .env   (MongoDB must be running)
echo   python app\main.py
endlocal
