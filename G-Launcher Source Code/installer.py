"""G-Launcher Wizard Installer — classic multi-step installer in G-Launcher neon-purple style."""

import json
import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog
import zipfile

import customtkinter as ctk
import minecraft_launcher_lib as mll
from PIL import Image
import requests

BG_PRIMARY = "#0E0B16"
BG_PANEL = "#1A1528"
BG_PANEL_HOVER = "#231C36"
BG_INPUT = "#130F1E"
BORDER_SUBTLE = "#2D2445"
ACCENT_PURPLE = "#8B5CF6"
ACCENT_PURPLE_HOVER = "#7C3AED"
ACCENT_MAGENTA = "#D946EF"
TEXT_PRIMARY = "#F8FAFC"
TEXT_LAVENDER = "#C4B5FD"
TEXT_MUTED = "#94A3B8"
SUCCESS = "#10B981"
WARNING = "#F59E0B"
ERROR = "#EF4444"

HORIZON_RELEASES_API = "https://api.github.com/repos/horizon-rust/horizon/releases?per_page=20"


def resource_path(rel_path: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel_path)


def detect_existing_minecraft() -> tuple[bool, str]:
    default_mc = mll.utils.get_minecraft_directory()
    has_versions = os.path.isdir(os.path.join(default_mc, "versions"))
    return (os.path.isdir(default_mc) and has_versions), default_mc


def detect_java(mc_dir: str) -> tuple[bool, str]:
    try:
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        out = subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT, text=True, **kw)
        first = out.splitlines()[0] if out else "Java"
        return True, f"Найдена системная {first}"
    except Exception:
        pass

    rt_dir = os.path.join(mc_dir, "runtime")
    if os.path.isdir(rt_dir):
        for _root, _dirs, files in os.walk(rt_dir):
            if "javaw.exe" in files or "java.exe" in files:
                return True, "Найдена Java в .minecraft/runtime"

    return False, "Java не найдена — рекомендуется установить"


def fetch_latest_horizon_release() -> tuple[str, str, int]:
    """Queries GitHub releases for latest horizon-windows-x64.zip. Returns (tag, url, size)."""
    r = requests.get(HORIZON_RELEASES_API, timeout=10, headers={"Accept": "application/vnd.github+json"})
    r.raise_for_status()
    for rel in r.json():
        tag = rel.get("tag_name", "")
        for asset in rel.get("assets", []):
            if asset.get("name", "").lower() == "horizon-windows-x64.zip":
                return tag, asset["browser_download_url"], int(asset.get("size", 0))
    raise RuntimeError("Релиз horizon-windows-x64.zip не найден на GitHub")


