"""
RebootCom - Activation System v3.0
Flow Baru: Serial Number (dibuat di komputer USER) → Admin generate Kode Registrasi

Alur lengkap:
  [USER]   Serial number di-generate OTOMATIS dari HWID komputer user
           Format: HSCAN-{DUR}{YEAR}-{HWID6}-{RAND4}
           User kirim serial ini ke admin via DM

  [ADMIN]  Terima serial dari user, pilih durasi, klik "Generate Kode Registrasi"
           Kode registrasi = HMAC(serial + secret) → dikirim balik ke user

  [USER]   Masukkan kode registrasi di app → lisensi aktif
           Kode hanya valid untuk serial number (= HWID) yang sama

Keunggulan vs v2:
  - Tidak terikat email, terikat HWID (komputer)
  - Serial selalu unik per perangkat per pembelian
  - Admin tidak perlu tahu email user
  - Offline validation (tidak perlu server)
"""

import hashlib
import hmac
import datetime
import json
import os
import base64
import secrets
import tkinter as tk
from tkinter import messagebox, ttk
import uuid
import platform

# ── PATH ─────────────────────────────────────────────────────────────────────
_DATA_DIR     = os.path.join(os.path.expanduser("~"), ".rebootcom")
_SERIALS_FILE = os.path.join(_DATA_DIR, "serials.dat")

# !! GANTI dengan secret key kuat — SAMA PERSIS antara admin tool & app user !!
_SECRET_KEY = "REBOOTCOM_SECRET_2025_@rebootcom.id_XK7mN9"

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
    1:  ("01M", 1),
    3:  ("03M", 3),
    6:  ("06M", 6),
    12: ("12M", 12),
}

DURASI_LABEL = {
    1:  "1 Bulan — Rp 15.000",
    3:  "3 Bulan — Rp 40.000",
    6:  "6 Bulan — Rp 75.000",
    12: "12 Bulan — Rp 140.000",
}


# ═══════════════════════════════════════════════════════════════════════════════
#  HARDWARE ID
# ═══════════════════════════════════════════════════════════════════════════════

def _get_hwid() -> str:
    """Fingerprint hardware stabil dari MAC + hostname. 8 karakter hex uppercase."""
    try:
        mac  = uuid.getnode()
        node = platform.node()
        raw  = f"{mac}-{node}-REBOOTCOM"
        return hashlib.sha256(raw.encode()).hexdigest()[:8].upper()
    except Exception:
        return "UNKNWNHW"


# ═══════════════════════════════════════════════════════════════════════════════
#  SERIAL DB HELPERS  (dipakai sisi admin untuk riwayat)
# ═══════════════════════════════════════════════════════════════════════════════

def _ensure_dir():
    os.makedirs(_DATA_DIR, exist_ok=True)

def _load_serials() -> dict:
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
    raw     = json.dumps(db, ensure_ascii=False, indent=2)
    encoded = base64.b64encode(raw.encode()).decode()
    with open(_SERIALS_FILE, "w") as f:
        f.write(encoded)


# ═══════════════════════════════════════════════════════════════════════════════
#  CORE: GENERATE SERIAL (SISI USER)
# ═══════════════════════════════════════════════════════════════════════════════

def generate_serial_for_user(months: int) -> str:
    """
    Buat serial number untuk komputer ini (berdasarkan HWID).
    Dipanggil dari sisi USER saat memilih paket sebelum bayar.

    Format: HSCAN-{DUR}{YEAR}-{HWID8}-{RAND4}
    Contoh: HSCAN-03M2026-A1B2C3D4-F8E2
    """
    if months not in DURASI_MAP:
        raise ValueError(f"Durasi tidak valid: {months}. Pilih: 1, 3, 6, 12")

    dur_code, _ = DURASI_MAP[months]
    year        = datetime.date.today().year
    hwid        = _get_hwid()                        # 8 karakter, unik per PC
    rand_part   = secrets.token_hex(2).upper()       # 4 karakter hex acak (anti-collision)
    serial      = f"HSCAN-{dur_code}{year}-{hwid}-{rand_part}"
    return serial


# ═══════════════════════════════════════════════════════════════════════════════
#  CORE: GENERATE KODE REGISTRASI (SISI ADMIN)
# ═══════════════════════════════════════════════════════════════════════════════

def generate_registration_code(serial: str, months: int) -> str:
    """
    Admin: terima serial dari user, generate kode registrasi.
    Kode = HMAC-SHA256(secret, serial+months)[:10] uppercase.

    Args:
        serial: Serial number yang dikirim user
        months: Durasi paket yang dibayar (1/3/6/12)

    Returns:
        Kode registrasi 10 karakter, contoh: A3F9C1B72E
    """
    payload = f"{serial.strip().upper()}:{months}"
    code = hmac.new(
        _SECRET_KEY.encode(),
        payload.encode(),
        hashlib.sha256
    ).hexdigest()[:10].upper()
    return code


# ═══════════════════════════════════════════════════════════════════════════════
#  CORE: VALIDASI KODE REGISTRASI (SISI USER)
# ═══════════════════════════════════════════════════════════════════════════════

