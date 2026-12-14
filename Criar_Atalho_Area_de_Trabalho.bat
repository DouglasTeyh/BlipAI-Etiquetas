@echo off
setlocal
title Criar Atalho - BlipAI Etiquetas
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ws = New-Object -ComObject WScript.Shell; $desk = [Environment]::GetFolderPath('Desktop'); $lnk = $ws.CreateShortcut((Join-Path $desk 'BlipAI Etiquetas.lnk')); $lnk.TargetPath = '%~dp0Abrir_BlipAI_Etiquetas.bat'; $lnk.WorkingDirectory = '%~dp0'; $lnk.WindowStyle = 7; $lnk.Description = 'BlipAI Etiquetas'; $lnk.Save(); Write-Host ('Atalho criado em: ' + $lnk.FullName)"

if errorlevel 1 (
    echo ERRO: nao foi possivel criar o atalho na Area de Trabalho.
    pause
    exit /b 1
)

echo.
echo Pronto! Use o icone "BlipAI Etiquetas" na Area de Trabalho para abrir o app.
pause
exit /b 0
