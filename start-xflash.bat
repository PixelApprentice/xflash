@echo off
setlocal enabledelayedexpansion
:: ============================================================================
:: Xflash - Zero-Trace USB Portable Launcher (Windows 10, 11)
:: ============================================================================
:: Runs directly from USB drive with zero installation and zero disk trace.
:: All inspection histories and HTML reports are written to this USB drive.
:: Supports: --auto (hands-free USB auto-scan), tui, scan, serve, --lite
:: ============================================================================

title Xflash Laptop Diagnostics [USB Portable Mode]
cd /d "%~dp0"

set "PYTHONPATH=%~dp0src;%~dp0;%PYTHONPATH%"
set "XFLASH_PORTABLE=1"

set "AUTO_FLAG=0"
if /i "%~1"=="--auto" set "AUTO_FLAG=1"
if /i "%~1"=="auto" set "AUTO_FLAG=1"
if /i "%~1"=="auto-scan" set "AUTO_FLAG=1"

set "BIN_EXE="
if exist "%~dp0xflash.exe" set "BIN_EXE=%~dp0xflash.exe"
if not defined BIN_EXE if exist "%~dp0xflash-windows-x86_64.exe" set "BIN_EXE=%~dp0xflash-windows-x86_64.exe"

if defined BIN_EXE (
    echo [Xflash] Found standalone zero-install binary: !BIN_EXE!
    if "!AUTO_FLAG!"=="1" (
        shift
        "!BIN_EXE!" auto --portable %*
        exit /b !ERRORLEVEL!
    )
    if not "%~1"=="" if /i not "%~1"=="--lite" (
        "!BIN_EXE!" --portable %*
        exit /b !ERRORLEVEL!
    )
    if /i "%~1"=="--lite" (
        start "" "!BIN_EXE!" serve --portable --no-browser
        timeout /t 2 /nobreak >nul
        start "" http://127.0.0.1:8080/lite
    ) else (
        "!BIN_EXE!" desktop --portable
    )
    exit /b 0
)

set "PY_CMD="
if exist "%~dp0python\python.exe" (
    set "PY_CMD=%~dp0python\python.exe"
    goto :Launch
)
if exist "%~dp0runtime\bin\python.exe" (
    set "PY_CMD=%~dp0runtime\bin\python.exe"
    goto :Launch
)

where python >nul 2>nul
if %ERRORLEVEL% equ 0 (
    set "PY_CMD=python"
    goto :Launch
)
where py >nul 2>nul
if %ERRORLEVEL% equ 0 (
    set "PY_CMD=py -3"
    goto :Launch
)

for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%D\python.exe" (
        set "PY_CMD=%%D\python.exe"
        goto :Launch
    )
)
if exist "%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe"
    goto :Launch
)
for /d %%D in ("C:\Program Files\Python3*") do (
    if exist "%%D\python.exe" (
        set "PY_CMD=%%D\python.exe"
        goto :Launch
    )
)
for /d %%D in ("C:\Python3*") do (
    if exist "%%D\python.exe" (
        set "PY_CMD=%%D\python.exe"
        goto :Launch
    )
)

:NotFound
echo.
echo ============================================================================
echo [Xflash] Python 3.10+ or xflash.exe was not detected on this Windows PC.
echo.
echo Options to run Xflash offline on Windows 10/11:
echo   1. Download standalone xflash-windows-x86_64.exe into this folder
echo   2. Or copy Windows Python Embeddable into %~dp0python\
echo   3. Or install Python 3.10+ from python.org (check "Add to PATH")
echo ============================================================================
echo.
pause
exit /b 1

:Launch
echo [Xflash] Found Python interpreter: !PY_CMD!

if "!AUTO_FLAG!"=="1" (
    shift
    !PY_CMD! -m xflash.cli auto --portable %*
    exit /b !ERRORLEVEL!
)

if not "%~1"=="" if /i not "%~1"=="--lite" (
    !PY_CMD! -m xflash.cli %*
    exit /b !ERRORLEVEL!
)

echo [Xflash] Starting zero-trace portable desktop diagnostics...
if /i "%~1"=="--lite" (
    start "" !PY_CMD! -m xflash.cli serve --portable --no-browser
    timeout /t 2 /nobreak >nul
    start "" http://127.0.0.1:8080/lite
) else (
    !PY_CMD! -m xflash.cli desktop --portable
)
exit /b 0
