"""Animated splash screen for G-Launcher: Global -> lobal into G -> -Launcher out of G."""

import math
import random
import tkinter as tk
import tkinter.font as tkfont
from typing import Callable

from theme_colors import (
    ACCENT_MAGENTA,
    ACCENT_PURPLE,
    BG_PANEL,
    BG_PRIMARY,
    BORDER_SUBTLE,
    TEXT_LAVENDER,
    TEXT_PRIMARY,
)


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _lerp_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    a, b = _hex_to_rgb(c1), _hex_to_rgb(c2)
    return _rgb_to_hex(
        (
            int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t),
        )
    )


def _ease_in_out_cubic(t: float) -> float:
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def _ease_out_cubic(t: float) -> float:
    return 1 - pow(1 - t, 3)


def _ease_out_quart(t: float) -> float:
    return 1 - pow(1 - t, 4)


class SplashScreen:
    """Borderless animated splash window with exact typographic kerning."""

    WIDTH = 580
    HEIGHT = 320

    def __init__(self, master: tk.Misc, on_complete: Callable[[], None]) -> None:
        self.master = master
        self.on_complete = on_complete

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=BG_PRIMARY)

        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        x = (sw - self.WIDTH) // 2
        y = (sh - self.HEIGHT) // 2
        self.win.geometry(f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}")

        self.canvas = tk.Canvas(
            self.win,
            width=self.WIDTH,
            height=self.HEIGHT,
            bg=BG_PRIMARY,
            highlightthickness=2,
            highlightbackground=ACCENT_PURPLE,
        )
        self.canvas.pack(fill="both", expand=True)

        self._font_main = tkfont.Font(family="Segoe UI", size=44, weight="bold")
        self._font_sub = tkfont.Font(family="Segoe UI", size=10, weight="bold")

        # Measure exact widths for seamless kerning
        self._w_G = self._font_main.measure("G")
        self._w_global = self._font_main.measure("Global")
        self._w_full = self._font_main.measure("G-Launcher")

        # Exact left-edge offsets for each letter of "lobal" relative to "Global" left edge
        self._lobal_chars: list[tuple[str, int]] = []
        prefix = "G"
        for ch in "lobal":
            self._lobal_chars.append((ch, self._font_main.measure(prefix)))
            prefix += ch

        self._frame = 0
        self._fps_ms = 16  # ~60 FPS
        self._total_frames = 210  # ~3.4s

        rng = random.Random(77)
        self._particles = [
            {
                "x": rng.uniform(24, self.WIDTH - 24),
                "y": rng.uniform(24, self.HEIGHT - 24),
                "vx": rng.uniform(-0.3, 0.3),
                "vy": rng.uniform(-0.4, -0.08),
                "r": rng.choice([1.5, 2.0, 2.5]),
                "col": ACCENT_PURPLE if rng.random() > 0.35 else ACCENT_MAGENTA,
            }
            for _ in range(24)
        ]

        self._draw_static_backdrop()
        self._animate()

    def _draw_static_backdrop(self) -> None:
        w, h = self.WIDTH, self.HEIGHT
        self.canvas.create_rectangle(
            14, 14, w - 14, h - 14,
            fill=BG_PANEL, outline=BORDER_SUBTLE, width=1,
        )
        self.canvas.create_line(14, 44, 14, 14, 44, 14, fill=ACCENT_MAGENTA, width=2)
        self.canvas.create_line(w - 44, 14, w - 14, 14, w - 14, 44, fill=ACCENT_PURPLE, width=2)
        self.canvas.create_line(14, h - 44, 14, h - 14, 44, h - 14, fill=ACCENT_PURPLE, width=2)
        self.canvas.create_line(w - 44, h - 14, w - 14, h - 14, w - 14, h - 44, fill=ACCENT_MAGENTA, width=2)

    def _draw_particles(self) -> None:
        for p in self._particles:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            if p["y"] < 20:
                p["y"] = self.HEIGHT - 20
            if p["x"] < 20:
                p["x"] = self.WIDTH - 20
            if p["x"] > self.WIDTH - 20:
                p["x"] = 20
            r = p["r"]
            self.canvas.create_oval(
                p["x"] - r, p["y"] - r, p["x"] + r, p["y"] + r,
                fill=p["col"], outline="", tags="anim",
            )

    def _animate(self) -> None:
        f = self._frame
        self.canvas.delete("anim")
        self._draw_particles()

        cx = self.WIDTH // 2
        cy = self.HEIGHT // 2 - 14

        global_left = cx - self._w_global / 2.0
        g_center_left = cx - self._w_G / 2.0
        final_left = cx - self._w_full / 2.0

        # Phase 1 (0..46): "Global" fades in with exact kerning and holds briefly
        if f < 46:
            t = _ease_out_cubic(min(1.0, f / 32.0))
            g_col = _lerp_hex(BG_PANEL, ACCENT_PURPLE, t)
            l_col = _lerp_hex(BG_PANEL, TEXT_PRIMARY, t)
            y_off = 10 * (1.0 - t)

            self.canvas.create_text(
                global_left, cy + y_off, text="G", anchor="w",
                font=self._font_main, fill=g_col, tags="anim",
            )
            for ch, rel_x in self._lobal_chars:
                self.canvas.create_text(
                    global_left + rel_x, cy + y_off, text=ch, anchor="w",
                    font=self._font_main, fill=l_col, tags="anim",
                )

        # Phase 2 (46..104): "lobal" smoothly slides behind/into G while G centers
        elif f < 104:
            t = (f - 46) / 58.0
            g_left = global_left + (g_center_left - global_left) * _ease_in_out_cubic(t)
            g_center_x = g_left + self._w_G / 2.0

            # Draw lobal letters sliding into G (behind the G mask)
            for i, (ch, rel_x) in enumerate(self._lobal_chars):
                start_t = i * 0.08
                end_t = min(1.0, start_t + 0.6)
                lt = max(0.0, min(1.0, (t - start_t) / (end_t - start_t)))
                elt = _ease_in_out_cubic(lt)
                start_x = global_left + rel_x
                lx = start_x + (g_left + 6 - start_x) * elt
                l_col = _lerp_hex(TEXT_PRIMARY, BG_PANEL, max(0.0, (elt - 0.55) / 0.45))
                if elt < 0.96:
                    self.canvas.create_text(
                        lx, cy, text=ch, anchor="w",
                        font=self._font_main, fill=l_col, tags="anim",
                    )

            # Mask left of G center so absorbed letters tuck cleanly into G
            self.canvas.create_rectangle(
                16, cy - 42, g_left + self._w_G * 0.65, cy + 42,
                fill=BG_PANEL, outline="", tags="anim",
            )

            # Neon absorption ripple around G
            pulse = math.sin(min(1.0, t * 1.15) * math.pi)
            if pulse > 0.05:
                for idx, mult in enumerate((1.0, 1.4)):
                    rr = 28 + 24 * pulse * mult
                    rc = _lerp_hex(
                        BG_PANEL,
                        ACCENT_MAGENTA if idx == 0 else ACCENT_PURPLE,
                        pulse * (0.85 - idx * 0.35),
                    )
                    self.canvas.create_oval(
                        g_center_x - rr, cy - rr, g_center_x + rr, cy + rr,
                        outline=rc, width=2, tags="anim",
                    )

            g_col = _lerp_hex(ACCENT_PURPLE, ACCENT_MAGENTA, pulse * 0.65)
            self.canvas.create_text(
                g_left, cy, text="G", anchor="w",
                font=self._font_main, fill=g_col, tags="anim",
            )

        # Phase 3 (104..162): "-Launcher" slides out from inside G to exact kerning
        elif f < 162:
            t = (f - 104) / 58.0
            et = _ease_out_quart(t)
            g_left = g_center_left + (final_left - g_center_left) * _ease_out_cubic(min(1.0, t * 1.1))
            target_l_left = final_left + self._w_G
            # Starts hidden inside G, emerges smoothly to target_l_left
            l_left = (g_left + 8) + (target_l_left - (g_left + 8)) * et
            l_col = _lerp_hex(BG_PANEL, TEXT_PRIMARY, min(1.0, t * 1.45))

            if t > 0.04:
                self.canvas.create_text(
                    l_left, cy, text="-Launcher", anchor="w",
                    font=self._font_main, fill=l_col, tags="anim",
                )

            # Mask left of G's right edge so "-Launcher" literally emerges from inside G
            self.canvas.create_rectangle(
                16, cy - 42, g_left + self._w_G * 0.85, cy + 42,
                fill=BG_PANEL, outline="", tags="anim",
            )
            self.canvas.create_text(
                g_left, cy, text="G", anchor="w",
                font=self._font_main, fill=ACCENT_PURPLE, tags="anim",
            )

        # Phase 4 (162..210): Settled G-Launcher, neon underline sweep, subtitle & fade-out
        else:
            t = min(1.0, (f - 162) / 26.0)
            self.canvas.create_text(
                final_left, cy, text="G", anchor="w",
                font=self._font_main, fill=ACCENT_PURPLE, tags="anim",
            )
            self.canvas.create_text(
                final_left + self._w_G, cy, text="-Launcher", anchor="w",
                font=self._font_main, fill=TEXT_PRIMARY, tags="anim",
            )

            bar_w = self._w_full * _ease_out_cubic(t)
            self.canvas.create_rectangle(
                cx - bar_w / 2, cy + 46, cx + bar_w / 2, cy + 49,
                fill=ACCENT_MAGENTA, outline="", tags="anim",
            )
            sub_col = _lerp_hex(BG_PANEL, TEXT_LAVENDER, t)
            self.canvas.create_text(
                cx, cy + 72, text="MINECRAFT  LAUNCHER",
                font=self._font_sub, fill=sub_col, tags="anim",
            )

            if f >= 192:
                fade_t = (f - 192) / 18.0
                self.win.attributes("-alpha", max(0.0, 1.0 - fade_t))

        self._frame += 1
        if self._frame <= self._total_frames:
            self.win.after(self._fps_ms, self._animate)
        else:
            self.win.destroy()
            self.on_complete()
