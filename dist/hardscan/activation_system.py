"""
HARDSCAN - Activation System
Serial Number Generator & Aktivasi Lisensi

Cara kerja:
  [ADMIN SIDE]   generate_serial(email, months) → XXXX-XXXX-XXXX-XXXX
  [CUSTOMER]     Input serial di app → validate_and_activate(serial, email)

Format Serial: HSCAN-{DURASI}{TAHUN}-{HASH6}-{CHECKSUM4}
Contoh:        HSCAN-01Y2025-A3F9C1-B72E

Setiap serial:
  - Terikat ke email customer
  - Hanya bisa dipakai SATU kali
  - Tidak bisa dipakai di akun lain
  - Tersimpan di DB lokal (serials.dat) dengan status used/unused
"""

import hashlib
import hmac
import datetime
import json
import os
import base64
import secrets
import string
import tkinter as tk
from tkinter import messagebox, ttk

# ── PATH ─────────────────────────────────────────────────────────────────────
_DATA_DIR      = os.path.join(os.path.expanduser("~"), ".hardscan")
_SERIALS_FILE  = os.path.join(_DATA_DIR, "serials.dat")

# !! GANTI dengan secret key yang kuat dan JANGAN dibagikan !!
_SECRET_KEY = "HARDSCAN_SECRET_2025_REBOOTCOM"

# Warna (sinkron dengan auth_system.py)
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

DURASI_MAP = {
    1:  ("01M", 1),    # 1 bulan
    3:  ("03M", 3),    # 3 bulan
    6:  ("06M", 6),    # 6 bulan
    12: ("12M", 12),   # 12 bulan
}

# ═══════════════════════════════════════════════════════════════════════════════
#  SERIAL DB HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _ensure_dir():
    os.makedirs(_DATA_DIR, exist_ok=True)


def _load_serials() -> dict:
    """Load database serial number. Format: {serial: {email, months, created, used, used_at}}"""
    if not os.path.exists(_SERIALS_FILE):
        return {}
    try:
        with open(_SERIALS_FILE, "r") as f:
            raw = base64.b64decode(f.read().encode()).decode()
        return json.loads(raw)
    except Exception:
        return {}


def _save_serials(db: dict):
    _ensure_dir()
    raw = json.dumps(db, ensure_ascii=False, indent=2)
    encoded = base64.b64encode(raw.encode()).decode()
    with open(_SERIALS_FILE, "w") as f:
        f.write(encoded)


# ═══════════════════════════════════════════════════════════════════════════════
#  CORE: GENERATE & VALIDATE
# ═══════════════════════════════════════════════════════════════════════════════

def _make_checksum(body: str) -> str:
    """HMAC-SHA256 checksum 4 karakter untuk validasi offline."""
    sig = hmac.new(
        _SECRET_KEY.encode(),
        body.encode(),
        hashlib.sha256
    ).hexdigest()
    return sig[:4].upper()


def generate_serial(email: str, months: int) -> str:
    """
    Generate serial number untuk customer setelah pembayaran.

    Args:
        email:  Email customer yang sudah daftar
        months: Durasi (1, 3, 6, atau 12)

    Returns:
        Serial string format: HSCAN-{DUR}{YEAR}-{RAND6}-{CHECK4}
        Contoh: HSCAN-03M2025-A1B2C3-D4E5
    """
    if months not in DURASI_MAP:
        raise ValueError(f"Durasi tidak valid: {months}. Pilih: 1, 3, 6, 12")

    dur_code, _ = DURASI_MAP[months]
    year        = datetime.date.today().year
    rand_part   = secrets.token_hex(3).upper()          # 6 karakter hex acak
    body        = f"HSCAN-{dur_code}{year}-{rand_part}"
    checksum    = _make_checksum(f"{body}:{email.lower()}")
    serial      = f"{body}-{checksum}"

    # Simpan ke DB
    db = _load_serials()
    db[serial] = {
        "email":    email.strip().lower(),
        "months":   months,
        "created":  datetime.date.today().isoformat(),
        "used":     False,
        "used_at":  None,
    }
    _save_serials(db)

    return serial


