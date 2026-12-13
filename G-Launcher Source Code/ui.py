"""Main CustomTkinter UI for G-Launcher."""

import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog
from typing import Any

import customtkinter as ctk
from PIL import Image

from backup_manager import (
    BackupTarget,
    create_fast_backup,
    get_backups_dir,
    list_backups,
    list_worlds,
    needs_auto_backup,
    restore_backup,
)
from mc_backend import (
    HORIZON_VERSION_ID,
    MS_REDIRECT_URI,
    LauncherConfig,
    apply_gcraft_theme,
    apply_patch_file,
    install_version,
    is_horizon_dir_valid,
    is_horizon_version,
    is_version_installed,
    launch_horizon,
    launch_minecraft,
    list_installed_versions,
    list_modded_versions,
    list_remote_versions,
    load_config,
    prepare_major_update_uninstall,
    refresh_microsoft_session,
    resolve_installed_version_id,
    save_config,
    start_microsoft_login,
)
from theme_colors import (
    ACCENT_MAGENTA,
    ACCENT_PURPLE,
    ACCENT_PURPLE_HOVER,
    BG_INPUT,
    BG_PANEL,
    BG_PANEL_HOVER,
    BG_PRIMARY,
    BORDER_SUBTLE,
    ERROR,
    SUCCESS,
    TEXT_LAVENDER,
    TEXT_MUTED,
    TEXT_PRIMARY,
)


def resource_path(rel_path: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel_path)


