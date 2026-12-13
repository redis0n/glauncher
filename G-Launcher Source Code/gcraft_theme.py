"""Generates and manages the G-Craft in-game Minecraft resource pack."""

import json
import os
import random
import re
import shutil
import zipfile
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from theme_colors import (
    ACCENT_MAGENTA,
    ACCENT_PURPLE,
    BG_INPUT,
    BG_PANEL,
    BG_PRIMARY,
    BORDER_SUBTLE,
    TEXT_LAVENDER,
    TEXT_PRIMARY,
)

PACK_NAME = "G-Craft Theme"
PACK_ENTRY = f'"file/{PACK_NAME}"'


def _hex(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _detect_pack_format(version_id: str | None, mc_dir: str | None = None) -> int:
    # Try reading exact resource pack format from the version jar's version.json
    if version_id and mc_dir:
        for candidate in (version_id, re.sub(r"^(Fabric|Forge|OptiFine|Quilt|NeoForge)\s+", "", version_id)):
            jar_path = os.path.join(mc_dir, "versions", candidate, f"{candidate}.jar")
            if os.path.isfile(jar_path):
                try:
                    with zipfile.ZipFile(jar_path, "r") as zf:
                        if "version.json" in zf.namelist():
                            vinfo = json.loads(zf.read("version.json"))
                            pv = vinfo.get("pack_version")
                            if isinstance(pv, dict):
                                if "resource_major" in pv:
                                    return int(pv["resource_major"])
                                if "resource" in pv:
                                    return int(pv["resource"])
                except Exception:
                    pass

    if not version_id:
        return 75
    if version_id.startswith("26."):
        return 75
    m = re.search(r"1\.(\d+)(?:\.(\d+))?", version_id)
    if not m:
        return 75
    minor = int(m.group(1))
    patch = int(m.group(2) or 0)
    if minor >= 21:
        if patch >= 11:
            return 75
        if patch >= 9:
            return 69
        if patch >= 5:
            return 55
        return 34 if patch < 4 else 46
    if minor == 20:
        if patch >= 5:
            return 32
        if patch >= 2:
            return 18
        return 15
    if minor == 19:
        return 13 if patch >= 4 else 9
    if minor == 18:
        return 8
    if minor == 17:
        return 7
    if minor == 16:
        return 6 if patch >= 2 else 5
    if minor in (13, 14, 15):
        return 4
    if minor in (11, 12):
        return 3
    return 2


def _write_panorama(bg_dir: str) -> None:
    os.makedirs(bg_dir, exist_ok=True)
    s = 512
    c_bg = _hex(BG_PRIMARY)
    c_pan = _hex(BG_PANEL)
    c_p = _hex(ACCENT_PURPLE)
    c_m = _hex(ACCENT_MAGENTA)
    c_lav = _hex(TEXT_LAVENDER)

    for idx in range(6):
        img = Image.new("RGBA", (s, s), (*c_bg, 255))
        draw = ImageDraw.Draw(img)

        if idx == 4:  # Top (sky)
            for y in range(s):
                draw.line([(0, y), (s, y)], fill=(*c_bg, 255))
            rng = random.Random(100 + idx)
            for _ in range(140):
                x, y = rng.randint(0, s - 1), rng.randint(0, s - 1)
                r = rng.choice([1, 1, 2])
                col = c_lav if rng.random() > 0.25 else c_m
                draw.ellipse([x - r, y - r, x + r, y + r], fill=(*col, rng.randint(90, 220)))
        elif idx == 5:  # Bottom (neon grid floor)
            draw.rectangle([0, 0, s, s], fill=(*c_bg, 255))
            step = 32
            for g in range(0, s + 1, step):
                draw.line([(g, 0), (g, s)], fill=(*c_p, 75), width=2)
                draw.line([(0, g), (s, g)], fill=(*c_p, 75), width=2)
        else:  # 4 side faces (0..3)
            for y in range(s):
                t = y / s
                col = (
                    int(c_bg[0] + (c_pan[0] - c_bg[0]) * t),
                    int(c_bg[1] + (c_pan[1] - c_bg[1]) * t),
                    int(c_bg[2] + (c_pan[2] - c_bg[2]) * t),
                )
                draw.line([(0, y), (s, y)], fill=(*col, 255))

            # Aurora / glow wave
            glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            gdraw = ImageDraw.Draw(glow)
            gdraw.ellipse([-80, s // 2 - 90, s + 80, s // 2 + 50], fill=(*c_p, 55))
            gdraw.ellipse([s // 4, s // 2 - 50, s, s // 2 + 60], fill=(*c_m, 40))
            glow = glow.filter(ImageFilter.GaussianBlur(34))
            img = Image.alpha_composite(img, glow)
            draw = ImageDraw.Draw(img)

            # Horizon line & lower grid
            hy = s // 2 + 24
            draw.line([(0, hy), (s, hy)], fill=(*c_m, 140), width=2)
            for i in range(1, 9):
                gy = hy + int(((i / 8.0) ** 1.5) * (s - hy))
                draw.line([(0, gy), (s, gy)], fill=(*c_p, 70), width=1)
            for vx in range(0, s + 1, 64):
                draw.line([(vx, hy), (vx, s)], fill=(*c_p, 55), width=1)

            rng = random.Random(200 + idx)
            for _ in range(70):
                x, y = rng.randint(4, s - 4), rng.randint(4, hy - 10)
                r = rng.choice([1, 1, 2])
                draw.ellipse([x - r, y - r, x + r, y + r], fill=(*c_lav, rng.randint(80, 210)))

        img.save(os.path.join(bg_dir, f"panorama_{idx}.png"))

    overlay = Image.new("RGBA", (64, 64), (*c_bg, 50))
    overlay.save(os.path.join(bg_dir, "panorama_overlay.png"))


def _is_legacy_split_logo(version_id: str | None) -> bool:
    """Minecraft <= 1.19.4 uses a 256x256 split title logo (155x44 + 119x44)."""
    if not version_id:
        return False
    if version_id.startswith("26."):
        return False
    m = re.search(r"1\.(\d+)", version_id)
    if not m:
        return False
    return int(m.group(1)) <= 19


def _write_title_logo(
    title_dir: str, edition_label: str = "JAVA EDITION", legacy_split: bool = False
) -> None:
    os.makedirs(title_dir, exist_ok=True)
    w, h = (1096, 176) if legacy_split else (1024, 256)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    c_p = _hex(ACCENT_PURPLE)
    c_m = _hex(ACCENT_MAGENTA)
    c_w = _hex(TEXT_PRIMARY)
    c_lav = _hex(TEXT_LAVENDER)

    font = _load_font(124 if legacy_split else 138, bold=True)
    text = "G-Craft"

    # Measure
    tmp = ImageDraw.Draw(img)
    bbox = tmp.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (w - tw) // 2 - bbox[0]
    ty = (h - th) // 2 - bbox[1] - (6 if legacy_split else 10)

    # Neon glow behind text
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.text((tx, ty), text, font=font, fill=(*c_p, 210))
    gdraw.text((tx + 4, ty + 4), text, font=font, fill=(*c_m, 160))
    glow = glow.filter(ImageFilter.GaussianBlur(12 if legacy_split else 14))
    img = Image.alpha_composite(img, glow)

    draw = ImageDraw.Draw(img)
    # Shadow
    draw.text((tx + 5, ty + 5), text, font=font, fill=(14, 11, 22, 230))
    # Main crisp text: "G" in electric purple, "-Craft" in cold white
    g_bbox = draw.textbbox((0, 0), "G", font=font)
    g_w = g_bbox[2] - g_bbox[0]
    draw.text((tx, ty), "G", font=font, fill=(*c_m, 255))
    draw.text((tx + g_w + 4, ty), "-Craft", font=font, fill=(*c_w, 255))

    # Accent underline bar
    bar_w = int(tw * 0.72)
    bx1 = (w - bar_w) // 2
    bar_y = h - 18 if legacy_split else h - 34
    draw.rounded_rectangle([bx1, bar_y, bx1 + bar_w, bar_y + 8], radius=4, fill=(*c_p, 230))

    if legacy_split:
        # 4x HD 256x256 sheet -> 1024x1024: (0,0)-(620,176) and (0,180)-(476,356)
        sheet = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        sheet.paste(img.crop((0, 0, 620, 176)), (0, 0))
        sheet.paste(img.crop((620, 0, 1096, 176)), (0, 180))
        sheet.save(os.path.join(title_dir, "minecraft.png"))
    else:
        img.save(os.path.join(title_dir, "minecraft.png"))

    # Edition subtitle: 512x64, rendered area is y=0..55; place text at y=20..50 so it's lower and never clipped
    ew, eh = 512, 64
    ed = Image.new("RGBA", (ew, eh), (0, 0, 0, 0))
    edraw = ImageDraw.Draw(ed)
    efont = _load_font(28, bold=True)
    eb = edraw.textbbox((0, 0), edition_label, font=efont)
    tw_e, th_e = eb[2] - eb[0], eb[3] - eb[1]
    ex = (ew - tw_e) // 2 - eb[0]
    # Bottom of text at y=50 (well inside 0..55), leaving ~22px gap above it
    ey = 50 - th_e - eb[1]
    edraw.text((ex + 2, ey + 2), edition_label, font=efont, fill=(14, 11, 22, 220))
    edraw.text((ex, ey), edition_label, font=efont, fill=(*c_lav, 250))
    ed.save(os.path.join(title_dir, "edition.png"))


def _write_mojang_loading_logo(title_dir: str) -> None:
    """Generates mojangstudios.png (512x512 split from 1024x256) with MOJANG higher and Powered by G-Launcher below."""
    os.makedirs(title_dir, exist_ok=True)
    wide = Image.new("RGBA", (1024, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(wide)

    # Upper row: "MOJANG STUDIOS" shifted higher
    m_font = _load_font(84, bold=True)
    m_text = "MOJANG STUDIOS"
    mb = d.textbbox((0, 0), m_text, font=m_font)
    mw = mb[2] - mb[0]
    mx = (1024 - mw) // 2 - mb[0]
    my = 38 - mb[1]
    d.text((mx, my), m_text, font=m_font, fill=(255, 255, 255, 255))

    # Lower row: "Powered by G-Launcher" centered below
    p_font = _load_font(34, bold=True)
    p_text = "Powered by G-Launcher"
    pb = d.textbbox((0, 0), p_text, font=p_font)
    pw = pb[2] - pb[0]
    px = (1024 - pw) // 2 - pb[0]
    py = 166 - pb[1]
    d.text((px, py), p_text, font=p_font, fill=(220, 208, 255, 240))

    # Minecraft draws top 512x256 on the left and bottom 512x256 on the right
    out = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    out.paste(wide.crop((0, 0, 512, 256)), (0, 0))
    out.paste(wide.crop((512, 0, 1024, 256)), (0, 256))
    out.save(os.path.join(title_dir, "mojangstudios.png"))


def _write_modern_widgets(widget_dir: str) -> None:
    os.makedirs(widget_dir, exist_ok=True)
    # 2x supersampled crisp non-pixelated rounded buttons
    w, h = 400, 40
    c_pan = _hex(BG_PANEL)
    c_in = _hex(BG_INPUT)
    c_brd = _hex(BORDER_SUBTLE)
    c_p = _hex(ACCENT_PURPLE)
    c_m = _hex(ACCENT_MAGENTA)

    def make_btn(
        name: str,
        fill_col: tuple[int, int, int],
        border_col: tuple[int, int, int],
        glow_col: tuple[int, int, int] | None = None,
        alpha: int = 242,
    ) -> None:
        # Draw at 2x then downsample with LANCZOS for ultra-smooth anti-aliased edges
        sw, sh = w * 2, h * 2
        img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(
            [2, 2, sw - 3, sh - 3],
            radius=16,
            fill=(*fill_col, alpha),
            outline=(*border_col, 255),
            width=4,
        )
        if glow_col is not None:
            # Subtle inner top highlight line in G-Launcher style
            d.rounded_rectangle(
                [6, 6, sw - 7, sh - 7],
                radius=12,
                outline=(*glow_col, 130),
                width=2,
            )
        img = img.resize((w, h), Image.Resampling.LANCZOS)
        img.save(os.path.join(widget_dir, f"{name}.png"))
        mcmeta = {
            "gui": {
                "scaling": {
                    "type": "nine_slice",
                    "width": w,
                    "height": h,
                    "border": 8,
                }
            }
        }
        with open(os.path.join(widget_dir, f"{name}.png.mcmeta"), "w", encoding="utf-8") as f:
            json.dump(mcmeta, f)

    make_btn("button", c_pan, c_brd, None, 240)
    make_btn("button_highlighted", (35, 28, 54), c_p, c_m, 252)
    make_btn("button_disabled", c_in, (30, 25, 45), None, 185)
    make_btn("slider", c_in, c_brd, None, 235)
    make_btn("slider_handle", c_p, c_m, _hex(TEXT_PRIMARY), 255)
    make_btn("slider_handle_highlighted", c_m, _hex(TEXT_PRIMARY), c_p, 255)


def _write_menu_backgrounds(gui_dir: str) -> None:
    """Replaces brown dirt menu background with sleek #0E0B16 dark purple grid."""
    os.makedirs(gui_dir, exist_ok=True)
    s = 64
    c_bg = _hex(BG_PRIMARY)
    c_pan = _hex(BG_PANEL)
    c_p = _hex(ACCENT_PURPLE)

    tile = Image.new("RGBA", (s, s), (*c_bg, 255))
    d = ImageDraw.Draw(tile)
    d.rectangle([0, 0, s - 1, s - 1], fill=(*c_bg, 255))
    d.line([(0, 0), (s - 1, 0)], fill=(*c_pan, 255), width=1)
    d.line([(0, 0), (0, s - 1)], fill=(*c_pan, 255), width=1)
    d.point((0, 0), fill=(*c_p, 90))

    for name in (
        "options_background.png",
        "menu_background.png",
        "menu_list_background.png",
        "inworld_menu_background.png",
        "inworld_menu_list_background.png",
    ):
        tile.save(os.path.join(gui_dir, name))


def _write_font(font_dir: str) -> None:
    os.makedirs(font_dir, exist_ok=True)
    candidates = [
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    src = next((p for p in candidates if os.path.exists(p)), None)
    if not src:
        return
    dst = os.path.join(font_dir, "gcraft.ttf")
    if not os.path.exists(dst):
        shutil.copy2(src, dst)

    font_json = {
        "providers": [
            {
                "type": "ttf",
                "file": "minecraft:gcraft.ttf",
                "shift": [0.0, 0.5],
                "size": 10.5,
                "oversample": 4.0,
            }
        ]
    }
    with open(os.path.join(font_dir, "default.json"), "w", encoding="utf-8") as f:
        json.dump(font_json, f, indent=2)


def _write_legacy_widgets(gui_dir: str) -> None:
    os.makedirs(gui_dir, exist_ok=True)
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c_in = _hex(BG_INPUT)
    c_pan = _hex(BG_PANEL)
    c_brd = _hex(BORDER_SUBTLE)
    c_p = _hex(ACCENT_PURPLE)

    # Disabled button (y=46..66)
    d.rounded_rectangle([0, 46, 199, 65], radius=3, fill=(*c_in, 200), outline=(*c_brd, 180))
    # Normal button (y=66..86)
    d.rounded_rectangle([0, 66, 199, 85], radius=3, fill=(*c_pan, 240), outline=(*c_brd, 255))
    # Highlighted button (y=86..106)
    d.rounded_rectangle([0, 86, 199, 105], radius=3, fill=(35, 28, 54, 250), outline=(*c_p, 255))

    img.save(os.path.join(gui_dir, "widgets.png"))


def ensure_gcraft_pack(
    mc_dir: str, version_id: str | None = None, edition_label: str = "JAVA EDITION"
) -> str:
    """Creates or updates the G-Craft Theme resource pack in .minecraft/resourcepacks."""
    pack_dir = os.path.join(mc_dir, "resourcepacks", PACK_NAME)
    os.makedirs(pack_dir, exist_ok=True)

    pack_format = _detect_pack_format(version_id, mc_dir)
    mcmeta = {
        "pack": {
            "pack_format": pack_format,
            "min_format": 1,
            "max_format": 999,
            "supported_formats": {"min_inclusive": 1, "max_inclusive": 999},
            "description": "G-Craft Neon Purple Theme by G-Launcher",
        }
    }
    with open(os.path.join(pack_dir, "pack.mcmeta"), "w", encoding="utf-8") as f:
        json.dump(mcmeta, f, indent=2)

    # Pack icon
    icon = Image.new("RGBA", (128, 128), (*_hex(BG_PANEL), 255))
    idraw = ImageDraw.Draw(icon)
    idraw.rounded_rectangle([4, 4, 123, 123], radius=24, outline=(*_hex(ACCENT_PURPLE), 255), width=6)
    font = _load_font(74, bold=True)
    idraw.text((34, 18), "G", font=font, fill=(*_hex(ACCENT_MAGENTA), 255))
    icon.save(os.path.join(pack_dir, "pack.png"))

    mc_assets = os.path.join(pack_dir, "assets", "minecraft")
    _write_panorama(os.path.join(mc_assets, "textures", "gui", "title", "background"))
    _write_title_logo(
        os.path.join(mc_assets, "textures", "gui", "title"),
        edition_label=edition_label,
        legacy_split=_is_legacy_split_logo(version_id),
    )
    _write_mojang_loading_logo(os.path.join(mc_assets, "textures", "gui", "title"))
    _write_modern_widgets(os.path.join(mc_assets, "textures", "gui", "sprites", "widget"))
    _write_legacy_widgets(os.path.join(mc_assets, "textures", "gui"))
    _write_menu_backgrounds(os.path.join(mc_assets, "textures", "gui"))
    _write_font(os.path.join(mc_assets, "font"))

    texts_dir = os.path.join(mc_assets, "texts")
    os.makedirs(texts_dir, exist_ok=True)
    splashes = [
        "G-Craft Edition!",
        "Powered by G-Launcher",
        "Electric Purple Vibes!",
        "Global -> G-Launcher",
        "Minimalist & Modern!",
        "100% G-Craft Style",
    ]
    with open(os.path.join(texts_dir, "splashes.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(splashes) + "\n")

    return pack_dir


def _is_pre_1_13(version_id: str | None) -> bool:
    """Minecraft <= 1.12.2 stores pack names in options.txt without 'file/' prefix."""
    if not version_id or version_id.startswith("26."):
        return False
    m = re.search(r"1\.(\d+)", version_id)
    if not m:
        return False
    return int(m.group(1)) <= 12


def set_gcraft_enabled_in_options(
    mc_dir: str, enabled: bool, version_id: str | None = None
) -> None:
    """Enables or disables G-Craft Theme in .minecraft/options.txt."""
    options_path = os.path.join(mc_dir, "options.txt")
    lines: list[str] = []
    if os.path.exists(options_path):
        with open(options_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.read().splitlines()

    found_rp = False
    found_dark = False
    new_lines: list[str] = []
    pack_entry = PACK_NAME if _is_pre_1_13(version_id) else f"file/{PACK_NAME}"

    for line in lines:
        if line.startswith("resourcePacks:"):
            found_rp = True
            raw = line.split(":", 1)[1].strip()
            try:
                items = json.loads(raw)
                if not isinstance(items, list):
                    items = ["vanilla"]
            except json.JSONDecodeError:
                items = ["vanilla"]

            items = [x for x in items if x not in (PACK_NAME, f"file/{PACK_NAME}")]
            if enabled:
                if not _is_pre_1_13(version_id) and "vanilla" not in items:
                    items.insert(0, "vanilla")
                # Append at the very end so Minecraft places G-Craft Theme on top of all other packs
                items.append(pack_entry)
            new_lines.append(f"resourcePacks:{json.dumps(items)}")
        elif line.startswith("darkMojangStudiosBackground:"):
            found_dark = True
            new_lines.append(f"darkMojangStudiosBackground:{'true' if enabled else 'false'}")
        else:
            new_lines.append(line)

    if not found_rp and enabled:
        if _is_pre_1_13(version_id):
            new_lines.append(f'resourcePacks:["{PACK_NAME}"]')
        else:
            new_lines.append(f'resourcePacks:["vanilla","file/{PACK_NAME}"]')
    if not found_dark and enabled:
        new_lines.append("darkMojangStudiosBackground:true")

    os.makedirs(mc_dir, exist_ok=True)
    with open(options_path, "w", encoding="utf-8") as f:
        f.write("\n".join(new_lines) + ("\n" if new_lines else ""))