def validate_registration_code(serial: str, code: str) -> tuple[bool, str, int]:
    """
    Validasi kode registrasi di komputer user.
    - Cek HMAC cocok untuk masing-masing durasi (1/3/6/12 bulan)
    - Cek serial mengandung HWID komputer ini

    Returns:
        (valid: bool, pesan: str, months: int)
    """
    serial = serial.strip().upper()
    code   = code.strip().upper()

    # Cek format serial dasar
    parts = serial.split("-")
    if len(parts) != 4 or parts[0] != "HSCAN":
        return False, "Format serial tidak valid.", 0

    # Cek HWID — serial harus cocok dengan komputer ini
    hwid_in_serial = parts[2]   # bagian ke-3 adalah HWID
    my_hwid        = _get_hwid()
    if hwid_in_serial != my_hwid:
        return False, (
            "Serial ini tidak valid untuk komputer ini.\n"
            f"Serial HWID: {hwid_in_serial} | PC ini: {my_hwid}\n"
            "Gunakan serial yang di-generate di komputer ini."
        ), 0

    # Coba cocokkan semua durasi (admin bisa pilih durasi berbeda)
    matched_months = 0
    for m in [1, 3, 6, 12]:
        expected = generate_registration_code(serial, m)
        if code == expected:
            matched_months = m
            break

    if matched_months == 0:
        return False, "Kode registrasi tidak valid atau salah ketik.", 0

    return True, "Kode valid.", matched_months


# ═══════════════════════════════════════════════════════════════════════════════
#  CORE: AKTIVASI (SISI USER)
# ═══════════════════════════════════════════════════════════════════════════════

def activate_with_code(serial: str, code: str) -> tuple[bool, str]:
    """
    Validasi kode + aktifkan lisensi di komputer user.

    Kode hanya bisa dipakai SATU KALI — setelah aktivasi berhasil,
    serial dicatat sebagai 'used' dan tidak bisa dipakai lagi.

    Returns:
        (success: bool, pesan: str)
    """
    from auth_system import _load, _save, _days_left

    # ── Cek apakah serial ini sudah pernah dipakai ────────────────────────────
    db = _load_serials()
    if serial.strip().upper() in db:
        entry = db[serial.strip().upper()]
        if entry.get("used"):
            used_at = entry.get("used_at", "—")
            return False, (
                f"Kode ini sudah pernah digunakan pada {used_at}.\n"
                "Setiap kode hanya berlaku untuk satu kali aktivasi.\n"
                "Hubungi admin jika butuh perpanjangan."
            )

    valid, msg, months = validate_registration_code(serial, code)
    if not valid:
        return False, msg

    data = _load()
    if data is None:
        return False, "Akun tidak ditemukan. Silakan register dulu."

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

    # Tandai serial sebagai sudah dipakai — tidak bisa digunakan lagi
    db = _load_serials()
    db[serial.strip().upper()] = {
        "months":     months,
        "created":    today.isoformat(),
        "used":       True,
        "used_at":    today.isoformat(),
        "paid_until": data["paid_until"],
    }
    _save_serials(db)

    return True, f"Lisensi aktif {months} bulan hingga {data['paid_until']}."


def list_serials() -> list[dict]:
    """Riwayat aktivasi lokal (sisi user)."""
    db = _load_serials()
    result = []
    for serial, info in db.items():
        result.append({
            "serial":  serial,
            "months":  info.get("months", "?"),
            "created": info.get("created", "—"),
            "used":    info.get("used", False),
            "used_at": info.get("used_at", "—"),
        })
    return sorted(result, key=lambda x: x["created"], reverse=True)


# ═══════════════════════════════════════════════════════════════════════════════
#  UI: WINDOW AKTIVASI (SISI USER)
# ═══════════════════════════════════════════════════════════════════════════════

