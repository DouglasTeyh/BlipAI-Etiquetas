@echo off
setlocal
title Buildar BlipAI-Etiquetas.exe

cd /d "%~dp0"

echo Procurando Python 3...
set "PYTHON="
where py >nul 2>nul
if not errorlevel 1 py -3.12 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PYTHON=py -3.12"
if not defined PYTHON (
    where py >nul 2>nul
    if not errorlevel 1 set "PYTHON=py -3"
)
if not defined PYTHON (
    where python >nul 2>nul
    if not errorlevel 1 set "PYTHON=python"
)
if not defined PYTHON (
    echo ERRO: Python 3 nao foi encontrado.
    echo Instale Python 3.10+ em https://www.python.org/downloads/windows/
    pause
    exit /b 1
)
echo Usando: %PYTHON%
%PYTHON% --version

echo Instalando dependencias do requirements.txt e PyInstaller...
%PYTHON% -m pip install --user --upgrade pip
%PYTHON% -m pip install --user --upgrade -r requirements.txt "pyinstaller>=6.0.0,<7"
if errorlevel 1 (
    echo ERRO: nao foi possivel instalar as dependencias.
    pause
    exit /b 1
)

echo Gerando BlipAI-Etiquetas.exe...
if exist "build" rmdir /s /q "build"
if exist "dist\BlipAI-Etiquetas.exe" del /q "dist\BlipAI-Etiquetas.exe"
if exist "BlipAI-Etiquetas.spec" del /q "BlipAI-Etiquetas.spec"
if exist "painel_automata.spec" del /q "painel_automata.spec"

%PYTHON% -m PyInstaller ^
    --clean ^
    --noconfirm ^
    --onefile ^
    --windowed ^
    --name "BlipAI-Etiquetas" ^
    --collect-submodules etiquetas_app ^
    --hidden-import win32print ^
    --hidden-import win32con ^
    --hidden-import win32api ^
    --exclude-module tkinter ^
    --exclude-module PySide6.QtWebEngineCore ^
    --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.QtMultimedia ^
    --exclude-module PySide6.QtQml ^
    --exclude-module PySide6.QtQuick ^
    painel_automata.py

if errorlevel 1 (
    echo ERRO: falha ao gerar o executavel.
    pause
    exit /b 1
)

echo.
echo Copiando painel_automata_config.json para junto do exe...
copy /y "painel_automata_config.json" "dist\painel_automata_config.json" >nul
if not exist "dist\painel_automata_config.json" (
    echo AVISO: nao foi possivel copiar o config. Copie painel_automata_config.json manualmente para dist\.
)

echo.
echo Pronto! EXE criado em:
echo %~dp0dist\BlipAI-Etiquetas.exe
pause