def create_desktop_shortcut(target_exe: str, icon_path: str) -> None:
    if sys.platform != "win32":
        return
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desktop):
        return
    lnk = os.path.join(desktop, "G-Launcher.lnk")
    ps_script = (
        f'$s = (New-Object -ComObject WScript.Shell).CreateShortcut("{lnk}");'
        f'$s.TargetPath = "{target_exe}";'
        f'$s.WorkingDirectory = "{os.path.dirname(target_exe)}";'
        f'$s.IconLocation = "{icon_path}";'
        f"$s.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    )


class GLauncherInstaller(ctk.CTk):
    """Classic multi-step wizard installer for G-Launcher & Rust Edition."""

    STEPS = ["Приветствие", "Компоненты", "Пути и Java", "Установка", "Готово"]

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")

        self.title("Мастер установки G-Launcher")
        self.geometry("760x540")
        self.resizable(False, False)
        self.configure(fg_color=BG_PRIMARY)

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"760x540+{(sw - 760) // 2}+{(sh - 540) // 2}")

        ico = resource_path(os.path.join("assets", "icon.ico"))
        if os.path.exists(ico):
            try:
                self.iconbitmap(ico)
            except Exception:
                pass

        self.img_logo = None
        logo_p = resource_path(os.path.join("assets", "logo_g.png"))
        if os.path.exists(logo_p):
            pil = Image.open(logo_p)
            self.img_logo = ctk.CTkImage(light_image=pil, dark_image=pil, size=(42, 42))

        self.mc_found, self.default_mc = detect_existing_minecraft()
        self.java_found, self.java_msg = detect_java(self.default_mc)
        self.horizon_tag = ""
        self.horizon_url = ""
        self.horizon_size = 0
        self.installed_exe_path = ""
        self.current_step = 0
        self.is_installing = False

        local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        self.install_dir_var = tk.StringVar(value=os.path.join(local_app, "G-Launcher"))
        self.shortcut_var = tk.BooleanVar(value=True)
        self.install_rust_var = tk.BooleanVar(value=False)
        self.rust_sounds_var = tk.BooleanVar(value=True)
        self.horizon_dir_var = tk.StringVar(value=os.path.join(local_app, "G-Launcher", "Horizon"))
        self.mc_mode_var = tk.StringVar(value="existing" if self.mc_found else "create")
        self.mc_dir_var = tk.StringVar(value=self.default_mc)
        self.java_mode_var = tk.StringVar(value="skip" if self.java_found else "install")

        self._build_shell()
        self._show_step(0)
        self._check_github_horizon_async()

    def _build_shell(self) -> None:
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=18, pady=18)

        # Left sidebar
        sidebar = ctk.CTkFrame(
            main, width=200, fg_color=BG_PANEL, corner_radius=16, border_width=1, border_color=BORDER_SUBTLE
        )
        sidebar.pack(side="left", fill="y", padx=(0, 14))
        sidebar.pack_propagate(False)

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=16, pady=(20, 18))
        if self.img_logo:
            ctk.CTkLabel(brand, image=self.img_logo, text="").pack(side="left", padx=(0, 8))
        title_col = ctk.CTkFrame(brand, fg_color="transparent")
        title_col.pack(side="left")
        ctk.CTkLabel(title_col, text="G-Launcher", font=("Segoe UI", 16, "bold"), text_color=TEXT_PRIMARY).pack(anchor="w")
        ctk.CTkLabel(title_col, text="Установщик", font=("Segoe UI", 11), text_color=TEXT_LAVENDER).pack(anchor="w")

        self.step_labels: list[ctk.CTkLabel] = []
        for idx, name in enumerate(self.STEPS):
            lbl = ctk.CTkLabel(
                sidebar,
                text=f"  {idx + 1}. {name}",
                font=("Segoe UI", 12, "bold"),
                text_color=TEXT_MUTED,
                anchor="w",
                height=34,
                corner_radius=10,
            )
            lbl.pack(fill="x", padx=12, pady=3)
            self.step_labels.append(lbl)

        # Right area: content + bottom navigation bar
        right = ctk.CTkFrame(main, fg_color="transparent")
        right.pack(side="right", fill="both", expand=True)

        self.content_card = ctk.CTkFrame(
            right, fg_color=BG_PANEL, corner_radius=16, border_width=1, border_color=BORDER_SUBTLE
        )
        self.content_card.pack(fill="both", expand=True, pady=(0, 12))

        nav = ctk.CTkFrame(right, fg_color="transparent", height=44)
        nav.pack(fill="x")
        nav.pack_propagate(False)

        self.cancel_btn = ctk.CTkButton(
            nav,
            text="Отмена",
            width=96,
            height=38,
            corner_radius=10,
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self.destroy,
        )
        self.cancel_btn.pack(side="left")

        self.next_btn = ctk.CTkButton(
            nav,
            text="Далее >",
            width=140,
            height=38,
            corner_radius=10,
            font=("Segoe UI", 13, "bold"),
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            command=self._on_next,
        )
        self.next_btn.pack(side="right")

        self.back_btn = ctk.CTkButton(
            nav,
            text="< Назад",
            width=105,
            height=38,
            corner_radius=10,
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._on_back,
        )
        self.back_btn.pack(side="right", padx=(0, 8))

    def _check_github_horizon_async(self) -> None:
        def worker() -> None:
            try:
                tag, url, sz = fetch_latest_horizon_release()
                self.horizon_tag = tag
                self.horizon_url = url
                self.horizon_size = sz
                if hasattr(self, "gh_status_lbl") and self.gh_status_lbl.winfo_exists():
                    mb = sz / (1024 * 1024) if sz else 0
                    self.after(
                        0,
                        lambda: self.gh_status_lbl.configure(
                            text=f"✓ GitHub: {tag} ({mb:.1f} MB)", text_color=SUCCESS
                        ),
                    )
            except Exception as exc:
                if hasattr(self, "gh_status_lbl") and self.gh_status_lbl.winfo_exists():
                    self.after(
                        0,
                        lambda: self.gh_status_lbl.configure(
                            text=f"⚠ Не удалось проверить GitHub: {exc}", text_color=WARNING
                        ),
                    )

        threading.Thread(target=worker, daemon=True).start()

    def _show_step(self, idx: int) -> None:
        self.current_step = idx
        for i, lbl in enumerate(self.step_labels):
            if i == idx:
                lbl.configure(fg_color=BG_INPUT, text_color=TEXT_PRIMARY)
            elif i < idx:
                lbl.configure(fg_color="transparent", text_color=TEXT_LAVENDER)
            else:
                lbl.configure(fg_color="transparent", text_color=TEXT_MUTED)

        for w in self.content_card.winfo_children():
            w.destroy()

        inner = ctk.CTkFrame(self.content_card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=22, pady=20)

        if idx == 0:
            self._render_step_welcome(inner)
            self.back_btn.configure(state="disabled")
            self.next_btn.configure(text="Далее >", state="normal")
        elif idx == 1:
            self._render_step_components(inner)
            self.back_btn.configure(state="normal")
            self.next_btn.configure(text="Далее >", state="normal")
        elif idx == 2:
            self._render_step_paths(inner)
            self.back_btn.configure(state="normal")
            self.next_btn.configure(text="Установить", state="normal")
        elif idx == 3:
            self._render_step_install(inner)
            self.back_btn.configure(state="disabled")
            self.next_btn.configure(text="Установка...", state="disabled")
            self.cancel_btn.configure(state="disabled")
            self._start_install_worker()
        elif idx == 4:
            self._render_step_done(inner)
            self.back_btn.configure(state="disabled")
            self.cancel_btn.configure(state="normal", text="Закрыть")
            self.next_btn.configure(
                text="Запустить", state="normal", fg_color=ACCENT_MAGENTA, hover_color=ACCENT_PURPLE
            )

    def _render_step_welcome(self, parent: ctk.CTkFrame) -> None:
        ctk.CTkLabel(
            parent, text="Добро пожаловать в мастер установки", font=("Segoe UI", 20, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 10))
        ctk.CTkLabel(
            parent,
            text="Этот мастер установит G-Launcher на ваш компьютер, настроит папку\n"
            ".minecraft, при необходимости установит Java и Minecraft Rust Edition\n"
            "(Horizon) со встроенными звуками игры.",
            font=("Segoe UI", 13),
            text_color=TEXT_LAVENDER,
            justify="left",
        ).pack(anchor="w", pady=(0, 18))

        info = ctk.CTkFrame(parent, fg_color=BG_INPUT, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        info.pack(fill="x")
        inf_in = ctk.CTkFrame(info, fg_color="transparent")
        inf_in.pack(fill="x", padx=16, pady=14)
        for line in (
            "• Поддержка Java Edition (Vanilla, Fabric, Forge, OptiFine, NeoForge, Quilt)",
            "• Поддержка Rust Edition (Horizon) с проверкой актуальной версии на GitHub",
            "• Встроенный дизайн G-Craft, авто-бэкапы миров и сетевая игра в Offline",
        ):
            ctk.CTkLabel(inf_in, text=line, font=("Segoe UI", 12), text_color=TEXT_PRIMARY).pack(anchor="w", pady=3)

    def _render_step_components(self, parent: ctk.CTkFrame) -> None:
        ctk.CTkLabel(
            parent, text="Выберите компоненты для установки", font=("Segoe UI", 18, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 14))

        # G-Launcher core
        b1 = ctk.CTkFrame(parent, fg_color=BG_INPUT, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        b1.pack(fill="x", pady=(0, 10))
        b1_in = ctk.CTkFrame(b1, fg_color="transparent")
        b1_in.pack(fill="x", padx=14, pady=12)
        cb_core = ctk.CTkCheckBox(
            b1_in,
            text="G-Launcher (обязательный компонент)",
            fg_color=ACCENT_PURPLE,
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 13, "bold"),
        )
        cb_core.select()
        cb_core.configure(state="disabled")
        cb_core.pack(anchor="w")
        ctk.CTkCheckBox(
            b1_in,
            text="Создать ярлык на рабочем столе",
            variable=self.shortcut_var,
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            text_color=TEXT_LAVENDER,
            font=("Segoe UI", 12),
        ).pack(anchor="w", pady=(8, 0), padx=(20, 0))

        # Rust Edition (Horizon)
        b2 = ctk.CTkFrame(parent, fg_color=BG_INPUT, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        b2.pack(fill="x")
        b2_in = ctk.CTkFrame(b2, fg_color="transparent")
        b2_in.pack(fill="x", padx=14, pady=12)

        top_r = ctk.CTkFrame(b2_in, fg_color="transparent")
        top_r.pack(fill="x")
        ctk.CTkCheckBox(
            top_r,
            text="Установить Minecraft Rust Edition (Horizon)",
            variable=self.install_rust_var,
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 13, "bold"),
        ).pack(side="left")

        gh_txt = "Проверка GitHub..."
        gh_col = TEXT_MUTED
        if self.horizon_tag:
            mb = self.horizon_size / (1024 * 1024) if self.horizon_size else 0
            gh_txt = f"✓ GitHub: {self.horizon_tag} ({mb:.1f} MB)"
            gh_col = SUCCESS
        self.gh_status_lbl = ctk.CTkLabel(b2_in, text=gh_txt, font=("Segoe UI", 11, "bold"), text_color=gh_col)
        self.gh_status_lbl.pack(anchor="w", padx=(28, 0), pady=(4, 4))

        ctk.CTkCheckBox(
            b2_in,
            text="Встроить звуки и ресурсы Minecraft в Rust Edition (horizon-prepare)",
            variable=self.rust_sounds_var,
            fg_color=ACCENT_PURPLE,
            hover_color=ACCENT_PURPLE_HOVER,
            text_color=TEXT_LAVENDER,
            font=("Segoe UI", 11),
        ).pack(anchor="w", padx=(28, 0), pady=(2, 0))

    def _render_step_paths(self, parent: ctk.CTkFrame) -> None:
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True)

        # Install dir
        self._dir_block(scroll, "Папка установки G-Launcher", self.install_dir_var)

        # .minecraft
        mc_box = ctk.CTkFrame(scroll, fg_color=BG_INPUT, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        mc_box.pack(fill="x", pady=(0, 10))
        mc_in = ctk.CTkFrame(mc_box, fg_color="transparent")
        mc_in.pack(fill="x", padx=14, pady=10)
        mc_top = ctk.CTkFrame(mc_in, fg_color="transparent")
        mc_top.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(mc_top, text="Папка .minecraft", font=("Segoe UI", 13, "bold"), text_color=TEXT_PRIMARY).pack(side="left")
        ctk.CTkLabel(
            mc_top,
            text="✓ Найдена" if self.mc_found else "⚠ Не найдена",
            font=("Segoe UI", 11, "bold"),
            text_color=SUCCESS if self.mc_found else WARNING,
        ).pack(side="right")
        r_mc = ctk.CTkFrame(mc_in, fg_color="transparent")
        r_mc.pack(fill="x", pady=(0, 6))
        ctk.CTkRadioButton(
            r_mc, text="Использовать существующую", variable=self.mc_mode_var, value="existing", fg_color=ACCENT_PURPLE
        ).pack(side="left", padx=(0, 14))
        ctk.CTkRadioButton(
            r_mc, text="Создать новую", variable=self.mc_mode_var, value="create", fg_color=ACCENT_PURPLE
        ).pack(side="left")
        self._path_entry_row(mc_in, self.mc_dir_var)

        # Horizon dir (if Rust Edition selected)
        if self.install_rust_var.get():
            self._dir_block(scroll, "Папка установки Horizon (Rust Edition)", self.horizon_dir_var)

        # Java
        j_box = ctk.CTkFrame(scroll, fg_color=BG_INPUT, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        j_box.pack(fill="x")
        j_in = ctk.CTkFrame(j_box, fg_color="transparent")
        j_in.pack(fill="x", padx=14, pady=10)
        j_top = ctk.CTkFrame(j_in, fg_color="transparent")
        j_top.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(j_top, text="Java", font=("Segoe UI", 13, "bold"), text_color=TEXT_PRIMARY).pack(side="left")
        ctk.CTkLabel(
            j_top,
            text=self.java_msg,
            font=("Segoe UI", 11, "bold"),
            text_color=SUCCESS if self.java_found else WARNING,
        ).pack(side="right")
        r_j = ctk.CTkFrame(j_in, fg_color="transparent")
        r_j.pack(fill="x")
        ctk.CTkRadioButton(
            r_j, text="Пропустить (уже есть)", variable=self.java_mode_var, value="skip", fg_color=ACCENT_PURPLE
        ).pack(side="left", padx=(0, 14))
        ctk.CTkRadioButton(
            r_j, text="Установить Java (8 и 21)", variable=self.java_mode_var, value="install", fg_color=ACCENT_PURPLE
        ).pack(side="left")

    def _dir_block(self, parent: ctk.CTkFrame, title: str, var: tk.StringVar) -> None:
        box = ctk.CTkFrame(parent, fg_color=BG_INPUT, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        box.pack(fill="x", pady=(0, 10))
        inner = ctk.CTkFrame(box, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=10)
        ctk.CTkLabel(inner, text=title, font=("Segoe UI", 13, "bold"), text_color=TEXT_PRIMARY).pack(anchor="w", pady=(0, 6))
        self._path_entry_row(inner, var)

    def _path_entry_row(self, parent: ctk.CTkFrame, var: tk.StringVar) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkEntry(
            row, textvariable=var, height=32, corner_radius=8, fg_color=BG_PANEL, border_color=BORDER_SUBTLE
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            row,
            text="Обзор...",
            width=84,
            height=32,
            corner_radius=8,
            fg_color=BG_PANEL,
            hover_color=BG_PANEL_HOVER,
            command=lambda: self._browse_to(var),
        ).pack(side="right")

    def _browse_to(self, var: tk.StringVar) -> None:
        chosen = filedialog.askdirectory(initialdir=var.get())
        if chosen:
            var.set(chosen)

    def _render_step_install(self, parent: ctk.CTkFrame) -> None:
        ctk.CTkLabel(
            parent, text="Установка компонентов...", font=("Segoe UI", 18, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 12))
        self.inst_status = ctk.CTkLabel(
            parent, text="Подготовка...", font=("Segoe UI", 13, "bold"), text_color=TEXT_LAVENDER
        )
        self.inst_status.pack(anchor="w", pady=(0, 8))
        self.inst_progress = ctk.CTkProgressBar(
            parent, height=12, corner_radius=6, fg_color=BG_INPUT, progress_color=ACCENT_PURPLE
        )
        self.inst_progress.pack(fill="x", pady=(0, 14))
        self.inst_progress.set(0)

        self.inst_log = ctk.CTkTextbox(
            parent, fg_color=BG_INPUT, text_color=TEXT_PRIMARY, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE
        )
        self.inst_log.pack(fill="both", expand=True)

    def _render_step_done(self, parent: ctk.CTkFrame) -> None:
        ctk.CTkLabel(
            parent, text="✓ Установка завершена!", font=("Segoe UI", 22, "bold"), text_color=SUCCESS
        ).pack(anchor="w", pady=(10, 10))
        ctk.CTkLabel(
            parent,
            text=f"G-Launcher установлен в:\n{self.install_dir_var.get()}\n\n"
            "Нажмите «Запустить», чтобы открыть лаунчер прямо сейчас.",
            font=("Segoe UI", 13),
            text_color=TEXT_LAVENDER,
            justify="left",
        ).pack(anchor="w")

    def _on_back(self) -> None:
        if self.current_step > 0 and not self.is_installing:
            self._show_step(self.current_step - 1)

    def _on_next(self) -> None:
        if self.current_step == 4:
            if self.installed_exe_path and os.path.isfile(self.installed_exe_path):
                subprocess.Popen([self.installed_exe_path], cwd=os.path.dirname(self.installed_exe_path))
            self.destroy()
            return
        if self.current_step < 3:
            self._show_step(self.current_step + 1)

    def _log(self, msg: str) -> None:
        def _append() -> None:
            if hasattr(self, "inst_log") and self.inst_log.winfo_exists():
                self.inst_log.insert("end", msg + "\n")
                self.inst_log.see("end")
            if hasattr(self, "inst_status") and self.inst_status.winfo_exists():
                self.inst_status.configure(text=msg)

        self.after(0, _append)

    def _set_prog(self, val: float) -> None:
        self.after(0, lambda: self.inst_progress.set(max(0.0, min(1.0, val))))

    def _start_install_worker(self) -> None:
        self.is_installing = True

        def worker() -> None:
            try:
                install_dir = self.install_dir_var.get().strip()
                mc_dir = self.mc_dir_var.get().strip() or self.default_mc
                os.makedirs(install_dir, exist_ok=True)
                os.makedirs(mc_dir, exist_ok=True)

                # 1. Copy G-Launcher.exe
                self._log("Копирование G-Launcher.exe...")
                src_exe = resource_path("G-Launcher.exe")
                if not os.path.isfile(src_exe):
                    src_exe = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "G-Launcher.exe")
                dst_exe = os.path.join(install_dir, "G-Launcher.exe")
                shutil.copy2(src_exe, dst_exe)
                self._set_prog(0.2)

                # 2. Prepare .minecraft if needed
                if self.mc_mode_var.get() == "create":
                    self._log("Создание структуры .minecraft...")
                    for sub in ("versions", "resourcepacks", "saves", "mods"):
                        os.makedirs(os.path.join(mc_dir, sub), exist_ok=True)
                self._set_prog(0.3)

                # 3. Java installation if selected
                if self.java_mode_var.get() == "install":
                    for i, comp in enumerate(("jre-legacy", "java-runtime-delta")):
                        self._log(f"Установка Java ({comp})...")
                        mll.runtime.install_jvm_runtime(comp, mc_dir)
                        self._set_prog(0.4 + i * 0.1)

                # 4. Rust Edition (Horizon) from GitHub + Sounds
                horizon_dir = ""
                if self.install_rust_var.get():
                    horizon_dir = self.horizon_dir_var.get().strip()
                    os.makedirs(horizon_dir, exist_ok=True)
                    if not self.horizon_url:
                        self._log("Поиск релиза Horizon на GitHub...")
                        self.horizon_tag, self.horizon_url, self.horizon_size = fetch_latest_horizon_release()

                    self._log(f"Скачивание Horizon {self.horizon_tag} с GitHub...")
                    zip_tmp = os.path.join(horizon_dir, "horizon-download.zip")
                    with requests.get(self.horizon_url, stream=True, timeout=60) as resp:
                        resp.raise_for_status()
                        total = int(resp.headers.get("content-length", 0)) or self.horizon_size or 1
                        done = 0
                        with open(zip_tmp, "wb") as f:
                            for chunk in resp.iter_content(chunk_size=262144):
                                if chunk:
                                    f.write(chunk)
                                    done += len(chunk)
                                    self._set_prog(0.5 + 0.25 * min(1.0, done / total))

                    self._log("Распаковка Horizon (Rust Edition)...")
                    with zipfile.ZipFile(zip_tmp, "r") as zf:
                        zf.extractall(horizon_dir)
                    os.remove(zip_tmp)

                    # Flatten if archive extracted into a single subfolder
                    entries = os.listdir(horizon_dir)
                    if len(entries) == 1 and os.path.isdir(os.path.join(horizon_dir, entries[0])):
                        sub = os.path.join(horizon_dir, entries[0])
                        for item in os.listdir(sub):
                            shutil.move(os.path.join(sub, item), os.path.join(horizon_dir, item))
                        os.rmdir(sub)

                    if self.rust_sounds_var.get():
                        self._log("Подготовка ресурсов и звуков Minecraft 26.3 для Rust Edition...")
                        mll.install.install_minecraft_version("26.3", mc_dir)
                        vjson = os.path.join(mc_dir, "versions", "26.3", "26.3.json")
                        server_jar = os.path.join(horizon_dir, "server.jar")
                        if os.path.isfile(vjson) and not os.path.isfile(server_jar):
                            with open(vjson, "r", encoding="utf-8") as f:
                                srv_url = json.load(f).get("downloads", {}).get("server", {}).get("url", "")
                            if srv_url:
                                self._log("Скачивание 26.3 server.jar для horizon-prepare...")
                                sr = requests.get(srv_url, timeout=60)
                                sr.raise_for_status()
                                with open(server_jar, "wb") as sf:
                                    sf.write(sr.content)

                        prep_exe = os.path.join(horizon_dir, "horizon-prepare.exe")
                        if os.path.isfile(prep_exe):
                            kw = {"cwd": horizon_dir}
                            if sys.platform == "win32":
                                kw["creationflags"] = subprocess.CREATE_NO_WINDOW
                            if os.path.isfile(server_jar):
                                self._log("Запуск horizon-prepare --prepare...")
                                subprocess.run(
                                    [prep_exe, "--prepare", "--server-jar", server_jar, "--minecraft-dir", mc_dir],
                                    check=False,
                                    **kw,
                                )
                            self._log("Встраивание звуков Minecraft (horizon-prepare sounds)...")
                            subprocess.run([prep_exe, "sounds", "--minecraft-dir", mc_dir], check=False, **kw)

                # 5. Save G-Launcher config.json
                appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
                cfg_dir = os.path.join(appdata, "G-Launcher")
                os.makedirs(cfg_dir, exist_ok=True)
                cfg_path = os.path.join(cfg_dir, "config.json")
                cfg_data: dict = {}
                if os.path.isfile(cfg_path):
                    try:
                        with open(cfg_path, "r", encoding="utf-8") as f:
                            cfg_data = json.load(f)
                    except Exception:
                        cfg_data = {}
                cfg_data["mc_dir"] = mc_dir
                if horizon_dir:
                    cfg_data["horizon_dir"] = horizon_dir
                with open(cfg_path, "w", encoding="utf-8") as f:
                    json.dump(cfg_data, f, indent=2, ensure_ascii=False)

                # 6. Shortcut
                if self.shortcut_var.get():
                    self._log("Создание ярлыка на рабочем столе...")
                    ico_src = resource_path(os.path.join("assets", "icon.ico"))
                    ico_dst = os.path.join(install_dir, "icon.ico")
                    if os.path.isfile(ico_src):
                        shutil.copy2(ico_src, ico_dst)
                    create_desktop_shortcut(dst_exe, ico_dst if os.path.isfile(ico_dst) else dst_exe)

                self.installed_exe_path = dst_exe
                self._set_prog(1.0)
                self._log("Готово!")
                self.after(0, lambda: self._show_step(4))
            except Exception as exc:
                self._log(f"Ошибка установки: {exc}")
                self.after(
                    0,
                    lambda: (
                        self.back_btn.configure(state="normal"),
                        self.cancel_btn.configure(state="normal"),
                    ),
                )
            finally:
                self.is_installing = False

        threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":
    app = GLauncherInstaller()
    app.mainloop()