def validate_serial(serial: str, email: str) -> tuple[bool, str, int]:
    """
    Validasi serial number.

    Returns:
        (valid: bool, pesan: str, months: int)
    """
    serial = serial.strip().upper()
    email  = email.strip().lower()

    # Cek format dasar
    parts = serial.split("-")
    if len(parts) != 4 or parts[0] != "HSCAN":
        return False, "Format serial tidak valid.", 0

    # Cek checksum
    body     = "-".join(parts[:3])
    expected = _make_checksum(f"{body}:{email}")
    if parts[3] != expected:
        return False, "Serial tidak valid atau bukan milik akun ini.", 0

    # Cek di database
    db = _load_serials()
    if serial not in db:
        return False, "Serial tidak ditemukan. Hubungi admin.", 0

    entry = db[serial]

    # Cek kepemilikan
    if entry["email"] != email:
        return False, "Serial ini terdaftar untuk email yang berbeda.", 0

    # Cek sudah dipakai
    if entry["used"]:
        used_at = entry.get("used_at", "—")
        return False, f"Serial ini sudah digunakan pada {used_at}.", 0

    return True, "Serial valid.", entry["months"]


def activate_with_serial(serial: str, email: str) -> tuple[bool, str]:
    """
    Validasi + aktifkan lisensi berdasarkan serial number.

    Returns:
        (success: bool, pesan: str)
    """
    # Import di sini untuk hindari circular import
    from auth_system import _load, _save, _days_left

    valid, msg, months = validate_serial(serial, email)
    if not valid:
        return False, msg

    # Update user data
    data = _load()
    if data is None:
        return False, "Akun tidak ditemukan. Silakan register dulu."

    if data["email"] != email:
        return False, "Email tidak cocok dengan akun aktif."

    today = datetime.date.today()
    # Perpanjang dari tanggal berakhir jika masih aktif
    if data.get("paid_until") and data.get("status") == "paid":
        base = datetime.date.fromisoformat(data["paid_until"])
        base = max(base, today)
    else:
        base = today

    data["status"]     = "paid"
    data["paid_until"] = (base + datetime.timedelta(days=30 * months)).isoformat()
    _save(data)

    # Tandai serial sebagai sudah dipakai
    db = _load_serials()
    db[serial]["used"]    = True
    db[serial]["used_at"] = today.isoformat()
    _save_serials(db)

    return True, f"Lisensi aktif {months} bulan hingga {data['paid_until']}."


def list_serials() -> list[dict]:
    """Ambil semua serial untuk panel admin."""
    db = _load_serials()
    result = []
    for serial, info in db.items():
        result.append({
            "serial":  serial,
            "email":   info["email"],
            "months":  info["months"],
            "created": info["created"],
            "used":    info["used"],
            "used_at": info.get("used_at") or "—",
        })
    return sorted(result, key=lambda x: x["created"], reverse=True)


# ═══════════════════════════════════════════════════════════════════════════════
#  UI: WINDOW AKTIVASI (untuk customer)
# ═══════════════════════════════════════════════════════════════════════════════

