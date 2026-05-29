@echo off
setlocal EnableDelayedExpansion

:: Pindah ke folder tempat file .bat ini berada (fix Run as Admin bug)
cd /d "%~dp0"

title RebootCom Builder

echo.
echo  ============================================================
echo   RebootCom v1.0 - Build dan Installer Script (SECURE)
echo  ============================================================
echo.
echo  CATATAN KEAMANAN:
echo  - auth_system.py dan activation_system.py TIDAK akan
echo    disalin ke folder dist (sudah di-bundle oleh PyInstaller)
echo  - activation_system.py (admin tool) TIDAK pernah ikut ke build
echo  ============================================================
echo.

:: ═══════════════════════════════════════════════════════════════
:: [1/6] CEK PYTHON
:: ═══════════════════════════════════════════════════════════════
echo [1/6] Memeriksa Python...
echo.

python --version
if %errorlevel% neq 0 (
    echo.
    echo  [ERROR] Python tidak ditemukan!
    echo  Download Python di: https://www.python.org/downloads/
    echo  Pastikan centang "Add Python to PATH" saat install.
    echo.
    pause
    exit /b 1
)

echo  OK: Python ditemukan
echo.
pause

:: ═══════════════════════════════════════════════════════════════
:: [2/6] CEK FILE SUMBER
:: ═══════════════════════════════════════════════════════════════
echo [2/6] Memeriksa file sumber...
echo  Lokasi saat ini:
cd
echo.

if not exist "rebootcom.py" (
    echo  [ERROR] rebootcom.py tidak ditemukan di folder ini!
    pause
    exit /b 1
)
echo  OK: rebootcom.py ditemukan

if not exist "auth_system.py" (
    echo  [WARNING] auth_system.py tidak ditemukan - fitur lisensi tidak aktif!
) else (
    echo  OK: auth_system.py ditemukan ^(akan di-bundle ke .exe oleh PyInstaller^)
)

:: activation_system.py adalah admin tool - JANGAN ikut ke dist
if exist "activation_system.py" (
    echo  OK: activation_system.py ditemukan ^(admin-only, TIDAK akan disalin ke dist^)
) else (
    echo  [INFO] activation_system.py tidak ditemukan - tidak masalah untuk build user
)

echo.
pause

:: ═══════════════════════════════════════════════════════════════
:: [3/6] INSTALL DEPENDENCIES
:: ═══════════════════════════════════════════════════════════════
echo [3/6] Menginstall dependencies Python...
echo.

python -m pip install --upgrade pip
python -m pip install psutil Pillow pyinstaller
echo.
if %errorlevel% neq 0 (
    echo  [ERROR] Gagal install dependencies!
    pause
    exit /b 1
)
echo  OK: Semua dependencies terinstall
echo.
pause

:: ═══════════════════════════════════════════════════════════════
:: [4/6] BUILD DENGAN PYINSTALLER
:: ═══════════════════════════════════════════════════════════════
echo [4/6] Building rebootcom.exe dengan PyInstaller...
echo  Proses ini bisa memakan waktu 1-3 menit...
echo.

if exist "dist\rebootcom"  rmdir /s /q "dist\rebootcom"
if exist "build\rebootcom" rmdir /s /q "build\rebootcom"
if exist "rebootcom.spec"  del /q "rebootcom.spec"

python -m PyInstaller ^
    --name rebootcom ^
    --onedir ^
    --windowed ^
    --noconfirm ^
    --clean ^
    --icon Reboot_logo.ico ^
    --hidden-import psutil ^
    --hidden-import PIL ^
    --hidden-import PIL._tkinter_finder ^
    --hidden-import tkinter ^
    --hidden-import tkinter.ttk ^
    --hidden-import winreg ^
    --hidden-import auth_system ^
    --collect-all psutil ^
    rebootcom.py

echo.
if not exist "dist\rebootcom\rebootcom.exe" (
    echo  [ERROR] rebootcom.exe tidak ditemukan setelah build!
    pause
    exit /b 1
)

echo  OK: rebootcom.exe berhasil dibuat di dist\rebootcom\
echo.
pause

:: ═══════════════════════════════════════════════════════════════
:: [5/6] KEAMANAN - BERSIHKAN FILE SENSITIF DARI DIST
:: ═══════════════════════════════════════════════════════════════
echo [5/6] Pemeriksaan keamanan dist\rebootcom\...
echo.

set SECURITY_WARN=0

:: Pastikan .py source tidak ikut ke dist (PyInstaller kadang menyertakan)
if exist "dist\rebootcom\auth_system.py" (
    echo  [SECURITY] Menghapus auth_system.py dari dist ^(tidak boleh ada di sini^)...
    del /q "dist\rebootcom\auth_system.py"
    echo  OK: auth_system.py dihapus dari dist
    set SECURITY_WARN=1
)

