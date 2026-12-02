"""Design A: Simple, user-friendly Windows PC Manager style GUI for Temp & Cache Cleaner."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import platform
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

try:
    import winsound
except ImportError:  # pragma: no cover - Windows only
    winsound = None  # type: ignore[assignment]

import customtkinter as ctk

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]

from cleaner import (
    AppConfig,
    CategoryScanResult,
    CleanCategory,
    CleanResult,
    LargeFileEntry,
    build_categories,
    clean_scan_results,
    delete_single_path,
    export_history_report,
    flush_dns_cache,
    format_size,
    get_all_drives_usage,
    get_drive_usage,
    is_admin,
    load_config,
    move_to_recycle_bin,
    open_in_explorer,
    record_clean_run,
    relaunch_as_admin,
    save_config,
    scan_categories,
    scan_large_files,
)
from updater import (
    APP_VERSION,
    GITHUB_REPO,
    UpdateInfo,
    check_for_updates,
    download_and_install_update,
    restart_application,
)

# Adaptive (Light, Dark) Cyber-Glass color palette
C_BG = ("#eef2f9", "#070b14")
C_TOPBAR = ("#ffffff", "#0c1220")
C_CARD = ("#ffffff", "#101829")
C_SUBCARD = ("#f8fafc", "#162136")
C_BORDER = ("#cbd5e1", "#223049")
C_TEXT = ("#0f172a", "#f8fafc")
C_MUTED = ("#475569", "#94a3b8")
C_BLUE = ("#0284c7", "#0ea5e9")
C_BLUE_TEXT = ("#0284c7", "#38bdf8")
C_BLUE_HOVER = ("#0369a1", "#0284c7")
C_GREEN = ("#059669", "#10b981")
C_GREEN_TEXT = ("#059669", "#34d399")
C_GREEN_HOVER = ("#047857", "#059669")
C_AMBER = ("#d97706", "#f59e0b")
C_RED = ("#dc2626", "#ef4444")
C_RED_HOVER = ("#b91c1c", "#dc2626")
C_DISABLED_BTN = ("#e2e8f0", "#1a2438")
C_DISABLED_TEXT = ("#94a3b8", "#64748b")
C_TAB_ACTIVE = ("#0284c7", "#0ea5e9")
C_TAB_HOVER = ("#e2e8f0", "#1a2438")

AGE_OPTIONS: dict[str, float] = {
    "Older than 24 hours (Recommended)": 24.0,
    "All unused files": 0.0,
    "Older than 7 days": 24.0 * 7.0,
}

LARGE_FILE_PRESETS: dict[str, tuple[float, tuple[str, ...]]] = {
    "All Large Files (> 50 MB)": (50.0, ()),
    "Huge Files (> 200 MB)": (200.0, ()),
    "Old Installers & Archives (.exe .msi .zip .iso)": (
        10.0,
        (".exe", ".msi", ".zip", ".iso", ".7z", ".rar"),
    ),
}

DEVELOPER_INFO: dict[str, str] = {
    "app_name": "CleanifyX",
    "version": f"v{APP_VERSION}",
    "developer_name": "Suraj Kumar",
    "role": "Creator & Developer",
    "company_name": "EarnifyX Automation",
    "tagline": "Smart Windows Temp & Cache Cleaner",
    "copyright": "© 2026 EarnifyX Automation. All rights reserved.",
    "channel_url": "https://t.me/EarnifyXAutomationIN",
    "whatsapp_url": "https://whatsapp.com/channel/0029VbD422MGOj9lYSbcc72c",
    "github_url": f"https://github.com/{GITHUB_REPO}",
    "website_url": "",
    "support_email": "",
}

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
LOGO_PNG_PATH = ASSETS_DIR / "cleanifyx_logo.png"
LOGO_ICO_PATH = ASSETS_DIR / "cleanifyx.ico"

# 4 Simple user-friendly cleanup groups mapped to underlying engine categories
FRIENDLY_GROUPS: list[dict[str, object]] = [
    {
        "id": "junk_temp",
        "title": "Junk & Temp Files",
        "subtitle": "Old setup installers, app logs & temporary files in Windows",
        "category_ids": ("user_temp", "windows_temp"),
        "default": True,
        "accent": "#38bdf8",
        "badge": "TMP",
        "badge_bg": ("#e0f2fe", "#0c2d48"),
    },
    {
        "id": "browser_cache",
        "title": "Browser Cache",
        "subtitle": "Chrome, Edge & Brave cached images only (passwords & history stay safe)",
        "category_ids": ("browser_cache",),
        "default": True,
        "accent": "#a78bfa",
        "badge": "WEB",
        "badge_bg": ("#ede9fe", "#24194a"),
    },
    {
        "id": "system_cache",
        "title": "System & App Cache",
        "subtitle": "Graphics shader cache, error reports, thumbnails & custom folders",
        "category_ids": ("shader_cache", "wer_dumps", "dev_cache", "thumb_cache", "win_update_cache"),
        "default": True,
        "accent": "#10b981",
        "badge": "SYS",
        "badge_bg": ("#d1fae5", "#063b2a"),
    },
    {
        "id": "recycle_bin",
        "title": "Recycle Bin",
        "subtitle": "Permanently empty files already sitting in your Windows Recycle Bin",
        "category_ids": ("recycle_bin",),
        "default": False,
        "accent": "#f59e0b",
        "badge": "BIN",
        "badge_bg": ("#fef3c7", "#3d2806"),
    },
]

ALERT_STYLES: dict[str, tuple[tuple[str, str], tuple[str, str], str]] = {
    "info": (("#e0f2fe", "#0c2d48"), ("#0284c7", "#38bdf8"), "INFO"),
    "success": (("#d1fae5", "#063b2a"), ("#059669", "#10b981"), "DONE"),
    "warning": (("#fef3c7", "#3d2806"), ("#d97706", "#f59e0b"), "ALERT"),
    "error": (("#fee2e2", "#450a0a"), ("#dc2626", "#ef4444"), "ERROR"),
}


class TempCleanerApp:
    """Design A: Hero-first Windows PC Manager style application."""

    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self.config: AppConfig = load_config()
        ctk.set_appearance_mode(self.config.theme)
        ctk.set_default_color_theme("blue")

        self.root.title(f"{DEVELOPER_INFO['app_name']} — {DEVELOPER_INFO['company_name']}")
        self.root.geometry("1080x730")
        self.root.minsize(940, 650)
        self.root.configure(fg_color=C_BG)
        self._logo_top_img: ctk.CTkImage | None = None
        self._logo_hero_img: ctk.CTkImage | None = None
        self._gauge_ctk_img: ctk.CTkImage | None = None
        self._icon_photo: tk.PhotoImage | None = None
        self._load_brand_images()
        self._apply_window_icon(self.root)

        self.categories: list[CleanCategory] = build_categories(self.config.custom_folders)
        self.scan_results: dict[str, CategoryScanResult] = {}
        self.group_vars: dict[str, ctk.BooleanVar] = {
            str(g["id"]): ctk.BooleanVar(value=bool(g["default"])) for g in FRIENDLY_GROUPS
        }
        self.group_stat_labels: dict[str, ctk.CTkLabel] = {}
        self.large_file_rows: dict[str, LargeFileEntry] = {}
        self.activity_logs: list[str] = []
        self.details_window: ctk.CTkToplevel | None = None

        initial_age = (
            self.config.age_label
            if self.config.age_label in AGE_OPTIONS
            else "Older than 24 hours (Recommended)"
        )
        self.age_var = ctk.StringVar(value=initial_age)
        self.hero_headline_var = ctk.StringVar(value="Ready to Scan Your PC")
        self.hero_sub_var = ctk.StringVar(
            value="Click 'Scan PC Now' to safely check how much junk space you can free."
        )
        self.status_var = ctk.StringVar(value="Idle — no files are deleted without your confirmation.")
        self.progress_pct_var = ctk.StringVar(value="0%")
        self.gauge_value_var = ctk.StringVar(value="0%")
        self.gauge_caption_var = ctk.StringVar(value="C: USED")
        self.drive_summary_var = ctk.StringVar(value="")
        self.lifetime_var = ctk.StringVar(value=format_size(self.config.lifetime_freed_bytes))

        self.theme_switch_var = ctk.BooleanVar(value=(self.config.theme.lower() == "dark"))
        self.autoscan_switch_var = ctk.BooleanVar(value=self.config.auto_scan_on_start)
        self.autoupdate_switch_var = ctk.BooleanVar(value=self.config.auto_check_updates)
        self.sound_switch_var = ctk.BooleanVar(value=self.config.alert_sounds)

        default_dl = Path.home() / "Downloads"
        self.lf_folder_var = ctk.StringVar(
            value=str(default_dl if default_dl.exists() else Path.home())
        )
        self.lf_preset_var = ctk.StringVar(value="All Large Files (> 50 MB)")
        self.lf_status_var = ctk.StringVar(value="Select a folder and click 'Find Large Files'.")
        self.lf_pct_var = ctk.StringVar(value="0%")
        self.update_pct_var = ctk.StringVar(value="")

        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.cancel_event = threading.Event()
        self.is_busy = False
        self.alert_after_id: str | None = None

        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self.pages: dict[str, ctk.CTkFrame] = {}

        self._build_layout()
        self._apply_treeview_theme()
        self._refresh_drive_status()
        self._select_page("quick_clean")
        self._add_log("App ready. Scan first to preview safely.")
        self.root.after(100, self._poll_queue)

        if self.config.auto_scan_on_start:
            self.root.after(400, self._start_scan)
        if self.config.auto_check_updates:
            self.root.after(1600, lambda: self._start_update_check(silent=True))

    def _load_brand_images(self) -> None:
        if Image is not None and LOGO_PNG_PATH.exists():
            try:
                pil_img = Image.open(LOGO_PNG_PATH).convert("RGBA")
                self._logo_top_img = ctk.CTkImage(
                    light_image=pil_img, dark_image=pil_img, size=(40, 40)
                )
                self._logo_hero_img = ctk.CTkImage(
                    light_image=pil_img, dark_image=pil_img, size=(74, 74)
                )
            except OSError:
                pass
        if LOGO_PNG_PATH.exists():
            try:
                self._icon_photo = tk.PhotoImage(file=str(LOGO_PNG_PATH))
            except tk.TclError:
                pass

    def _apply_window_icon(self, window: tk.Misc) -> None:
        if LOGO_ICO_PATH.exists():
            try:
                window.iconbitmap(default=str(LOGO_ICO_PATH))
            except tk.TclError:
                try:
                    window.iconbitmap(str(LOGO_ICO_PATH))
                except tk.TclError:
                    pass
        if self._icon_photo is not None:
            try:
                window.iconphoto(False, self._icon_photo)
            except tk.TclError:
                pass

    def _build_layout(self) -> None:
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(2, weight=1)

        self._build_topbar()
        self._build_toast_banner()

        self.content = ctk.CTkFrame(self.root, fg_color="transparent")
        self.content.grid(row=2, column=0, sticky="nsew", padx=22, pady=(8, 18))
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        self.pages["quick_clean"] = self._build_quick_clean_page(self.content)
        self.pages["large_files"] = self._build_large_files_page(self.content)
        self.pages["settings"] = self._build_settings_page(self.content)
        self.pages["about"] = self._build_about_page(self.content)

    def _build_topbar(self) -> None:
        bar = ctk.CTkFrame(
            self.root,
            height=62,
            corner_radius=0,
            fg_color=C_TOPBAR,
            border_width=1,
            border_color=C_BORDER,
        )
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)

        # Left Brand
        brand = ctk.CTkFrame(bar, fg_color="transparent")
        brand.pack(side="left", padx=(20, 14))

        if self._logo_top_img is not None:
            ctk.CTkLabel(brand, text="", image=self._logo_top_img).pack(side="left", padx=(0, 10))
        else:
            badge = ctk.CTkFrame(brand, width=36, height=36, corner_radius=10, fg_color=C_BLUE)
            badge.pack(side="left", padx=(0, 10))
            badge.pack_propagate(False)
            ctk.CTkLabel(
                badge,
                text="CX",
                font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
                text_color="#ffffff",
            ).place(relx=0.5, rely=0.5, anchor="center")

        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side="left")
        ctk.CTkLabel(
            brand_text,
            text=DEVELOPER_INFO["app_name"],
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
            text_color=C_TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand_text,
            text=DEVELOPER_INFO["company_name"],
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=C_BLUE_TEXT,
        ).pack(anchor="w")

        # Center Pill Navigation
        nav_wrap = ctk.CTkFrame(bar, fg_color=C_SUBCARD, corner_radius=10, border_width=1, border_color=C_BORDER)
        nav_wrap.pack(side="left", padx=12, pady=11)

        tabs = [
            ("quick_clean", "Quick Clean"),
            ("large_files", "Large Files"),
            ("settings", "Settings & History"),
            ("about", "About"),
        ]
        for key, label in tabs:
            btn = ctk.CTkButton(
                nav_wrap,
                text=label,
                height=32,
                width=118 if key != "settings" else 136,
                corner_radius=8,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                fg_color="transparent",
                hover_color=C_TAB_HOVER,
                text_color=C_TEXT,
                command=lambda k=key: self._select_page(k),
            )
            btn.pack(side="left", padx=3, pady=3)
            self.nav_buttons[key] = btn

        # Right Controls (Theme + Admin)
        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", padx=18)

        if is_admin():
            ctk.CTkLabel(
                right,
                text="Admin Mode",
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                text_color=C_GREEN_TEXT,
                fg_color=C_SUBCARD,
                corner_radius=8,
                padx=10,
                pady=4,
            ).pack(side="right", padx=(10, 0))
        else:
            ctk.CTkButton(
                right,
                text="Run as Admin",
                height=30,
                width=102,
                corner_radius=8,
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                fg_color=C_SUBCARD,
                hover_color=C_TAB_HOVER,
                border_width=1,
                border_color=C_BORDER,
                text_color=C_AMBER,
                command=self._on_restart_admin,
            ).pack(side="right", padx=(10, 0))

        ctk.CTkSwitch(
            right,
            text="Dark",
            width=42,
            variable=self.theme_switch_var,
            command=self._toggle_theme,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=C_MUTED,
        ).pack(side="right")

    def _build_toast_banner(self) -> None:
        self.toast_frame = ctk.CTkFrame(
            self.root,
            corner_radius=10,
            border_width=1,
            border_color=C_BORDER,
        )
        # Hidden initially until an alert fires
        self.toast_tag = ctk.CTkLabel(
            self.toast_frame,
            text="INFO",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            corner_radius=6,
            padx=8,
            pady=2,
        )
        self.toast_tag.pack(side="left", padx=(12, 10), pady=8)

        self.toast_msg = ctk.CTkLabel(
            self.toast_frame,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=C_TEXT,
        )
        self.toast_msg.pack(side="left", fill="x", expand=True, pady=8)

        ctk.CTkButton(
            self.toast_frame,
            text="×",
            width=28,
            height=24,
            corner_radius=6,
            fg_color="transparent",
            hover_color=C_TAB_HOVER,
            text_color=C_TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            command=self._hide_alert,
        ).pack(side="right", padx=8, pady=6)

    def _show_alert(
        self,
        message: str,
        level: str = "info",
        chime: bool = True,
        duration_ms: int = 6500,
    ) -> None:
        bg_pair, accent_pair, tag_text = ALERT_STYLES.get(level, ALERT_STYLES["info"])
        self.toast_frame.configure(fg_color=bg_pair, border_color=accent_pair)
        self.toast_tag.configure(text=tag_text, fg_color=accent_pair, text_color="#ffffff")
        self.toast_msg.configure(text=message)
        self.toast_frame.grid(row=1, column=0, sticky="ew", padx=22, pady=(10, 0))

        if self.alert_after_id:
            self.root.after_cancel(self.alert_after_id)
            self.alert_after_id = None
        if duration_ms > 0:
            self.alert_after_id = self.root.after(duration_ms, self._hide_alert)

        if chime and self.config.alert_sounds and winsound is not None:
            try:
                sound_type = (
                    winsound.MB_ICONEXCLAMATION
                    if level in ("warning", "error")
                    else winsound.MB_OK
                )
                winsound.MessageBeep(sound_type)
            except RuntimeError:
                pass

    def _hide_alert(self) -> None:
        if self.alert_after_id:
            self.root.after_cancel(self.alert_after_id)
            self.alert_after_id = None
        self.toast_frame.grid_forget()

    def _build_quick_clean_page(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color="transparent")
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)

        # 1. Cyber-Glass Hero Card (3-Column: Circular Gauge | Status & Drive | Actions)
        hero = ctk.CTkFrame(
            page,
            fg_color=C_CARD,
            corner_radius=18,
            border_width=1,
            border_color=C_BORDER,
        )
        hero.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        hero.grid_columnconfigure(0, weight=1)

        hero_body = ctk.CTkFrame(hero, fg_color="transparent")
        hero_body.grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 12))
        hero_body.grid_columnconfigure(0, weight=0)
        hero_body.grid_columnconfigure(1, weight=3)
        hero_body.grid_columnconfigure(2, weight=2)

        # Column 0: Circular Ring Gauge
        gauge_wrap = ctk.CTkFrame(hero_body, fg_color="transparent", width=152, height=152)
        gauge_wrap.grid(row=0, column=0, sticky="n", padx=(0, 20), pady=(4, 0))
        gauge_wrap.grid_propagate(False)

        self.gauge_ring_label = ctk.CTkLabel(gauge_wrap, text="")
        self.gauge_ring_label.place(relx=0.5, rely=0.5, anchor="center")

        gauge_text_box = ctk.CTkFrame(gauge_wrap, fg_color="transparent")
        gauge_text_box.place(relx=0.5, rely=0.5, anchor="center")
        self.gauge_val_lbl = ctk.CTkLabel(
            gauge_text_box,
            textvariable=self.gauge_value_var,
            font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
            text_color=C_TEXT,
        )
        self.gauge_val_lbl.pack()
        ctk.CTkLabel(
            gauge_text_box,
            textvariable=self.gauge_caption_var,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=C_BLUE_TEXT,
        ).pack()

        # Column 1: Headline + Drive Health + Lifetime Stat
        left = ctk.CTkFrame(hero_body, fg_color="transparent")
        left.grid(row=0, column=1, sticky="nsew", padx=(0, 18))

        ctk.CTkLabel(
            left,
            textvariable=self.hero_headline_var,
            font=ctk.CTkFont(family="Segoe UI", size=24, weight="bold"),
            text_color=C_TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            left,
            textvariable=self.hero_sub_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=C_MUTED,
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(4, 12))

        # C: Drive Bar inside Hero
        drive_box = ctk.CTkFrame(
            left,
            fg_color=C_SUBCARD,
            corner_radius=12,
            border_width=1,
            border_color=C_BORDER,
        )
        drive_box.pack(fill="x")
        d_top = ctk.CTkFrame(drive_box, fg_color="transparent")
        d_top.pack(fill="x", padx=12, pady=(8, 4))
        ctk.CTkLabel(
            d_top,
            text="C: Drive Health",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=C_TEXT,
        ).pack(side="left")
        ctk.CTkLabel(
            d_top,
            textvariable=self.drive_summary_var,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=C_MUTED,
        ).pack(side="right")
        self.hero_drive_bar = ctk.CTkProgressBar(drive_box, height=8, corner_radius=4)
        self.hero_drive_bar.pack(fill="x", padx=12, pady=(0, 10))

        # Quick meta row under Drive bar
        meta_row = ctk.CTkFrame(left, fg_color="transparent")
        meta_row.pack(fill="x", pady=(10, 0))

        life_pill = ctk.CTkFrame(
            meta_row, fg_color=C_SUBCARD, corner_radius=8, border_width=1, border_color=C_BORDER
        )
        life_pill.pack(side="left", padx=(0, 10))
        ctk.CTkLabel(
            life_pill,
            text="Freed:",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=C_MUTED,
        ).pack(side="left", padx=(8, 4), pady=4)
        ctk.CTkLabel(
            life_pill,
            textvariable=self.lifetime_var,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=C_GREEN_TEXT,
        ).pack(side="left", padx=(0, 8), pady=4)

        self.age_menu = ctk.CTkOptionMenu(
            meta_row,
            values=list(AGE_OPTIONS.keys()),
            variable=self.age_var,
            width=235,
            height=29,
            corner_radius=8,
            fg_color=C_SUBCARD,
            button_color=C_BLUE,
            button_hover_color=C_BLUE_HOVER,
            text_color=C_TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            command=self._on_age_changed,
        )
        self.age_menu.pack(side="left")

        # Column 2: Big Action Panel
        right = ctk.CTkFrame(
            hero_body,
            fg_color=C_SUBCARD,
            corner_radius=14,
            border_width=1,
            border_color=C_BORDER,
        )
        right.grid(row=0, column=2, sticky="nsew")

        self.scan_btn = ctk.CTkButton(
            right,
            text="Scan PC Now",
            height=44,
            corner_radius=10,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color=C_BLUE,
            hover_color=C_BLUE_HOVER,
            text_color="#ffffff",
            command=self._start_scan,
        )
        self.scan_btn.pack(fill="x", padx=16, pady=(16, 8))

        self.clean_btn = ctk.CTkButton(
            right,
            text="Clean Now",
            height=44,
            corner_radius=10,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color=C_DISABLED_BTN,
            hover_color=C_GREEN_HOVER,
            text_color=C_DISABLED_TEXT,
            state="disabled",
            command=self._start_clean,
        )
        self.clean_btn.pack(fill="x", padx=16, pady=(0, 8))

        sub_actions = ctk.CTkFrame(right, fg_color="transparent")
        sub_actions.pack(fill="x", padx=16, pady=(0, 14))

        self.details_btn = ctk.CTkButton(
            sub_actions,
            text="View File Details",
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=C_CARD,
            hover_color=C_TAB_HOVER,
            border_width=1,
            border_color=C_BORDER,
            text_color=C_TEXT,
            command=self._open_details_window,
        )
        self.details_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.cancel_btn = ctk.CTkButton(
            sub_actions,
            text="Cancel",
            width=76,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=C_DISABLED_BTN,
            hover_color=C_RED_HOVER,
            text_color=C_DISABLED_TEXT,
            state="disabled",
            command=self._cancel_operation,
        )
        self.cancel_btn.pack(side="right")

        # Progress bar strip at bottom of Hero
        prog_box = ctk.CTkFrame(hero, fg_color="transparent")
        prog_box.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 14))

        bar_row = ctk.CTkFrame(prog_box, fg_color="transparent")
        bar_row.pack(fill="x", pady=(0, 4))
        self.progress = ctk.CTkProgressBar(
            bar_row, height=10, corner_radius=5, progress_color=C_BLUE
        )
        self.progress.set(0)
        self.progress.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkLabel(
            bar_row,
            textvariable=self.progress_pct_var,
            width=46,
            anchor="e",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=C_BLUE_TEXT,
        ).pack(side="right")

        ctk.CTkLabel(
            prog_box,
            textvariable=self.status_var,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=C_MUTED,
        ).pack(anchor="w")

        # 2. 2x2 Friendly Group Cards
        grid = ctk.CTkFrame(page, fg_color="transparent")
        grid.grid(row=1, column=0, sticky="nsew")
        grid.grid_rowconfigure(0, weight=1, uniform="grp_r")
        grid.grid_rowconfigure(1, weight=1, uniform="grp_r")
        grid.grid_columnconfigure(0, weight=1, uniform="grp_c")
        grid.grid_columnconfigure(1, weight=1, uniform="grp_c")

        for idx, grp in enumerate(FRIENDLY_GROUPS):
            r, c = divmod(idx, 2)
            gid = str(grp["id"])
            accent = str(grp["accent"])
            badge_code = str(grp["badge"])
            badge_bg = grp["badge_bg"]  # type: ignore[assignment]
            card = ctk.CTkFrame(
                grid,
                fg_color=C_CARD,
                corner_radius=16,
                border_width=1,
                border_color=C_BORDER,
            )
            card.grid(
                row=r,
                column=c,
                sticky="nsew",
                padx=(0 if c == 0 else 7, 7 if c == 0 else 0),
                pady=(0 if r == 0 else 7, 7 if r == 0 else 0),
            )
            card.bind("<Enter>", lambda _e, fr=card, col=accent: fr.configure(border_color=col))
            card.bind("<Leave>", lambda _e, fr=card: fr.configure(border_color=C_BORDER))

            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=16, pady=(16, 6))

            icon_box = ctk.CTkFrame(
                top,
                width=40,
                height=40,
                corner_radius=10,
                fg_color=badge_bg,  # type: ignore[arg-type]
                border_width=1,
                border_color=accent,
            )
            icon_box.pack(side="left", padx=(0, 12))
            icon_box.pack_propagate(False)
            ctk.CTkLabel(
                icon_box,
                text=badge_code,
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                text_color=accent,
            ).place(relx=0.5, rely=0.5, anchor="center")

            title_block = ctk.CTkFrame(top, fg_color="transparent")
            title_block.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(
                title_block,
                text=str(grp["title"]),
                font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
                text_color=C_TEXT,
            ).pack(anchor="w")

            ctk.CTkSwitch(
                top,
                text="",
                width=44,
                progress_color=accent,
                variable=self.group_vars[gid],
                command=self._refresh_hero_totals,
            ).pack(side="right")

            ctk.CTkLabel(
                card,
                text=str(grp["subtitle"]),
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color=C_MUTED,
                wraplength=410,
                justify="left",
            ).pack(anchor="w", padx=16, pady=(2, 10))

            pill = ctk.CTkFrame(
                card,
                fg_color=C_SUBCARD,
                corner_radius=8,
                border_width=1,
                border_color=C_BORDER,
            )
            pill.pack(anchor="w", padx=16, pady=(0, 14))
            stat_lbl = ctk.CTkLabel(
                pill,
                text="Not scanned yet",
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                text_color=C_MUTED,
            )
            stat_lbl.pack(padx=10, pady=4)
            self.group_stat_labels[gid] = stat_lbl

        return page

    def _build_large_files_page(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color="transparent")
        page.grid_rowconfigure(2, weight=1)
        page.grid_columnconfigure(0, weight=1)

        hdr = ctk.CTkFrame(page, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        ctk.CTkLabel(
            hdr,
            text="Large Files & Old Installers Finder",
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
            text_color=C_TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            hdr,
            text="Find forgotten huge files or old .exe/.zip setups and safely move them to Recycle Bin",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=C_MUTED,
        ).pack(anchor="w", pady=(2, 0))

        controls = ctk.CTkFrame(
            page, fg_color=C_CARD, corner_radius=12, border_width=1, border_color=C_BORDER
        )
        controls.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        controls.grid_columnconfigure(0, weight=1)

        row1 = ctk.CTkFrame(controls, fg_color="transparent")
        row1.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 8))
        ctk.CTkLabel(
            row1,
            text="Folder:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=C_TEXT,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkEntry(
            row1,
            textvariable=self.lf_folder_var,
            height=32,
            corner_radius=8,
            fg_color=C_SUBCARD,
            border_color=C_BORDER,
            text_color=C_TEXT,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        for label, target in (
            ("Downloads", Path.home() / "Downloads"),
            ("Desktop", Path.home() / "Desktop"),
            ("Browse...", None),
        ):
            cmd = (
                self._browse_large_files_folder
                if target is None
                else (lambda p=target: self.lf_folder_var.set(str(p)))
            )
            ctk.CTkButton(
                row1,
                text=label,
                width=80,
                height=30,
                corner_radius=8,
                fg_color=C_SUBCARD,
                hover_color=C_TAB_HOVER,
                border_width=1,
                border_color=C_BORDER,
                text_color=C_TEXT,
                command=cmd,
            ).pack(side="left", padx=(0, 6))

        row2 = ctk.CTkFrame(controls, fg_color="transparent")
        row2.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 12))
        ctk.CTkLabel(
            row2,
            text="Filter:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=C_TEXT,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
            row2,
            values=list(LARGE_FILE_PRESETS.keys()),
            variable=self.lf_preset_var,
            width=320,
            height=32,
            corner_radius=8,
            fg_color=C_SUBCARD,
            button_color=C_BLUE,
            button_hover_color=C_BLUE_HOVER,
            text_color=C_TEXT,
        ).pack(side="left")

        self.lf_scan_btn = ctk.CTkButton(
            row2,
            text="Find Large Files",
            width=142,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=C_BLUE,
            text_color="#ffffff",
            hover_color=C_BLUE_HOVER,
            command=self._start_large_file_scan,
        )
        self.lf_scan_btn.pack(side="right")

        table_card = ctk.CTkFrame(
            page, fg_color=C_CARD, corner_radius=12, border_width=1, border_color=C_BORDER
        )
        table_card.grid(row=2, column=0, sticky="nsew")
        table_card.grid_rowconfigure(0, weight=1)
        table_card.grid_rowconfigure(1, weight=0)
        table_card.grid_rowconfigure(2, weight=0)
        table_card.grid_columnconfigure(0, weight=1)

        wrap = tk.Frame(table_card, bd=0, highlightthickness=0)
        wrap.grid(row=0, column=0, sticky="nsew", padx=12, pady=(12, 8))
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        self.lf_tree = ttk.Treeview(
            wrap,
            columns=("name", "size", "modified", "path"),
            show="headings",
            style="Clean.Treeview",
        )
        self.lf_tree.heading("name", text="File Name")
        self.lf_tree.heading("size", text="Size")
        self.lf_tree.heading("modified", text="Modified")
        self.lf_tree.heading("path", text="Location")
        self.lf_tree.column("name", width=210, anchor="w")
        self.lf_tree.column("size", width=95, anchor="e")
        self.lf_tree.column("modified", width=130, anchor="center")
        self.lf_tree.column("path", width=360, anchor="w")

        lf_scroll = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=self.lf_tree.yview)
        self.lf_tree.configure(yscrollcommand=lf_scroll.set)
        self.lf_tree.grid(row=0, column=0, sticky="nsew")
        lf_scroll.grid(row=0, column=1, sticky="ns")

        lf_prog_row = ctk.CTkFrame(table_card, fg_color="transparent")
        lf_prog_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))
        self.lf_progress = ctk.CTkProgressBar(
            lf_prog_row, height=8, corner_radius=4, progress_color=C_BLUE
        )
        self.lf_progress.set(0)
        self.lf_progress.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkLabel(
            lf_prog_row,
            textvariable=self.lf_pct_var,
            width=44,
            anchor="e",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=C_BLUE_TEXT,
        ).pack(side="right")

        bottom = ctk.CTkFrame(table_card, fg_color="transparent")
        bottom.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 12))
        ctk.CTkLabel(
            bottom,
            textvariable=self.lf_status_var,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=C_MUTED,
        ).pack(side="left")

        ctk.CTkButton(
            bottom,
            text="Delete Permanently",
            width=140,
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=C_RED,
            text_color="#ffffff",
            hover_color=C_RED_HOVER,
            command=lambda: self._act_on_large_file(recycle=False),
        ).pack(side="right")

        ctk.CTkButton(
            bottom,
            text="Move to Recycle Bin",
            width=148,
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=C_GREEN,
            text_color="#ffffff",
            hover_color=C_GREEN_HOVER,
            command=lambda: self._act_on_large_file(recycle=True),
        ).pack(side="right", padx=(0, 8))

        ctk.CTkButton(
            bottom,
            text="Open in Explorer",
            width=126,
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=C_SUBCARD,
            hover_color=C_TAB_HOVER,
            border_width=1,
            border_color=C_BORDER,
            text_color=C_TEXT,
            command=self._open_selected_large_file,
        ).pack(side="right", padx=(0, 8))

        return page

    def _build_settings_page(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color="transparent")
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)

        # Quick Preferences & Tools Row
        prefs = ctk.CTkFrame(
            page, fg_color=C_CARD, corner_radius=12, border_width=1, border_color=C_BORDER
        )
        prefs.grid(row=0, column=0, sticky="ew", pady=(0, 12))

        p_inner = ctk.CTkFrame(prefs, fg_color="transparent")
        p_inner.pack(fill="x", padx=16, pady=12)

        ctk.CTkSwitch(
            p_inner,
            text="Auto-Scan on Startup",
            variable=self.autoscan_switch_var,
            command=self._toggle_autoscan,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=C_TEXT,
        ).pack(side="left", padx=(0, 16))

        ctk.CTkSwitch(
            p_inner,
            text="Auto-Check Updates",
            variable=self.autoupdate_switch_var,
            command=self._toggle_autoupdate,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=C_TEXT,
        ).pack(side="left", padx=(0, 16))

        ctk.CTkSwitch(
            p_inner,
            text="Alert Sounds",
            variable=self.sound_switch_var,
            command=self._toggle_sounds,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=C_TEXT,
        ).pack(side="left")

        ctk.CTkButton(
            p_inner,
            text="Export Report (.txt)",
            width=136,
            height=30,
            corner_radius=8,
            fg_color=C_BLUE,
            text_color="#ffffff",
            hover_color=C_BLUE_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._export_report,
        ).pack(side="right")

        ctk.CTkButton(
            p_inner,
            text="Flush DNS Cache",
            width=126,
            height=30,
            corner_radius=8,
            fg_color=C_SUBCARD,
            hover_color=C_TAB_HOVER,
            border_width=1,
            border_color=C_BORDER,
            text_color=C_TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._on_flush_dns,
        ).pack(side="right", padx=(0, 8))

        # Tabs for Exclusions, Custom Folders, History, Drives
        tabs = ctk.CTkTabview(
            page,
            fg_color=C_CARD,
            segmented_button_fg_color=C_SUBCARD,
            segmented_button_selected_color=C_BLUE,
            segmented_button_unselected_color=C_SUBCARD,
            corner_radius=12,
            border_width=1,
            border_color=C_BORDER,
        )
        tabs.grid(row=1, column=0, sticky="nsew")

        hist_tab = tabs.add("Cleanup History")
        ex_tab = tabs.add("Exclusions (Never Delete)")
        cu_tab = tabs.add("Custom Folders")
        drives_tab = tabs.add("All Drives")

        # History Tab
        hist_tab.grid_rowconfigure(1, weight=1)
        hist_tab.grid_columnconfigure(0, weight=1)
        h_top = ctk.CTkFrame(hist_tab, fg_color="transparent")
        h_top.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 6))
        ctk.CTkLabel(
            h_top,
            text="Recent cleanup sessions & freed space",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=C_MUTED,
        ).pack(side="left")
        ctk.CTkButton(
            h_top,
            text="Clear History",
            width=104,
            height=26,
            corner_radius=6,
            fg_color=C_SUBCARD,
            hover_color=C_TAB_HOVER,
            border_width=1,
            border_color=C_BORDER,
            text_color=C_TEXT,
            command=self._clear_history,
        ).pack(side="right")

        self.history_scroll = ctk.CTkScrollableFrame(hist_tab, fg_color="transparent")
        self.history_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)

        # Exclusions Tab
        ex_tab.grid_rowconfigure(1, weight=1)
        ex_tab.grid_columnconfigure(0, weight=1)
        ex_top = ctk.CTkFrame(ex_tab, fg_color="transparent")
        ex_top.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 6))
        ctk.CTkLabel(
            ex_top,
            text="Files or folders listed here are completely skipped during scans and cleans",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=C_MUTED,
        ).pack(side="left")
        ctk.CTkButton(
            ex_top, text="+ File", width=66, height=28, corner_radius=6, command=self._add_exclusion_file
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            ex_top, text="+ Folder", width=78, height=28, corner_radius=6, command=self._add_exclusion_folder
        ).pack(side="right")

        self.exclusions_scroll = ctk.CTkScrollableFrame(ex_tab, fg_color="transparent")
        self.exclusions_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)

        # Custom Folders Tab
        cu_tab.grid_rowconfigure(1, weight=1)
        cu_tab.grid_columnconfigure(0, weight=1)
        cu_top = ctk.CTkFrame(cu_tab, fg_color="transparent")
        cu_top.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 6))
        ctk.CTkLabel(
            cu_top,
            text="Extra folders included inside 'System & App Cache'",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=C_MUTED,
        ).pack(side="left")
        ctk.CTkButton(
            cu_top,
            text="+ Add Folder",
            width=102,
            height=28,
            corner_radius=6,
            fg_color=C_GREEN,
            hover_color=C_GREEN_HOVER,
            command=self._add_custom_folder,
        ).pack(side="right")

        self.custom_scroll = ctk.CTkScrollableFrame(cu_tab, fg_color="transparent")
        self.custom_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)

        # Drives Tab
        drives_tab.grid_rowconfigure(0, weight=1)
        drives_tab.grid_columnconfigure(0, weight=1)
        self.drives_scroll = ctk.CTkScrollableFrame(drives_tab, fg_color="transparent")
        self.drives_scroll.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)

        self._refresh_settings_lists()
        self._refresh_history_list()
        return page

    def _build_about_page(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color="transparent")
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)

        hero = ctk.CTkFrame(
            page, fg_color=C_CARD, corner_radius=14, border_width=1, border_color=C_BORDER
        )
        hero.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        inner = ctk.CTkFrame(hero, fg_color="transparent")
        inner.pack(fill="x", padx=20, pady=18)

        if self._logo_hero_img is not None:
            ctk.CTkLabel(inner, text="", image=self._logo_hero_img).pack(side="left", padx=(0, 16))
        else:
            avatar = ctk.CTkFrame(inner, width=68, height=68, corner_radius=16, fg_color=C_BLUE)
            avatar.pack(side="left", padx=(0, 16))
            avatar.pack_propagate(False)
            ctk.CTkLabel(
                avatar,
                text="CX",
                font=ctk.CTkFont(family="Segoe UI", size=24, weight="bold"),
                text_color="#ffffff",
            ).place(relx=0.5, rely=0.5, anchor="center")

        info = ctk.CTkFrame(inner, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True)

        t_row = ctk.CTkFrame(info, fg_color="transparent")
        t_row.pack(fill="x")
        ctk.CTkLabel(
            t_row,
            text=DEVELOPER_INFO["app_name"],
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
            text_color=C_TEXT,
        ).pack(side="left")
        ctk.CTkLabel(
            t_row,
            text=DEVELOPER_INFO["version"],
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=C_BLUE_TEXT,
            fg_color=C_SUBCARD,
            corner_radius=6,
            padx=8,
            pady=2,
        ).pack(side="left", padx=(10, 0))

        ctk.CTkLabel(
            info,
            text=f"Developed by {DEVELOPER_INFO['developer_name']}  •  {DEVELOPER_INFO['company_name']}",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=C_GREEN_TEXT,
        ).pack(anchor="w", pady=(4, 2))
        ctk.CTkLabel(
            info,
            text=f"{DEVELOPER_INFO['tagline']}  |  {DEVELOPER_INFO['copyright']}",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=C_MUTED,
        ).pack(anchor="w")

        cols = ctk.CTkFrame(page, fg_color="transparent")
        cols.grid(row=1, column=0, sticky="nsew")
        cols.grid_rowconfigure(0, weight=1)
        cols.grid_columnconfigure(0, weight=1, uniform="abt")
        cols.grid_columnconfigure(1, weight=1, uniform="abt")

        # Left: Safety
        left = ctk.CTkFrame(
            cols, fg_color=C_CARD, corner_radius=12, border_width=1, border_color=C_BORDER
        )
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        ctk.CTkLabel(
            left,
            text="Safety Guarantees",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            text_color=C_TEXT,
        ).pack(anchor="w", padx=16, pady=(14, 10))

        for heading, detail in (
            ("Preview First", "Nothing is deleted until you scan and confirm."),
            ("Privacy Safe", "Browser passwords, cookies, and history are never touched."),
            ("In-Use Protection", "Active files locked by running apps are safely skipped."),
            ("Recycle Bin Safety", "Large Files Finder lets you move files to Recycle Bin first."),
        ):
            row = ctk.CTkFrame(
                left, fg_color=C_SUBCARD, corner_radius=8, border_width=1, border_color=C_BORDER
            )
            row.pack(fill="x", padx=14, pady=(0, 8))
            ctk.CTkLabel(
                row,
                text=heading,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                text_color=C_BLUE_TEXT,
            ).pack(anchor="w", padx=12, pady=(8, 1))
            ctk.CTkLabel(
                row,
                text=detail,
                font=ctk.CTkFont(family="Segoe UI", size=11),
                text_color=C_MUTED,
            ).pack(anchor="w", padx=12, pady=(0, 8))

        # Right: Developer & Channels
        right = ctk.CTkFrame(
            cols, fg_color=C_CARD, corner_radius=12, border_width=1, border_color=C_BORDER
        )
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        ctk.CTkLabel(
            right,
            text="Developer & Channels",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            text_color=C_TEXT,
        ).pack(anchor="w", padx=16, pady=(14, 10))

        for key_label, val_label in (
            ("Developer", DEVELOPER_INFO["developer_name"]),
            ("Company", DEVELOPER_INFO["company_name"]),
            ("Runtime", f"Python {platform.python_version()}  •  CustomTkinter {ctk.__version__}"),
            ("Privilege", "Administrator" if is_admin() else "Standard User"),
        ):
            item = ctk.CTkFrame(
                right, fg_color=C_SUBCARD, corner_radius=8, border_width=1, border_color=C_BORDER
            )
            item.pack(fill="x", padx=14, pady=(0, 6))
            ctk.CTkLabel(
                item,
                text=key_label,
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                text_color=C_MUTED,
            ).pack(side="left", padx=12, pady=8)
            ctk.CTkLabel(
                item,
                text=val_label,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                text_color=C_TEXT,
            ).pack(side="right", padx=12, pady=8)

        links_box = ctk.CTkFrame(right, fg_color="transparent")
        links_box.pack(fill="x", padx=14, pady=(10, 14))

        for btn_text, url, fg, hover in (
            ("Join Telegram (@EarnifyXAutomationIN)", DEVELOPER_INFO["channel_url"], C_BLUE, C_BLUE_HOVER),
            ("Join WhatsApp Channel", DEVELOPER_INFO["whatsapp_url"], C_GREEN, C_GREEN_HOVER),
            ("View Source on GitHub", DEVELOPER_INFO["github_url"], C_SUBCARD, C_TAB_HOVER),
            ("Visit Website", DEVELOPER_INFO["website_url"], C_BLUE, C_BLUE_HOVER),
        ):
            if url:
                is_neutral = fg == C_SUBCARD
                ctk.CTkButton(
                    links_box,
                    text=btn_text,
                    height=32,
                    corner_radius=8,
                    font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                    fg_color=fg,
                    text_color=C_TEXT if is_neutral else "#ffffff",
                    border_width=1 if is_neutral else 0,
                    border_color=C_BORDER,
                    hover_color=hover,
                    command=lambda u=url: webbrowser.open(u),
                ).pack(fill="x", pady=(0, 7))

        action_btns = ctk.CTkFrame(links_box, fg_color="transparent")
        action_btns.pack(fill="x")

        self.check_update_btn = ctk.CTkButton(
            action_btns,
            text="Check for Updates",
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=C_BLUE,
            hover_color=C_BLUE_HOVER,
            text_color="#ffffff",
            command=lambda: self._start_update_check(silent=False),
        )
        self.check_update_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            action_btns,
            text="Copy Developer Info",
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=C_SUBCARD,
            hover_color=C_TAB_HOVER,
            border_width=1,
            border_color=C_BORDER,
            text_color=C_TEXT,
            command=self._copy_developer_info,
        ).pack(side="right", fill="x", expand=True)

        upd_prog_row = ctk.CTkFrame(links_box, fg_color="transparent")
        upd_prog_row.pack(fill="x", pady=(8, 0))
        self.update_progress = ctk.CTkProgressBar(
            upd_prog_row, height=7, corner_radius=4, progress_color=C_GREEN
        )
        self.update_progress.set(0)
        self.update_progress.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkLabel(
            upd_prog_row,
            textvariable=self.update_pct_var,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=C_MUTED,
        ).pack(side="right")

        return page

    def _select_page(self, page_key: str) -> None:
        for key, frame in self.pages.items():
            if key == page_key:
                frame.grid(row=0, column=0, sticky="nsew")
            else:
                frame.grid_forget()
        for key, btn in self.nav_buttons.items():
            is_active = key == page_key
            btn.configure(
                fg_color=C_TAB_ACTIVE if is_active else "transparent",
                text_color="#ffffff" if is_active else C_TEXT,
            )

    def _apply_treeview_theme(self) -> None:
        is_dark = ctk.get_appearance_mode().lower() == "dark"
        bg = "#1e293b" if is_dark else "#f8fafc"
        head_bg = "#151f32" if is_dark else "#e2e8f0"
        fg = "#f8fafc" if is_dark else "#0f172a"
        sel_bg = "#0284c7" if is_dark else "#bae6fd"
        sel_fg = "#ffffff" if is_dark else "#0f172a"

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Clean.Treeview",
            background=bg,
            fieldbackground=bg,
            foreground=fg,
            borderwidth=0,
            rowheight=28,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Clean.Treeview.Heading",
            background=head_bg,
            foreground=fg,
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Clean.Treeview",
            background=[("selected", sel_bg)],
            foreground=[("selected", sel_fg)],
        )

    def _refresh_drive_status(self) -> None:
        total, used, free = get_drive_usage("C:\\")
        ratio = (used / total) if total > 0 else 0.0
        self.hero_drive_bar.set(min(1.0, max(0.0, ratio)))
        self.hero_drive_bar.configure(progress_color=C_AMBER if ratio > 0.85 else C_BLUE)
        self.drive_summary_var.set(f"{format_size(free)} free of {format_size(total)}")
        if not self.scan_results and not self.is_busy:
            pct = int(round(ratio * 100))
            self._update_gauge(
                ratio,
                f"{pct}%",
                "C: USED",
                accent="#f59e0b" if ratio > 0.85 else "#38bdf8",
            )

        for child in self.drives_scroll.winfo_children():
            child.destroy()
        for label, d_tot, d_used, d_free in get_all_drives_usage():
            d_ratio = (d_used / d_tot) if d_tot > 0 else 0.0
            card = ctk.CTkFrame(
                self.drives_scroll,
                fg_color=C_SUBCARD,
                corner_radius=10,
                border_width=1,
                border_color=C_BORDER,
            )
            card.pack(fill="x", padx=4, pady=(0, 8))
            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=12, pady=(10, 4))
            ctk.CTkLabel(
                top,
                text=f"Drive {label}",
                font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
                text_color=C_TEXT,
            ).pack(side="left")
            ctk.CTkLabel(
                top,
                text=f"{format_size(d_free)} free of {format_size(d_tot)}",
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color=C_MUTED,
            ).pack(side="right")
            bar = ctk.CTkProgressBar(
                card,
                height=8,
                corner_radius=4,
                progress_color=C_AMBER if d_ratio > 0.85 else C_BLUE,
            )
            bar.set(min(1.0, max(0.0, d_ratio)))
            bar.pack(fill="x", padx=12, pady=(0, 10))

    def _categories_for_group(self, group_id: str) -> list[CleanCategory]:
        grp = next((g for g in FRIENDLY_GROUPS if g["id"] == group_id), None)
        if not grp:
            return []
        ids = set(grp["category_ids"])  # type: ignore[arg-type]
        matched = [cat for cat in self.categories if cat.id in ids]
        if group_id == "system_cache":
            matched.extend(cat for cat in self.categories if cat.is_custom)
        return matched

    def _selected_categories(self) -> list[CleanCategory]:
        selected: list[CleanCategory] = []
        for grp in FRIENDLY_GROUPS:
            gid = str(grp["id"])
            if self.group_vars[gid].get():
                selected.extend(self._categories_for_group(gid))
        return selected

    def _update_gauge(
        self,
        ratio: float,
        value_text: str,
        caption_text: str,
        accent: str = "#38bdf8",
    ) -> None:
        """Render an anti-aliased 2x supersampled circular ring gauge."""
        self.gauge_value_var.set(value_text)
        self.gauge_caption_var.set(caption_text)
        if Image is None or ImageDraw is None or not hasattr(self, "gauge_ring_label"):
            return

        size = 288  # 2x supersampling -> 144px
        is_dark = ctk.get_appearance_mode().lower() == "dark"
        track_color = "#1e293b" if is_dark else "#e2e8f0"
        inner_fill = "#101829" if is_dark else "#ffffff"

        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        pad = 22
        bbox = (pad, pad, size - pad, size - pad)

        # Track circle
        draw.arc(bbox, start=0, end=360, fill=track_color, width=22)

        # Progress arc starting at 12 o'clock (-90 deg)
        clamped = min(1.0, max(0.0, ratio))
        if clamped > 0.0:
            span = clamped * 360.0
            draw.arc(bbox, start=-90, end=-90 + span, fill=accent, width=22)

        # Subtle inner halo ring
        halo_pad = 50
        draw.ellipse(
            (halo_pad, halo_pad, size - halo_pad, size - halo_pad),
            fill=inner_fill,
        )

        smooth = img.resize((144, 144), Image.Resampling.LANCZOS)
        self._gauge_ctk_img = ctk.CTkImage(light_image=smooth, dark_image=smooth, size=(144, 144))
        self.gauge_ring_label.configure(image=self._gauge_ctk_img)

    def _refresh_hero_totals(self) -> None:
        total_bytes = 0
        total_files = 0
        for grp in FRIENDLY_GROUPS:
            gid = str(grp["id"])
            grp_cats = self._categories_for_group(gid)
            grp_bytes = 0
            grp_files = 0
            scanned_any = False
            for cat in grp_cats:
                res = self.scan_results.get(cat.id)
                if res is not None:
                    scanned_any = True
                    grp_bytes += res.total_size
                    grp_files += res.file_count

            lbl = self.group_stat_labels[gid]
            if not scanned_any:
                lbl.configure(text="Not scanned yet", text_color=C_MUTED)
            elif grp_files == 0:
                lbl.configure(text="Clean (0 B)", text_color=C_GREEN_TEXT)
            else:
                lbl.configure(
                    text=f"{format_size(grp_bytes)}  •  {grp_files:,} files",
                    text_color=C_BLUE_TEXT,
                )

            if self.group_vars[gid].get():
                total_bytes += grp_bytes
                total_files += grp_files

        if self.scan_results and not self.is_busy:
            if total_files > 0:
                self.hero_headline_var.set(f"{format_size(total_bytes)} Ready to Clean")
                self.hero_sub_var.set(
                    f"Found {total_files:,} temporary or cache files across your selected categories."
                )
                self._update_gauge(1.0, format_size(total_bytes), "JUNK FOUND", accent="#38bdf8")
                self.clean_btn.configure(
                    text=f"Clean Now ({format_size(total_bytes)})",
                    state="normal",
                    fg_color=C_GREEN,
                    text_color="#ffffff",
                )
            else:
                self.hero_headline_var.set("Your PC Looks Clean!")
                self.hero_sub_var.set("No eligible junk files found in your selected categories.")
                self._update_gauge(1.0, "100%", "PC CLEAN", accent="#10b981")
                self.clean_btn.configure(
                    text="Clean Now",
                    state="disabled",
                    fg_color=C_DISABLED_BTN,
                    text_color=C_DISABLED_TEXT,
                )

    def _set_busy(self, busy: bool) -> None:
        self.is_busy = busy
        self.scan_btn.configure(
            state="disabled" if busy else "normal",
            fg_color=C_DISABLED_BTN if busy else C_BLUE,
            text_color=C_DISABLED_TEXT if busy else "#ffffff",
        )
        self.cancel_btn.configure(
            state="normal" if busy else "disabled",
            fg_color=C_RED if busy else C_DISABLED_BTN,
            text_color="#ffffff" if busy else C_DISABLED_TEXT,
        )
        self.age_menu.configure(state="disabled" if busy else "normal")
        if busy:
            self.clean_btn.configure(
                state="disabled",
                fg_color=C_DISABLED_BTN,
                text_color=C_DISABLED_TEXT,
            )
        else:
            self._refresh_hero_totals()

    def _add_log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.activity_logs.append(f"[{stamp}] {message}")
        self.activity_logs = self.activity_logs[-200:]

    def _start_scan(self) -> None:
        selected = self._selected_categories()
        if not selected:
            self._show_alert("Please turn ON at least one category card to scan.", level="warning")
            return

        self.cancel_event.clear()
        self.scan_results.clear()
        for lbl in self.group_stat_labels.values():
            lbl.configure(text="Scanning...", text_color=C_MUTED)

        min_age = AGE_OPTIONS.get(self.age_var.get(), 24.0)
        exclusions = list(self.config.exclusions)
        self.progress.configure(progress_color=C_BLUE)
        self.progress.set(0)
        self.progress_pct_var.set("0%")
        self._update_gauge(0.0, "0%", "SCANNING", accent="#38bdf8")
        self.hero_headline_var.set("Scanning Your PC...")
        self.hero_sub_var.set("Checking temporary and cache folders safely without deleting anything.")
        self.status_var.set(f"0% done  •  100% left  •  Scanning {len(selected)} locations...")
        self._set_busy(True)
        self._add_log(f"Started scan ({self.age_var.get()}).")

        def worker() -> None:
            completed = 0

            def on_cat_done(cat: CleanCategory, res: CategoryScanResult) -> None:
                nonlocal completed
                completed += 1
                self.ui_queue.put(("scan_progress", (completed, len(selected), cat, res)))

            results = scan_categories(
                selected,
                min_age_hours=min_age,
                exclusions=exclusions,
                progress_cb=on_cat_done,
                cancel_check=self.cancel_event.is_set,
            )
            self.ui_queue.put(("scan_done", (results, self.cancel_event.is_set())))

        threading.Thread(target=worker, daemon=True).start()

    def _start_clean(self) -> None:
        selected = self._selected_categories()
        eligible_results = [
            self.scan_results[cat.id]
            for cat in selected
            if cat.id in self.scan_results and self.scan_results[cat.id].file_count > 0
        ]
        if not eligible_results:
            self._show_alert("Nothing to clean yet — click 'Scan PC Now' first.", level="info")
            return

        total_bytes = sum(r.total_size for r in eligible_results)
        total_files = sum(r.file_count for r in eligible_results)
        if not messagebox.askyesno(
            "Confirm Cleanup",
            f"Ready to clean {total_files:,} files ({format_size(total_bytes)})?\n\n"
            "Files currently in use by running apps will be safely skipped.",
        ):
            return

        self.cancel_event.clear()
        min_age = AGE_OPTIONS.get(self.age_var.get(), 24.0)
        exclusions = list(self.config.exclusions)
        self.progress.configure(progress_color=C_GREEN)
        self.progress.set(0)
        self.progress_pct_var.set("0%")
        self._update_gauge(0.0, "0%", "CLEANING", accent="#10b981")
        self.hero_headline_var.set("Cleaning in Progress...")
        self.hero_sub_var.set("Safely removing selected temporary and cache files.")
        self.status_var.set(f"0% done  •  100% left  •  Cleaning {total_files:,} files...")
        self._set_busy(True)
        self._add_log(f"Started cleaning {total_files:,} items ({format_size(total_bytes)}).")

        def worker() -> None:
            def on_progress(done: int, total: int, current_name: str) -> None:
                self.ui_queue.put(("clean_progress", (done, total, current_name)))

            clean_res = clean_scan_results(
                eligible_results,
                min_age_hours=min_age,
                exclusions=exclusions,
                progress_cb=on_progress,
                cancel_check=self.cancel_event.is_set,
            )
            self.ui_queue.put(("clean_done", (clean_res, self.cancel_event.is_set())))

        threading.Thread(target=worker, daemon=True).start()

    def _cancel_operation(self) -> None:
        self.cancel_event.set()
        self.status_var.set("Cancelling...")
        self._add_log("Operation cancelled by user.")

    def _open_details_window(self) -> None:
        if self.details_window is not None and self.details_window.winfo_exists():
            self.details_window.focus()
            return

        win = ctk.CTkToplevel(self.root)
        win.title(f"{DEVELOPER_INFO['app_name']} — Scanned File Details & Activity Log")
        win.geometry("760x500")
        win.configure(fg_color=C_BG)
        self._apply_window_icon(win)
        win.after(250, lambda: self._apply_window_icon(win))
        self.details_window = win

        tabs = ctk.CTkTabview(
            win,
            fg_color=C_CARD,
            segmented_button_fg_color=C_SUBCARD,
            segmented_button_selected_color=C_BLUE,
            segmented_button_unselected_color=C_SUBCARD,
            corner_radius=12,
        )
        tabs.pack(fill="both", expand=True, padx=14, pady=14)
        p_tab = tabs.add("Largest Items Preview")
        l_tab = tabs.add("Activity Log")

        p_tab.grid_rowconfigure(0, weight=1)
        p_tab.grid_columnconfigure(0, weight=1)

        wrap = tk.Frame(p_tab, bd=0, highlightthickness=0)
        wrap.grid(row=0, column=0, sticky="nsew")
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        tree = ttk.Treeview(
            wrap,
            columns=("category", "name", "size"),
            show="headings",
            style="Clean.Treeview",
        )
        tree.heading("category", text="Category")
        tree.heading("name", text="File / Folder")
        tree.heading("size", text="Size")
        tree.column("category", width=180, anchor="w")
        tree.column("name", width=360, anchor="w")
        tree.column("size", width=100, anchor="e")

        scroll = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        row_targets: dict[str, tuple[CleanCategory, Path | None]] = {}
        entries: list[tuple[int, CleanCategory, str, Path | None]] = []
        for cat in self._selected_categories():
            res = self.scan_results.get(cat.id)
            if not res:
                continue
            for name, size, path_obj in res.largest_entries:
                entries.append((size, cat, name, path_obj))
        entries.sort(reverse=True, key=lambda x: x[0])
        for size, cat, name, path_obj in entries[:60]:
            rid = tree.insert("", tk.END, values=(cat.name, name, format_size(size)))
            row_targets[rid] = (cat, path_obj)

        menu = tk.Menu(win, tearoff=0)

        def selected_target() -> tuple[CleanCategory, Path] | None:
            sel = tree.selection()
            if not sel:
                return None
            info = row_targets.get(sel[0])
            if not info or info[1] is None:
                return None
            return info[0], info[1]

        def ctx_open() -> None:
            s = selected_target()
            if s:
                open_in_explorer(s[1])

        def ctx_delete() -> None:
            s = selected_target()
            if not s:
                return
            cat, target_path = s
            if not messagebox.askyesno("Delete Item", f"Delete '{target_path.name}'?\n\n{target_path}"):
                return
            deleted, freed, skipped = delete_single_path(
                target_path, cat.paths, exclusions=self.config.exclusions
            )
            self._show_alert(
                f"Deleted '{target_path.name}' ({format_size(freed)} freed, {skipped} skipped).",
                level="success" if deleted > 0 else "warning",
            )
            if freed > 0:
                self.config.lifetime_freed_bytes += freed
                save_config(self.config)
                self.lifetime_var.set(format_size(self.config.lifetime_freed_bytes))
                self._refresh_drive_status()
            win.destroy()
            self._start_scan()

        def ctx_exclude() -> None:
            s = selected_target()
            if not s:
                return
            self._add_exclusion_path(str(s[1]))
            win.destroy()
            self._start_scan()

        menu.add_command(label="Open in Explorer", command=ctx_open)
        menu.add_command(label="Delete Only This Item", command=ctx_delete)
        menu.add_separator()
        menu.add_command(label="Add to Exclusions (Never Delete)", command=ctx_exclude)

        def on_rclick(event: tk.Event) -> None:
            rid = tree.identify_row(event.y)
            if not rid:
                return
            tree.selection_set(rid)
            if row_targets.get(rid, (None, None))[1] is not None:
                menu.tk_popup(event.x_root, event.y_root)

        tree.bind("<Button-3>", on_rclick)

        ctk.CTkLabel(
            p_tab,
            text="Right-click any item to open in Explorer, delete individually, or protect it.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=C_MUTED,
        ).grid(row=1, column=0, sticky="w", pady=(6, 0))

        log_box = ctk.CTkTextbox(
            l_tab,
            fg_color=C_SUBCARD,
            text_color=C_TEXT,
            corner_radius=8,
            font=ctk.CTkFont(family="Consolas", size=11),
        )
        log_box.pack(fill="both", expand=True)
        log_box.insert("end", "\n".join(self.activity_logs) or "No activity yet.")
        log_box.configure(state="disabled")

    def _toggle_theme(self) -> None:
        new_mode = "Dark" if self.theme_switch_var.get() else "Light"
        ctk.set_appearance_mode(new_mode)
        self.config.theme = new_mode
        save_config(self.config)
        self._apply_treeview_theme()
        self._refresh_drive_status()
        self._refresh_hero_totals()

    def _toggle_autoscan(self) -> None:
        self.config.auto_scan_on_start = bool(self.autoscan_switch_var.get())
        save_config(self.config)
        self._show_alert(
            f"Auto-Scan on Startup {'enabled' if self.config.auto_scan_on_start else 'disabled'}.",
            level="info",
            chime=False,
        )

    def _toggle_sounds(self) -> None:
        self.config.alert_sounds = bool(self.sound_switch_var.get())
        save_config(self.config)
        self._show_alert(
            f"Alert Sounds {'enabled' if self.config.alert_sounds else 'muted'}.",
            level="info",
            chime=self.config.alert_sounds,
        )

    def _toggle_autoupdate(self) -> None:
        self.config.auto_check_updates = bool(self.autoupdate_switch_var.get())
        save_config(self.config)
        self._show_alert(
            f"Auto-Check Updates {'enabled' if self.config.auto_check_updates else 'disabled'}.",
            level="info",
            chime=False,
        )

    def _start_update_check(self, silent: bool = False) -> None:
        if hasattr(self, "check_update_btn"):
            self.check_update_btn.configure(state="disabled", text="Checking...")
        if not silent:
            self._show_alert("Checking GitHub for CleanifyX updates...", level="info", chime=False)

        def worker() -> None:
            try:
                info = check_for_updates(APP_VERSION, GITHUB_REPO)
                self.ui_queue.put(("update_check_done", (info, silent, None)))
            except Exception as exc:  # pragma: no cover - network error path
                self.ui_queue.put(("update_check_done", (None, silent, str(exc))))

        threading.Thread(target=worker, daemon=True).start()

    def _install_update(self, info: UpdateInfo) -> None:
        if hasattr(self, "check_update_btn"):
            self.check_update_btn.configure(state="disabled", text="Updating...")
        self.update_progress.set(0)
        self.update_pct_var.set("0% (100% left)")
        self._show_alert(
            f"Downloading CleanifyX v{info.latest_version}...", level="info", chime=False, duration_ms=0
        )

        def worker() -> None:
            try:
                def on_dl_progress(downloaded: int, total: int) -> None:
                    self.ui_queue.put(("update_download_progress", (downloaded, total)))

                needs_restart, msg = download_and_install_update(info, progress_cb=on_dl_progress)
                self.ui_queue.put(("update_install_done", (needs_restart, msg, None)))
            except Exception as exc:  # pragma: no cover - network error path
                self.ui_queue.put(("update_install_done", (False, "", str(exc))))

        threading.Thread(target=worker, daemon=True).start()

    def _on_age_changed(self, value: str) -> None:
        self.config.age_label = value
        save_config(self.config)
        self._show_alert(f"Filter updated: {value}", level="info", chime=False)

    def _on_restart_admin(self) -> None:
        if relaunch_as_admin(Path(__file__).resolve()):
            self.root.destroy()
        else:
            self._show_alert("Administrator elevation was cancelled.", level="warning")

    def _on_flush_dns(self) -> None:
        ok, msg = flush_dns_cache()
        self._add_log(f"DNS Flush: {msg}")
        self._show_alert(
            "Windows DNS cache flushed successfully!" if ok else f"DNS Flush: {msg}",
            level="success" if ok else "warning",
        )

    def _export_report(self) -> None:
        save_path = filedialog.asksaveasfilename(
            title="Export Cleanup Report",
            defaultextension=".txt",
            initialfile=f"cleanup_report_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not save_path:
            return
        export_history_report(self.config, Path(save_path))
        self._show_alert(f"Report exported to {Path(save_path).name}", level="success")

    def _copy_developer_info(self) -> None:
        info_text = (
            f"{DEVELOPER_INFO['app_name']} ({DEVELOPER_INFO['version']})\n"
            f"Developer: {DEVELOPER_INFO['developer_name']}\n"
            f"Company: {DEVELOPER_INFO['company_name']}\n"
            f"Telegram: {DEVELOPER_INFO['channel_url']}\n"
            f"WhatsApp: {DEVELOPER_INFO['whatsapp_url']}"
        )
        self.root.clipboard_clear()
        self.root.clipboard_append(info_text)
        self._show_alert("Developer details copied to clipboard!", level="success")

    def _refresh_settings_lists(self) -> None:
        for child in self.exclusions_scroll.winfo_children():
            child.destroy()
        for child in self.custom_scroll.winfo_children():
            child.destroy()

        if not self.config.exclusions:
            ctk.CTkLabel(
                self.exclusions_scroll,
                text="No exclusions added yet.",
                text_color=C_MUTED,
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).pack(pady=16)
        else:
            for p_str in self.config.exclusions:
                self._render_path_row(
                    self.exclusions_scroll, p_str, lambda p=p_str: self._remove_exclusion(p)
                )

        if not self.config.custom_folders:
            ctk.CTkLabel(
                self.custom_scroll,
                text="No custom cleanup folders added.",
                text_color=C_MUTED,
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).pack(pady=16)
        else:
            for p_str in self.config.custom_folders:
                self._render_path_row(
                    self.custom_scroll, p_str, lambda p=p_str: self._remove_custom_folder(p)
                )

    def _render_path_row(
        self, parent: ctk.CTkScrollableFrame, path_str: str, on_remove: callable
    ) -> None:
        row = ctk.CTkFrame(
            parent, fg_color=C_SUBCARD, corner_radius=8, border_width=1, border_color=C_BORDER
        )
        row.pack(fill="x", padx=4, pady=(0, 6))
        ctk.CTkLabel(
            row,
            text=path_str,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=C_TEXT,
            anchor="w",
        ).pack(side="left", fill="x", expand=True, padx=10, pady=8)
        ctk.CTkButton(
            row,
            text="Remove",
            width=66,
            height=24,
            corner_radius=6,
            fg_color=C_RED,
            text_color="#ffffff",
            hover_color=C_RED_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            command=on_remove,
        ).pack(side="right", padx=8, pady=6)

    def _add_exclusion_folder(self) -> None:
        selected = filedialog.askdirectory(title="Select Folder to Exclude")
        if selected:
            self._add_exclusion_path(selected)

    def _add_exclusion_file(self) -> None:
        selected = filedialog.askopenfilename(title="Select File to Exclude")
        if selected:
            self._add_exclusion_path(selected)

    def _add_exclusion_path(self, path_str: str) -> None:
        norm = str(Path(path_str))
        if norm not in self.config.exclusions:
            self.config.exclusions.append(norm)
            save_config(self.config)
            self._refresh_settings_lists()
            self._add_log(f"Added exclusion: {norm}")
            self._show_alert(f"Protected from deletion: {Path(norm).name}", level="info")

    def _remove_exclusion(self, path_str: str) -> None:
        self.config.exclusions = [p for p in self.config.exclusions if p != path_str]
        save_config(self.config)
        self._refresh_settings_lists()
        self._show_alert(f"Removed exclusion: {Path(path_str).name}", level="info", chime=False)

    def _add_custom_folder(self) -> None:
        selected = filedialog.askdirectory(title="Select Custom Folder to Clean")
        if not selected:
            return
        norm = str(Path(selected))
        if norm not in self.config.custom_folders:
            self.config.custom_folders.append(norm)
            save_config(self.config)
            self.categories = build_categories(self.config.custom_folders)
            self._refresh_settings_lists()
            self._show_alert(f"Added custom folder: {Path(norm).name}", level="success")

    def _remove_custom_folder(self, path_str: str) -> None:
        self.config.custom_folders = [p for p in self.config.custom_folders if p != path_str]
        save_config(self.config)
        self.categories = build_categories(self.config.custom_folders)
        self._refresh_settings_lists()
        self._refresh_hero_totals()
        self._show_alert(f"Removed custom folder: {Path(path_str).name}", level="info", chime=False)

    def _refresh_history_list(self) -> None:
        for child in self.history_scroll.winfo_children():
            child.destroy()

        if not self.config.history:
            ctk.CTkLabel(
                self.history_scroll,
                text="No cleanup runs recorded yet.",
                text_color=C_MUTED,
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).pack(pady=24)
            return

        for entry in reversed(self.config.history):
            card = ctk.CTkFrame(
                self.history_scroll,
                fg_color=C_SUBCARD,
                corner_radius=10,
                border_width=1,
                border_color=C_BORDER,
            )
            card.pack(fill="x", padx=4, pady=(0, 6))
            ctk.CTkLabel(
                card,
                text=entry.timestamp,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                text_color=C_TEXT,
            ).pack(side="left", padx=14, pady=9)
            ctk.CTkLabel(
                card,
                text=(
                    f"{format_size(entry.freed_bytes)} freed  |  "
                    f"{entry.deleted_files:,} files, {entry.deleted_dirs:,} folders deleted  |  "
                    f"{entry.skipped_files:,} skipped"
                ),
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color=C_GREEN_TEXT,
            ).pack(side="right", padx=14, pady=9)

    def _clear_history(self) -> None:
        self.config.history.clear()
        save_config(self.config)
        self._refresh_history_list()
        self._show_alert("Cleanup history cleared.", level="info", chime=False)

    def _browse_large_files_folder(self) -> None:
        selected = filedialog.askdirectory(title="Select Folder to Scan for Large Files")
        if selected:
            self.lf_folder_var.set(selected)

    def _start_large_file_scan(self) -> None:
        target = Path(self.lf_folder_var.get().strip())
        if not target.exists() or not target.is_dir():
            self._show_alert("Please select an existing folder to scan.", level="warning")
            return
        min_mb, exts = LARGE_FILE_PRESETS.get(self.lf_preset_var.get(), (50.0, ()))
        self.lf_scan_btn.configure(state="disabled", text="Scanning...")
        self.lf_progress.set(0)
        self.lf_pct_var.set("0%")
        self.lf_status_var.set(f"0% done  •  100% left  •  Scanning {target}...")
        exclusions = list(self.config.exclusions)

        def worker() -> None:
            def on_lf_progress(done_dirs: int, total_dirs: int, folder_name: str) -> None:
                self.ui_queue.put(("large_files_progress", (done_dirs, total_dirs, folder_name)))

            found = scan_large_files(
                target,
                min_size_mb=min_mb,
                extensions=exts,
                exclusions=exclusions,
                progress_cb=on_lf_progress,
            )
            self.ui_queue.put(("large_files_done", found))

        threading.Thread(target=worker, daemon=True).start()

    def _populate_large_files_tree(self, entries: list[LargeFileEntry]) -> None:
        for row_id in self.lf_tree.get_children():
            self.lf_tree.delete(row_id)
        self.large_file_rows.clear()
        total_size = 0
        for entry in entries:
            total_size += entry.size
            modified = datetime.fromtimestamp(entry.mtime).strftime("%Y-%m-%d %H:%M")
            row_id = self.lf_tree.insert(
                "",
                tk.END,
                values=(entry.path.name, format_size(entry.size), modified, str(entry.path.parent)),
            )
            self.large_file_rows[row_id] = entry

        msg = f"Found {len(entries)} large files ({format_size(total_size)})."
        self.lf_status_var.set(msg)
        self._show_alert(
            msg if entries else "No large files matched your filter in that folder.",
            level="info" if entries else "success",
        )

    def _selected_large_file(self) -> tuple[str, LargeFileEntry] | None:
        sel = self.lf_tree.selection()
        if not sel:
            self._show_alert("Please select a file from the list first.", level="warning")
            return None
        row_id = sel[0]
        entry = self.large_file_rows.get(row_id)
        return (row_id, entry) if entry else None

    def _open_selected_large_file(self) -> None:
        selected = self._selected_large_file()
        if selected:
            open_in_explorer(selected[1].path)

    def _act_on_large_file(self, recycle: bool) -> None:
        selected = self._selected_large_file()
        if not selected:
            return
        row_id, entry = selected
        action_label = "Move to Recycle Bin" if recycle else "Permanently Delete"
        if not messagebox.askyesno(
            action_label, f"{action_label}:\n\n{entry.path}\nSize: {format_size(entry.size)}"
        ):
            return

        if recycle:
            ok = move_to_recycle_bin(entry.path)
            freed = entry.size if ok else 0
        else:
            _, freed, _ = delete_single_path(
                entry.path, (entry.path.parent,), exclusions=self.config.exclusions
            )
            ok = freed > 0 or not entry.path.exists()

        if ok:
            self.lf_tree.delete(row_id)
            self.large_file_rows.pop(row_id, None)
            self.config.lifetime_freed_bytes += freed
            save_config(self.config)
            self.lifetime_var.set(format_size(self.config.lifetime_freed_bytes))
            self._refresh_drive_status()
            verb = "Moved to Recycle Bin" if recycle else "Deleted"
            msg = f"{verb}: {entry.path.name} ({format_size(freed)})."
            self.lf_status_var.set(msg)
            self._show_alert(msg, level="success")
        else:
            self._show_alert(
                f"Could not remove '{entry.path.name}' (may be open in another app).",
                level="error",
            )

    def _poll_queue(self) -> None:
        try:
            while True:
                event_type, payload = self.ui_queue.get_nowait()
                if event_type == "scan_progress":
                    completed, total, cat, res = payload  # type: ignore[misc]
                    self.scan_results[cat.id] = res
                    ratio = completed / max(1, total)
                    pct = int(round(ratio * 100))
                    left_pct = max(0, 100 - pct)
                    self.progress.set(ratio)
                    self.progress_pct_var.set(f"{pct}%")
                    self._update_gauge(ratio, f"{pct}%", "SCANNING", accent="#38bdf8")
                    self.status_var.set(
                        f"{pct}% done  •  {left_pct}% left  •  Scanned {cat.name} ({completed}/{total})"
                    )
                    self._refresh_hero_totals()
                elif event_type == "scan_done":
                    results, cancelled = payload  # type: ignore[misc]
                    total_b = sum(r.total_size for r in results)
                    total_f = sum(r.file_count for r in results)
                    self._set_busy(False)
                    if cancelled:
                        self.status_var.set("Scan cancelled.")
                        self._add_log("Scan cancelled.")
                        self._show_alert("Scan was cancelled.", level="warning")
                    else:
                        self.progress.set(1.0)
                        self.progress_pct_var.set("100%")
                        self.status_var.set(
                            f"100% done  •  0% left  •  {format_size(total_b)} across {total_f:,} files ready."
                        )
                        self._add_log(f"Scan complete: {format_size(total_b)} ({total_f:,} files).")
                        if total_f > 0:
                            self._show_alert(
                                f"Scan Complete! {format_size(total_b)} ({total_f:,} files) ready to clean.",
                                level="info",
                            )
                        else:
                            self._show_alert("Scan Complete! Your PC is already clean.", level="success")
                elif event_type == "clean_progress":
                    done, total, current_name = payload  # type: ignore[misc]
                    ratio = done / max(1, total)
                    pct = int(round(ratio * 100))
                    left_pct = max(0, 100 - pct)
                    self.progress.set(ratio)
                    self.progress_pct_var.set(f"{pct}%")
                    self._update_gauge(ratio, f"{pct}%", "CLEANING", accent="#10b981")
                    self.status_var.set(
                        f"{pct}% done  •  {left_pct}% left  •  Cleaning ({done:,}/{total:,}): {current_name}"
                    )
                elif event_type == "clean_done":
                    clean_res, cancelled = payload  # type: ignore[misc]
                    assert isinstance(clean_res, CleanResult)
                    self._set_busy(False)
                    record_clean_run(self.config, clean_res)
                    self.lifetime_var.set(format_size(self.config.lifetime_freed_bytes))
                    self._refresh_history_list()
                    self._refresh_drive_status()

                    summary = (
                        f"Freed {format_size(clean_res.freed_bytes)} | "
                        f"{clean_res.deleted_files:,} files & {clean_res.deleted_dirs:,} folders deleted | "
                        f"{clean_res.skipped_files:,} in-use skipped"
                    )
                    if not cancelled:
                        self.progress.set(1.0)
                        self.progress_pct_var.set("100%")
                    self.status_var.set(
                        ("Cancelled. " if cancelled else "100% done  •  0% left  •  ") + summary
                    )
                    self._add_log(("Clean cancelled. " if cancelled else "Clean finished. ") + summary)

                    if cancelled:
                        self._show_alert(f"Cleanup cancelled. {summary}", level="warning")
                    else:
                        self._show_alert(
                            f"Cleanup Complete! Freed {format_size(clean_res.freed_bytes)}.",
                            level="success",
                        )
                        messagebox.showinfo(
                            "Cleanup Complete!",
                            f"Space Freed: {format_size(clean_res.freed_bytes)}\n"
                            f"Files Deleted: {clean_res.deleted_files:,}\n"
                            f"Empty Folders Removed: {clean_res.deleted_dirs:,}\n"
                            f"In-Use / Protected Skipped: {clean_res.skipped_files:,}",
                        )
                        self._start_scan()
                elif event_type == "large_files_progress":
                    done_dirs, total_dirs, folder_name = payload  # type: ignore[misc]
                    ratio = min(0.99, done_dirs / max(1, total_dirs))
                    pct = int(round(ratio * 100))
                    left_pct = max(0, 100 - pct)
                    self.lf_progress.set(ratio)
                    self.lf_pct_var.set(f"{pct}%")
                    self.lf_status_var.set(
                        f"{pct}% done  •  {left_pct}% left  •  Scanning: {folder_name}"
                    )
                elif event_type == "large_files_done":
                    found = payload  # type: ignore[assignment]
                    assert isinstance(found, list)
                    self.lf_scan_btn.configure(state="normal", text="Find Large Files")
                    self.lf_progress.set(1.0)
                    self.lf_pct_var.set("100%")
                    self._populate_large_files_tree(found)
                elif event_type == "update_download_progress":
                    dl_bytes, total_bytes = payload  # type: ignore[misc]
                    if total_bytes > 0:
                        ratio = min(1.0, dl_bytes / total_bytes)
                        pct = int(round(ratio * 100))
                        left_pct = max(0, 100 - pct)
                        self.update_progress.set(ratio)
                        self.update_pct_var.set(
                            f"{pct}% ({left_pct}% left) • {format_size(dl_bytes)}/{format_size(total_bytes)}"
                        )
                    else:
                        self.update_pct_var.set(f"Downloaded {format_size(dl_bytes)}")
                elif event_type == "update_check_done":
                    info, silent, err_msg = payload  # type: ignore[misc]
                    if hasattr(self, "check_update_btn"):
                        self.check_update_btn.configure(state="normal", text="Check for Updates")
                    if err_msg:
                        if not silent:
                            self._show_alert(f"Update check failed: {err_msg}", level="warning")
                    elif info is not None and info.is_update_available:
                        self._show_alert(
                            f"New CleanifyX v{info.latest_version} is available!",
                            level="info",
                        )
                        if messagebox.askyesno(
                            "Update Available",
                            f"CleanifyX v{info.latest_version} is available (current: v{APP_VERSION}).\n\n"
                            f"Release Notes:\n{info.release_notes[:350]}\n\n"
                            "Download and install update now?",
                        ):
                            self._install_update(info)
                    elif not silent:
                        self._show_alert(
                            f"CleanifyX v{APP_VERSION} is already up to date!",
                            level="success",
                        )
                elif event_type == "update_install_done":
                    needs_restart, msg, err_msg = payload  # type: ignore[misc]
                    if hasattr(self, "check_update_btn"):
                        self.check_update_btn.configure(state="normal", text="Check for Updates")
                    if err_msg:
                        self.update_pct_var.set("Failed")
                        self._show_alert(f"Update install failed: {err_msg}", level="error")
                    else:
                        self.update_progress.set(1.0)
                        self.update_pct_var.set("100% (0% left)")
                        self._show_alert(msg, level="success")
                        if needs_restart:
                            messagebox.showinfo("Update Installed", msg)
                            restart_application(Path(__file__).resolve())
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self._poll_queue)


def main() -> None:
    """Launch the Temp & Cache Cleaner desktop application."""
    root = ctk.CTk()
    TempCleanerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
