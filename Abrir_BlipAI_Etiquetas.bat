@echo off
setlocal
title BlipAI Etiquetas
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" goto verify_venv_py

echo Procurando exclusivamente Python 3.8 no Windows...
set "PYTHON="
where py >nul 2>nul
if not errorlevel 1 (
    py -3.8 -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,8) else 1)" >nul 2>nul && set "PYTHON=py -3.8"
)
if not defined PYTHON (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,8) else 1)" >nul 2>nul && set "PYTHON=python"
    )
)

if not defined PYTHON (
    echo.
    echo ERRO: Python 3.8.0 nao foi encontrado neste PC.
    echo.
    echo Este aplicativo exige exclusivamente Python 3.8 (ideal para PCs fracos):
    echo   Baixe Python 3.8.0 em: https://www.python.org/downloads/release/python-380/
    echo   (Marque "Add Python 3.8 to PATH" durante a instalacao)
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

:verify_venv_py
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,8) else 1)" >nul 2>nul
if errorlevel 1 (
    echo ERRO: a pasta .venv nao usa Python 3.8. Apague .venv e rode novamente.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import PyQt5.QtWidgets, win32print" >nul 2>nul
if not errorlevel 1 goto launch

echo Instalando dependencias para Python 3.8 (primeira execucao)...
".venv\Scripts\python.exe" -m pip install --upgrade "pip<25"
if errorlevel 1 (
    echo ERRO: falha ao atualizar pip.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERRO: falha ao instalar PyQt5 / pywin32.
    echo Verifique a conexao com a internet e tente novamente.
    pause
    exit /b 1
)

:launch
start "" /D "%~dp0" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0painel_automata.py"
exit /b 0