def show_activation_window(parent_root=None, on_activated=None):
    """
    Window aktivasi + info pembayaran untuk user (satu halaman penuh).
    Alur: Pilih paket → Pilih metode bayar (QRIS / Transfer Bank) → Generate Serial → Aktivasi.
    """
    import random

    # ── Import data auth untuk QRIS ───────────────────────────────────────────
    try:
        from auth_system import PAKET, _DATA_DIR as _AUTH_DATA_DIR, _QRIS_B64
        _QRIS_PATH = os.path.join(_AUTH_DATA_DIR, "qris.png")
    except Exception:
        PAKET      = []
        _QRIS_PATH = ""
        _QRIS_B64  = ""

    try:
        from PIL import Image, ImageTk
        PIL_OK = True
    except ImportError:
        PIL_OK = False

    # ── Buat window ───────────────────────────────────────────────────────────
    if parent_root:
        win = tk.Toplevel(parent_root)
        win.grab_set()
    else:
        win = tk.Tk()
        win.configure(bg=C["bg_deep"])

    win.title("RebootCom — Aktivasi Lisensi")
    win.geometry("500x720")
    win.resizable(False, True)
    win.configure(bg=C["bg_deep"])
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    win.geometry(f"500x720+{(sw-500)//2}+{(sh-720)//2}")

    # ── Topbar ────────────────────────────────────────────────────────────────
    bar = tk.Frame(win, bg=C["topbar"], height=54)
    bar.pack(fill="x")
    bar.pack_propagate(False)
    tk.Label(bar, text="🔑  Aktivasi Lisensi — RebootCom",
             bg=C["topbar"], fg="#FFFFFF",
             font=("Segoe UI", 13, "bold")).pack(side="left", padx=18, pady=14)

    # ── Scrollable body ───────────────────────────────────────────────────────
    body_frame = tk.Frame(win, bg=C["bg_deep"])
    body_frame.pack(fill="both", expand=True)

    canvas    = tk.Canvas(body_frame, bg=C["bg_deep"], highlightthickness=0)
    scrollbar = tk.Scrollbar(body_frame, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    scroll_frame  = tk.Frame(canvas, bg=C["bg_deep"])
    scroll_window = canvas.create_window((0, 0), window=scroll_frame, anchor="nw")

    canvas.bind("<Configure>", lambda e: canvas.itemconfig(scroll_window, width=e.width))
    scroll_frame.bind("<Configure>", lambda e: canvas.configure(
        scrollregion=canvas.bbox("all")))
    canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(
        int(-1 * (e.delta / 120)), "units"))

    # ═══════════════════════════════════════════════════════════════════════════
    #  DATA PAKET  (months, label, nominal, harga_str)
    # ═══════════════════════════════════════════════════════════════════════════
    dur_options = {
        "1 Bulan — Rp 15.000":   (1,  15_000, "Rp 15.000"),
        "3 Bulan — Rp 40.000":   (3,  40_000, "Rp 40.000"),
        "6 Bulan — Rp 75.000":   (6,  75_000, "Rp 75.000"),
        "12 Bulan — Rp 140.000": (12, 140_000, "Rp 140.000"),
    }

    # Info rekening — GANTI sesuai rekening Anda
    rek_data = [
        ("Bank BCA",     "1234567890", "RebootCom"),
        ("Bank BRI",     "0987654321", "RebootCom"),
        ("Bank Mandiri", "1122334455", "RebootCom"),
    ]

    # ── Shared state ──────────────────────────────────────────────────────────
    paket_var      = tk.StringVar(value="")   # label paket terpilih
    serial_var     = tk.StringVar()           # serial yang di-generate
    serial_act_var = tk.StringVar()           # serial di form aktivasi
    _active_panel  = [None]                   # "qris" / "tf" / None
    _unik_ref      = [0]                      # kode unik transfer saat ini

    # ═══════════════════════════════════════════════════════════════════════════
    #  CARD 0 — PILIH PAKET & BAYAR
    # ═══════════════════════════════════════════════════════════════════════════
    card0 = tk.Frame(scroll_frame, bg=C["panel_bg"],
                     highlightbackground=C["panel_bdr"], highlightthickness=1)
    card0.pack(fill="x", padx=20, pady=(14, 6))
    tk.Canvas(card0, height=3, bg=C["blue_br"], highlightthickness=0).pack(fill="x")
    inner0 = tk.Frame(card0, bg=C["panel_bg"], padx=20, pady=14)
    inner0.pack(fill="x")

    # ── Judul ─────────────────────────────────────────────────────────────────
    tk.Label(inner0, text="💳  Step 0 — Pilih Paket & Bayar",
             bg=C["panel_bg"], fg=C["blue_br"],
             font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))

    # ── Radio pilih paket ─────────────────────────────────────────────────────
    paket_row = tk.Frame(inner0, bg=C["panel_bg"])
    paket_row.pack(fill="x", pady=(0, 8))
    for lbl in dur_options:
        tk.Radiobutton(
            paket_row, text=lbl,
            variable=paket_var, value=lbl,
            bg=C["panel_bg"], fg=C["white70"],
            selectcolor=C["panel_bg"],
            activebackground=C["panel_bg"],
            font=("Segoe UI", 9), cursor="hand2",
            command=lambda: _on_paket_change(),
        ).pack(anchor="w", pady=1)

    # ── Prompt "pilih metode" (muncul setelah paket dipilih) ──────────────────
    metode_label = tk.Label(inner0, text="",
                             bg=C["panel_bg"], fg=C["white40"],
                             font=("Segoe UI", 9))
    metode_label.pack(anchor="w")

    # ── Tombol QRIS & Transfer Bank ───────────────────────────────────────────
    btn_pay_row = tk.Frame(inner0, bg=C["panel_bg"])
    btn_pay_row.pack(fill="x", pady=(4, 6))

    btn_qris = tk.Button(btn_pay_row, text="📱  QRIS",
                         bg=C["white08"], fg=C["white"],
                         font=("Segoe UI", 9, "bold"),
                         relief="flat", cursor="hand2",
                         padx=16, pady=6, state="disabled")
    btn_qris.pack(side="left", padx=(0, 8))

    btn_tf = tk.Button(btn_pay_row, text="🏦  Transfer Bank",
                       bg=C["white08"], fg=C["white"],
                       font=("Segoe UI", 9, "bold"),
                       relief="flat", cursor="hand2",
                       padx=16, pady=6, state="disabled")
    btn_tf.pack(side="left")

    # ─────────────────────────────────────────────────────────────────────────
    #  PANEL QRIS  (hidden by default)
    # ─────────────────────────────────────────────────────────────────────────
    qris_panel = tk.Frame(inner0, bg="#F1F8E9",
                          highlightbackground="#A5D6A7", highlightthickness=1)

    qris_title_lbl = tk.Label(qris_panel,
                               text="",
                               bg="#F1F8E9", fg=C["green"],
                               font=("Segoe UI", 13, "bold"))
    qris_title_lbl.pack(pady=(12, 2))

    qris_sub_lbl = tk.Label(qris_panel,
                             text="",
                             bg="#F1F8E9", fg=C["white40"],
                             font=("Segoe UI", 9))
    qris_sub_lbl.pack(pady=(0, 6))

    # ── Gambar QRIS ───────────────────────────────────────────────────────────
    qr_loaded = False
    if PIL_OK:
        try:
            import io as _io
            if os.path.exists(_QRIS_PATH):
                img = Image.open(_QRIS_PATH).resize((200, 200), Image.LANCZOS)
            elif _QRIS_B64:
                img = Image.open(_io.BytesIO(base64.b64decode(_QRIS_B64))).resize(
                    (200, 200), Image.LANCZOS)
            else:
                raise FileNotFoundError
            ph = ImageTk.PhotoImage(img)
            lbl_qr = tk.Label(qris_panel, image=ph, bg="#F1F8E9")
            lbl_qr.image = ph
            lbl_qr.pack(pady=4)
            qr_loaded = True
        except Exception:
            pass

    if not qr_loaded:
        ph_frame = tk.Frame(qris_panel, bg="#FFFFFF", width=200, height=200)
        ph_frame.pack(pady=4)
        ph_frame.pack_propagate(False)
        tk.Label(ph_frame,
                 text="[ QRIS ]\n\nLetakkan qris.png\ndi folder:\n~/.rebootcom/",
                 bg="#FFFFFF", fg=C["white40"],
                 font=("Segoe UI", 9), justify="center").place(
                     relx=.5, rely=.5, anchor="center")

    tk.Label(qris_panel,
             text="⚠  Scan & bayar TEPAT sesuai nominal di atas\n"
                  "⚠  Screenshot bukti bayar sebelum menutup panel ini",
             bg="#F1F8E9", fg=C["yellow"],
             font=("Segoe UI", 8), justify="center").pack(pady=(2, 12))

    # ─────────────────────────────────────────────────────────────────────────
    #  PANEL TRANSFER BANK  (hidden by default)
    # ─────────────────────────────────────────────────────────────────────────
    tf_panel = tk.Frame(inner0, bg="#E3F2FD",
                        highlightbackground="#90CAF9", highlightthickness=1)

    tf_title_lbl = tk.Label(tf_panel,
                             text="",
                             bg="#E3F2FD", fg=C["blue_glow"],
                             font=("Segoe UI", 13, "bold"))
    tf_title_lbl.pack(pady=(12, 2))

    tf_sub_lbl = tk.Label(tf_panel,
                           text="",
                           bg="#E3F2FD", fg=C["white40"],
                           font=("Segoe UI", 9))
    tf_sub_lbl.pack(pady=(0, 8))

    # ── Baris rekening (klik nomor → salin) ──────────────────────────────────
    for bank, no_rek, atas_nama in rek_data:
        rek_frame = tk.Frame(tf_panel, bg="#E3F2FD")
        rek_frame.pack(fill="x", padx=20, pady=3)

        tk.Label(rek_frame, text=bank,
                 bg="#E3F2FD", fg=C["white40"],
                 font=("Segoe UI", 8), width=14, anchor="w").pack(side="left")

        rek_val_frame = tk.Frame(rek_frame, bg="#E3F2FD")
        rek_val_frame.pack(side="left", fill="x", expand=True)

        rek_no_lbl = tk.Label(rek_val_frame, text=no_rek,
                               bg="#E3F2FD", fg=C["blue_glow"],
                               font=("Courier New", 11, "bold"), cursor="hand2")
        rek_no_lbl.pack(side="left")

        def _make_copy_rek(txt, lbl):
            def _do():
                win.clipboard_clear()
                win.clipboard_append(txt)
                lbl.config(fg=C["green"])
                win.after(1500, lambda: lbl.config(fg=C["blue_glow"]))
            return _do
        rek_no_lbl.bind("<Button-1>",
                        lambda e, t=no_rek, l=rek_no_lbl: _make_copy_rek(t, l)())

        tk.Label(rek_val_frame, text=" (klik untuk salin)",
                 bg="#E3F2FD", fg=C["white15"],
                 font=("Segoe UI", 7)).pack(side="left")

        tk.Label(rek_frame, text=f"a/n {atas_nama}",
                 bg="#E3F2FD", fg=C["white70"],
                 font=("Segoe UI", 8)).pack(side="right")

    tk.Label(tf_panel,
             text="⚠  Transfer TEPAT sesuai nominal (sudah termasuk kode unik)\n"
                  "⚠  Screenshot bukti transfer sebelum menutup panel ini",
             bg="#E3F2FD", fg=C["yellow"],
             font=("Segoe UI", 8), justify="center").pack(pady=(8, 12))

    # ─────────────────────────────────────────────────────────────────────────
    #  LOGIKA TAMPIL / SEMBUNYIKAN PANEL
    # ─────────────────────────────────────────────────────────────────────────
    def _hide_panels():
        qris_panel.pack_forget()
        tf_panel.pack_forget()
        _active_panel[0] = None
        btn_qris.config(relief="flat", bg=C["white08"], fg=C["white"])
        btn_tf.config(  relief="flat", bg=C["white08"], fg=C["white"])

    def _show_qris():
        """Toggle panel QRIS. Jika sudah terbuka → tutup."""
        if _active_panel[0] == "qris":
            _hide_panels()
            return
        _hide_panels()
        _, _, harga_str = dur_options.get(paket_var.get(), (1, 0, "—"))
        label_paket     = paket_var.get()
        qris_title_lbl.config(text=f"💰  Bayar: {harga_str}")
        qris_sub_lbl.config(  text=f"Paket: {label_paket}")
        qris_panel.pack(fill="x", pady=(0, 8))
        btn_qris.config(relief="sunken", bg=C["green"], fg="#FFFFFF")
        _active_panel[0] = "qris"

    def _show_transfer():
        """Toggle panel Transfer. Kode unik di-generate ulang setiap klik."""
        if _active_panel[0] == "tf":
            _hide_panels()
            return
        _hide_panels()
        _, nominal, harga_str = dur_options.get(paket_var.get(), (1, 0, "—"))
        label_paket = paket_var.get()
        unik        = random.randint(1, 999)
        total       = nominal + unik
        _unik_ref[0] = unik
        tf_title_lbl.config(text=f"💰  Transfer: Rp {total:,}")
        tf_sub_lbl.config(
            text=f"Paket: {label_paket}   |   Kode unik: +{unik:03d}"
        )
        tf_panel.pack(fill="x", pady=(0, 8))
        btn_tf.config(relief="sunken", bg=C["blue_br"], fg="#FFFFFF")
        _active_panel[0] = "tf"

    btn_qris.config(command=_show_qris)
    btn_tf.config(  command=_show_transfer)

    def _on_paket_change():
        """Dipanggil setiap kali pilihan paket berubah."""
        label = paket_var.get()
        if not label:
            return
        # Aktifkan tombol bayar
        metode_label.config(
            text=f"Pilih metode pembayaran untuk  {label}:",
            fg=C["blue_br"], font=("Segoe UI", 9, "bold"))
        btn_qris.config(state="normal", bg=C["white08"], fg=C["white"])
        btn_tf.config(  state="normal", bg=C["white08"], fg=C["white"])
        # Tutup panel yang sedang terbuka & refresh nominalnya nanti saat dibuka
        _hide_panels()

    # ═══════════════════════════════════════════════════════════════════════════
    #  CARD 1 — GENERATE SERIAL NUMBER
    # ═══════════════════════════════════════════════════════════════════════════
    card1 = tk.Frame(scroll_frame, bg=C["panel_bg"],
                     highlightbackground=C["panel_bdr"], highlightthickness=1)
    card1.pack(fill="x", padx=20, pady=(6, 6))
    inner1 = tk.Frame(card1, bg=C["panel_bg"], padx=20, pady=16)
    inner1.pack(fill="x")

    tk.Label(inner1, text="📋  Step 1 — Generate & Kirim Serial ke Admin",
             bg=C["panel_bg"], fg=C["blue_br"],
             font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))
    tk.Label(inner1,
             text="Klik Generate, lalu kirim serial + bukti bayar ke admin via WA/Instagram.",
             bg=C["panel_bg"], fg=C["white70"],
             font=("Segoe UI", 9), justify="left").pack(anchor="w", pady=(0, 8))

    # ── Paket terpilih (read-only, sinkron dengan card0) ─────────────────────
    paket_info_lbl = tk.Label(inner1,
                               text="⚠  Pilih paket di Step 0 terlebih dahulu",
                               bg="#FFF8E1", fg=C["yellow"],
                               font=("Segoe UI", 9),
                               relief="solid", bd=1, padx=8, pady=4, anchor="w")
    paket_info_lbl.pack(fill="x", pady=(0, 8))

    serial_out = tk.Entry(inner1, textvariable=serial_var,
                          font=("Courier New", 11, "bold"),
                          bg="#FFFDE7", fg=C["green"],
                          relief="solid", bd=1, state="readonly")
    serial_out.pack(fill="x", ipady=6, pady=(0, 6))

    status1 = tk.Label(inner1, text="", bg=C["panel_bg"],
                       fg=C["blue_br"], font=("Segoe UI", 9))
    status1.pack(anchor="w")

    def _get_selected_months() -> int | None:
        label = paket_var.get()
        if not label:
            return None
        months, _, _ = dur_options[label]
        return months

    def _generate_serial():
        months = _get_selected_months()
        if months is None:
            status1.config(
                text="⚠  Pilih paket di Step 0 dulu sebelum generate serial.",
                fg=C["red_br"])
            return
        sn = generate_serial_for_user(months)
        serial_var.set(sn)
        status1.config(
            text=f"✅  Serial dibuat untuk {paket_var.get()}",
            fg=C["green"])

    def _copy_serial():
        sn = serial_var.get()
        if sn:
            win.clipboard_clear()
            win.clipboard_append(sn)
            status1.config(text="📋  Serial disalin ke clipboard!", fg=C["blue_br"])

    btn_row1 = tk.Frame(inner1, bg=C["panel_bg"])
    btn_row1.pack(fill="x", pady=(6, 0))
    tk.Button(btn_row1, text="⚡  Generate Serial Saya",
              command=_generate_serial,
              bg=C["blue_br"], fg="#FFFFFF",
              font=("Segoe UI", 9, "bold"),
              relief="flat", cursor="hand2",
              activebackground=C["blue_glow"],
              padx=14, pady=6).pack(side="left", padx=(0, 6))
    tk.Button(btn_row1, text="📋  Salin",
              command=_copy_serial,
              bg=C["white15"], fg=C["white"],
              font=("Segoe UI", 9),
              relief="flat", cursor="hand2",
              padx=14, pady=6).pack(side="left")

    # ── Update label paket di card1 setiap kali paket_var berubah ─────────────
    def _update_paket_info(*_):
        label = paket_var.get()
        if label:
            paket_info_lbl.config(
                text=f"✅  Paket dipilih: {label}",
                bg="#E8F5E9", fg=C["green"])
            # Reset serial lama agar tidak membingungkan
            if serial_var.get():
                serial_var.set("")
                serial_act_var.set("")
                status1.config(text="ℹ  Paket berubah — generate serial baru.", fg=C["yellow"])
    paket_var.trace_add("write", _update_paket_info)

    # ═══════════════════════════════════════════════════════════════════════════
    #  CARD 2 — LANGKAH SETELAH BAYAR
    # ═══════════════════════════════════════════════════════════════════════════
    card2 = tk.Frame(scroll_frame, bg=C["panel_bg"],
                     highlightbackground=C["panel_bdr"], highlightthickness=1)
    card2.pack(fill="x", padx=20, pady=4)
    inner2 = tk.Frame(card2, bg=C["panel_bg"], padx=20, pady=12)
    inner2.pack(fill="x")

    tk.Label(inner2, text="📋  Step 2 — Setelah Bayar",
             bg=C["panel_bg"], fg=C["blue_br"],
             font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
    for s in [
        "1️⃣  Bayar via QRIS / Transfer Bank sesuai paket",
        "2️⃣  Screenshot bukti bayar",
        "3️⃣  Kirim bukti bayar + Serial Number ke @rebootcom.id",
        "4️⃣  Admin validasi & kirim Kode Registrasi balik ke Anda",
        "5️⃣  Masukkan Kode Registrasi di bawah lalu klik Aktivasi",
    ]:
        tk.Label(inner2, text=s, bg=C["panel_bg"], fg=C["white70"],
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", pady=1)

    # ═══════════════════════════════════════════════════════════════════════════
    #  CARD 3 — INPUT KODE REGISTRASI
    # ═══════════════════════════════════════════════════════════════════════════
    card3 = tk.Frame(scroll_frame, bg=C["panel_bg"],
                     highlightbackground=C["green"], highlightthickness=2)
    card3.pack(fill="x", padx=20, pady=(8, 14))
    tk.Canvas(card3, height=3, bg=C["green"], highlightthickness=0).pack(fill="x")
    inner3 = tk.Frame(card3, bg=C["panel_bg"], padx=20, pady=16)
    inner3.pack(fill="x")

    tk.Label(inner3, text="🔑  Step 3 — Masukkan Kode Registrasi dari Admin",
             bg=C["panel_bg"], fg=C["green"],
             font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))

    # ── Serial Number (auto-isi dari Step 1, bisa edit manual) ───────────────
    tk.Label(inner3, text="Serial Number:", bg=C["panel_bg"],
             fg=C["white40"], font=("Segoe UI", 9)).pack(anchor="w")

    def _sync_serial(*_):
        """Auto-isi serial_act_var ketika serial_var terisi (tidak overwrite jika sudah ada isi)."""
        if serial_var.get() and not serial_act_var.get():
            serial_act_var.set(serial_var.get())
    serial_var.trace_add("write", _sync_serial)

    serial_act_entry = tk.Entry(inner3, textvariable=serial_act_var,
                                 font=("Courier New", 10, "bold"),
                                 bg="#FFFFFF", fg=C["white"],
                                 relief="solid", bd=1,
                                 highlightthickness=1,
                                 highlightcolor=C["blue_br"],
                                 highlightbackground=C["white15"])
    serial_act_entry.pack(fill="x", ipady=5, pady=(2, 10))

    # ── Kode Registrasi ───────────────────────────────────────────────────────
    tk.Label(inner3, text="Kode Registrasi:", bg=C["panel_bg"],
             fg=C["white40"], font=("Segoe UI", 9)).pack(anchor="w")
    code_var = tk.StringVar()

    def _auto_upper(*_):
        v = code_var.get().upper().replace(" ", "")
        if v != code_var.get():
            code_var.set(v)
    code_var.trace_add("write", _auto_upper)

    code_entry = tk.Entry(inner3, textvariable=code_var,
                          font=("Courier New", 12, "bold"),
                          bg="#FFFFFF", fg=C["blue_glow"],
                          insertbackground=C["blue_glow"],
                          relief="solid", bd=1,
                          highlightthickness=2,
                          highlightcolor=C["green"],
                          highlightbackground=C["white15"])
    code_entry.pack(fill="x", ipady=7, pady=(2, 0))

    status3 = tk.Label(inner3, text="", bg=C["panel_bg"],
                       fg=C["red_br"], font=("Segoe UI", 9), wraplength=420)
    status3.pack(anchor="w", pady=(8, 0))

    def _activate():
        serial = serial_act_var.get().strip()
        code   = code_var.get().strip()
        if not serial:
            status3.config(text="⚠  Generate serial terlebih dahulu (Step 1).",
                           fg=C["red_br"]); return
        if not code:
            status3.config(text="⚠  Masukkan kode registrasi dari admin.",
                           fg=C["red_br"]); return
        success, msg = activate_with_code(serial, code)
        if success:
            messagebox.showinfo("Aktivasi Berhasil",
                                f"✅  {msg}\n\nSelamat menikmati RebootCom!",
                                parent=win)
            win.destroy()
            if on_activated:
                on_activated()
        else:
            status3.config(text=f"❌  {msg}", fg=C["red_br"])

    btn_row3 = tk.Frame(inner3, bg=C["panel_bg"])
    btn_row3.pack(fill="x", pady=(14, 0))
    tk.Button(btn_row3, text="✔  AKTIVASI SEKARANG",
              command=_activate,
              bg=C["green"], fg="#FFFFFF",
              font=("Segoe UI", 10, "bold"),
              relief="flat", cursor="hand2",
              activebackground="#1B5E20",
              padx=20, pady=8).pack(side="left", expand=True, fill="x", padx=(0, 6))
    tk.Button(btn_row3, text="✖  Batal",
              command=win.destroy,
              bg=C["white15"], fg=C["white"],
              font=("Segoe UI", 10),
              relief="flat", cursor="hand2",
              padx=20, pady=8).pack(side="left", expand=True, fill="x")

    # ── Footer ────────────────────────────────────────────────────────────────
    tk.Label(scroll_frame,
             text="Butuh bantuan? Hubungi: @rebootcom.id (WA/Instagram)",
             bg=C["bg_deep"], fg=C["white40"],
             font=("Segoe UI", 9)).pack(pady=(4, 12))

    if not parent_root:
        win.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
#  UI: PANEL ADMIN — Generate Kode Registrasi dari Serial User
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_months_from_serial(serial: str) -> int | None:
    """
    Baca durasi langsung dari serial number.
    Format: HSCAN-{DUR}{YEAR}-{HWID}-{RAND}
    DUR contoh: 01M, 03M, 06M, 12M
    Returns months (int) atau None jika tidak terbaca.
    """
    _dur_code_to_months = {"01M": 1, "03M": 3, "06M": 6, "12M": 12}
    try:
        parts = serial.strip().upper().split("-")
        if len(parts) != 4 or parts[0] != "HSCAN":
            return None
        dur_code = parts[1][:3]   # 3 karakter pertama: "03M"
        return _dur_code_to_months.get(dur_code)
    except Exception:
        return None


def show_admin_panel():
    """
    Panel admin: terima serial dari user, generate kode registrasi.
    Durasi dibaca OTOMATIS dari serial — admin tidak perlu pilih manual.
    Jalankan standalone: python activation_system.py
    """
    root = tk.Tk()
    root.title("RebootCom — Admin Panel (Kode Registrasi Generator)")
    root.configure(bg=C["bg_deep"])
    root.geometry("800x600")
    root.resizable(True, True)
    root.update_idletasks()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"800x600+{(sw-800)//2}+{(sh-600)//2}")

    # Topbar
    bar = tk.Frame(root, bg=C["topbar"], height=54)
    bar.pack(fill="x")
    bar.pack_propagate(False)
    tk.Label(bar, text="🛠  REBOOTCOM  ·  Admin — Generator Kode Registrasi",
             bg=C["topbar"], fg="#FFFFFF",
             font=("Segoe UI", 13, "bold")).pack(side="left", padx=18, pady=14)

    body = tk.Frame(root, bg=C["bg_deep"])
    body.pack(fill="both", expand=True, padx=20, pady=14)

    # ── KIRI: Form Generate Kode Registrasi ──────────────────────────────────
    left = tk.Frame(body, bg=C["panel_bg"],
                    highlightbackground=C["panel_bdr"], highlightthickness=1)
    left.pack(side="left", fill="y", padx=(0, 10), ipadx=12, ipady=12, anchor="n")

    tk.Label(left, text="Generate Kode Registrasi",
             bg=C["panel_bg"], fg=C["blue_glow"],
             font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=16, pady=(12, 8))

    tk.Label(left,
             text="Tempel serial number dari user.\nPaket terbaca otomatis dari serial.",
             bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9), justify="left").pack(anchor="w", padx=16, pady=(0, 8))

    # Input serial
    row_s = tk.Frame(left, bg=C["panel_bg"])
    row_s.pack(fill="x", padx=16, pady=4)
    tk.Label(row_s, text="Serial Number dari User:", bg=C["panel_bg"],
             fg=C["white40"], font=("Segoe UI", 9), anchor="w").pack(anchor="w")
    serial_var = tk.StringVar()
    serial_e = tk.Entry(row_s, textvariable=serial_var,
                        font=("Courier New", 10),
                        bg="#FFFFFF", fg=C["white"],
                        relief="solid", bd=1,
                        highlightthickness=1,
                        highlightcolor=C["blue_br"],
                        highlightbackground=C["white15"])
    serial_e.pack(fill="x", ipady=4)

    # Paket terdeteksi — read-only, auto-update saat serial berubah
    row_d = tk.Frame(left, bg=C["panel_bg"])
    row_d.pack(fill="x", padx=16, pady=(6, 4))
    tk.Label(row_d, text="Paket Terdeteksi:", bg=C["panel_bg"],
             fg=C["white40"], font=("Segoe UI", 9), anchor="w").pack(anchor="w")
    detected_lbl = tk.Label(row_d, text="— (tempel serial dulu)",
                             bg=C["white08"], fg=C["white40"],
                             font=("Segoe UI", 10, "bold"),
                             relief="solid", bd=1, anchor="w", padx=8, pady=4)
    detected_lbl.pack(fill="x")

    # Variabel internal untuk menyimpan months hasil parse
    _months_ref = [None]   # pakai list agar bisa dimodifikasi dari nested func

    def _on_serial_change(*_):
        """Parse serial setiap kali isinya berubah, update label paket."""
        serial = serial_var.get().strip().upper()
        months = _parse_months_from_serial(serial)
        _months_ref[0] = months
        if months is None:
            detected_lbl.config(
                text="— (belum terbaca)",
                fg=C["white40"], bg=C["white08"])
        else:
            label = DURASI_LABEL.get(months, f"{months} Bulan")
            detected_lbl.config(
                text=f"✅  {label}",
                fg=C["green"], bg="#E8F5E9")

    serial_var.trace_add("write", _on_serial_change)

    # Output kode
    result_frame = tk.Frame(left, bg=C["panel_bg"])
    result_frame.pack(fill="x", padx=16, pady=(14, 4))
    tk.Label(result_frame, text="Kode Registrasi untuk User:",
             bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 9)).pack(anchor="w")
    code_out = tk.Entry(result_frame,
                        font=("Courier New", 16, "bold"),
                        bg="#FFFDE7", fg=C["green"],
                        relief="solid", bd=1, state="readonly",
                        justify="center")
    code_out.pack(fill="x", ipady=10)

    tk.Label(result_frame,
             text="Kirim kode ini ke user via WA/Instagram",
             bg=C["panel_bg"], fg=C["white40"],
             font=("Segoe UI", 8), justify="center").pack()

    status_lbl = tk.Label(left, text="", bg=C["panel_bg"],
                           fg=C["red_br"], font=("Segoe UI", 9), wraplength=280)
    status_lbl.pack(padx=16, pady=(6, 0))

    def _do_generate():
        serial = serial_var.get().strip().upper()
        months = _months_ref[0]
        if not serial:
            status_lbl.config(text="⚠  Masukkan serial number dari user.",
                              fg=C["red_br"]); return
        parts = serial.split("-")
        if len(parts) != 4 or parts[0] != "HSCAN":
            status_lbl.config(text="⚠  Format serial tidak valid.\nHarus: HSCAN-XXXYYYYY-ZZZZZZZZ-WWWW",
                              fg=C["red_br"]); return
        if months is None:
            status_lbl.config(text="⚠  Durasi tidak terbaca dari serial.\nPastikan serial lengkap dan benar.",
                              fg=C["red_br"]); return
        try:
            code = generate_registration_code(serial, months)
            code_out.config(state="normal")
            code_out.delete(0, "end")
            code_out.insert(0, code)
            code_out.config(state="readonly")
            label = DURASI_LABEL.get(months, f"{months} Bulan")
            status_lbl.config(
                text=f"✅  Kode dibuat — {label}\nSerial: {serial}",
                fg=C["green"])
            _log_to_table(serial, months, code)
        except Exception as ex:
            status_lbl.config(text=f"❌  Error: {ex}", fg=C["red_br"])

    def _copy_code():
        c = code_out.get()
        if c:
            root.clipboard_clear()
            root.clipboard_append(c)
            status_lbl.config(text="📋  Kode disalin ke clipboard!", fg=C["blue_br"])

    tk.Button(left, text="⚡  GENERATE KODE REGISTRASI",
              command=_do_generate,
              bg=C["blue_br"], fg="#FFFFFF",
              font=("Segoe UI", 10, "bold"),
              relief="flat", cursor="hand2",
              activebackground=C["blue_glow"],
              padx=20, pady=8).pack(fill="x", padx=16, pady=(16, 4))

    tk.Button(left, text="📋  Salin Kode",
              command=_copy_code,
              bg=C["white15"], fg=C["white"],
              font=("Segoe UI", 9),
              relief="flat", cursor="hand2",
              padx=20, pady=6).pack(fill="x", padx=16, pady=(0, 12))

    # ── KANAN: Riwayat ────────────────────────────────────────────────────────
    right = tk.Frame(body, bg=C["panel_bg"],
                     highlightbackground=C["panel_bdr"], highlightthickness=1)
    right.pack(side="left", fill="both", expand=True, ipady=8)

    tk.Label(right, text="Riwayat Kode yang Digenerate (sesi ini)",
             bg=C["panel_bg"], fg=C["blue_glow"],
             font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=14, pady=(12, 6))

    cols = ("serial", "paket", "kode", "waktu")
    tree = ttk.Treeview(right, columns=cols, show="headings", height=20)
    tree.heading("serial", text="Serial Number dari User")
    tree.heading("paket",  text="Paket")
    tree.heading("kode",   text="Kode Registrasi")
    tree.heading("waktu",  text="Waktu")
    tree.column("serial", width=220, minwidth=180)
    tree.column("paket",  width=110, minwidth=90, anchor="center")
    tree.column("kode",   width=120, minwidth=100, anchor="center")
    tree.column("waktu",  width=100, minwidth=80, anchor="center")

    style = ttk.Style()
    style.configure("Treeview", font=("Segoe UI", 9),
                    background="#FFFFFF", foreground=C["white"],
                    fieldbackground="#FFFFFF", rowheight=26)
    style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"),
                    foreground=C["blue_glow"])
    style.map("Treeview", background=[("selected", C["blue_br"])])

    sb2 = ttk.Scrollbar(right, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb2.set)
    tree.pack(side="left", fill="both", expand=True, padx=(14, 0), pady=(0, 8))
    sb2.pack(side="right", fill="y", padx=(0, 8), pady=(0, 8))

    def _log_to_table(serial, months, code):
        now = datetime.datetime.now().strftime("%H:%M:%S")
        tree.insert("", 0, values=(serial, DURASI_LABEL.get(months, f"{months}bln"),
                                   code, now))

    root.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    show_admin_panel()
