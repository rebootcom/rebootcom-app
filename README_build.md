# HARDSCAN v1.0 — Cara Build Installer Windows

## File yang Disertakan

| File | Fungsi |
|---|---|
| `build_installer.bat` | Script build utama — jalankan ini |
| `hardscan_setup.iss` | Script Inno Setup untuk membuat installer |

---

## Persyaratan

- **Windows 10/11** (64-bit)
- **Python 3.9+** — https://www.python.org/downloads/  
  ⚠️ Centang **"Add Python to PATH"** saat install!
- **Inno Setup 6** *(opsional, untuk membuat file installer .exe)*  
  https://jrsoftware.org/isdl.php

---

## Langkah-Langkah

### 1. Siapkan folder
Letakkan semua file ini dalam satu folder:
```
📁 hardscan_build/
   ├── hardscan.py
   ├── build_installer.bat
   └── hardscan_setup.iss
```

### 2. Jalankan build script
Klik kanan `build_installer.bat` → **Run as Administrator**

Script akan otomatis:
1. Memeriksa Python
2. Menginstall `psutil`, `Pillow`, `pyinstaller`
3. Build `hardscan.exe` dengan PyInstaller
4. Membuat `HardScan_v1.0_Setup.exe` dengan Inno Setup

### 3. Hasil
```
📁 dist/hardscan/           → Folder app (hardscan.exe + dependencies)
📁 installer_output/        → HardScan_v1.0_Setup.exe  ← INSTALLER FINAL
```

---

## Yang Dilakukan Installer Saat Dijalankan User

- Install HardScan ke `C:\Program Files\HardScan\` (atau pilihan user)
- Buat shortcut di Start Menu
- Buat shortcut di Desktop *(opsional, ditanya saat install)*
- Daftarkan ke Windows Startup *(opsional, ditanya saat install)*
- Sediakan Uninstall via Control Panel

---

## Troubleshooting

**"Python tidak ditemukan"**  
→ Install Python dari python.org, centang *Add to PATH*, restart CMD

**PyInstaller gagal / antivirus memblokir**  
→ Tambahkan folder project ke pengecualian antivirus, lalu coba lagi

**Inno Setup tidak ditemukan**  
→ Install Inno Setup 6, atau jalankan manual:
```
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" hardscan_setup.iss
```

**App crash saat dibuka (missing DLL)**  
→ Install [Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) di PC target