def show_activation_window(parent_root=None, on_activated=None):
    """
    Tampilkan window input serial number untuk customer.
    Dipanggil dari show_payment() atau menu Settings.
    """
    from auth_system import _load

    data  = _load()
    email = data["email"] if data else ""

    if parent_root:
        win = tk.Toplevel(parent_root)
        win.grab_set()
    else:
        win = tk.Tk()
        win.configure(bg=C["bg_deep"])

    win.title("HARDSCAN — Aktivasi Lisensi")
    win.geometry("480x360")
    win.resizable(False, False)
    win.configure(bg=C["bg_deep"])
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    win.geometry(f"480x360+{(sw-480)//2}+{(sh-360)//2}")

    # Topbar
    bar = tk.Frame(win, bg=C["topbar"], height=54)
    bar.pack(fill="x")
    bar.pack_propagate(False)
    tk.Label(bar, text="🔑  Aktivasi Serial Number",
             bg=C["topbar"], fg="#FFFFFF",
             font=("Segoe UI", 13, "bold")).pack(side="left", padx=18, pady=14)

    # Card
    card = tk.Frame(win, bg=C["panel_bg"],
                    highlightbackground=C["panel_bdr"],
                    highlightthickness=1)
    card.pack(fill="both", expand=True, padx=24, pady=18)
    inner = tk.Frame(card, bg=C["panel_bg"], padx=24, pady=20)
    inner.pack(fill="both", expand=True)

    tk.Label(inner,
             text="Masukkan serial number yang Anda terima setelah pembayaran.\n"
                  "Format: HSCAN-01M2026-A1B2C3-D4E5",
             bg=C["panel_bg"], fg=C["white70"],
             font=("Segoe UI", 10), justify="left", wraplength=400
             ).pack(anchor="w", pady=(0, 16))

    # Input serial
    tk.Label(inner, text="Serial Number:", bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9)).pack(anchor="w")
    serial_var = tk.StringVar()
    serial_entry = tk.Entry(inner, textvariable=serial_var,
                            font=("Segoe UI", 12, "bold"),
                            bg="#FFFFFF", fg=C["blue_glow"],
                            insertbackground=C["blue_glow"],
                            relief="solid", bd=1,
                            highlightthickness=2,
                            highlightcolor=C["blue_br"],
                            highlightbackground=C["white15"])
    serial_entry.pack(fill="x", ipady=6, pady=(4, 0))

    # Auto-format: uppercase + otomatis sisipkan dash sesuai format HSCAN-XXXXXX-XXXXXX-XXXX
    def _auto_format(*_):
        raw = serial_var.get().upper().replace(" ", "")
        # Pisah berdasarkan dash yang ada, bersihkan
        clean = raw.replace("-", "")
        # Format: HSCAN(5) - dur+year(7) - rand6(6) - check4(4)
        # Total tanpa dash: 5+7+6+4 = 22 karakter
        groups = []
        if len(clean) > 0:  groups.append(clean[:5])    # HSCAN
        if len(clean) > 5:  groups.append(clean[5:12])  # 01M2026 (7 char)
        if len(clean) > 12: groups.append(clean[12:18]) # RAND6
        if len(clean) > 18: groups.append(clean[18:22]) # CHECK4
        formatted = "-".join(groups)
        if formatted != serial_var.get():
            pos = serial_entry.index(tk.INSERT)
            serial_var.set(formatted)
            serial_entry.icursor(min(pos, len(formatted)))
    serial_var.trace_add("write", _auto_format)

    # Email (read-only, dari akun)
    tk.Label(inner, text="Email akun:", bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9)).pack(anchor="w", pady=(12, 0))
    email_lbl = tk.Label(inner, text=email or "(belum login)",
                         bg=C["panel_bg"], fg=C["blue_br"],
                         font=("Segoe UI", 10, "bold"))
    email_lbl.pack(anchor="w", pady=(2, 0))

    # Status label
    status_lbl = tk.Label(inner, text="", bg=C["panel_bg"],
                          fg=C["red_br"], font=("Segoe UI", 9), wraplength=400)
    status_lbl.pack(anchor="w", pady=(10, 0))

    def _activate():
        serial = serial_var.get().strip()
        if not serial:
            status_lbl.config(text="⚠  Masukkan serial number terlebih dahulu.",
                              fg=C["red_br"])
            return
        if not email:
            status_lbl.config(text="⚠  Tidak ada akun aktif. Silakan login dulu.",
                              fg=C["red_br"])
            return

        success, msg = activate_with_serial(serial, email)
        if success:
            messagebox.showinfo("Aktivasi Berhasil",
                                f"✅  {msg}\n\nSelamat menikmati HARDSCAN!",
                                parent=win)
            win.destroy()
            if on_activated:
                on_activated()
        else:
            status_lbl.config(text=f"❌  {msg}", fg=C["red_br"])

    btn_frame = tk.Frame(inner, bg=C["panel_bg"])
    btn_frame.pack(fill="x", pady=(16, 0))

    tk.Button(btn_frame, text="✔  AKTIVASI",
              command=_activate,
              bg=C["green"], fg="#FFFFFF",
              font=("Segoe UI", 10, "bold"),
              relief="flat", cursor="hand2",
              activebackground="#1B5E20",
              padx=20, pady=8).pack(side="left", expand=True, fill="x", padx=(0, 6))

    tk.Button(btn_frame, text="✖  Batal",
              command=win.destroy,
              bg=C["white15"], fg=C["white"],
              font=("Segoe UI", 10),
              relief="flat", cursor="hand2",
              padx=20, pady=8).pack(side="left", expand=True, fill="x")

    tk.Label(win, text="Butuh serial? Hubungi: @rebootcom.id setelah transfer",
             bg=C["bg_deep"], fg=C["white40"],
             font=("Segoe UI", 9)).pack(pady=(0, 10))

    if not parent_root:
        win.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
