@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1

set "PYTHON="
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
if not defined PYTHON (
    where py.exe >nul 2>nul
    if not errorlevel 1 set "PYTHON=py.exe -3.10"
)
if not defined PYTHON (
    where python.exe >nul 2>nul
    if not errorlevel 1 set "PYTHON=python.exe"
)
if not defined PYTHON (
    echo Python 3.10+ was not found.
    echo Install 64-bit Python and run: python -m pip install -r requirements-dev.txt
    goto :failed
)

set "APP_VERSION="
for /f "usebackq delims=" %%V in (`%PYTHON% -B -X utf8 build_onefile.py --default-version`) do set "APP_VERSION=%%V"
if not defined APP_VERSION set "APP_VERSION=V1.0.0"
set "CHARGESCOPE_DEFAULT_VERSION=%APP_VERSION%"

set "VERSION_INPUT="
if defined CHARGESCOPE_VERSION set "VERSION_INPUT=%CHARGESCOPE_VERSION%"
if defined VERSION_INPUT goto :version_chosen
for /f "usebackq delims=" %%V in (`powershell.exe -NoProfile -STA -Command "Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.Interaction]::InputBox('Enter release version (X.Y.Z or VX.Y.Z):','ChargeScope Release Version',$env:CHARGESCOPE_DEFAULT_VERSION)"`) do set "VERSION_INPUT=%%V"
if not defined VERSION_INPUT set "VERSION_INPUT=%APP_VERSION%"

:version_chosen
set "APP_VERSION="
for /f "usebackq delims=" %%V in (`%PYTHON% -B -X utf8 build_onefile.py --normalize-version "%VERSION_INPUT%"`) do set "APP_VERSION=%%V"
if not defined APP_VERSION (
    echo Invalid version: %VERSION_INPUT%
    echo Use MAJOR.MINOR.PATCH, for example V1.1.0.
    goto :failed
)

set "RELEASE_NAME=ChargeScope-%APP_VERSION%-Windows-x64"
title ChargeScope %APP_VERSION% - Build and Release
echo ============================================================
echo   ChargeScope %APP_VERSION%  Windows x64 Build and Release
echo   Author Miki-Hunter  https://github.com/Miki-Hunter/ChargeScope
echo ============================================================
echo.
echo [1/2] Version selected: %APP_VERSION%
echo [2/2] Verify, build EXE, check isolation and package Release...
%PYTHON% -B -X utf8 build_onefile.py --version --version-number "%APP_VERSION%"
if errorlevel 1 goto :failed
%PYTHON% -B -X utf8 build_onefile.py --version-number "%APP_VERSION%" --release --replace-dist --no-open %*
if errorlevel 1 goto :failed

echo.
echo ============================================================
echo   ChargeScope %APP_VERSION% build and Release completed
echo   EXE:     dist\ChargeScope.exe
echo   Release: release\%RELEASE_NAME%.zip
echo   SHA-256: release\%RELEASE_NAME%.zip.sha256
echo ============================================================
popd
exit /b 0

:failed
echo.
echo ChargeScope build or release failed. See the error above.
popd
if /i not "%~1"=="--no-open" pause
exit /b 1
