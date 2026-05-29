"""
HARDSCAN - Auth System v2.0
Alur: Register → Trial 3 hari → Pembayaran QRIS → Aktivasi Key
Key divalidasi secara offline (HMAC-SHA256) + binding ke hardware ID.
Admin generate serial via activation_system.py (jalankan standalone).
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json, os, hashlib, datetime, base64, re, threading, time, hmac, uuid, platform

# ── FOLDER & FILE DATA ────────────────────────────────────────────────────────
_DATA_DIR  = os.path.join(os.path.expanduser("~"), ".hardscan")
_DATA_FILE = os.path.join(_DATA_DIR, "user.dat")

# ── SECRET KEY (ganti dengan string panjang rahasia milik Anda) ───────────────
# JANGAN share / commit ke git. Sama persis antara auth_system.py dan tool admin.
_SECRET    = "HARDSCAN-2025-@rebootcom.id-SECRET-XK7mN9pQ"

# ── HARGA & KONFIGURASI ───────────────────────────────────────────────────────
TRIAL_DAYS = 3
PAKET      = [
    (1,  "1 Bulan",   "Rp 15.000",  15_000),
    (3,  "3 Bulan",   "Rp 40.000",  40_000),
    (6,  "6 Bulan",   "Rp 75.000",  75_000),
    (12, "12 Bulan",  "Rp 140.000", 140_000),
]

# ── QRIS BASE64 (ganti dengan QRIS Anda) ─────────────────────────────────────
_QRIS_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAMgAAADICAYAAACtWK6eAAAABHNCSVQICAgIfAhkiAAAAAlwSFlz"
    "AAALEgAACxIB0t1+/AAAABZ0RVh0Q3JlYXRpb24gVGltZQAxMC8yOS8xMiKqq3kAAAAcdEVYdFNv"
    "ZnR3YXJlAEFkb2JlIEZpcmV3b3JrcyBDUzVxteM2AAAMKklEQVR4nO3dT2/bSBrH8e9QuocAe0iA"
    "Hna3Ry8FepT0AEsX6KGHvYAeWqCHFuih9l56KNDDHnroYYEeWqCHFuiiBVqggBZooIUW6KEFemiBH"
    "lqghxbooQV66IEeWqCHFuih9V56KNDDHQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
)

# ── WARNA (sinkron dengan hardscan.py) ───────────────────────────────────────
C = {
    "bg_deep":   "#D6E4F0", "bg_dark":   "#EAF2FB",
    "panel_bg":  "#EAF2FB", "panel_bdr": "#90CAF9",
    "blue_acc":  "#1565C0", "blue_br":   "#1976D2",
    "blue_glow": "#0D47A1", "white":     "#1A1A2E",
    "white40":   "#37474F", "white70":   "#263238",
    "white15":   "#B0BEC5", "white08":   "#CFD8DC",
    "green":     "#2E7D32", "red_br":    "#D32F2F",
    "yellow":    "#F57F17", "topbar":    "#1565C0",
    "cyan":      "#00838F",
}


# ═══════════════════════════════════════════════════════════════════════════════
#  HARDWARE ID  —  binding key ke perangkat
# ═══════════════════════════════════════════════════════════════════════════════

def _get_hwid() -> str:
    """
    Buat fingerprint hardware yang stabil dari MAC address + platform.
    Tidak 100% unik tapi cukup untuk mencegah key sharing antar perangkat.
    """
    try:
        mac = uuid.getnode()
        node = platform.node()
        raw  = f"{mac}-{node}-HARDSCAN"
        return hashlib.sha256(raw.encode()).hexdigest()[:32]
    except Exception:
        return "UNKNOWN-HWID"


# ═══════════════════════════════════════════════════════════════════════════════
#  AKTIVASI — delegate ke activation_system.py
# ═══════════════════════════════════════════════════════════════════════════════
# Semua logika generate/validate serial ada di activation_system.py.
# auth_system.py hanya memanggil fungsi dari sana agar satu format serial.

def _activate_with_serial_bridge(serial: str) -> dict:
    """
    Bridge: panggil activate_with_serial dari activation_system,
    lalu kembalikan user data yang sudah diupdate.
    Raises ValueError dengan pesan user-friendly jika gagal.
    """
    from activation_system import activate_with_serial
    data = _load()
    if data is None:
        raise ValueError("Akun tidak ditemukan. Silakan register terlebih dahulu.")
    success, msg = activate_with_serial(serial, data["email"])
    if not success:
        raise ValueError(msg)
    return _load()  # kembalikan data terbaru

# ═══════════════════════════════════════════════════════════════════════════════
#  DATA HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _ensure_dir():
    os.makedirs(_DATA_DIR, exist_ok=True)

def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()

def _save(data: dict):
    _ensure_dir()
    raw     = json.dumps(data)
    encoded = base64.b64encode(raw.encode()).decode()
    with open(_DATA_FILE, "w") as f:
        f.write(encoded)

def _load() -> dict | None:
    if not os.path.exists(_DATA_FILE):
        return None
    try:
        with open(_DATA_FILE, "r") as f:
            raw = base64.b64decode(f.read().encode()).decode()
        return json.loads(raw)
    except Exception:
        return None

def _today_str() -> str:
    return datetime.date.today().isoformat()

def _days_left(data: dict) -> int:
    status = data.get("status", "trial")
    if status == "trial":
        start = datetime.date.fromisoformat(data["trial_start"])
        end   = start + datetime.timedelta(days=TRIAL_DAYS)
        return max(0, (end - datetime.date.today()).days)
    elif status == "paid":
        end = datetime.date.fromisoformat(data["paid_until"])
        return max(0, (end - datetime.date.today()).days)
    return 0

def check_access() -> tuple[bool, dict | None]:
    data = _load()
    if data is None:
        return False, None
    return _days_left(data) > 0, data

def register_user(name: str, email: str, password: str) -> dict:
    data = {
        "name":        name.strip(),
        "email":       email.strip().lower(),
        "password":    _hash(password),
        "hwid":        _get_hwid(),
        "status":      "trial",
        "trial_start": _today_str(),
        "paid_until":  None,
        "registered":  _today_str(),
        "activation_key": None,
    }
    _save(data)
    return data

def login_user(email: str, password: str) -> dict | None:
    data = _load()
    if data is None:
        return None
    if data["email"] == email.strip().lower() and data["password"] == _hash(password):
        return data
    return None


# ═══════════════════════════════════════════════════════════════════════════════
#  UI HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _styled_window(title: str, w: int = 480, h: int = 540) -> tk.Tk:
    root = tk.Tk()
    root.title(title)
    root.configure(bg=C["bg_deep"])
    root.resizable(False, False)
    root.update_idletasks()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
    return root

def _topbar(root, text: str, color: str | None = None):
    bar = tk.Frame(root, bg=color or C["topbar"], height=54)
    bar.pack(fill="x")
    bar.pack_propagate(False)
    tk.Label(bar, text=text, bg=color or C["topbar"], fg="#FFFFFF",
             font=("Segoe UI", 13, "bold")).pack(side="left", padx=18, pady=14)

def _card(parent, pad_x=24, pad_y=18) -> tk.Frame:
    outer = tk.Frame(parent, bg=C["panel_bg"],
                     highlightbackground=C["panel_bdr"], highlightthickness=1)
    outer.pack(fill="both", expand=True, padx=pad_x, pady=pad_y)
    inner = tk.Frame(outer, bg=C["panel_bg"], padx=24, pady=20)
    inner.pack(fill="both", expand=True)
    return inner

def _entry_row(parent, label: str, show: str = "") -> tk.Entry:
    row = tk.Frame(parent, bg=C["panel_bg"])
    row.pack(fill="x", pady=5)
    tk.Label(row, text=label, bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9), width=14, anchor="w").pack(side="left")
    e = tk.Entry(row, font=("Segoe UI", 11), show=show,
                 bg="#FFFFFF", fg=C["white"], insertbackground=C["white"],
                 relief="solid", bd=1, highlightthickness=1,
                 highlightcolor=C["blue_br"], highlightbackground=C["white15"])
    e.pack(side="left", fill="x", expand=True, ipady=4)
    return e

def _btn(parent, text: str, command, color=None, fg="#FFFFFF", **kw):
    color = color or C["blue_br"]
    b = tk.Button(parent, text=text, command=command,
                  bg=color, fg=fg, font=("Segoe UI", 10, "bold"),
                  relief="flat", cursor="hand2",
                  activebackground=C["blue_glow"], activeforeground="#FFFFFF",
                  padx=20, pady=8, **kw)
    return b

def _divider(parent, pady=8):
    tk.Frame(parent, bg=C["white15"], height=1).pack(fill="x", pady=pady)

def _section_label(parent, text: str):
    tk.Label(parent, text=text, bg=C["panel_bg"], fg=C["blue_br"],
             font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 10))


# ═══════════════════════════════════════════════════════════════════════════════
#  WINDOW REGISTER
# ═══════════════════════════════════════════════════════════════════════════════

def show_register(on_success=None):
    root = _styled_window("HARDSCAN — Buat Akun", 480, 540)
    _topbar(root, "💻  HARDSCAN  ·  Buat Akun Baru")

    inner = _card(root)
    _section_label(inner, f"🎁  Daftar & nikmati Trial {TRIAL_DAYS} hari GRATIS")

    e_name  = _entry_row(inner, "Nama Lengkap")
    e_email = _entry_row(inner, "Email")
    e_pass  = _entry_row(inner, "Password", show="•")
    e_pass2 = _entry_row(inner, "Konfirmasi", show="•")

    err_lbl = tk.Label(inner, text="", bg=C["panel_bg"],
                       fg=C["red_br"], font=("Segoe UI", 9), wraplength=360)
    err_lbl.pack(anchor="w", pady=(4, 0))

    def _do_register():
        name  = e_name.get().strip()
        email = e_email.get().strip()
        pw, pw2 = e_pass.get(), e_pass2.get()
        err_lbl.config(text="")
        if not name:
            err_lbl.config(text="⚠  Nama tidak boleh kosong."); return
        if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
            err_lbl.config(text="⚠  Format email tidak valid."); return
        if len(pw) < 6:
            err_lbl.config(text="⚠  Password minimal 6 karakter."); return
        if pw != pw2:
            err_lbl.config(text="⚠  Konfirmasi password tidak cocok."); return
        if _load() is not None:
            err_lbl.config(text="⚠  Akun sudah terdaftar di perangkat ini."); return
        data = register_user(name, email, pw)
        messagebox.showinfo(
            "Registrasi Berhasil", 
            f"Selamat, {name}!\n\n"
            f"Trial GRATIS {TRIAL_DAYS} hari dimulai sekarang.\n\n"
            "Setelah trial berakhir, hubungi admin untuk\n"
            "mendapatkan key aktivasi setelah pembayaran.",
            parent=root)
        root.destroy()
        if on_success:
            on_success(data)

    _divider(inner)
    _btn(inner, "✔  DAFTAR SEKARANG", _do_register).pack(fill="x", pady=(0, 6))
    tk.Label(inner, text="Sudah punya akun?", bg=C["panel_bg"],
             fg=C["white40"], font=("Segoe UI", 9)).pack()
    tk.Button(inner, text="Login di sini", bg=C["panel_bg"],
              fg=C["blue_br"], font=("Segoe UI", 9, "underline"),
              relief="flat", cursor="hand2",
              command=lambda: [root.destroy(), show_login(on_success=on_success)]).pack()

    # Badge trial
    badge = tk.Frame(root, bg=C["green"], padx=10, pady=5)
    badge.pack(fill="x", padx=24, pady=(0, 14))
    tk.Label(badge, text=f"🎁  Trial GRATIS {TRIAL_DAYS} hari  •  Lanjutkan mulai Rp 15.000/bulan",
             bg=C["green"], fg="#FFFFFF", font=("Segoe UI", 9, "bold")).pack()
    root.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
#  WINDOW LOGIN
# ═══════════════════════════════════════════════════════════════════════════════

def show_login(on_success=None):
    root = _styled_window("HARDSCAN — Login", 460, 400)
    _topbar(root, "💻  HARDSCAN  ·  Login")

    inner = _card(root)
    _section_label(inner, "Masuk ke akun HARDSCAN Anda")

    e_email = _entry_row(inner, "Email")
    e_pass  = _entry_row(inner, "Password", show="•")

    err_lbl = tk.Label(inner, text="", bg=C["panel_bg"],
                       fg=C["red_br"], font=("Segoe UI", 9))
    err_lbl.pack(anchor="w", pady=(4, 0))

    def _do_login():
        data = login_user(e_email.get(), e_pass.get())
        if data is None:
            err_lbl.config(text="⚠  Email atau password salah."); return
        root.destroy()
        if on_success:
            on_success(data)

    _divider(inner)
    _btn(inner, "➜  MASUK", _do_login).pack(fill="x", pady=(0, 8))
    tk.Label(inner, text="Belum punya akun?", bg=C["panel_bg"],
             fg=C["white40"], font=("Segoe UI", 9)).pack(pady=(8, 0))
    tk.Button(inner, text="Daftar gratis (trial 3 hari)", bg=C["panel_bg"],
              fg=C["blue_br"], font=("Segoe UI", 9, "underline"),
              relief="flat", cursor="hand2",
              command=lambda: [root.destroy(), show_register(on_success=on_success)]).pack()
    root.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
#  WINDOW PEMBAYARAN QRIS
# ═══════════════════════════════════════════════════════════════════════════════

def show_payment(parent_root=None, on_paid=None):
    """
    Tampilkan instruksi pembayaran QRIS + form input key aktivasi.
    Tombol 'Sudah Bayar' sekarang TIDAK langsung aktivasi —
    ia hanya membuka form input key, sehingga tanpa key admin tidak bisa aktif.
    """
    try:
        from PIL import Image, ImageTk
        PIL_OK = True
    except ImportError:
        PIL_OK = False

    if parent_root:
        win = tk.Toplevel(parent_root)
        win.grab_set()
    else:
        win = _styled_window("HARDSCAN — Pembayaran", 500, 660)

    win.title("HARDSCAN — Pembayaran QRIS")
    win.configure(bg=C["bg_deep"])
    win.resizable(False, False)
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    win.geometry(f"500x660+{(sw-500)//2}+{(sh-660)//2}")

    _topbar(win, "💳  Pembayaran via QRIS")

    # ── Scrollable body ───────────────────────────────────────────────────────
    canvas_w = tk.Canvas(win, bg=C["bg_deep"], highlightthickness=0)
    sb = ttk.Scrollbar(win, orient="vertical", command=canvas_w.yview)
    canvas_w.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    canvas_w.pack(fill="both", expand=True)
    body = tk.Frame(canvas_w, bg=C["bg_deep"])
    canvas_w.create_window((0, 0), window=body, anchor="nw", width=500)
    body.bind("<Configure>", lambda e: canvas_w.configure(
        scrollregion=canvas_w.bbox("all")))

    # ── Paket harga ───────────────────────────────────────────────────────────
    pf = tk.Frame(body, bg=C["panel_bg"],
                  highlightbackground=C["panel_bdr"], highlightthickness=1)
    pf.pack(fill="x", padx=24, pady=(16, 8))
    tk.Canvas(pf, height=3, bg=C["blue_br"], highlightthickness=0).pack(fill="x")
    pi = tk.Frame(pf, bg=C["panel_bg"], padx=20, pady=14)
    pi.pack(fill="x")
    tk.Label(pi, text="📦  Paket Langganan HARDSCAN",
             bg=C["panel_bg"], fg=C["blue_br"],
             font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
    for months, label, harga, _ in PAKET:
        r = tk.Frame(pi, bg=C["panel_bg"])
        r.pack(fill="x", pady=2)
        tk.Label(r, text=f"  •  {label}", bg=C["panel_bg"], fg=C["white70"],
                 font=("Segoe UI", 10), width=14, anchor="w").pack(side="left")
        tk.Label(r, text=harga, bg=C["panel_bg"], fg=C["green"],
                 font=("Segoe UI", 10, "bold")).pack(side="left")

    # ── QRIS image ────────────────────────────────────────────────────────────
    qf = tk.Frame(body, bg=C["panel_bg"],
                  highlightbackground=C["panel_bdr"], highlightthickness=1)
    qf.pack(padx=24, pady=8, fill="x")
    tk.Label(qf, text="Scan QRIS di bawah ini:",
             bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9)).pack(pady=(10, 4))

    _qris_path = os.path.join(_DATA_DIR, "qris.png")
    qr_loaded  = False
    if PIL_OK:
        try:
            src = _qris_path if os.path.exists(_qris_path) else None
            if src:
                img = Image.open(src).resize((220, 220), Image.LANCZOS)
            else:
                import io
                img = Image.open(io.BytesIO(base64.b64decode(_QRIS_B64))).resize(
                    (220, 220), Image.LANCZOS)
            ph = ImageTk.PhotoImage(img)
            lbl_qr = tk.Label(qf, image=ph, bg=C["panel_bg"])
            lbl_qr.image = ph
            lbl_qr.pack(pady=6)
            qr_loaded = True
        except Exception:
            pass

    if not qr_loaded:
        ph_frame = tk.Frame(qf, bg="#FFFFFF", width=220, height=220)
        ph_frame.pack(pady=6)
        ph_frame.pack_propagate(False)
        tk.Label(ph_frame, text="[ QRIS ]\n\nLetakkan qris.png\ndi folder:\n~/.hardscan/",
                 bg="#FFFFFF", fg=C["white40"],
                 font=("Segoe UI", 10), justify="center").place(relx=.5, rely=.5,
                                                                 anchor="center")

    tk.Label(qf,
             text="⚠  Pastikan nominal sesuai paket yang dipilih\n"
                  "⚠  Simpan bukti pembayaran Anda",
             bg=C["panel_bg"], fg=C["yellow"],
             font=("Segoe UI", 9), justify="center").pack(pady=(0, 6))

    # ── Instruksi langkah ─────────────────────────────────────────────────────
    sf = tk.Frame(body, bg=C["panel_bg"],
                  highlightbackground=C["panel_bdr"], highlightthickness=1)
    sf.pack(fill="x", padx=24, pady=8)
    si = tk.Frame(sf, bg=C["panel_bg"], padx=20, pady=14)
    si.pack(fill="x")
    tk.Label(si, text="📋  Cara Aktivasi Setelah Bayar",
             bg=C["panel_bg"], fg=C["blue_br"],
             font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
    steps = [
        "1️⃣   Scan QRIS & bayar sesuai paket",
        "2️⃣   Screenshot / simpan bukti transfer",
        "3️⃣   Kirim bukti ke: @rebootcom.id (WhatsApp / Instagram)",
        "4️⃣   Admin verifikasi & kirim KEY AKTIVASI",
        "5️⃣   Masukkan key di tombol 'Input Key Aktivasi' di bawah",
    ]
    for s in steps:
        tk.Label(si, text=s, bg=C["panel_bg"], fg=C["white70"],
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", pady=1)

    # ── Tombol input key aktivasi ─────────────────────────────────────────────
    af = tk.Frame(body, bg=C["panel_bg"],
                  highlightbackground=C["panel_bdr"], highlightthickness=1)
    af.pack(fill="x", padx=24, pady=(8, 16))
    tk.Canvas(af, height=3, bg=C["green"], highlightthickness=0).pack(fill="x")
    ai = tk.Frame(af, bg=C["panel_bg"], padx=20, pady=16)
    ai.pack(fill="x")

    tk.Label(ai, text="🔑  Sudah dapat Key Aktivasi dari Admin?",
             bg=C["panel_bg"], fg=C["white"],
             font=("Segoe UI", 10, "bold")).pack(anchor="w")
    tk.Label(ai, text="Masukkan key di bawah untuk mengaktifkan lisensi.",
             bg=C["panel_bg"], fg=C["white70"],
             font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 8))

    def _open_key_input():
        win.destroy()
        show_activation(parent_root=parent_root, on_activated=on_paid)

    _btn(ai, "🔑  Input Key Aktivasi", _open_key_input,
         color=C["green"]).pack(fill="x")

    tk.Label(body, text="Masalah pembayaran? Hubungi: @rebootcom.id",
             bg=C["bg_deep"], fg=C["white40"],
             font=("Segoe UI", 9)).pack(pady=(4, 16))

    if not parent_root:
        win.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
#  WINDOW AKTIVASI KEY
# ═══════════════════════════════════════════════════════════════════════════════

def show_activation(parent_root=None, on_activated=None):
    """
    Tampilkan window aktivasi serial number.
    Delegate ke activation_system.show_activation_window agar
    format serial konsisten dengan admin panel.
    """
    try:
        from activation_system import show_activation_window
        show_activation_window(parent_root=parent_root, on_activated=on_activated)
    except ImportError:
        messagebox.showerror(
            "Module Tidak Ditemukan",
            "File activation_system.py tidak ditemukan.\n\n"
            "Pastikan file tersebut ada di folder yang sama dengan hardscan.py.",
            parent=parent_root
        )

def show_expired(parent_root=None, on_paid=None):
    if parent_root:
        win = tk.Toplevel(parent_root)
        win.grab_set()
    else:
        win = _styled_window("HARDSCAN — Trial Habis", 460, 380)

    win.title("HARDSCAN — Masa Trial Habis | RebootCom")
    win.configure(bg=C["bg_deep"])
    win.resizable(False, False)
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    win.geometry(f"460x380+{(sw-460)//2}+{(sh-380)//2}")

    _topbar(win, "⏰  Masa Trial Anda Telah Berakhir — RebootCom", color=C["red_br"])

    inner = _card(win, pad_y=16)
    data = _load()
    name = data["name"] if data else "Pengguna"

    tk.Label(inner, text=f"Halo, {name}!", bg=C["panel_bg"], fg=C["white"],
             font=("Segoe UI", 12, "bold")).pack(anchor="w")
    tk.Label(inner,
             text=f"Trial gratis {TRIAL_DAYS} hari Anda telah berakhir.\n"
                  "Untuk melanjutkan akses, lakukan pembayaran via QRIS\n"
                  "lalu minta key aktivasi ke admin @rebootcom.id.",
             bg=C["panel_bg"], fg=C["white70"],
             font=("Segoe UI", 10), justify="left").pack(anchor="w", pady=(8, 16))

    def _pay():
        win.destroy()
        show_payment(parent_root=parent_root, on_paid=on_paid)

    def _activate_direct():
        win.destroy()
        show_activation(parent_root=parent_root, on_activated=on_paid)

    def _exit():
        (parent_root or win).destroy()

    _btn(inner, "💳  BAYAR via QRIS", _pay, color=C["green"]).pack(fill="x", pady=(0, 6))
    _btn(inner, "🔑  Input Key Aktivasi", _activate_direct,
         color=C["blue_br"]).pack(fill="x", pady=(0, 6))
    _btn(inner, "✖  Keluar", _exit, color=C["red_br"]).pack(fill="x")

    if not parent_root:
        win.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
#  LICENSE BADGE (footer widget)
# ═══════════════════════════════════════════════════════════════════════════════

class LicenseBadge(tk.Frame):
    def __init__(self, parent, app_root, **kw):
        super().__init__(parent, **kw)
        self._app_root = app_root
        self._lbl = tk.Label(self, font=("Segoe UI", 9, "bold"), cursor="hand2")
        self._lbl.pack(side="left", padx=6, pady=4)
        self._lbl.bind("<Button-1>", self._on_click)
        self.bind("<Button-1>", self._on_click)
        self._refresh()
        self._schedule()

    def _refresh(self):
        data = _load()
        if data is None:
            self.config(bg=C["red_br"])
            self._lbl.config(text="⚠  Belum Login", bg=C["red_br"], fg="#FFFFFF")
            return
        left   = _days_left(data)
        status = data.get("status", "trial")
        if left <= 0:
            self.config(bg=C["red_br"])
            self._lbl.config(text="⏰  Akses Habis — Klik untuk Aktivasi",
                             bg=C["red_br"], fg="#FFFFFF")
        elif status == "trial":
            col = C["yellow"] if left <= 1 else C["blue_br"]
            self.config(bg=col)
            self._lbl.config(text=f"🕐  Trial: {left} hari tersisa  (Klik → Bayar)",
                             bg=col, fg="#FFFFFF")
        else:
            self.config(bg=C["green"])
            self._lbl.config(text=f"✅  Lisensi aktif hingga {data['paid_until']}",
                             bg=C["green"], fg="#FFFFFF")

    def _schedule(self):
        self.after(60_000, lambda: [self._refresh(), self._schedule()])

    def _on_click(self, _=None):
        data = _load()
        left = _days_left(data) if data else 0
        if left <= 0:
            show_expired(parent_root=self._app_root, on_paid=self._refresh)
        else:
            show_payment(parent_root=self._app_root, on_paid=self._refresh)


# ═══════════════════════════════════════════════════════════════════════════════
#  AUTH GATE  —  entry point utama
# ═══════════════════════════════════════════════════════════════════════════════

def run_auth_gate(launch_app_callback):
    """
    Alur lengkap:
    1. Belum ada akun               → Register
    2. Akun ada, akses aktif        → Langsung launch
    3. Akun ada, expired            → show_expired (Bayar / Input Key)
    """
    access, data = check_access()
    if data is None:
        show_register(on_success=lambda d: _after_auth(d, launch_app_callback))
    elif access:
        launch_app_callback(data)
    else:
        show_expired(on_paid=lambda: launch_app_callback(_load()))

def _after_auth(data, launch_app_callback):
    if _days_left(data) > 0:
        launch_app_callback(data)
    else:
        show_expired(on_paid=lambda: launch_app_callback(_load()))


# ═══════════════════════════════════════════════════════════════════════════════
#  QUICK TEST
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Untuk generate serial: jalankan activation_system.py
    # python activation_system.py
    def _fake_launch(data):
        print(f"[OK] App launched: {data['name']} | status: {data['status']}")
    run_auth_gate(_fake_launch)
