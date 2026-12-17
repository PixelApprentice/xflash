@echo off
setlocal DisableDelayedExpansion
title Xflash Laptop Diagnostics [Portable]
cd /d "%~dp0" || exit /b 1
set "XFLASH_PORTABLE_DIR=%~dp0"
set "XFLASH_PORTABLE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONPATH=%~dp0src;%~dp0;%PYTHONPATH%"
set "PREFIX="

if defined XFLASH_PYTHON goto :Override
for %%F in (xflash.exe xflash-windows-x86_64.exe) do (
    if exist "%~dp0%%F" (
        set "PROGRAM=%~dp0%%F"
        goto :Launch
    )
)
for %%F in ("python\python.exe" "runtime\bin\python.exe" "py.exe" "python.exe") do (
    if /i "%%~F"=="py.exe" (
        py -3 -c "import sys, sqlite3; sys.exit(sys.version_info < (3,10))" >nul 2>&1
        if not errorlevel 1 (
            set "PROGRAM=py.exe"
            set "PREFIX=-3 -m xflash.cli"
            goto :Launch
        )
    ) else (
        "%%~F" -c "import sys, sqlite3; sys.exit(sys.version_info < (3,10))" >nul 2>&1
        if not errorlevel 1 (
            set "PROGRAM=%%~F"
            set "PREFIX=-m xflash.cli"
            goto :Launch
        )
    )
)
echo Xflash requires Python 3.10+ with SQLite or xflash.exe. Set XFLASH_PYTHON to a compatible interpreter.
exit /b 1

:Override
set "PROGRAM=%XFLASH_PYTHON%"
set "PREFIX=-m xflash.cli"

:Launch
if /i "%~1"=="--lite" goto :Lite
"%PROGRAM%" %PREFIX% --portable %*
exit /b %ERRORLEVEL%

:Lite
start "" "%PROGRAM%" %PREFIX% serve --portable --no-browser
timeout /t 2 /nobreak >nul
start "" http://127.0.0.1:8080/lite
