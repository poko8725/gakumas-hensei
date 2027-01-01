@echo off
setlocal
title 学マス編成
cd /d "%~dp0"
if not exist "python\pythonw.exe" goto nofile
if not exist "app\win\launch.pyw" goto nofile
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File app\win\shortcut.ps1
start "" python\pythonw.exe app\win\launch.pyw
exit /b 0

:nofile
echo.
echo zipの中から直接開いているようです。
echo zipを右クリックして「すべて展開」をしてから、展開したフォルダの「はじめる」を開いてください。
echo.
pause
exit /b 1
