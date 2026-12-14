@echo off
setlocal
title BlipAI Etiquetas
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" goto check_deps

echo Procurando Python 3.10+ no Windows...
set "PYTHON="
where py >nul 2>nul
if not errorlevel 1 (
    py -3.12 -c "import sys" >nul 2>nul && set "PYTHON=py -3.12"
)
if not defined PYTHON (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3.11 -c "import sys" >nul 2>nul && set "PYTHON=py -3.11"
    )
)
if not defined PYTHON (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3.10 -c "import sys" >nul 2>nul && set "PYTHON=py -3.10"
    )
)
if not defined PYTHON (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -c "import sys" >nul 2>nul && set "PYTHON=py -3"
    )
)
if not defined PYTHON (
    where python >nul 2>nul
    if not errorlevel 1 set "PYTHON=python"
)

if not defined PYTHON (
    echo.
    echo ERRO: Python 3 nao foi encontrado neste PC.
    echo.
    echo Instale o Python oficial (assinado pela Python Software Foundation):
    echo   1. Pelo terminal:  winget install -e --id Python.Python.3.12
    echo   2. Ou baixe em:    https://www.python.org/downloads/windows/
    echo      (Marque "Add Python to PATH" na instalacao)
    echo.
    pause
    exit /b 1
)

echo Criando ambiente local .venv com %PYTHON%...
%PYTHON% -m venv ".venv"
if errorlevel 1 (
    echo ERRO: nao foi possivel criar .venv.
    pause
    exit /b 1
)

:check_deps
".venv\Scripts\python.exe" -c "import PySide6.QtWidgets, win32print" >nul 2>nul
if not errorlevel 1 goto launch

echo Instalando dependencias (primeira execucao)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo ERRO: falha ao atualizar pip.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERRO: falha ao instalar PySide6-Essentials / pywin32.
    echo Verifique a conexao com a internet e tente novamente.
    pause
    exit /b 1
)

:launch
start "" /D "%~dp0" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0painel_automata.py"
exit /b 0
