"""
RebootCom - Auto Update System v1.0
====================================
Fitur:
  1. Cek versi terbaru dari server (GitHub Releases atau URL custom)
  2. Download file baru jika ada update
  3. Restart otomatis setelah update
  4. Bisa update konten iklan (gambar/video) tanpa update seluruh app

Cara pakai di rebootcom.py:
    from updater import check_and_apply_update, check_ad_update
    # Di __init__ HardScan / RebootCom:
    self.after(2000, lambda: check_and_apply_update(parent=self))
    self.after(3000, lambda: check_ad_update())

Konfigurasi:
    Edit bagian UPDATE_CONFIG di bawah sesuai GitHub / server Anda.
"""

import os
import sys
import json
import shutil
import hashlib
import zipfile
import tempfile
import platform
import threading
import subprocess
import urllib.request
import urllib.error
import tkinter as tk
from tkinter import messagebox, ttk
import datetime
import time

# ══════════════════════════════════════════════════════════════════════════════
#  KONFIGURASI — sesuaikan dengan repo/server Anda
# ══════════════════════════════════════════════════════════════════════════════

UPDATE_CONFIG = {
    # ── Versi aplikasi saat ini ──────────────────────────────────────────────
    "current_version": "1.0.0",

    # ── Sumber cek versi (pilih salah satu mode) ─────────────────────────────
    # Mode "github" : gunakan GitHub Releases API (gratis, disarankan)
    # Mode "url"    : gunakan URL JSON custom di server Anda sendiri
    "mode": "github",

    # ── GitHub Releases ───────────────────────────────────────────────────────
    # Format URL: https://api.github.com/repos/{owner}/{repo}/releases/latest
    "github_api_url": "https://api.github.com/repos/rebootcom/rebootcom-app/releases/latest",

    # ── URL Custom (dipakai jika mode = "url") ────────────────────────────────
    # JSON harus mengandung: {"version":"1.2.0","download_url":"...","notes":"..."}
    "custom_version_url": "https://rebootcom.id/update/version.json",

    # ── Nama file installer / zip yang akan didownload ────────────────────────
    # Untuk GitHub: nama asset di release (cth: "rebootcom-win.zip")
    # Untuk mode url: nama file di download_url
    "asset_name": "RebootCom_v1.0_Setup.zip",

    # ── Update iklan (konten iklan bisa diperbarui tanpa update app) ──────────
    "ad_manifest_url": "https://rebootcom.id/ads/manifest.json",
    # manifest.json format:
    # {
    #   "version": "2025-07-01",
    #   "files": [
    #     {"name": "eresa.mp4",   "url": "https://...eresa.mp4",   "md5": "abc123"},
    #     {"name": "eresa.id.jpeg","url": "https://...eresa.id.jpeg","md5": "def456"}
    #   ]
    # }

    # ── Folder tempat app & iklan berada ─────────────────────────────────────
    # None = gunakan folder yang sama dengan script ini
    "app_dir": None,

    # ── Interval cek otomatis (detik). 0 = nonaktif ───────────────────────────
    "check_interval_seconds": 3600,   # 1 jam

    # ── Timeout request (detik) ───────────────────────────────────────────────
    "timeout": 15,

    # ── Izinkan restart otomatis tanpa tanya user ─────────────────────────────
    "auto_restart": False,
}

# ══════════════════════════════════════════════════════════════════════════════
#  WARNA (sinkron dengan rebootcom.py)
# ══════════════════════════════════════════════════════════════════════════════

C = {
    "bg_deep":   "#D6E4F0",
    "panel_bg":  "#EAF2FB",
    "panel_bdr": "#90CAF9",
    "blue_br":   "#1976D2",
    "blue_acc":  "#1565C0",
    "blue_glow": "#0D47A1",
    "white":     "#1A1A2E",
    "white40":   "#37474F",
    "white70":   "#263238",
    "white15":   "#B0BEC5",
    "white08":   "#CFD8DC",
    "green":     "#2E7D32",
    "red_br":    "#D32F2F",
    "yellow":    "#F57F17",
    "topbar":    "#1565C0",
}

# ══════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _app_dir() -> str:
    """Kembalikan folder aplikasi (lokasi script utama)."""
    d = UPDATE_CONFIG.get("app_dir")
    if d:
        return d
    # Jika dijalankan sebagai .exe (PyInstaller)
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    # Jalankan sebagai .py biasa
    return os.path.dirname(os.path.abspath(__file__))


