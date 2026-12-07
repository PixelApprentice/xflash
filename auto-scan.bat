@echo off
setlocal enabledelayedexpansion
:: ============================================================================
:: Xflash - Pre-Installed USB Auto-Scan Launcher (Windows 10 / 11)
:: ============================================================================
:: Automatically runs a non-destructive full hardware scan from this USB drive,
:: saves the HTML/JSON reports to xflash_reports\ and SQLite DB to xflash_data\,
:: prints the plain-English buyer direction, and keeps results open on screen.
:: ============================================================================

cd /d "%~dp0"
call "%~dp0start-xflash.bat" --auto %*
set "SCAN_RC=%ERRORLEVEL%"
echo.
if "%~1"=="" pause
exit /b %SCAN_RC%
