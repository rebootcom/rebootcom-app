@echo off
setlocal EnableDelayedExpansion

cd /d "%~dp0"

title HARDSCAN - Build Admin Panel

echo.
echo  ============================================================
echo   HARDSCAN - Build activation_system.exe (Admin Panel)
echo  ============================================================
echo.

:: -- Cek Python ----------------------------------------------
echo [1/4] Memeriksa Python...
python --version
if %errorlevel% neq 0 (
    echo  [ERROR] Python tidak ditemukan!
    pause
    exit /b 1
)
echo  OK: Python ditemukan
echo.

:: -- Cek file sumber -----------------------------------------
echo [2/4] Memeriksa file sumber...

if not exist "activation_system.py" (
    echo  [ERROR] activation_system.py tidak ditemukan di folder ini!
    pause
    exit /b 1
)
echo  OK: activation_system.py ditemukan

if not exist "auth_system.py" (
    echo  [ERROR] auth_system.py tidak ditemukan - diperlukan oleh activation_system!
    pause
    exit /b 1
)
echo  OK: auth_system.py ditemukan
echo.

:: -- Install dependencies ------------------------------------
echo [3/4] Menginstall dependencies...
python -m pip install --upgrade pip
python -m pip install pyinstaller
if %errorlevel% neq 0 (
    echo  [ERROR] Gagal install PyInstaller!
    pause
    exit /b 1
)
echo  OK: Dependencies siap
echo.

:: -- Build dengan PyInstaller --------------------------------
echo [4/4] Building activation_system.exe...
echo  Harap tunggu...
echo.

:: Bersihkan build lama
if exist "dist\activation_system"  rmdir /s /q "dist\activation_system"
if exist "build\activation_system" rmdir /s /q "build\activation_system"
if exist "activation_system.spec"  del /q "activation_system.spec"

:: Build — --onefile agar jadi 1 file .exe saja
python -m PyInstaller ^
    --name activation_system ^
    --onefile ^
    --windowed ^
    --noconfirm ^
    --clean ^
    --hidden-import tkinter ^
    --hidden-import tkinter.ttk ^
    --add-data "auth_system.py;." ^
    activation_system.py

echo.
if not exist "dist\activation_system.exe" (
    echo  [ERROR] activation_system.exe tidak ditemukan setelah build!
    echo  Cek pesan error PyInstaller di atas.
    pause
    exit /b 1
)

echo  ============================================================
echo   SELESAI!
echo  ============================================================
echo   Admin Panel EXE : dist\activation_system.exe
echo.
echo   Salin file ini ke komputer admin.
echo   Jalankan langsung - tidak perlu Python terinstall.
echo  ============================================================
echo.
pause