def _version_tuple(v: str) -> tuple:
    """'1.2.3' → (1, 2, 3) untuk perbandingan versi."""
    try:
        return tuple(int(x) for x in str(v).strip().lstrip("v").split("."))
    except Exception:
        return (0,)


def _md5_file(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _fetch_json(url: str) -> dict:
    """Ambil JSON dari URL. Raise Exception jika gagal."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "RebootCom-Updater/1.0"}
    )
    with urllib.request.urlopen(req, timeout=UPDATE_CONFIG["timeout"]) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, dest_path: str,
                   progress_cb=None) -> str:
    """
    Download file dari URL ke dest_path.
    progress_cb(downloaded_bytes, total_bytes) dipanggil tiap chunk.
    Kembalikan dest_path.
    """
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "RebootCom-Updater/1.0"}
    )
    with urllib.request.urlopen(req, timeout=UPDATE_CONFIG["timeout"]) as resp:
        total = int(resp.headers.get("Content-Length", 0))
        downloaded = 0
        with open(dest_path, "wb") as f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)
    return dest_path


# ══════════════════════════════════════════════════════════════════════════════
#  FITUR 1 — CEK VERSI TERBARU
# ══════════════════════════════════════════════════════════════════════════════

def get_latest_version_info() -> dict:
    """
    Ambil info versi terbaru dari GitHub Releases atau URL custom.
    Kembalikan dict:
        {
            "latest_version": "1.2.0",
            "download_url":   "https://...",
            "release_notes":  "...",
            "published_at":   "2025-07-01",
        }
    Raise Exception jika gagal fetch.
    """
    mode = UPDATE_CONFIG["mode"]

    if mode == "github":
        data = _fetch_json(UPDATE_CONFIG["github_api_url"])
        # Cari asset sesuai nama
        asset_name = UPDATE_CONFIG["asset_name"]
        download_url = ""
        for asset in data.get("assets", []):
            if asset.get("name", "").lower() == asset_name.lower():
                download_url = asset.get("browser_download_url", "")
                break
        # Fallback: zipball
        if not download_url:
            download_url = data.get("zipball_url", "")

        return {
            "latest_version": data.get("tag_name", "0.0.0").lstrip("v"),
            "download_url":   download_url,
            "release_notes":  data.get("body", ""),
            "published_at":   data.get("published_at", "")[:10],
        }

    else:  # mode == "url"
        data = _fetch_json(UPDATE_CONFIG["custom_version_url"])
        return {
            "latest_version": data.get("version", "0.0.0"),
            "download_url":   data.get("download_url", ""),
            "release_notes":  data.get("notes", ""),
            "published_at":   data.get("date", ""),
        }


def is_update_available() -> tuple[bool, dict]:
    """
    Cek apakah ada versi baru.
    Kembalikan (True, info_dict) atau (False, {}).
    """
    try:
        info = get_latest_version_info()
        current = _version_tuple(UPDATE_CONFIG["current_version"])
        latest  = _version_tuple(info["latest_version"])
        if latest > current:
            return True, info
        return False, {}
    except Exception as e:
        return False, {"error": str(e)}


# ══════════════════════════════════════════════════════════════════════════════
#  FITUR 2 — DOWNLOAD UPDATE
# ══════════════════════════════════════════════════════════════════════════════

def download_update(download_url: str,
                    progress_cb=None) -> str:
    """
    Download file update ke folder temp.
    Kembalikan path file yang didownload.
    """
    ext  = os.path.splitext(download_url.split("?")[0])[-1] or ".zip"
    dest = os.path.join(tempfile.gettempdir(),
                        f"rebootcom_update{ext}")
    _download_file(download_url, dest, progress_cb=progress_cb)
    return dest


def apply_update(downloaded_path: str) -> bool:
    """
    Ekstrak / salin file update ke folder app.
    Kembalikan True jika berhasil.
    """
    app_dir = _app_dir()

    if downloaded_path.endswith(".zip"):
        # Ekstrak zip ke folder sementara, lalu salin ke app_dir
        tmp_extract = tempfile.mkdtemp(prefix="rebootcom_upd_")
        try:
            with zipfile.ZipFile(downloaded_path, "r") as z:
                z.extractall(tmp_extract)
            # Salin semua file ke app_dir (overwrite)
            for root, dirs, files in os.walk(tmp_extract):
                rel = os.path.relpath(root, tmp_extract)
                dst_root = os.path.join(app_dir, rel)
                os.makedirs(dst_root, exist_ok=True)
                for fname in files:
                    src = os.path.join(root, fname)
                    dst = os.path.join(dst_root, fname)
                    # Jangan overwrite diri sendiri jika sedang berjalan
                    if os.path.abspath(dst) == os.path.abspath(sys.executable):
                        # Ganti nama lama, copy baru
                        bak = dst + ".bak"
                        if os.path.exists(bak):
                            os.remove(bak)
                        os.rename(dst, bak)
                    shutil.copy2(src, dst)
            return True
        except Exception as e:
            print(f"[Updater] apply_update error: {e}")
            return False
        finally:
            shutil.rmtree(tmp_extract, ignore_errors=True)

    elif downloaded_path.endswith((".exe", ".msi")):
        # Jalankan installer langsung
        try:
            subprocess.Popen([downloaded_path], close_fds=True)
            return True
        except Exception as e:
            print(f"[Updater] installer launch error: {e}")
            return False

    else:
        # File tunggal — ganti langsung
        fname = os.path.basename(downloaded_path)
        dst   = os.path.join(app_dir, fname)
        try:
            shutil.copy2(downloaded_path, dst)
            return True
        except Exception as e:
            print(f"[Updater] copy error: {e}")
            return False


# ══════════════════════════════════════════════════════════════════════════════
#  FITUR 3 — RESTART OTOMATIS
# ══════════════════════════════════════════════════════════════════════════════

def restart_app(delay_seconds: int = 2):
    """
    Restart aplikasi RebootCom setelah delay_seconds.
    Buat script launcher kecil lalu jalankan, tutup proses saat ini.
    """
    time.sleep(delay_seconds)

    if getattr(sys, "frozen", False):
        # PyInstaller .exe
        exe = sys.executable
    else:
        # .py biasa
        exe = sys.executable
        script = os.path.abspath(sys.argv[0])

    sys_os = platform.system()

    if sys_os == "Windows":
        if getattr(sys, "frozen", False):
            cmd = f'start "" "{exe}"'
        else:
            cmd = f'start "" "{exe}" "{script}"'
        # Jalankan via cmd /c agar tidak blocking
        subprocess.Popen(
            ["cmd", "/c", cmd],
            creationflags=0x00000008,   # DETACHED_PROCESS
            close_fds=True
        )
    elif sys_os == "Darwin":
        subprocess.Popen(["open", exe])
    else:
        if getattr(sys, "frozen", False):
            subprocess.Popen([exe])
        else:
            subprocess.Popen([exe, script])

    # Tutup proses ini
    os._exit(0)


# ══════════════════════════════════════════════════════════════════════════════
#  FITUR 4 — UPDATE KONTEN IKLAN
# ══════════════════════════════════════════════════════════════════════════════

def check_ad_update(force: bool = False) -> dict:
    """
    Cek dan download file iklan terbaru (gambar/video).
    Tidak perlu update seluruh app — cukup ganti file iklan.

    Manifest format:
    {
      "version": "2025-07-01",
      "files": [
        {"name": "eresa.mp4",    "url": "https://...", "md5": "abc123"},
        {"name": "eresa.id.jpeg","url": "https://...", "md5": "def456"}
      ]
    }

    Kembalikan dict hasil: {"updated": [...], "skipped": [...], "errors": [...]}
    """
    ad_url = UPDATE_CONFIG.get("ad_manifest_url", "")
    if not ad_url:
        return {"updated": [], "skipped": [], "errors": ["ad_manifest_url tidak dikonfigurasi"]}

    result = {"updated": [], "skipped": [], "errors": []}
    app_dir = _app_dir()

    # File cache versi iklan lokal
    ad_version_cache = os.path.join(app_dir, ".ad_version")

    try:
        manifest = _fetch_json(ad_url)
    except Exception as e:
        result["errors"].append(f"Gagal fetch manifest: {e}")
        return result

    remote_version = manifest.get("version", "")

    # Cek cache
    if not force and os.path.exists(ad_version_cache):
        try:
            with open(ad_version_cache, "r") as f:
                local_version = f.read().strip()
            if local_version == remote_version:
                result["skipped"].append("Iklan sudah terbaru")
                return result
        except Exception:
            pass

    # Download file yang MD5-nya berbeda
    for file_info in manifest.get("files", []):
        fname    = file_info.get("name", "")
        url      = file_info.get("url", "")
        expected = file_info.get("md5", "").lower()
        dst      = os.path.join(app_dir, fname)

        if not fname or not url:
            continue

        # Cek apakah file lokal sudah sama
        if os.path.exists(dst) and expected:
            local_md5 = _md5_file(dst)
            if local_md5 == expected:
                result["skipped"].append(fname)
                continue

        # Download
        try:
            tmp = dst + ".tmp"
            _download_file(url, tmp)
            # Verifikasi MD5 setelah download
            if expected:
                got_md5 = _md5_file(tmp)
                if got_md5 != expected:
                    os.remove(tmp)
                    result["errors"].append(
                        f"{fname}: MD5 tidak cocok (expected={expected}, got={got_md5})"
                    )
                    continue
            # Ganti file lama
            if os.path.exists(dst):
                os.remove(dst)
            os.rename(tmp, dst)
            result["updated"].append(fname)
        except Exception as e:
            result["errors"].append(f"{fname}: {e}")

    # Simpan versi iklan terbaru
    if result["updated"] or not result["errors"]:
        try:
            with open(ad_version_cache, "w") as f:
                f.write(remote_version)
        except Exception:
            pass

    return result


# ══════════════════════════════════════════════════════════════════════════════
#  UI — POPUP CEK UPDATE (Tkinter)
# ══════════════════════════════════════════════════════════════════════════════

def _show_update_available_popup(parent, info: dict, on_confirm=None):
    """
    Popup ketika ada update tersedia.
    Tombol "Update Sekarang" → download & apply → restart.
    """
    win = tk.Toplevel(parent)
    win.title("RebootCom — Update Tersedia")
    win.resizable(False, False)
    win.configure(bg=C["bg_deep"])
    win.grab_set()
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w, h = 460, 380
    win.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    # Topbar
    bar = tk.Frame(win, bg=C["blue_br"], height=52)
    bar.pack(fill="x")
    bar.pack_propagate(False)
    tk.Label(bar, text="🚀  Update Tersedia — RebootCom",
             bg=C["blue_br"], fg="#FFFFFF",
             font=("Segoe UI", 12, "bold")).pack(side="left", padx=16, pady=14)

    # Body
    body = tk.Frame(win, bg=C["bg_deep"], padx=24, pady=16)
    body.pack(fill="both", expand=True)

    # Versi info
    ver_row = tk.Frame(body, bg=C["panel_bg"],
                       highlightbackground=C["panel_bdr"],
                       highlightthickness=1)
    ver_row.pack(fill="x", pady=(0, 12))
    ver_inner = tk.Frame(ver_row, bg=C["panel_bg"], padx=16, pady=12)
    ver_inner.pack(fill="x")

    tk.Label(ver_inner, text="Versi saat ini:",
             bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w")
    tk.Label(ver_inner, text=UPDATE_CONFIG["current_version"],
             bg=C["panel_bg"], fg=C["white"],
             font=("Segoe UI", 9, "bold")).grid(row=0, column=1, sticky="w", padx=(8, 0))

    tk.Label(ver_inner, text="Versi terbaru:",
             bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9)).grid(row=1, column=0, sticky="w")
    tk.Label(ver_inner, text=info.get("latest_version", "?"),
             bg=C["panel_bg"], fg=C["green"],
             font=("Segoe UI", 9, "bold")).grid(row=1, column=1, sticky="w", padx=(8, 0))

    if info.get("published_at"):
        tk.Label(ver_inner, text="Tanggal rilis:",
                 bg=C["panel_bg"], fg=C["white40"],
                 font=("Segoe UI", 9)).grid(row=2, column=0, sticky="w")
        tk.Label(ver_inner, text=info["published_at"],
                 bg=C["panel_bg"], fg=C["white70"],
                 font=("Segoe UI", 9)).grid(row=2, column=1, sticky="w", padx=(8, 0))

    # Release notes
    notes = info.get("release_notes", "")
    if notes:
        tk.Label(body, text="Catatan rilis:",
                 bg=C["bg_deep"], fg=C["white40"],
                 font=("Segoe UI", 9)).pack(anchor="w")
        txt = tk.Text(body, height=5, wrap="word",
                      bg=C["panel_bg"], fg=C["white70"],
                      font=("Segoe UI", 9), relief="solid", bd=1,
                      state="normal")
        txt.insert("1.0", notes[:800])
        txt.config(state="disabled")
        txt.pack(fill="x", pady=(2, 12))

    # Progress bar (tersembunyi dulu)
    prog_frame = tk.Frame(body, bg=C["bg_deep"])
    prog_frame.pack(fill="x")
    prog_label = tk.Label(prog_frame, text="",
                          bg=C["bg_deep"], fg=C["blue_br"],
                          font=("Segoe UI", 9))
    prog_label.pack(anchor="w")
    prog_bar = ttk.Progressbar(prog_frame, length=400,
                                mode="determinate")

    # Tombol
    btn_row = tk.Frame(body, bg=C["bg_deep"])
    btn_row.pack(fill="x", pady=(12, 0))

    _state = {"downloading": False}

    def _do_update():
        if _state["downloading"]:
            return
        _state["downloading"] = True
        btn_update.config(state="disabled", text="⏳  Mengunduh...")
        btn_skip.config(state="disabled")
        prog_label.pack(anchor="w")
        prog_bar.pack(fill="x", pady=(2, 0))

        def _progress(downloaded, total):
            if total > 0:
                pct = int(downloaded / total * 100)
                prog_bar["value"] = pct
                kb = downloaded // 1024
                prog_label.config(
                    text=f"Mengunduh... {kb} KB ({pct}%)")
            else:
                prog_label.config(text="Mengunduh...")
            win.update_idletasks()

        def _worker():
            try:
                # Download
                dl_path = download_update(
                    info["download_url"],
                    progress_cb=_progress
                )
                prog_label.config(text="✅  Download selesai. Menerapkan update...")
                win.update_idletasks()

                # Apply
                ok = apply_update(dl_path)
                try:
                    os.remove(dl_path)
                except Exception:
                    pass

                if ok:
                    # Simpan versi baru ke config
                    UPDATE_CONFIG["current_version"] = info["latest_version"]

                    if UPDATE_CONFIG["auto_restart"]:
                        prog_label.config(text="✅  Update berhasil! Merestart...")
                        win.update_idletasks()
                        time.sleep(1)
                        win.destroy()
                        threading.Thread(
                            target=restart_app, daemon=True).start()
                    else:
                        win.destroy()
                        messagebox.showinfo(
                            "Update Berhasil",
                            f"✅  RebootCom berhasil diperbarui ke v{info['latest_version']}.\n\n"
                            "Silakan restart aplikasi untuk menerapkan perubahan.",
                            parent=parent
                        )
                        if on_confirm:
                            on_confirm()
                else:
                    prog_label.config(
                        text="❌  Gagal menerapkan update. Coba lagi nanti.",
                        fg=C["red_br"])
                    btn_update.config(state="normal", text="🔄  Coba Lagi")
                    btn_skip.config(state="normal")
                    _state["downloading"] = False

            except Exception as e:
                prog_label.config(
                    text=f"❌  Error: {e}", fg=C["red_br"])
                btn_update.config(state="normal", text="🔄  Coba Lagi")
                btn_skip.config(state="normal")
                _state["downloading"] = False

        threading.Thread(target=_worker, daemon=True).start()

    btn_update = tk.Button(btn_row,
                           text="🚀  Update Sekarang",
                           command=_do_update,
                           bg=C["green"], fg="#FFFFFF",
                           font=("Segoe UI", 10, "bold"),
                           relief="flat", cursor="hand2",
                           padx=18, pady=8)
    btn_update.pack(side="left", expand=True, fill="x", padx=(0, 6))

    btn_skip = tk.Button(btn_row,
                         text="✖  Nanti Saja",
                         command=win.destroy,
                         bg=C["white15"], fg=C["white"],
                         font=("Segoe UI", 10),
                         relief="flat", cursor="hand2",
                         padx=18, pady=8)
    btn_skip.pack(side="left", expand=True, fill="x")


def _show_no_update_popup(parent):
    """Popup singkat: aplikasi sudah versi terbaru."""
    messagebox.showinfo(
        "Tidak Ada Update",
        f"✅  RebootCom v{UPDATE_CONFIG['current_version']} sudah merupakan versi terbaru.",
        parent=parent
    )


def _show_update_error_popup(parent, error_msg: str):
    """Popup error saat cek update."""
    messagebox.showwarning(
        "Gagal Cek Update",
        f"⚠  Tidak dapat memeriksa update:\n\n{error_msg}\n\n"
        "Periksa koneksi internet Anda.",
        parent=parent
    )


# ══════════════════════════════════════════════════════════════════════════════
#  FUNGSI UTAMA — dipanggil dari rebootcom.py
# ══════════════════════════════════════════════════════════════════════════════

def check_and_apply_update(parent=None, silent: bool = True):
    """
    Cek update di background thread.
    Jika ada update → tampilkan popup.
    Jika tidak ada & silent=True → tidak tampilkan apa-apa.
    Jika tidak ada & silent=False → tampilkan "sudah terbaru".

    Cara pakai:
        # Di __init__ atau menu:
        check_and_apply_update(parent=self, silent=True)
        # Atau dari tombol "Cek Update":
        check_and_apply_update(parent=self, silent=False)
    """
    def _worker():
        try:
            available, info = is_update_available()
        except Exception as e:
            if not silent and parent:
                parent.after(0, lambda: _show_update_error_popup(parent, str(e)))
            return

        if available:
            if parent:
                parent.after(0, lambda: _show_update_available_popup(parent, info))
            else:
                # Fallback tanpa GUI
                print(f"[Updater] Update tersedia: v{info['latest_version']}")
        else:
            err = info.get("error")
            if err and not silent and parent:
                parent.after(0, lambda: _show_update_error_popup(parent, err))
            elif not silent and parent:
                parent.after(0, lambda: _show_no_update_popup(parent))

    threading.Thread(target=_worker, daemon=True).start()


def start_auto_check(parent=None):
    """
    Mulai cek update berkala sesuai check_interval_seconds.
    Panggil sekali di startup.
    """
    interval = UPDATE_CONFIG.get("check_interval_seconds", 0)
    if interval <= 0:
        return

    def _loop():
        while True:
            time.sleep(interval)
            check_and_apply_update(parent=parent, silent=True)

    t = threading.Thread(target=_loop, daemon=True)
    t.start()


def check_ad_update_silent():
    """
    Cek & download iklan terbaru di background. Tidak tampilkan popup.
    Panggil dari startup app.
    """
    def _worker():
        result = check_ad_update()
        if result["updated"]:
            print(f"[Updater] Iklan diperbarui: {result['updated']}")
        if result["errors"]:
            print(f"[Updater] Error iklan: {result['errors']}")

    threading.Thread(target=_worker, daemon=True).start()


# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT — test standalone
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("RebootCom Updater — Test Mode")
    print("=" * 60)
    print(f"Versi saat ini : {UPDATE_CONFIG['current_version']}")
    print(f"Mode           : {UPDATE_CONFIG['mode']}")
    print()

    print("▶ Cek versi terbaru...")
    try:
        available, info = is_update_available()
        if available:
            print(f"  ✅  Update tersedia: v{info['latest_version']}")
            print(f"  URL      : {info['download_url']}")
            print(f"  Rilis    : {info.get('published_at', '-')}")
        else:
            err = info.get("error")
            if err:
                print(f"  ⚠  Error: {err}")
            else:
                print("  ✅  Sudah versi terbaru.")
    except Exception as e:
        print(f"  ❌  Gagal: {e}")

    print()
    print("▶ Cek konten iklan...")
    result = check_ad_update()
    print(f"  Updated : {result['updated']}")
    print(f"  Skipped : {result['skipped']}")
    print(f"  Errors  : {result['errors']}")

    print()
    print("▶ Demo UI (perlu tkinter)...")
    try:
        root = tk.Tk()
        root.withdraw()
        # Simulasi update tersedia
        dummy_info = {
            "latest_version": "2.0.0",
            "download_url": "https://example.com/rebootcom.zip",
            "release_notes": "• Fitur baru: Dashboard GPU\n• Perbaikan bug baterai\n• Update iklan otomatis",
            "published_at": datetime.date.today().isoformat(),
        }
        _show_update_available_popup(root, dummy_info)
        root.mainloop()
    except Exception as e:
        print(f"  ⚠  Tidak bisa buka GUI: {e}")
