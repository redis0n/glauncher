"""Generates crisp, built-in PNG and ICO visual assets for G-Launcher."""

import math
import os
import random
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from theme_colors import (
    ACCENT_MAGENTA,
    ACCENT_PURPLE,
    BG_INPUT,
    BG_PANEL,
    BG_PRIMARY,
    TEXT_LAVENDER,
    TEXT_PRIMARY,
)


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _lerp_color(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default()


def generate_logo_and_icon(assets_dir: str) -> None:
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    c_bg = _hex_to_rgb(BG_PANEL)
    c_p = _hex_to_rgb(ACCENT_PURPLE)
    c_m = _hex_to_rgb(ACCENT_MAGENTA)

    # Outer glow layer
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.rounded_rectangle([24, 24, size - 24, size - 24], radius=56, outline=(*c_p, 160), width=16)
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # Main rounded tile
    draw.rounded_rectangle([28, 28, size - 28, size - 28], radius=52, fill=(*c_bg, 255))

    # Gradient border
    for i in range(6):
        t = i / 5.0
        col = _lerp_color(c_p, c_m, t)
        draw.rounded_rectangle(
            [28 + i, 28 + i, size - 28 - i, size - 28 - i],
            radius=max(10, 52 - i),
            outline=(*col, 255 if i < 3 else 140),
            width=2,
        )

    # Stylized geometric "G"
    font = _load_font(152, bold=True)
    text_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(text_layer)
    bbox = tdraw.textbbox((0, 0), "G", font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (size - tw) // 2 - bbox[0]
    ty = (size - th) // 2 - bbox[1] - 4

    # Glow behind G
    tglow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    tgdraw = ImageDraw.Draw(tglow)
    tgdraw.text((tx, ty), "G", font=font, fill=(*c_m, 180))
    tglow = tglow.filter(ImageFilter.GaussianBlur(10))
    img = Image.alpha_composite(img, tglow)

    tdraw.text((tx, ty), "G", font=font, fill=(*_hex_to_rgb(TEXT_PRIMARY), 255))
    # Small accent voxel dot inside G
    tdraw.rectangle([size // 2 + 12, size // 2 - 4, size // 2 + 34, size // 2 + 18], fill=(*c_p, 255))
    img = Image.alpha_composite(img, text_layer)

    img.save(os.path.join(assets_dir, "logo_g.png"))
    img.save(
        os.path.join(assets_dir, "icon.ico"),
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )


def generate_hero_banner(assets_dir: str) -> None:
    w, h = 760, 210
    c_top = _hex_to_rgb(BG_PRIMARY)
    c_bot = _hex_to_rgb(BG_PANEL)
    c_p = _hex_to_rgb(ACCENT_PURPLE)
    c_m = _hex_to_rgb(ACCENT_MAGENTA)
    c_lav = _hex_to_rgb(TEXT_LAVENDER)

    img = Image.new("RGBA", (w, h), (*c_top, 255))
    draw = ImageDraw.Draw(img)

    # Vertical gradient
    for y in range(h):
        col = _lerp_color(c_top, c_bot, y / h)
        draw.line([(0, y), (w, y)], fill=(*col, 255))

    # Glowing nebula blobs
    nebula = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ndraw = ImageDraw.Draw(nebula)
    ndraw.ellipse([w - 300, -60, w + 40, h + 40], fill=(*c_p, 65))
    ndraw.ellipse([w - 200, 20, w - 20, h + 60], fill=(*c_m, 55))
    ndraw.ellipse([-60, 40, 220, h + 80], fill=(*c_p, 35))
    nebula = nebula.filter(ImageFilter.GaussianBlur(36))
    img = Image.alpha_composite(img, nebula)
    draw = ImageDraw.Draw(img)

    # Perspective neon grid on bottom half
    horizon_y = int(h * 0.58)
    for i in range(1, 8):
        t = (i / 7.0) ** 1.6
        gy = int(horizon_y + (h - horizon_y) * t)
        alpha = int(30 + 60 * t)
        draw.line([(0, gy), (w, gy)], fill=(*c_p, alpha), width=1)

    cx = w // 2
    for offset in range(-12, 13):
        x_top = cx + offset * 28
        x_bot = cx + offset * 90
        draw.line([(x_top, horizon_y), (x_bot, h)], fill=(*c_p, 40), width=1)

    # Horizon glow line
    draw.line([(0, horizon_y), (w, horizon_y)], fill=(*c_m, 110), width=2)

    # Stars
    rng = random.Random(42)
    for _ in range(55):
        sx = rng.randint(10, w - 10)
        sy = rng.randint(8, horizon_y - 8)
        sr = rng.choice([1, 1, 2])
        sa = rng.randint(80, 210)
        sc = c_lav if rng.random() > 0.3 else c_m
        draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(*sc, sa))

    # Floating stylized voxel cubes on the right
    def draw_cube(cx_pos: int, cy_pos: int, r: int, accent: tuple[int, int, int]) -> None:
        top_pts = [
            (cx_pos, cy_pos - r),
            (cx_pos + int(r * 0.86), cy_pos - int(r * 0.5)),
            (cx_pos, cy_pos),
            (cx_pos - int(r * 0.86), cy_pos - int(r * 0.5)),
        ]
        left_pts = [
            (cx_pos - int(r * 0.86), cy_pos - int(r * 0.5)),
            (cx_pos, cy_pos),
            (cx_pos, cy_pos + r),
            (cx_pos - int(r * 0.86), cy_pos + int(r * 0.5)),
        ]
        right_pts = [
            (cx_pos, cy_pos),
            (cx_pos + int(r * 0.86), cy_pos - int(r * 0.5)),
            (cx_pos + int(r * 0.86), cy_pos + int(r * 0.5)),
            (cx_pos, cy_pos + r),
        ]
        draw.polygon(top_pts, fill=(*_lerp_color(accent, (255, 255, 255), 0.25), 230))
        draw.polygon(left_pts, fill=(*_lerp_color(accent, c_top, 0.45), 230))
        draw.polygon(right_pts, fill=(*_lerp_color(accent, c_top, 0.7), 230))
        draw.line(top_pts + [top_pts[0]], fill=(*c_lav, 180), width=1)

    draw_cube(w - 135, 108, 42, c_p)
    draw_cube(w - 68, 72, 24, c_m)
    draw_cube(w - 205, 138, 22, c_lav)

    # Welcome typography directly on banner (no opaque box artifact)
    title_font = _load_font(28, bold=True)
    sub_font = _load_font(14, bold=True)
    c_white = _hex_to_rgb(TEXT_PRIMARY)

    # Soft shadow behind text for readability
    draw.text((27, 72), "Добро пожаловать в G-Craft", font=title_font, fill=(8, 6, 13, 230))
    draw.text((25, 70), "Добро пожаловать в G-Craft", font=title_font, fill=(*c_white, 255))

    sub_text = "Минималистичный запуск Minecraft без лишних окон.\nВыбирай любую версию и играй в пару кликов."
    # Subtle soft dark glow behind subtitle so grid lines don't reduce contrast
    sub_glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sg_draw = ImageDraw.Draw(sub_glow)
    sg_draw.text((25, 134), sub_text, font=sub_font, fill=(8, 6, 13, 230), spacing=6)
    sub_glow = sub_glow.filter(ImageFilter.GaussianBlur(4))
    img = Image.alpha_composite(img, sub_glow)
    draw = ImageDraw.Draw(img)

    draw.text((26, 135), sub_text, font=sub_font, fill=(8, 6, 13, 240), spacing=6)
    draw.text((25, 134), sub_text, font=sub_font, fill=(241, 233, 255, 255), spacing=6)

    # Rounded mask
    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([0, 0, w, h], radius=18, fill=255)
    img.putalpha(mask)

    img.save(os.path.join(assets_dir, "hero_banner.png"))


def generate_avatar(assets_dir: str) -> None:
    s = 64
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    c_bg = _hex_to_rgb(BG_INPUT)
    c_p = _hex_to_rgb(ACCENT_PURPLE)
    c_m = _hex_to_rgb(ACCENT_MAGENTA)
    c_lav = _hex_to_rgb(TEXT_LAVENDER)

    draw.rounded_rectangle([2, 2, s - 2, s - 2], radius=14, fill=(*c_bg, 255), outline=(*c_p, 220), width=2)
    # Voxel face
    draw.rectangle([16, 16, 48, 48], fill=(*c_p, 255))
    draw.rectangle([16, 16, 48, 25], fill=(*c_m, 255))
    # Eyes
    draw.rectangle([21, 29, 28, 35], fill=(*c_lav, 255))
    draw.rectangle([36, 29, 43, 35], fill=(*c_lav, 255))
    # Visor/mouth accent
    draw.rectangle([26, 39, 38, 43], fill=(248, 250, 252, 230))

    img.save(os.path.join(assets_dir, "avatar.png"))


def generate_icons(assets_dir: str) -> None:
    s = 32
    white = (*_hex_to_rgb(TEXT_PRIMARY), 255)
    lav = (*_hex_to_rgb(TEXT_LAVENDER), 255)
    purple = (*_hex_to_rgb(ACCENT_PURPLE), 255)

    # Play icon
    play = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(play).polygon([(9, 6), (26, 16), (9, 26)], fill=white)
    play.save(os.path.join(assets_dir, "icon_play.png"))

    # Download icon
    dl = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dl)
    dd.rectangle([14, 5, 18, 18], fill=white)
    dd.polygon([(9, 15), (23, 15), (16, 23)], fill=white)
    dd.rounded_rectangle([6, 24, 26, 27], radius=1, fill=white)
    dl.save(os.path.join(assets_dir, "icon_download.png"))

    # Settings gear-like icon
    cfg = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cfg)
    cx, cy = 16, 16
    for ang in range(0, 360, 45):
        rad = math.radians(ang)
        px = cx + math.cos(rad) * 10
        py = cy + math.sin(rad) * 10
        cd.ellipse([px - 3, py - 3, px + 3, py + 3], fill=lav)
    cd.ellipse([8, 8, 24, 24], fill=lav)
    cd.ellipse([12, 12, 20, 20], fill=(0, 0, 0, 0))
    cfg.save(os.path.join(assets_dir, "icon_settings.png"))

    # Folder icon
    fld = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fld)
    fd.rounded_rectangle([4, 7, 14, 13], radius=2, fill=lav)
    fd.rounded_rectangle([4, 10, 28, 25], radius=3, fill=lav)
    fld.save(os.path.join(assets_dir, "icon_folder.png"))

    # Sparkle / Theme icon
    spk = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sd = ImageDraw.Draw(spk)
    sd.polygon([(16, 3), (19, 13), (29, 16), (19, 19), (16, 29), (13, 19), (3, 16), (13, 13)], fill=purple)
    sd.polygon([(16, 8), (18, 14), (24, 16), (18, 18), (16, 24), (14, 18), (8, 16), (14, 14)], fill=white)
    spk.save(os.path.join(assets_dir, "icon_theme.png"))


def ensure_assets(assets_dir: str) -> None:
    os.makedirs(assets_dir, exist_ok=True)
    generate_logo_and_icon(assets_dir)
    generate_hero_banner(assets_dir)
    generate_avatar(assets_dir)
    generate_icons(assets_dir)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    ensure_assets(os.path.join(here, "assets"))
    print("Assets generated successfully.")
