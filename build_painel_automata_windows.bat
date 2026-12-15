@echo off
setlocal
title Buildar BlipAI-Etiquetas.exe (Python 3.8)

cd /d "%~dp0"

echo Procurando exclusivamente Python 3.8...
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
    echo ERRO: Python 3.8 nao foi encontrado.
    echo Instale Python 3.8.0 em https://www.python.org/downloads/release/python-380/
    pause
    exit /b 1
)
echo Usando: %PYTHON%
%PYTHON% --version

echo Instalando dependencias do requirements.txt e PyInstaller para Python 3.8...
%PYTHON% -m pip install --user --upgrade "pip<25"
%PYTHON% -m pip install --user --upgrade -r requirements.txt "pyinstaller>=5.13.0,<6.10"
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
    --icon "assets\blipai_etiquetas.ico" ^
    --add-data "assets;assets" ^
    --collect-submodules etiquetas_app ^
    --hidden-import win32print ^
    --hidden-import win32con ^
    --hidden-import win32api ^
    --exclude-module tkinter ^
    --exclude-module PyQt5.QtWebEngineCore ^
    --exclude-module PyQt5.QtWebEngineWidgets ^
    --exclude-module PyQt5.QtMultimedia ^
    --exclude-module PyQt5.QtQml ^
    --exclude-module PyQt5.QtQuick ^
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