if exist "dist\rebootcom\activation_system.py" (
    echo  [SECURITY] Menghapus activation_system.py dari dist ^(admin tool, jangan ikut^)...
    del /q "dist\rebootcom\activation_system.py"
    echo  OK: activation_system.py dihapus dari dist
    set SECURITY_WARN=1
)

if exist "dist\rebootcom\rebootcom.py" (
    echo  [SECURITY] Menghapus rebootcom.py dari dist...
    del /q "dist\rebootcom\rebootcom.py"
    set SECURITY_WARN=1
)

:: Cek apakah ada file .py lain yang tidak seharusnya ada
for %%f in ("dist\rebootcom\*.py") do (
    echo  [WARNING] File Python ditemukan di dist: %%f
    echo            Pertimbangkan untuk menghapusnya sebelum distribute.
    set SECURITY_WARN=1
)

if %SECURITY_WARN%==0 (
    echo  OK: Tidak ada file sensitif di dist - aman untuk didistribusikan
) else (
    echo.
    echo  [INFO] File sensitif sudah dibersihkan dari dist.
)

:: Copy file aset non-sensitif yang dibutuhkan saat runtime
echo.
echo  Menyalin aset runtime yang diperlukan...

if exist "eresa.mp4" (
    copy /Y "eresa.mp4" "dist\rebootcom\eresa.mp4" >nul
    echo  OK: eresa.mp4 disalin
)

if exist "eresa.id.jpeg" (
    copy /Y "eresa.id.jpeg" "dist\rebootcom\eresa.id.jpeg" >nul
    echo  OK: eresa.id.jpeg disalin
)

if exist "Reboot_logo.ico" (
    copy /Y "Reboot_logo.ico" "dist\rebootcom\Reboot_logo.ico" >nul
    echo  OK: Reboot_logo.ico disalin
)

echo.
pause

:: ═══════════════════════════════════════════════════════════════
:: [6/6] BUAT INSTALLER DENGAN INNO SETUP
:: ═══════════════════════════════════════════════════════════════
echo [6/6] Mencari Inno Setup...
echo.

set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe"      set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 5\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 5\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 5\ISCC.exe"      set "ISCC=%ProgramFiles%\Inno Setup 5\ISCC.exe"

if "%ISCC%"=="" (
    echo  Inno Setup tidak ditemukan - installer .exe tidak dibuat.
    echo.
    echo  Untuk membuat installer:
    echo  1. Download Inno Setup 6: https://jrsoftware.org/isdl.php
    echo  2. Install, lalu jalankan lagi script ini
    echo.
    goto :build_done
)

echo  Found: %ISCC%
echo.

if not exist "rebootcom_setup.iss" (
    echo  [ERROR] rebootcom_setup.iss tidak ditemukan!
    goto :build_done
)

if not exist "installer_output" mkdir installer_output

"%ISCC%" rebootcom_setup.iss
echo.

:: Setelah Inno Setup selesai, verifikasi installer tidak mengandung file sensitif
if exist "installer_output\RebootCom_v1.0_Setup.exe" (
    echo  OK: Installer berhasil dibuat.
    echo.
    echo  CHECKLIST KEAMANAN FINAL:
    echo  [ ] Pastikan .iss TIDAK menyertakan auth_system.py
    echo  [ ] Pastikan .iss TIDAK menyertakan activation_system.py
    echo  [ ] Pastikan .iss TIDAK menyertakan *.py apapun
    echo  [ ] Test install di user account berbeda sebelum distribute
)

:build_done
echo.
echo  ============================================================
echo   SELESAI
echo  ============================================================
echo   Executable  : dist\rebootcom\rebootcom.exe
if exist "installer_output\RebootCom_v1.0_Setup.exe" (
    echo   Installer   : installer_output\RebootCom_v1.0_Setup.exe
)
echo.
echo   FILE YANG AMAN DI DIST (tidak ada .py sensitif):
if exist "dist\rebootcom\rebootcom.exe"  echo   - rebootcom.exe
if exist "dist\rebootcom\eresa.mp4"      echo   - eresa.mp4
if exist "dist\rebootcom\eresa.id.jpeg"  echo   - eresa.id.jpeg
if exist "dist\rebootcom\Reboot_logo.ico" echo   - Reboot_logo.ico
echo.
echo   FILE YANG TIDAK IKUT KE DIST (tetap di folder dev):
echo   - auth_system.py      ^(di-bundle ke dalam rebootcom.exe^)
echo   - activation_system.py ^(admin tool, jangan pernah distribute^)
echo   - rebootcom.py        ^(source code^)
echo  ============================================================
echo.
pause
