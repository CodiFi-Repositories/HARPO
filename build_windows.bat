@echo off
setlocal
cd /d "%~dp0"
echo ==============================================
echo   Building HARPO for Windows
echo ==============================================
python --version >nul 2>&1 || (echo ERROR: Python not found. Install Python 3.11 or newer from python.org and tick "Add python.exe to PATH". & goto :fail)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" || (echo ERROR: Python 3.11 or newer is needed. Install the latest Python from python.org. & goto :fail)
python --version

rem ---- check free disk space (the build needs about 2 GB while it runs) ----
set "FREEGB=99"
for /f %%G in ('powershell -NoProfile -Command "[math]::Floor((Get-PSDrive -Name ((Get-Location).Drive.Name)).Free/1GB)"') do set "FREEGB=%%G"
if %FREEGB% LSS 2 (
    echo.
    echo WARNING: only %FREEGB% GB free on this drive. The build needs about 2 GB.
    echo Free up space first: delete old HARPO build folders, empty the Recycle Bin,
    echo and use Settings - System - Storage - Temporary files.
    goto :fail
)

echo [1/3] Installing build tools...
python -m pip install -r requirements-build.txt || goto :fail

echo [2/3] Building HARPO.exe (one file, Python and everything else packed inside)...
if exist "dist" rmdir /s /q "dist"
python -m PyInstaller --noconfirm --clean HARPO.spec || goto :fail
if exist "build" rmdir /s /q "build"
if not exist "dist\HARPO.exe" goto :fail

echo [3/3] Copying the finished app...
if not exist "release" mkdir "release"
copy /y "dist\HARPO.exe" "release\HARPO-3.6.0.exe" >nul || goto :fail

echo.
echo SUCCESS! Share this ONE file with your team:
echo   %CD%\release\HARPO-3.6.0.exe
echo They do not need Python or anything else. Double-click to run.
explorer "%CD%\release"
pause
exit /b 0

:fail
echo.
echo BUILD FAILED - see the message above.
pause
exit /b 1