#  UI: PANEL ADMIN — Generate & Lihat Serial
# ═══════════════════════════════════════════════════════════════════════════════

def show_admin_panel():
    """
    Panel admin untuk generate serial number setelah customer bayar.
    Jalankan standalone: python activation_system.py
    """
    root = tk.Tk()
    root.title("HARDSCAN — Admin Panel (Serial Generator) | RebootCom")
    root.configure(bg=C["bg_deep"])
    root.geometry("780x580")
    root.resizable(True, True)
    root.update_idletasks()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"780x580+{(sw-780)//2}+{(sh-580)//2}")

    # Topbar
    bar = tk.Frame(root, bg=C["topbar"], height=54)
    bar.pack(fill="x")
    bar.pack_propagate(False)
    tk.Label(bar, text="🛠  REBOOTCOM · HARDSCAN  ·  Admin — Serial Number Generator",
             bg=C["topbar"], fg="#FFFFFF",
             font=("Segoe UI", 13, "bold")).pack(side="left", padx=18, pady=14)

    body = tk.Frame(root, bg=C["bg_deep"])
    body.pack(fill="both", expand=True, padx=20, pady=14)

    # ── KIRI: Form Generate ───────────────────────────────────────────────────
    left = tk.Frame(body, bg=C["panel_bg"],
                    highlightbackground=C["panel_bdr"],
                    highlightthickness=1)
    left.pack(side="left", fill="y", padx=(0, 10), ipadx=12, ipady=12)

    tk.Label(left, text="Generate Serial Baru",
             bg=C["panel_bg"], fg=C["blue_glow"],
             font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=16, pady=(12, 8))

    def _lbl_entry(parent, label):
        row = tk.Frame(parent, bg=C["panel_bg"])
        row.pack(fill="x", padx=16, pady=4)
        tk.Label(row, text=label, bg=C["panel_bg"], fg=C["white40"],
                 font=("Segoe UI", 9), anchor="w").pack(anchor="w")
        e = tk.Entry(row, font=("Segoe UI", 10),
                     bg="#FFFFFF", fg=C["white"],
                     relief="solid", bd=1,
                     highlightthickness=1,
                     highlightcolor=C["blue_br"],
                     highlightbackground=C["white15"])
        e.pack(fill="x", ipady=4)
        return e

    email_e  = _lbl_entry(left, "Email Customer:")
    
    # Durasi dropdown
    dur_frame = tk.Frame(left, bg=C["panel_bg"])
    dur_frame.pack(fill="x", padx=16, pady=4)
    tk.Label(dur_frame, text="Durasi:", bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9), anchor="w").pack(anchor="w")
    dur_var = tk.StringVar(value="1 Bulan — Rp 15.000")
    dur_options = {
        "1 Bulan — Rp 15.000":   1,
        "3 Bulan — Rp 40.000":   3,
        "6 Bulan — Rp 75.000":   6,
        "12 Bulan — Rp 140.000": 12,
    }
    dur_combo = ttk.Combobox(dur_frame, textvariable=dur_var,
                              values=list(dur_options.keys()),
                              state="readonly",
                              font=("Segoe UI", 10))
    dur_combo.pack(fill="x", ipady=3)

    # Output serial
    result_frame = tk.Frame(left, bg=C["panel_bg"])
    result_frame.pack(fill="x", padx=16, pady=(12, 4))
    tk.Label(result_frame, text="Serial Number:", bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9)).pack(anchor="w")
    serial_out = tk.Entry(result_frame,
                          font=("Segoe UI", 12, "bold"),
                          bg="#FFFDE7", fg=C["green"],
                          relief="solid", bd=1, state="readonly")
    serial_out.pack(fill="x", ipady=6)

    status_lbl = tk.Label(left, text="", bg=C["panel_bg"],
                           fg=C["red_br"], font=("Segoe UI", 9), wraplength=260)
    status_lbl.pack(padx=16, pady=(4, 0))

    def _do_generate():
        email  = email_e.get().strip()
        months = dur_options.get(dur_var.get(), 1)
        if not email or "@" not in email:
            status_lbl.config(text="⚠  Masukkan email yang valid.", fg=C["red_br"])
            return
        try:
            sn = generate_serial(email, months)
            serial_out.config(state="normal")
            serial_out.delete(0, "end")
            serial_out.insert(0, sn)
            serial_out.config(state="readonly")
            status_lbl.config(text=f"✅  Serial dibuat untuk {email}", fg=C["green"])
            _refresh_table()
        except Exception as ex:
            status_lbl.config(text=f"❌  Error: {ex}", fg=C["red_br"])

    def _copy_serial():
        sn = serial_out.get()
        if sn:
            root.clipboard_clear()
            root.clipboard_append(sn)
            status_lbl.config(text="📋  Disalin ke clipboard!", fg=C["blue_br"])

    tk.Button(left, text="⚡  GENERATE SERIAL",
              command=_do_generate,
              bg=C["blue_br"], fg="#FFFFFF",
              font=("Segoe UI", 10, "bold"),
              relief="flat", cursor="hand2",
              activebackground=C["blue_glow"],
              padx=20, pady=8).pack(fill="x", padx=16, pady=(14, 4))

    tk.Button(left, text="📋  Salin Serial",
              command=_copy_serial,
              bg=C["white15"], fg=C["white"],
              font=("Segoe UI", 9),
              relief="flat", cursor="hand2",
              padx=20, pady=6).pack(fill="x", padx=16, pady=(0, 8))

    # ── KANAN: Tabel Riwayat Serial ───────────────────────────────────────────
    right = tk.Frame(body, bg=C["panel_bg"],
                     highlightbackground=C["panel_bdr"],
                     highlightthickness=1)
    right.pack(side="left", fill="both", expand=True, ipady=8)

    tk.Label(right, text="Riwayat Serial",
             bg=C["panel_bg"], fg=C["blue_glow"],
             font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=14, pady=(12, 6))

    cols = ("serial", "email", "bln", "dibuat", "status")
    tree = ttk.Treeview(right, columns=cols, show="headings", height=18)
    tree.heading("serial",  text="Serial Number")
    tree.heading("email",   text="Email")
    tree.heading("bln",     text="Bln")
    tree.heading("dibuat",  text="Dibuat")
    tree.heading("status",  text="Status")
    tree.column("serial",  width=200, minwidth=180)
    tree.column("email",   width=160, minwidth=120)
    tree.column("bln",     width=40,  minwidth=36, anchor="center")
    tree.column("dibuat",  width=90,  minwidth=80, anchor="center")
    tree.column("status",  width=80,  minwidth=70, anchor="center")

    style = ttk.Style()
    style.configure("Treeview", font=("Segoe UI", 9),
                    background="#FFFFFF", foreground=C["white"],
                    fieldbackground="#FFFFFF", rowheight=24)
    style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"),
                    foreground=C["blue_glow"])
    style.map("Treeview", background=[("selected", C["blue_br"])])

    scrollbar = ttk.Scrollbar(right, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(side="left", fill="both", expand=True, padx=(14, 0), pady=(0, 8))
    scrollbar.pack(side="right", fill="y", padx=(0, 8), pady=(0, 8))

    def _refresh_table():
        for row in tree.get_children():
            tree.delete(row)
        for item in list_serials():
            status = "✅ Dipakai" if item["used"] else "🟢 Aktif"
            tree.insert("", "end",
                        values=(item["serial"], item["email"],
                                item["months"], item["created"], status),
                        tags=("used",) if item["used"] else ("active",))
        tree.tag_configure("used",   foreground=C["white40"])
        tree.tag_configure("active", foreground=C["green"])

    _refresh_table()

    tk.Button(right, text="🔄  Refresh", command=_refresh_table,
              bg=C["white15"], fg=C["white"],
              font=("Segoe UI", 9), relief="flat", cursor="hand2",
              padx=14, pady=5).pack(pady=(0, 8))

    root.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    show_admin_panel()
