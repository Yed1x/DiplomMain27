@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "TEMPO_ARG="
if /i "%~1"=="--dean" set "TEMPO_ARG=--dean"
if /i "%~1"=="--test" set "TEMPO_ARG=--test"
if /i "%~1"=="--no-browser" set "TEMPO_ARG=--no-browser"
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $p=$null; try { $p=Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime*' | Sort-Object Version -Descending | ForEach-Object {Join-Path $_.InstallLocation 'dependencies\python\python.exe'} | Where-Object {Test-Path -LiteralPath $_} | Select-Object -First 1 } catch { }; if (!$p) { if (Get-Command py.exe -ErrorAction SilentlyContinue) { $p='py.exe' } else {$p='python.exe'} }; & $p launch.py %TEMPO_ARG%; exit $LASTEXITCODE"
if errorlevel 1 pause