class GLauncherApp(ctk.CTk):
    """Compact, minimalist, neon-purple Minecraft launcher."""

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")

        self.cfg: LauncherConfig = load_config()
        self.installed_ids: set[str] = set()
        self.remote_versions: list[dict[str, Any]] = []
        self.modded_versions: list[str] = []
        self.is_busy: bool = False
        self._progress_max: int = 100

        self.title("G-Launcher")
        self.geometry("820x570")
        self.resizable(False, False)
        self.configure(fg_color=BG_PRIMARY)

        ico = resource_path(os.path.join("assets", "icon.ico"))
        if os.path.exists(ico):
            try:
                self.iconbitmap(ico)
            except Exception:
                pass

        self._center_window(820, 570)
        self._load_images()
        self._build_ui()
        # Ensure G-Craft Theme is not left active in options.txt outside G-Launcher
        try:
            apply_gcraft_theme(self.cfg.mc_dir, "", False)
            if is_horizon_dir_valid(self.cfg.horizon_dir):
                apply_gcraft_theme(self.cfg.horizon_dir, "", False)
        except Exception:
            pass
        self._refresh_versions_async()

    def _center_window(self, w: int, h: int) -> None:
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _load_images(self) -> None:
        def load_ctk_img(name: str, size: tuple[int, int]) -> ctk.CTkImage | None:
            p = resource_path(os.path.join("assets", name))
            if not os.path.exists(p):
                return None
            pil_img = Image.open(p)
            return ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=size)

        self.img_logo = load_ctk_img("logo_g.png", (34, 34))
        self.img_hero = load_ctk_img("hero_banner.png", (760, 195))
        self.img_avatar = load_ctk_img("avatar.png", (42, 42))
        self.img_play = load_ctk_img("icon_play.png", (18, 18))
        self.img_download = load_ctk_img("icon_download.png", (18, 18))
        self.img_settings = load_ctk_img("icon_settings.png", (18, 18))
        self.img_folder = load_ctk_img("icon_folder.png", (18, 18))
        self.img_theme = load_ctk_img("icon_theme.png", (18, 18))

    def _build_ui(self) -> None:
        # Top Header
        self.header = ctk.CTkFrame(self, fg_color="transparent", height=54)
        self.header.pack(fill="x", padx=24, pady=(16, 8))
        self.header.pack_propagate(False)

        brand_frame = ctk.CTkFrame(self.header, fg_color="transparent")
        brand_frame.pack(side="left", fill="y")

        if self.img_logo:
            ctk.CTkLabel(brand_frame, image=self.img_logo, text="").pack(side="left", padx=(0, 10))

        ctk.CTkLabel(
            brand_frame, text="G", font=("Segoe UI", 22, "bold"), text_color=ACCENT_PURPLE
        ).pack(side="left")
        ctk.CTkLabel(
            brand_frame, text="-Launcher", font=("Segoe UI", 22, "bold"), text_color=TEXT_PRIMARY
        ).pack(side="left")

        self.auth_pill = ctk.CTkLabel(
            brand_frame,
            text="MICROSOFT" if self.cfg.auth_mode == "microsoft" else "OFFLINE",
            font=("Segoe UI", 10, "bold"),
            text_color=TEXT_LAVENDER,
            fg_color=BG_PANEL,
            corner_radius=8,
            padx=8,
            pady=2,
        )
        self.auth_pill.pack(side="left", padx=(12, 0))

        # Header action buttons
        nav_frame = ctk.CTkFrame(self.header, fg_color="transparent")
        nav_frame.pack(side="right", fill="y")

        self.btn_folder = ctk.CTkButton(
            nav_frame,
            text="",
            image=self.img_folder,
            width=38,
            height=38,
            corner_radius=12,
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._open_mc_folder,
        )
        self.btn_folder.pack(side="left", padx=(0, 8))

        self.btn_backups = ctk.CTkButton(
            nav_frame,
            text="Бэкапы",
            width=96,
            height=38,
            corner_radius=12,
            font=("Segoe UI", 12, "bold"),
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            text_color=TEXT_LAVENDER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._toggle_backups,
        )
        self.btn_backups.pack(side="left", padx=(0, 8))

        self.btn_update = ctk.CTkButton(
            nav_frame,
            text="Обновить",
            width=96,
            height=38,
            corner_radius=12,
            font=("Segoe UI", 12, "bold"),
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            text_color=TEXT_LAVENDER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._toggle_update,
        )
        self.btn_update.pack(side="left", padx=(0, 8))

        self.btn_settings = ctk.CTkButton(
            nav_frame,
            text="Настройки",
            image=self.img_settings,
            compound="left",
            width=118,
            height=38,
            corner_radius=12,
            font=("Segoe UI", 12, "bold"),
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            text_color=TEXT_PRIMARY,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._toggle_settings,
        )
        self.btn_settings.pack(side="left")

        # Main Container (swaps between Home and Settings)
        self.container = ctk.CTkFrame(self, fg_color="transparent")
        self.container.pack(fill="both", expand=True, padx=24, pady=(4, 20))

        self.home_frame = ctk.CTkFrame(self.container, fg_color="transparent")
        self.settings_frame = ctk.CTkFrame(self.container, fg_color="transparent")
        self.backups_frame = ctk.CTkFrame(self.container, fg_color="transparent")
        self.update_frame = ctk.CTkFrame(self.container, fg_color="transparent")

        self._build_home_view()
        self._build_settings_view()
        self._build_backups_view()
        self._build_update_view()
        self.home_frame.pack(fill="both", expand=True)
        self._active_view = "home"

    def _build_home_view(self) -> None:
        # 1. Hero Banner Card
        hero_card = ctk.CTkFrame(
            self.home_frame,
            fg_color=BG_PANEL,
            corner_radius=18,
            border_width=1,
            border_color=BORDER_SUBTLE,
            height=205,
        )
        hero_card.pack(fill="x", pady=(0, 14))
        hero_card.pack_propagate(False)

        if self.img_hero:
            bg_lbl = ctk.CTkLabel(hero_card, image=self.img_hero, text="", corner_radius=18)
            bg_lbl.place(relx=0.5, rely=0.5, anchor="center")

        self.theme_badge = ctk.CTkLabel(
            hero_card,
            text=self._get_theme_badge_text(),
            font=("Segoe UI", 11, "bold"),
            text_color=TEXT_LAVENDER,
            fg_color=BG_INPUT,
            corner_radius=8,
            padx=10,
            pady=4,
        )
        self.theme_badge.place(x=24, y=24)

        # 2. Controls Card (Nickname + Version)
        ctrl_card = ctk.CTkFrame(
            self.home_frame,
            fg_color=BG_PANEL,
            corner_radius=18,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        ctrl_card.pack(fill="x", pady=(0, 14))

        cols = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        cols.pack(fill="x", padx=20, pady=18)
        cols.grid_columnconfigure(0, weight=1)
        cols.grid_columnconfigure(1, weight=1)

        # Left: Nickname
        left_col = ctk.CTkFrame(cols, fg_color="transparent")
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        ctk.CTkLabel(
            left_col, text="ИГРОВОЙ НИКНЕЙМ", font=("Segoe UI", 11, "bold"), text_color=TEXT_LAVENDER
        ).pack(anchor="w", pady=(0, 8))

        nick_row = ctk.CTkFrame(left_col, fg_color="transparent")
        nick_row.pack(fill="x")

        if self.img_avatar:
            ctk.CTkLabel(nick_row, image=self.img_avatar, text="").pack(side="left", padx=(0, 10))

        self.nick_var = tk.StringVar(value=self.cfg.username)
        self.nick_entry = ctk.CTkEntry(
            nick_row,
            textvariable=self.nick_var,
            placeholder_text="Введите ник...",
            height=42,
            corner_radius=12,
            fg_color=BG_INPUT,
            border_color=BORDER_SUBTLE,
            border_width=1,
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 14, "bold"),
        )
        self.nick_entry.pack(side="left", fill="x", expand=True)
        self.nick_entry.bind("<FocusOut>", lambda _e: self._save_nick())

        auth_row = ctk.CTkFrame(left_col, fg_color="transparent")
        auth_row.pack(fill="x", pady=(8, 0))

        self.auth_mode_lbl = ctk.CTkLabel(
            auth_row,
            text=self._get_auth_mode_text(),
            font=("Segoe UI", 11),
            text_color=TEXT_MUTED,
        )
        self.auth_mode_lbl.pack(side="left")

        if self.cfg.auth_mode == "microsoft" and self.cfg.ms_username:
            self.nick_entry.configure(state="disabled")

        # Right: Version Selection
        right_col = ctk.CTkFrame(cols, fg_color="transparent")
        right_col.grid(row=0, column=1, sticky="nsew", padx=(14, 0))

        ver_top = ctk.CTkFrame(right_col, fg_color="transparent")
        ver_top.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(
            ver_top, text="ВЕРСИЯ MINECRAFT", font=("Segoe UI", 11, "bold"), text_color=TEXT_LAVENDER
        ).pack(side="left")

        self.filter_seg = ctk.CTkSegmentedButton(
            ver_top,
            values=["Установл.", "Релизы", "Моды", "Rust", "Все"],
            height=26,
            corner_radius=8,
            font=("Segoe UI", 10, "bold"),
            fg_color=BG_INPUT,
            selected_color=ACCENT_PURPLE,
            selected_hover_color=ACCENT_PURPLE_HOVER,
            unselected_color=BG_INPUT,
            unselected_hover_color=BG_PANEL_HOVER,
            text_color=TEXT_PRIMARY,
            command=self._on_filter_change,
        )
        filter_map = {"installed": "Установл.", "release": "Релизы", "mods": "Моды", "rust": "Rust", "all": "Все"}
        self.filter_seg.set(filter_map.get(self.cfg.filter_mode, "Установл."))
        self.filter_seg.pack(side="right")

        self.version_var = tk.StringVar(value=self.cfg.selected_version or "Загрузка...")
        self.version_menu = ctk.CTkComboBox(
            right_col,
            variable=self.version_var,
            values=["Загрузка..."],
            height=42,
            corner_radius=12,
            fg_color=BG_INPUT,
            border_color=BORDER_SUBTLE,
            button_color=ACCENT_PURPLE,
            button_hover_color=ACCENT_PURPLE_HOVER,
            dropdown_fg_color=BG_PANEL,
            dropdown_hover_color=BG_PANEL_HOVER,
            dropdown_text_color=TEXT_PRIMARY,
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 13, "bold"),
            state="readonly",
            command=self._on_version_selected,
        )
        self.version_menu.pack(fill="x")

        self.ver_status_lbl = ctk.CTkLabel(
            right_col,
            text="Папка: .minecraft",
            font=("Segoe UI", 11),
            text_color=TEXT_MUTED,
        )
        self.ver_status_lbl.pack(anchor="w", pady=(8, 0))

        # 3. Footer: Progress + Big Launch Button
        footer = ctk.CTkFrame(
            self.home_frame,
            fg_color=BG_PANEL,
            corner_radius=18,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        footer.pack(fill="x", pady=(0, 0))

        foot_inner = ctk.CTkFrame(footer, fg_color="transparent")
        foot_inner.pack(fill="x", padx=20, pady=16)

        status_col = ctk.CTkFrame(foot_inner, fg_color="transparent")
        status_col.pack(side="left", fill="both", expand=True, padx=(0, 18))

        self.status_lbl = ctk.CTkLabel(
            status_col,
            text="Готов к запуску",
            font=("Segoe UI", 13, "bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.status_lbl.pack(fill="x", pady=(0, 8))

        self.progress_bar = ctk.CTkProgressBar(
            status_col,
            height=10,
            corner_radius=6,
            fg_color=BG_INPUT,
            progress_color=ACCENT_PURPLE,
        )
        self.progress_bar.pack(fill="x")
        self.progress_bar.set(0)

        self.play_btn = ctk.CTkButton(
            foot_inner,
            text="ИГРАТЬ",
            image=self.img_play,
            compound="left",
            width=210,
            height=50,
            corner_radius=14,
            font=("Segoe UI", 15, "bold"),
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            text_color=TEXT_PRIMARY,
            command=self._on_play_clicked,
        )
        self.play_btn.pack(side="right")

    def _build_settings_view(self) -> None:
        card = ctk.CTkFrame(
            self.settings_frame,
            fg_color=BG_PANEL,
            corner_radius=18,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        card.pack(fill="both", expand=True)

        inner = ctk.CTkScrollableFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=18, pady=18)

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x", pady=(0, 18))

        ctk.CTkLabel(
            top, text="Настройки лаунчера", font=("Segoe UI", 20, "bold"), text_color=TEXT_PRIMARY
        ).pack(side="left")

        ctk.CTkButton(
            top,
            text="Сохранить и назад",
            width=150,
            height=36,
            corner_radius=12,
            font=("Segoe UI", 12, "bold"),
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            command=self._toggle_settings,
        ).pack(side="right")

        # G-Craft In-Game Theme Switch
        theme_row = ctk.CTkFrame(inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE)
        theme_row.pack(fill="x", pady=(0, 14))

        tr_in = ctk.CTkFrame(theme_row, fg_color="transparent")
        tr_in.pack(fill="x", padx=16, pady=14)

        tr_text = ctk.CTkFrame(tr_in, fg_color="transparent")
        tr_text.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            tr_text,
            text="Фирменный дизайн G-Craft в Minecraft",
            font=("Segoe UI", 14, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w")
        ctk.CTkLabel(
            tr_text,
            text="Автоматически включает ресурспак G-Craft (логотип G-Craft, фиолетовый фон и кнопки)",
            font=("Segoe UI", 11),
            text_color=TEXT_MUTED,
        ).pack(anchor="w")

        self.theme_switch_var = tk.BooleanVar(value=self.cfg.gcraft_theme_enabled)
        self.theme_switch = ctk.CTkSwitch(
            tr_in,
            text="",
            variable=self.theme_switch_var,
            progress_color=ACCENT_PURPLE,
            button_color=TEXT_PRIMARY,
            command=self._on_theme_switch,
        )
        self.theme_switch.pack(side="right")

        # RAM Slider
        ram_row = ctk.CTkFrame(inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE)
        ram_row.pack(fill="x", pady=(0, 14))

        rr_in = ctk.CTkFrame(ram_row, fg_color="transparent")
        rr_in.pack(fill="x", padx=16, pady=14)

        ram_top = ctk.CTkFrame(rr_in, fg_color="transparent")
        ram_top.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(
            ram_top, text="Оперативная память (RAM)", font=("Segoe UI", 14, "bold"), text_color=TEXT_PRIMARY
        ).pack(side="left")
        self.ram_val_lbl = ctk.CTkLabel(
            ram_top,
            text=f"{self.cfg.ram_mb} MB ({self.cfg.ram_mb / 1024:.1f} GB)",
            font=("Segoe UI", 13, "bold"),
            text_color=TEXT_LAVENDER,
        )
        self.ram_val_lbl.pack(side="right")

        self.ram_slider = ctk.CTkSlider(
            rr_in,
            from_=1024,
            to=16384,
            number_of_steps=30,
            progress_color=ACCENT_PURPLE,
            button_color=ACCENT_MAGENTA,
            button_hover_color=ACCENT_PURPLE,
            command=self._on_ram_change,
        )
        self.ram_slider.set(self.cfg.ram_mb)
        self.ram_slider.pack(fill="x")

        # .minecraft Directory
        dir_row = ctk.CTkFrame(inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE)
        dir_row.pack(fill="x", pady=(0, 14))

        dr_in = ctk.CTkFrame(dir_row, fg_color="transparent")
        dr_in.pack(fill="x", padx=16, pady=14)
        ctk.CTkLabel(
            dr_in, text="Папка .minecraft", font=("Segoe UI", 14, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 8))

        dir_input_row = ctk.CTkFrame(dr_in, fg_color="transparent")
        dir_input_row.pack(fill="x")
        self.mc_dir_var = tk.StringVar(value=self.cfg.mc_dir)
        ctk.CTkEntry(
            dir_input_row,
            textvariable=self.mc_dir_var,
            height=36,
            corner_radius=10,
            fg_color=BG_PANEL,
            border_color=BORDER_SUBTLE,
            text_color=TEXT_PRIMARY,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            dir_input_row,
            text="Обзор...",
            width=90,
            height=36,
            corner_radius=10,
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._browse_mc_dir,
        ).pack(side="left")

        # Horizon (Rust Edition) Directory
        h_row = ctk.CTkFrame(inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE)
        h_row.pack(fill="x", pady=(0, 14))

        hr_in = ctk.CTkFrame(h_row, fg_color="transparent")
        hr_in.pack(fill="x", padx=16, pady=14)
        ctk.CTkLabel(
            hr_in, text="Папка Horizon (Minecraft Rust Edition)", font=("Segoe UI", 14, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 8))

        h_input_row = ctk.CTkFrame(hr_in, fg_color="transparent")
        h_input_row.pack(fill="x")
        self.horizon_dir_var = tk.StringVar(value=self.cfg.horizon_dir)
        ctk.CTkEntry(
            h_input_row,
            textvariable=self.horizon_dir_var,
            placeholder_text="Выберите папку, где находится horizon-client.exe...",
            height=36,
            corner_radius=10,
            fg_color=BG_PANEL,
            border_color=BORDER_SUBTLE,
            text_color=TEXT_PRIMARY,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            h_input_row,
            text="Обзор...",
            width=90,
            height=36,
            corner_radius=10,
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._browse_horizon_dir,
        ).pack(side="left")

        # Auto-backup before launch Switch
        ab_row = ctk.CTkFrame(inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE)
        ab_row.pack(fill="x", pady=(0, 14))

        ab_in = ctk.CTkFrame(ab_row, fg_color="transparent")
        ab_in.pack(fill="x", padx=16, pady=14)

        ab_text = ctk.CTkFrame(ab_in, fg_color="transparent")
        ab_text.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            ab_text,
            text="Авто-бэкап последнего мира перед запуском",
            font=("Segoe UI", 14, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w")
        ctk.CTkLabel(
            ab_text,
            text="Молниеносная копия самого свежего мира и настроек перед стартом игры",
            font=("Segoe UI", 11),
            text_color=TEXT_MUTED,
        ).pack(anchor="w")

        self.auto_backup_var = tk.BooleanVar(value=self.cfg.auto_backup)
        ctk.CTkSwitch(
            ab_in,
            text="",
            variable=self.auto_backup_var,
            progress_color=ACCENT_PURPLE,
            button_color=TEXT_PRIMARY,
            command=self._on_auto_backup_switch,
        ).pack(side="right")

        # Microsoft Azure Client ID + Login (hidden in Settings)
        ms_row = ctk.CTkFrame(inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE)
        ms_row.pack(fill="x", pady=(0, 14))

        ms_in = ctk.CTkFrame(ms_row, fg_color="transparent")
        ms_in.pack(fill="x", padx=16, pady=14)
        ctk.CTkLabel(
            ms_in, text="Аккаунт Microsoft (необязательно, Azure Client ID)", font=("Segoe UI", 13, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor="w")
        ctk.CTkLabel(
            ms_in, text=f"Redirect URI: {MS_REDIRECT_URI}", font=("Segoe UI", 11), text_color=TEXT_MUTED
        ).pack(anchor="w", pady=(2, 6))

        ms_input_row = ctk.CTkFrame(ms_in, fg_color="transparent")
        ms_input_row.pack(fill="x")
        self.ms_client_id_var = tk.StringVar(value=self.cfg.ms_client_id)
        ctk.CTkEntry(
            ms_input_row,
            textvariable=self.ms_client_id_var,
            placeholder_text="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
            height=34,
            corner_radius=10,
            fg_color=BG_PANEL,
            border_color=BORDER_SUBTLE,
            text_color=TEXT_PRIMARY,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.ms_auth_btn = ctk.CTkButton(
            ms_input_row,
            text="Выйти" if self.cfg.auth_mode == "microsoft" else "Войти через Microsoft",
            width=165,
            height=34,
            corner_radius=10,
            font=("Segoe UI", 11, "bold"),
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            text_color=TEXT_PRIMARY,
            command=self._on_ms_auth_clicked,
        )
        self.ms_auth_btn.pack(side="right")

        # Extra JVM Args
        jvm_row = ctk.CTkFrame(inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE)
        jvm_row.pack(fill="x")

        jr_in = ctk.CTkFrame(jvm_row, fg_color="transparent")
        jr_in.pack(fill="x", padx=16, pady=14)
        ctk.CTkLabel(
            jr_in, text="Дополнительные аргументы JVM (необязательно)", font=("Segoe UI", 13, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 6))
        self.jvm_var = tk.StringVar(value=self.cfg.jvm_args)
        ctk.CTkEntry(
            jr_in,
            textvariable=self.jvm_var,
            placeholder_text="-XX:+UseG1GC",
            height=34,
            corner_radius=10,
            fg_color=BG_PANEL,
            border_color=BORDER_SUBTLE,
            text_color=TEXT_PRIMARY,
        ).pack(fill="x")

    def _build_backups_view(self) -> None:
        card = ctk.CTkFrame(
            self.backups_frame,
            fg_color=BG_PANEL,
            corner_radius=18,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        card.pack(fill="both", expand=True)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=22, pady=18)

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            top, text="Бэкапы миров", font=("Segoe UI", 18, "bold"), text_color=TEXT_PRIMARY
        ).pack(side="left")

        ctk.CTkButton(
            top,
            text="Назад",
            width=90,
            height=34,
            corner_radius=10,
            font=("Segoe UI", 12, "bold"),
            fg_color=BG_INPUT,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=lambda: self._switch_view("home"),
        ).pack(side="right")

        ctk.CTkButton(
            top,
            text="Папка бэкапов",
            width=125,
            height=34,
            corner_radius=10,
            font=("Segoe UI", 12, "bold"),
            fg_color=BG_INPUT,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._open_backups_folder,
        ).pack(side="right", padx=(0, 8))

        # Create Backup Box
        create_box = ctk.CTkFrame(
            inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE
        )
        create_box.pack(fill="x", pady=(0, 12))

        cb_in = ctk.CTkFrame(create_box, fg_color="transparent")
        cb_in.pack(fill="x", padx=16, pady=12)

        row1 = ctk.CTkFrame(cb_in, fg_color="transparent")
        row1.pack(fill="x", pady=(0, 8))

        self._backup_worlds: list[BackupTarget] = []
        self.backup_target_var = tk.StringVar(value="Все миры")
        self.backup_target_menu = ctk.CTkComboBox(
            row1,
            variable=self.backup_target_var,
            values=["Все миры"],
            height=38,
            corner_radius=10,
            fg_color=BG_PANEL,
            border_color=BORDER_SUBTLE,
            button_color=ACCENT_PURPLE,
            button_hover_color=ACCENT_PURPLE_HOVER,
            dropdown_fg_color=BG_PANEL,
            dropdown_hover_color=BG_PANEL_HOVER,
            dropdown_text_color=TEXT_PRIMARY,
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 12, "bold"),
            state="readonly",
        )
        self.backup_target_menu.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.backup_btn = ctk.CTkButton(
            row1,
            text="Создать бэкап",
            width=160,
            height=38,
            corner_radius=12,
            font=("Segoe UI", 13, "bold"),
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            command=self._on_create_backup,
        )
        self.backup_btn.pack(side="right")

        row2 = ctk.CTkFrame(cb_in, fg_color="transparent")
        row2.pack(fill="x")

        self.backup_configs_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            row2,
            text="Настройки и серверы (options.txt, servers.dat)",
            variable=self.backup_configs_var,
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            text_color=TEXT_LAVENDER,
            font=("Segoe UI", 11),
        ).pack(side="left")

        self.backup_status_lbl = ctk.CTkLabel(
            row2, text="Готово к бэкапу", font=("Segoe UI", 11, "bold"), text_color=TEXT_MUTED
        )
        self.backup_status_lbl.pack(side="right")

        self.backup_progress = ctk.CTkProgressBar(
            cb_in, height=6, corner_radius=4, fg_color=BG_PANEL, progress_color=ACCENT_PURPLE
        )
        self.backup_progress.pack(fill="x", pady=(8, 0))
        self.backup_progress.set(0)

        # Backups List
        self.backups_list_frame = ctk.CTkScrollableFrame(
            inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE
        )
        self.backups_list_frame.pack(fill="both", expand=True)

    def _get_auth_mode_text(self) -> str:
        if self.cfg.auth_mode == "microsoft" and self.cfg.ms_username:
            return f"Microsoft: {self.cfg.ms_username}"
        return "Режим: Неофициальный (Offline)"

    def _refresh_auth_ui(self) -> None:
        is_ms = self.cfg.auth_mode == "microsoft" and bool(self.cfg.ms_username)
        self.auth_pill.configure(text="MICROSOFT" if is_ms else "OFFLINE")
        self.auth_mode_lbl.configure(text=self._get_auth_mode_text())
        self.ms_auth_btn.configure(text="Выйти" if is_ms else "Войти через Microsoft")
        if is_ms:
            self.nick_var.set(self.cfg.ms_username)
            self.nick_entry.configure(state="disabled")
        else:
            self.nick_entry.configure(state="normal")

    def _on_ms_auth_clicked(self) -> None:
        if self.cfg.auth_mode == "microsoft":
            self.cfg.auth_mode = "offline"
            self.cfg.ms_access_token = ""
            self.cfg.ms_refresh_token = ""
            self.cfg.ms_username = ""
            self.cfg.ms_uuid = ""
            save_config(self.cfg)
            self._refresh_auth_ui()
            return

        if not self.cfg.ms_client_id.strip():
            self._ask_ms_client_id_modal()
        else:
            self._run_ms_login_async()

    def _ask_ms_client_id_modal(self) -> None:
        modal = ctk.CTkToplevel(self)
        modal.title("Вход через Microsoft")
        modal.geometry("500x260")
        modal.resizable(False, False)
        modal.configure(fg_color=BG_PRIMARY)
        modal.transient(self)
        modal.grab_set()

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        modal.geometry(f"500x260+{(sw - 500) // 2}+{(sh - 260) // 2}")

        box = ctk.CTkFrame(
            modal, fg_color=BG_PANEL, corner_radius=18, border_width=1, border_color=ACCENT_PURPLE
        )
        box.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            box, text="Укажите Azure Client ID", font=("Segoe UI", 17, "bold"), text_color=TEXT_PRIMARY
        ).pack(pady=(16, 6))
        ctk.CTkLabel(
            box,
            text=f"Для OAuth-входа Microsoft нужен Client ID вашего Azure-приложения\n(Redirect URI: {MS_REDIRECT_URI})",
            font=("Segoe UI", 11),
            text_color=TEXT_LAVENDER,
            justify="center",
        ).pack(padx=16, pady=(0, 12))

        cid_var = tk.StringVar(value=self.cfg.ms_client_id)
        ctk.CTkEntry(
            box,
            textvariable=cid_var,
            placeholder_text="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
            width=400,
            height=36,
            corner_radius=10,
            fg_color=BG_INPUT,
            border_color=BORDER_SUBTLE,
            text_color=TEXT_PRIMARY,
        ).pack(pady=(0, 14))

        btns = ctk.CTkFrame(box, fg_color="transparent")
        btns.pack()

        def proceed() -> None:
            val = cid_var.get().strip()
            if not val:
                return
            self.cfg.ms_client_id = val
            self.ms_client_id_var.set(val)
            save_config(self.cfg)
            modal.destroy()
            self._run_ms_login_async()

        ctk.CTkButton(
            btns,
            text="Войти в браузере",
            width=165,
            height=38,
            corner_radius=12,
            font=("Segoe UI", 12, "bold"),
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            command=proceed,
        ).pack(side="left", padx=8)
        ctk.CTkButton(
            btns,
            text="Отмена",
            width=100,
            height=38,
            corner_radius=12,
            font=("Segoe UI", 12, "bold"),
            fg_color=BG_INPUT,
            hover_color=BG_PANEL_HOVER,
            command=modal.destroy,
        ).pack(side="left", padx=8)

    def _run_ms_login_async(self) -> None:
        self.ms_auth_btn.configure(state="disabled")
        self.status_lbl.configure(text="Ожидание входа Microsoft в браузере...", text_color=TEXT_LAVENDER)

        def worker() -> None:
            try:
                res = start_microsoft_login(self.cfg.ms_client_id)
                self.cfg.auth_mode = "microsoft"
                self.cfg.ms_username = res["name"]
                self.cfg.ms_uuid = res["id"]
                self.cfg.ms_access_token = res["access_token"]
                self.cfg.ms_refresh_token = res["refresh_token"]
                self.cfg.username = res["name"]
                save_config(self.cfg)
                self.after(
                    0,
                    lambda: (
                        self._refresh_auth_ui(),
                        self.status_lbl.configure(text=f"✓ Вход выполнен: {res['name']}", text_color=SUCCESS),
                    ),
                )
            except Exception as exc:
                self.after(0, lambda: self.status_lbl.configure(text=f"Ошибка входа: {exc}", text_color=ERROR))
            finally:
                self.after(0, lambda: self.ms_auth_btn.configure(state="normal"))

        threading.Thread(target=worker, daemon=True).start()

    def _build_update_view(self) -> None:
        card = ctk.CTkFrame(
            self.update_frame,
            fg_color=BG_PANEL,
            corner_radius=18,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        card.pack(fill="both", expand=True)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=24, pady=20)

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(
            top, text="Обновить G-Launcher", font=("Segoe UI", 20, "bold"), text_color=TEXT_PRIMARY
        ).pack(side="left")

        ctk.CTkButton(
            top,
            text="Назад",
            width=90,
            height=34,
            corner_radius=10,
            font=("Segoe UI", 12, "bold"),
            fg_color=BG_INPUT,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=lambda: self._switch_view("home"),
        ).pack(side="right")

        # 1) Установить патч
        p_box = ctk.CTkFrame(inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE)
        p_box.pack(fill="x", pady=(0, 14))
        p_in = ctk.CTkFrame(p_box, fg_color="transparent")
        p_in.pack(fill="x", padx=18, pady=16)

        ctk.CTkLabel(
            p_in, text="1) Установить патч", font=("Segoe UI", 15, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor="w")
        ctk.CTkLabel(
            p_in,
            text="Вставьте сюда патч (.zip или .exe) — я всё сам обновлю без потери ваших данных.",
            font=("Segoe UI", 12),
            text_color=TEXT_LAVENDER,
        ).pack(anchor="w", pady=(4, 10))

        p_row = ctk.CTkFrame(p_in, fg_color="transparent")
        p_row.pack(fill="x")
        self.patch_path_var = tk.StringVar(value="")
        ctk.CTkEntry(
            p_row,
            textvariable=self.patch_path_var,
            placeholder_text="Выберите файл патча (.zip / .exe)...",
            height=38,
            corner_radius=10,
            fg_color=BG_PANEL,
            border_color=BORDER_SUBTLE,
            text_color=TEXT_PRIMARY,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            p_row,
            text="Обзор...",
            width=90,
            height=38,
            corner_radius=10,
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._browse_patch,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            p_row,
            text="Применить патч",
            width=145,
            height=38,
            corner_radius=10,
            font=("Segoe UI", 12, "bold"),
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            command=self._apply_patch_clicked,
        ).pack(side="right")

        self.update_status_lbl = ctk.CTkLabel(
            p_in, text="", font=("Segoe UI", 11, "bold"), text_color=TEXT_MUTED
        )
        self.update_status_lbl.pack(anchor="w", pady=(8, 0))

        # 2) Установить масштабное обновление
        m_box = ctk.CTkFrame(inner, fg_color=BG_INPUT, corner_radius=14, border_width=1, border_color=BORDER_SUBTLE)
        m_box.pack(fill="x")
        m_in = ctk.CTkFrame(m_box, fg_color="transparent")
        m_in.pack(fill="x", padx=18, pady=16)

        ctk.CTkLabel(
            m_in, text="2) Установить масштабное обновление", font=("Segoe UI", 15, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor="w")
        ctk.CTkLabel(
            m_in,
            text="Текущий файл лаунчера будет аккуратно удалён, а ваша папка .minecraft, Rust Edition (Horizon),\n"
            "миры, бэкапы и настройки полностью сохранятся. После этого скачайте и запустите\n"
            "новый установщик или лаунчер — все ваши данные подхватятся автоматически.",
            font=("Segoe UI", 12),
            text_color=TEXT_LAVENDER,
            justify="left",
        ).pack(anchor="w", pady=(6, 12))

        ctk.CTkButton(
            m_in,
            text="Удалить старый лаунчер и подготовить к обновлению",
            height=40,
            corner_radius=12,
            font=("Segoe UI", 12, "bold"),
            fg_color=BG_PANEL,
            hover_color=ERROR,
            text_color=TEXT_PRIMARY,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._on_major_update_clicked,
        ).pack(anchor="w")

    def _browse_patch(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Выберите файл патча",
            filetypes=[("Патчи G-Launcher", "*.zip *.exe"), ("Все файлы", "*.*")],
        )
        if chosen:
            self.patch_path_var.set(chosen)

    def _apply_patch_clicked(self) -> None:
        path = self.patch_path_var.get().strip().strip('"')
        if not path:
            self.update_status_lbl.configure(text="Сначала выберите или вставьте путь к патчу", text_color=WARNING)
            return
        try:
            res = apply_patch_file(path)
            if res == "restarting":
                self.update_status_lbl.configure(text="Патч принят, перезапуск G-Launcher...", text_color=SUCCESS)
                self.after(400, self.destroy)
            else:
                self.update_status_lbl.configure(text=res, text_color=SUCCESS)
        except Exception as exc:
            self.update_status_lbl.configure(text=f"Ошибка: {exc}", text_color=ERROR)

    def _on_major_update_clicked(self) -> None:
        modal = ctk.CTkToplevel(self)
        modal.title("Масштабное обновление")
        modal.geometry("460x220")
        modal.resizable(False, False)
        modal.configure(fg_color=BG_PRIMARY)
        modal.transient(self)
        modal.grab_set()

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        modal.geometry(f"460x220+{(sw - 460) // 2}+{(sh - 220) // 2}")

        box = ctk.CTkFrame(
            modal, fg_color=BG_PANEL, corner_radius=18, border_width=1, border_color=ACCENT_PURPLE
        )
        box.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            box, text="Удалить текущий G-Launcher?", font=("Segoe UI", 17, "bold"), text_color=TEXT_PRIMARY
        ).pack(pady=(18, 8))
        ctk.CTkLabel(
            box,
            text="Лаунчер будет удалён, а .minecraft, Horizon (Rust Edition),\n"
            "миры и настройки останутся на месте.",
            font=("Segoe UI", 12),
            text_color=TEXT_LAVENDER,
            justify="center",
        ).pack(padx=16, pady=(0, 16))

        btns = ctk.CTkFrame(box, fg_color="transparent")
        btns.pack()

        def confirm() -> None:
            prepare_major_update_uninstall()
            modal.destroy()
            self.destroy()

        ctk.CTkButton(
            btns,
            text="Да, удалить лаунчер",
            width=165,
            height=38,
            corner_radius=12,
            font=("Segoe UI", 12, "bold"),
            fg_color=ERROR,
            hover_color="#DC2626",
            command=confirm,
        ).pack(side="left", padx=8)
        ctk.CTkButton(
            btns,
            text="Отмена",
            width=110,
            height=38,
            corner_radius=12,
            font=("Segoe UI", 12, "bold"),
            fg_color=BG_INPUT,
            hover_color=BG_PANEL_HOVER,
            command=modal.destroy,
        ).pack(side="left", padx=8)

    def _get_theme_badge_text(self) -> str:
        return "✦ G-Craft Дизайн: ВКЛ" if self.cfg.gcraft_theme_enabled else "✦ G-Craft Дизайн: ВЫКЛ"

    def _switch_view(self, target: str) -> None:
        if self._active_view == "settings":
            self.cfg.mc_dir = self.mc_dir_var.get().strip() or self.cfg.mc_dir
            self.cfg.horizon_dir = self.horizon_dir_var.get().strip()
            self.cfg.ms_client_id = self.ms_client_id_var.get().strip()
            self.cfg.jvm_args = self.jvm_var.get().strip()
            save_config(self.cfg)
            self._refresh_versions_async()

        for frame in (self.home_frame, self.settings_frame, self.backups_frame, self.update_frame):
            frame.pack_forget()

        self._active_view = target
        self.btn_settings.configure(text="Главная" if target == "settings" else "Настройки")
        self.btn_backups.configure(text="Главная" if target == "backups" else "Бэкапы")
        self.btn_update.configure(text="Главная" if target == "update" else "Обновить")

        if target == "settings":
            self.horizon_dir_var.set(self.cfg.horizon_dir)
            self.settings_frame.pack(fill="both", expand=True)
        elif target == "backups":
            self._refresh_backups_view()
            self.backups_frame.pack(fill="both", expand=True)
        elif target == "update":
            self.update_frame.pack(fill="both", expand=True)
        else:
            self.home_frame.pack(fill="both", expand=True)

    def _toggle_settings(self) -> None:
        self._switch_view("home" if self._active_view == "settings" else "settings")

    def _toggle_backups(self) -> None:
        self._switch_view("home" if self._active_view == "backups" else "backups")

    def _toggle_update(self) -> None:
        self._switch_view("home" if self._active_view == "update" else "update")

    def _on_auto_backup_switch(self) -> None:
        self.cfg.auto_backup = bool(self.auto_backup_var.get())
        save_config(self.cfg)

    def _open_backups_folder(self) -> None:
        bdir = get_backups_dir(self.cfg.mc_dir)
        if sys.platform == "win32":
            os.startfile(bdir)
        else:
            subprocess.Popen(["xdg-open", bdir])

    def _refresh_backups_view(self) -> None:
        self._backup_worlds = list_worlds(self.cfg.mc_dir, self.cfg.horizon_dir)
        options = ["Все миры (полный бэкап)"] + [
            f"[{w.edition}] {w.name}" for w in self._backup_worlds
        ]
        self.backup_target_menu.configure(values=options)
        if self.backup_target_var.get() not in options:
            self.backup_target_var.set(options[0])

        for child in self.backups_list_frame.winfo_children():
            child.destroy()

        backups = list_backups(self.cfg.mc_dir)
        if not backups:
            ctk.CTkLabel(
                self.backups_list_frame,
                text="Пока нет сохранённых бэкапов",
                font=("Segoe UI", 12),
                text_color=TEXT_MUTED,
            ).pack(pady=24)
            return

        for b in backups:
            row = ctk.CTkFrame(
                self.backups_list_frame,
                fg_color=BG_PANEL,
                corner_radius=10,
                border_width=1,
                border_color=BORDER_SUBTLE,
            )
            row.pack(fill="x", padx=6, pady=4)
            size_mb = b.size_bytes / (1024 * 1024)
            ctk.CTkLabel(
                row,
                text=f"{b.filename}  •  {size_mb:.2f} MB",
                font=("Segoe UI", 12, "bold"),
                text_color=TEXT_PRIMARY,
                anchor="w",
            ).pack(side="left", padx=12, pady=8, fill="x", expand=True)

            ctk.CTkButton(
                row,
                text="Удалить",
                width=74,
                height=28,
                corner_radius=8,
                font=("Segoe UI", 11, "bold"),
                fg_color=BG_INPUT,
                hover_color=ERROR,
                command=lambda p=b.filepath: self._delete_backup(p),
            ).pack(side="right", padx=(4, 10), pady=6)

            ctk.CTkButton(
                row,
                text="Восстановить",
                width=105,
                height=28,
                corner_radius=8,
                font=("Segoe UI", 11, "bold"),
                fg_color=ACCENT_PURPLE,
                hover_color=ACCENT_PURPLE_HOVER,
                command=lambda p=b.filepath, n=b.filename: self._restore_backup(p, n),
            ).pack(side="right", padx=4, pady=6)

    def _on_create_backup(self) -> None:
        choice = self.backup_target_var.get()
        if choice.startswith("Все миры"):
            selected = self._backup_worlds
        else:
            selected = [w for w in self._backup_worlds if f"[{w.edition}] {w.name}" == choice]

        include_cfg = bool(self.backup_configs_var.get())
        self.backup_btn.configure(state="disabled")
        self.backup_progress.set(0)
        self.backup_status_lbl.configure(text="Создание бэкапа...", text_color=TEXT_LAVENDER)

        def worker() -> None:
            try:
                _zp, sec, sz = create_fast_backup(
                    self.cfg.mc_dir,
                    selected,
                    include_configs=include_cfg,
                    horizon_dir=self.cfg.horizon_dir,
                    progress_cb=lambda r, s: self.after(
                        0,
                        lambda: (
                            self.backup_progress.set(r),
                            self.backup_status_lbl.configure(text=s),
                        ),
                    ),
                )
                mb = sz / (1024 * 1024)
                self.after(
                    0,
                    lambda: (
                        self.backup_progress.set(1.0),
                        self.backup_status_lbl.configure(
                            text=f"✓ Готово за {sec:.2f} сек • {mb:.2f} MB", text_color=SUCCESS
                        ),
                        self._refresh_backups_view(),
                    ),
                )
            except Exception as exc:
                self.after(
                    0,
                    lambda: self.backup_status_lbl.configure(text=f"Ошибка: {exc}", text_color=ERROR),
                )
            finally:
                self.after(0, lambda: self.backup_btn.configure(state="normal"))

        threading.Thread(target=worker, daemon=True).start()

    def _restore_backup(self, zip_path: str, name: str) -> None:
        self.backup_status_lbl.configure(text=f"Восстановление {name}...", text_color=TEXT_LAVENDER)

        def worker() -> None:
            try:
                cnt = restore_backup(zip_path, self.cfg.mc_dir, self.cfg.horizon_dir)
                self.after(
                    0,
                    lambda: self.backup_status_lbl.configure(
                        text=f"✓ Восстановлено файлов: {cnt}", text_color=SUCCESS
                    ),
                )
            except Exception as exc:
                self.after(
                    0,
                    lambda: self.backup_status_lbl.configure(text=f"Ошибка: {exc}", text_color=ERROR),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _delete_backup(self, zip_path: str) -> None:
        try:
            os.remove(zip_path)
            self._refresh_backups_view()
        except OSError:
            pass

    def _on_ram_change(self, val: float) -> None:
        mb = int(round(val / 512) * 512)
        self.cfg.ram_mb = mb
        self.ram_val_lbl.configure(text=f"{mb} MB ({mb / 1024:.1f} GB)")

    def _on_theme_switch(self) -> None:
        enabled = bool(self.theme_switch_var.get())
        self.cfg.gcraft_theme_enabled = enabled
        self.cfg.gcraft_theme_asked = True
        save_config(self.cfg)
        self.theme_badge.configure(text=self._get_theme_badge_text())
        try:
            apply_gcraft_theme(self.cfg.mc_dir, self.version_var.get(), enabled)
        except Exception:
            pass

    def _browse_mc_dir(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.cfg.mc_dir, title="Выберите папку .minecraft")
        if chosen:
            self.mc_dir_var.set(chosen)

    def _browse_horizon_dir(self) -> None:
        initial = self.cfg.horizon_dir if os.path.isdir(self.cfg.horizon_dir) else "D:\\"
        chosen = filedialog.askdirectory(initialdir=initial, title="Выберите папку Horizon (horizon-client.exe)")
        if chosen:
            self.horizon_dir_var.set(chosen)
            self.cfg.horizon_dir = chosen
            save_config(self.cfg)

    def _open_mc_folder(self) -> None:
        os.makedirs(self.cfg.mc_dir, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(self.cfg.mc_dir)
        else:
            subprocess.Popen(["xdg-open", self.cfg.mc_dir])

    def _save_nick(self) -> None:
        nick = self.nick_var.get().strip() or "Player"
        self.nick_var.set(nick)
        self.cfg.username = nick
        save_config(self.cfg)

    def _on_filter_change(self, label: str) -> None:
        rev = {"Установл.": "installed", "Релизы": "release", "Моды": "mods", "Rust": "rust", "Все": "all"}
        self.cfg.filter_mode = rev.get(label, "installed")
        save_config(self.cfg)
        self._populate_version_dropdown()

    def _refresh_versions_async(self) -> None:
        def worker() -> None:
            installed = list_installed_versions(self.cfg.mc_dir)
            installed_ids = {v["id"] for v in installed}
            remote = list_remote_versions()
            modded = list_modded_versions(remote)
            self.after(0, lambda: self._on_versions_loaded(installed_ids, remote, modded))

        threading.Thread(target=worker, daemon=True).start()

    def _on_versions_loaded(
        self, installed_ids: set[str], remote: list[dict[str, Any]], modded: list[str]
    ) -> None:
        self.installed_ids = installed_ids
        self.remote_versions = remote
        self.modded_versions = modded
        self._populate_version_dropdown()

    def _populate_version_dropdown(self) -> None:
        mode = self.cfg.filter_mode
        items: list[str] = []

        if mode == "installed":
            items = [HORIZON_VERSION_ID] + sorted(self.installed_ids, reverse=True)
        elif mode == "release":
            items = [v["id"] for v in self.remote_versions if v.get("type") == "release"]
        elif mode == "mods":
            items = list(self.modded_versions)
        elif mode == "rust":
            items = [HORIZON_VERSION_ID]
        else:
            items = [HORIZON_VERSION_ID] + list(self.modded_versions) + [v["id"] for v in self.remote_versions]
            for iid in sorted(self.installed_ids, reverse=True):
                if iid not in items:
                    items.insert(1, iid)

        if not items:
            items = sorted(self.installed_ids, reverse=True) or ["Нет версий"]

        self.version_menu.configure(values=items)
        if self.cfg.selected_version in items:
            self.version_var.set(self.cfg.selected_version)
        else:
            self.version_var.set(items[0])
            self.cfg.selected_version = items[0]
            save_config(self.cfg)

        self._update_play_button_state()

    def _on_version_selected(self, choice: str) -> None:
        self.cfg.selected_version = choice
        save_config(self.cfg)
        self._update_play_button_state()

    def _update_play_button_state(self) -> None:
        ver = self.version_var.get()
        if ver in ("Загрузка...", "Нет версий", ""):
            self.play_btn.configure(state="disabled", text="НЕДОСТУПНО")
            self.ver_status_lbl.configure(text="Версия не выбрана", text_color=TEXT_MUTED)
            return

        self.play_btn.configure(state="normal" if not self.is_busy else "disabled")
        if is_horizon_version(ver):
            if is_horizon_dir_valid(self.cfg.horizon_dir):
                self.play_btn.configure(text="ИГРАТЬ", image=self.img_play)
                self.ver_status_lbl.configure(
                    text=f"✓ Rust Edition: {os.path.basename(self.cfg.horizon_dir)}",
                    text_color=SUCCESS,
                )
            else:
                self.play_btn.configure(text="УКАЗАТЬ ПАПКУ", image=self.img_folder)
                self.ver_status_lbl.configure(
                    text="↓ Укажите папку Horizon (horizon-client.exe)",
                    text_color=TEXT_LAVENDER,
                )
        elif is_version_installed(ver, self.cfg.mc_dir):
            self.play_btn.configure(text="ИГРАТЬ", image=self.img_play)
            self.ver_status_lbl.configure(text="✓ Установлена в .minecraft", text_color=SUCCESS)
        else:
            self.play_btn.configure(text="СКАЧАТЬ И ИГРАТЬ", image=self.img_download)
            self.ver_status_lbl.configure(text="↓ Будет скачана при запуске", text_color=TEXT_LAVENDER)

    def _ask_gcraft_theme_modal(self, on_done: Any) -> None:
        modal = ctk.CTkToplevel(self)
        modal.title("Дизайн G-Craft")
        modal.geometry("460x240")
        modal.resizable(False, False)
        modal.configure(fg_color=BG_PRIMARY)
        modal.transient(self)
        modal.grab_set()

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        modal.geometry(f"460x240+{(sw - 460) // 2}+{(sh - 240) // 2}")

        box = ctk.CTkFrame(
            modal, fg_color=BG_PANEL, corner_radius=18, border_width=1, border_color=ACCENT_PURPLE
        )
        box.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            box,
            text="Встроить дизайн в Minecraft?",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(pady=(20, 8))

        ctk.CTkLabel(
            box,
            text="Вы хотите встроить этот дизайн в Minecraft?\nВас встретит фирменное оформление G-Craft.\n(Можно включить или отключить позже в настройках)",
            font=("Segoe UI", 12),
            text_color=TEXT_LAVENDER,
            justify="center",
        ).pack(padx=20, pady=(0, 18))

        btns = ctk.CTkFrame(box, fg_color="transparent")
        btns.pack()

        def choose(ans: bool) -> None:
            self.cfg.gcraft_theme_asked = True
            self.cfg.gcraft_theme_enabled = ans
            self.theme_switch_var.set(ans)
            self.theme_badge.configure(text=self._get_theme_badge_text())
            save_config(self.cfg)
            modal.destroy()
            on_done()

        ctk.CTkButton(
            btns,
            text="Да, встроить",
            width=150,
            height=40,
            corner_radius=12,
            font=("Segoe UI", 13, "bold"),
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            command=lambda: choose(True),
        ).pack(side="left", padx=8)

        ctk.CTkButton(
            btns,
            text="Нет",
            width=120,
            height=40,
            corner_radius=12,
            font=("Segoe UI", 13, "bold"),
            fg_color=BG_INPUT,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=lambda: choose(False),
        ).pack(side="left", padx=8)

    def _ask_horizon_dir_modal(self, on_done: Any) -> None:
        modal = ctk.CTkToplevel(self)
        modal.title("Папка Horizon (Rust Edition)")
        modal.geometry("480x240")
        modal.resizable(False, False)
        modal.configure(fg_color=BG_PRIMARY)
        modal.transient(self)
        modal.grab_set()

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        modal.geometry(f"480x240+{(sw - 480) // 2}+{(sh - 240) // 2}")

        box = ctk.CTkFrame(
            modal, fg_color=BG_PANEL, corner_radius=18, border_width=1, border_color=ACCENT_PURPLE
        )
        box.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            box,
            text="Где находится папка Horizon?",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(pady=(20, 8))

        ctk.CTkLabel(
            box,
            text="Для запуска Minecraft Rust Edition выберите папку Horizon,\nв которой расположен файл horizon-client.exe.",
            font=("Segoe UI", 12),
            text_color=TEXT_LAVENDER,
            justify="center",
        ).pack(padx=20, pady=(0, 18))

        btns = ctk.CTkFrame(box, fg_color="transparent")
        btns.pack()

        def pick() -> None:
            chosen = filedialog.askdirectory(initialdir="D:\\", title="Выберите папку Horizon (horizon-client.exe)")
            if chosen and is_horizon_dir_valid(chosen):
                self.cfg.horizon_dir = chosen
                self.horizon_dir_var.set(chosen)
                save_config(self.cfg)
                self._update_play_button_state()
                modal.destroy()
                on_done()
            elif chosen:
                self.status_lbl.configure(text="В выбранной папке не найден horizon-client.exe", text_color=ERROR)

        ctk.CTkButton(
            btns,
            text="Выбрать папку...",
            width=165,
            height=40,
            corner_radius=12,
            font=("Segoe UI", 13, "bold"),
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            command=pick,
        ).pack(side="left", padx=8)

        ctk.CTkButton(
            btns,
            text="Отмена",
            width=110,
            height=40,
            corner_radius=12,
            font=("Segoe UI", 13, "bold"),
            fg_color=BG_INPUT,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=modal.destroy,
        ).pack(side="left", padx=8)

    def _on_play_clicked(self) -> None:
        if self.is_busy:
            return
        self._save_nick()
        ver = self.version_var.get()

        if is_horizon_version(ver):
            if not is_horizon_dir_valid(self.cfg.horizon_dir):
                self._ask_horizon_dir_modal(
                    lambda: (
                        self._ask_gcraft_theme_modal(self._start_launch_flow)
                        if not self.cfg.gcraft_theme_asked
                        else self._start_launch_flow()
                    )
                )
                return
            if not self.cfg.gcraft_theme_asked:
                self._ask_gcraft_theme_modal(self._start_launch_flow)
            else:
                self._start_launch_flow()
            return

        if not self.cfg.gcraft_theme_asked:
            self._ask_gcraft_theme_modal(self._start_launch_flow)
        else:
            self._start_launch_flow()

    def _start_launch_flow(self) -> None:
        ver = self.version_var.get()
        if not ver or ver in ("Загрузка...", "Нет версий"):
            return

        self.is_busy = True
        self.play_btn.configure(state="disabled")
        self.progress_bar.set(0)

        def set_status(text: str, color: str = TEXT_PRIMARY) -> None:
            self.after(0, lambda: self.status_lbl.configure(text=text, text_color=color))

        def set_max(val: int) -> None:
            self._progress_max = max(1, val)

        def set_progress(val: int) -> None:
            ratio = min(1.0, max(0.0, val / float(self._progress_max)))
            self.after(0, lambda: self.progress_bar.set(ratio))

        def worker() -> None:
            try:
                if self.cfg.auto_backup:
                    worlds = list_worlds(self.cfg.mc_dir, self.cfg.horizon_dir)
                    target_ed = "Rust" if is_horizon_version(ver) else "Java"
                    ed_worlds = [w for w in worlds if w.edition == target_ed][:1]
                    if ed_worlds and needs_auto_backup(self.cfg.mc_dir, ed_worlds[0]):
                        set_status(f"Авто-бэкап мира {ed_worlds[0].name}...", TEXT_LAVENDER)
                        create_fast_backup(
                            self.cfg.mc_dir,
                            ed_worlds,
                            include_configs=True,
                            horizon_dir=self.cfg.horizon_dir,
                        )

                if is_horizon_version(ver):
                    if self.cfg.gcraft_theme_enabled:
                        set_status("Применение темы G-Craft для Rust Edition...", TEXT_LAVENDER)
                        apply_gcraft_theme(self.cfg.horizon_dir, "26.3", True, edition_label="RUST EDITION")
                    set_status(f"Запуск Rust Edition ({self.cfg.username})...", SUCCESS)
                    self.after(0, lambda: self.progress_bar.set(1.0))
                    self.after(0, self.iconify)
                    proc = launch_horizon(self.cfg.horizon_dir, self.cfg.username)
                    set_status("Horizon (Rust Edition) запущен!", SUCCESS)
                    proc.wait()
                    if self.cfg.gcraft_theme_enabled:
                        try:
                            apply_gcraft_theme(self.cfg.horizon_dir, "26.3", False)
                        except Exception:
                            pass
                    self.after(0, self.deiconify)
                    set_status("Готов к запуску", TEXT_PRIMARY)
                    self.after(0, lambda: self.progress_bar.set(0))
                    return

                actual_ver = resolve_installed_version_id(ver, self.cfg.mc_dir)
                if not actual_ver:
                    set_status(f"Установка {ver}...", TEXT_LAVENDER)
                    callback = {
                        "setStatus": lambda s: set_status(s, TEXT_LAVENDER),
                        "setMax": set_max,
                        "setProgress": set_progress,
                    }
                    actual_ver = install_version(ver, self.cfg.mc_dir, callback)
                    self.installed_ids.add(actual_ver)

                if self.cfg.gcraft_theme_enabled:
                    set_status("Применение темы G-Craft...", TEXT_LAVENDER)
                    apply_gcraft_theme(self.cfg.mc_dir, actual_ver, True, edition_label="JAVA EDITION")

                launch_user = self.cfg.username
                launch_uuid = ""
                launch_token = "0"
                if self.cfg.auth_mode == "microsoft":
                    set_status("Обновление сессии Microsoft...", TEXT_LAVENDER)
                    launch_user, launch_uuid, launch_token = refresh_microsoft_session(self.cfg)

                set_status(f"Запуск {actual_ver} ({launch_user})...", SUCCESS)
                self.after(0, lambda: self.progress_bar.set(1.0))

                proc = launch_minecraft(
                    version_id=actual_ver,
                    username=launch_user,
                    ram_mb=self.cfg.ram_mb,
                    mc_dir=self.cfg.mc_dir,
                    extra_jvm_args=self.cfg.jvm_args,
                    use_gcraft_splash=self.cfg.gcraft_theme_enabled,
                    uuid_override=launch_uuid,
                    token_override=launch_token,
                )
                set_status(f"Minecraft {actual_ver} запущен!", SUCCESS)
                proc.wait()
                # Clean up G-Craft Theme from options.txt when game exits so external launchers don't use it
                if self.cfg.gcraft_theme_enabled:
                    try:
                        apply_gcraft_theme(self.cfg.mc_dir, actual_ver, False)
                    except Exception:
                        pass
                set_status("Готов к запуску", TEXT_PRIMARY)
                self.after(0, lambda: self.progress_bar.set(0))
            except Exception as exc:
                set_status(f"Ошибка: {exc}", ERROR)
            finally:
                self.is_busy = False
                self.after(0, self._update_play_button_state)

        threading.Thread(target=worker, daemon=True).start()
