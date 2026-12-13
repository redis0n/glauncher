"""Backend logic for G-Launcher: config, versions, offline auth, install & launch."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import Any
import urllib.parse
import uuid
import webbrowser

import minecraft_launcher_lib as mll
import requests

from gcraft_theme import ensure_gcraft_pack, set_gcraft_enabled_in_options

# Patch minecraft-launcher-lib to support TLauncher-style "values" key in arguments
_orig_get_arguments = mll.command.get_arguments


def _normalized_get_arguments(
    data: list[Any], versionData: Any, path: str, options: Any, classpath: str
) -> list[str]:
    normalized = []
    for item in data:
        if isinstance(item, dict) and "value" not in item and "values" in item:
            item = {**item, "value": item["values"]}
        normalized.append(item)
    return _orig_get_arguments(normalized, versionData, path, options, classpath)


mll.command.get_arguments = _normalized_get_arguments


def get_config_path() -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    cfg_dir = os.path.join(appdata, "G-Launcher")
    os.makedirs(cfg_dir, exist_ok=True)
    return os.path.join(cfg_dir, "config.json")


HORIZON_VERSION_ID = "Horizon 26.3 (Rust Edition)"
MS_REDIRECT_URI = "http://127.0.0.1:28945/callback"


@dataclass
class LauncherConfig:
    username: str = "Player"
    selected_version: str = ""
    ram_mb: int = 4096
    mc_dir: str = ""
    horizon_dir: str = ""
    gcraft_theme_asked: bool = False
    gcraft_theme_enabled: bool = False
    auto_backup: bool = True
    jvm_args: str = ""
    filter_mode: str = "installed"  # installed | release | mods | rust | all
    auth_mode: str = "offline"  # offline | microsoft
    ms_client_id: str = ""
    ms_refresh_token: str = ""
    ms_access_token: str = ""
    ms_username: str = ""
    ms_uuid: str = ""

    def __post_init__(self) -> None:
        if not self.mc_dir:
            self.mc_dir = mll.utils.get_minecraft_directory()


def load_config() -> LauncherConfig:
    path = get_config_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            valid = {k: v for k, v in data.items() if k in LauncherConfig.__dataclass_fields__}
            return LauncherConfig(**valid)
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    return LauncherConfig()


def save_config(cfg: LauncherConfig) -> None:
    path = get_config_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(asdict(cfg), f, indent=2, ensure_ascii=False)


def offline_uuid(username: str) -> str:
    """Generates standard Minecraft offline-mode UUID v3."""
    digest = bytearray(hashlib.md5(f"OfflinePlayer:{username}".encode("utf-8")).digest())
    digest[6] = (digest[6] & 0x0F) | 0x30
    digest[8] = (digest[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(digest)))


def list_installed_versions(mc_dir: str) -> list[dict[str, Any]]:
    if not os.path.exists(mc_dir):
        return []
    try:
        return mll.utils.get_installed_versions(mc_dir)
    except Exception:
        return []


def list_remote_versions() -> list[dict[str, Any]]:
    try:
        return mll.utils.get_version_list()
    except Exception:
        return []


_OPTIFINE_CACHE: dict[str, dict[str, str]] = {}


def list_modded_versions(remote_versions: list[dict[str, Any]]) -> list[str]:
    """Builds downloadable modded version list fast: Fabric, Forge, NeoForge, Quilt, OptiFine, ForgeOptiFine."""
    releases = [v["id"] for v in remote_versions if v.get("type") == "release"][:30]
    if not releases:
        return []

    def fetch_fabric() -> set[str]:
        try:
            r = requests.get("https://meta.fabricmc.net/v2/versions/game", timeout=5)
            if r.ok:
                return {x["version"] for x in r.json() if x.get("stable")}
        except Exception:
            pass
        return set()

    def fetch_quilt() -> set[str]:
        try:
            r = requests.get("https://meta.quiltmc.org/v3/versions/game", timeout=5)
            if r.ok:
                return {x["version"] for x in r.json() if x.get("stable")}
        except Exception:
            pass
        return set()

    def fetch_forge() -> set[str]:
        try:
            r = requests.get(
                "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json",
                timeout=5,
            )
            if r.ok:
                promos = r.json().get("promos", {})
                return {k.rsplit("-", 1)[0] for k in promos.keys() if "-" in k}
        except Exception:
            pass
        return set()

    def fetch_neoforge() -> set[str]:
        try:
            r = requests.get(
                "https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge",
                timeout=5,
            )
            if r.ok:
                out: set[str] = set()
                for v in r.json().get("versions", []):
                    parts = v.split(".")
                    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                        out.add(f"1.{parts[0]}.{parts[1]}" if parts[1] != "0" else f"1.{parts[0]}")
                return out
        except Exception:
            pass
        return set()

    def fetch_optifine() -> dict[str, dict[str, str]]:
        global _OPTIFINE_CACHE
        if _OPTIFINE_CACHE:
            return _OPTIFINE_CACHE
        out: dict[str, dict[str, str]] = {}
        try:
            r = requests.get("https://bmclapi2.bangbang93.com/optifine/versionList", timeout=5)
            if r.ok:
                for item in r.json():
                    mcver = item.get("mcversion", "")
                    if mcver and mcver not in out:
                        out[mcver] = {
                            "type": item.get("type", "HD_U"),
                            "patch": item.get("patch", ""),
                            "filename": item.get("filename", f"OptiFine_{mcver}.jar"),
                        }
        except Exception:
            pass
        _OPTIFINE_CACHE = out
        return out

    with ThreadPoolExecutor(max_workers=5) as pool:
        f_fab = pool.submit(fetch_fabric)
        f_frg = pool.submit(fetch_forge)
        f_neo = pool.submit(fetch_neoforge)
        f_qlt = pool.submit(fetch_quilt)
        f_of = pool.submit(fetch_optifine)

        fab_vers = f_fab.result()
        frg_vers = f_frg.result()
        neo_vers = f_neo.result()
        qlt_vers = f_qlt.result()
        of_map = f_of.result()

    items: list[str] = []
    for ver in releases:
        if ver in fab_vers:
            items.append(f"Fabric {ver}")
        if ver in frg_vers:
            items.append(f"Forge {ver}")
        if ver in of_map and ver in frg_vers:
            items.append(f"ForgeOptiFine {ver}")
        if ver in of_map:
            items.append(f"OptiFine {ver}")
        if ver in neo_vers:
            items.append(f"NeoForge {ver}")
        if ver in qlt_vers:
            items.append(f"Quilt {ver}")
    return items


def _parse_modded_id(version_id: str) -> tuple[str, str] | None:
    for prefix, key in (
        ("ForgeOptiFine ", "forgeoptifine"),
        ("OptiFine ", "optifine"),
        ("Fabric ", "fabric"),
        ("NeoForge ", "neoforge"),
        ("Forge ", "forge"),
        ("Quilt ", "quilt"),
    ):
        if version_id.startswith(prefix):
            return key, version_id[len(prefix) :].strip()
    return None


def resolve_installed_version_id(version_id: str, mc_dir: str) -> str | None:
    """Returns actual .minecraft/versions/<id> folder name if installed, else None."""
    if not version_id:
        return None
    direct_json = os.path.join(mc_dir, "versions", version_id, f"{version_id}.json")
    if os.path.isfile(direct_json):
        return version_id

    parsed = _parse_modded_id(version_id)
    if not parsed or not os.path.isdir(os.path.join(mc_dir, "versions")):
        return None
    kind, mc_ver = parsed

    if kind in ("fabric", "forge", "neoforge", "quilt"):
        try:
            installed = mll.utils.get_installed_versions(mc_dir)
            for v in installed:
                vid = v["id"]
                if kind == "fabric" and "fabric-loader-" in vid and vid.endswith(f"-{mc_ver}"):
                    return vid
                if kind == "quilt" and "quilt-loader-" in vid and vid.endswith(f"-{mc_ver}"):
                    return vid
                if kind == "forge" and vid.startswith(f"{mc_ver}-forge-"):
                    return vid
                if kind == "neoforge" and vid.startswith("neoforge-") and mc_ver.split(".", 1)[-1] in vid:
                    return vid
        except Exception:
            pass
    elif kind == "optifine":
        try:
            for v in mll.utils.get_installed_versions(mc_dir):
                if v["id"].startswith(f"{mc_ver}-OptiFine"):
                    return v["id"]
        except Exception:
            pass
    elif kind == "forgeoptifine":
        forge_id = resolve_installed_version_id(f"Forge {mc_ver}", mc_dir)
        mods_dir = os.path.join(mc_dir, "mods")
        if forge_id and os.path.isdir(mods_dir):
            for fn in os.listdir(mods_dir):
                if "OptiFine" in fn and mc_ver in fn and fn.endswith(".jar"):
                    return forge_id
    return None


def is_horizon_version(version_id: str) -> bool:
    return version_id == HORIZON_VERSION_ID


def is_horizon_dir_valid(horizon_dir: str) -> bool:
    if not horizon_dir:
        return False
    return os.path.isfile(os.path.join(horizon_dir, "horizon-client.exe"))


def is_version_installed(version_id: str, mc_dir: str, horizon_dir: str = "") -> bool:
    if not version_id:
        return False
    if is_horizon_version(version_id):
        return is_horizon_dir_valid(horizon_dir)
    return resolve_installed_version_id(version_id, mc_dir) is not None


def _download_optifine_jar(mc_ver: str, dest_path: str) -> None:
    info = _OPTIFINE_CACHE.get(mc_ver)
    if not info:
        list_modded_versions([{"id": mc_ver, "type": "release"}])
        info = _OPTIFINE_CACHE.get(mc_ver)
    if not info:
        raise RuntimeError(f"OptiFine для {mc_ver} не найден")

    of_type = info["type"]
    of_patch = info["patch"]
    filename = info["filename"]

    urls = []
    try:
        ad_resp = requests.get(f"https://optifine.net/adloadx?f={filename}", timeout=12)
        m = re.search(r"downloadx\?f=[^\"']+", ad_resp.text)
        if m:
            urls.append(f"https://optifine.net/{m.group(0)}")
    except Exception:
        pass
    urls.append(f"https://bmclapi2.bangbang93.com/optifine/{mc_ver}/{of_type}/{of_patch}")

    last_err: Exception | None = None
    for url in urls:
        try:
            r = requests.get(url, timeout=45)
            if r.ok and len(r.content) > 100_000:
                with open(dest_path, "wb") as f:
                    f.write(r.content)
                return
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Не удалось скачать OptiFine {mc_ver}: {last_err}")


def install_version(version_id: str, mc_dir: str, callback: dict[str, Any]) -> str:
    """Installs vanilla or modded version and returns the launchable version ID."""
    os.makedirs(mc_dir, exist_ok=True)
    parsed = _parse_modded_id(version_id)
    if not parsed:
        mll.install.install_minecraft_version(version_id, mc_dir, callback=callback)
        return version_id

    kind, mc_ver = parsed
    if kind in ("fabric", "forge", "neoforge", "quilt"):
        ml = mll.mod_loader.get_mod_loader(kind)
        return ml.install(mc_ver, mc_dir, callback=callback)

    if kind == "forgeoptifine":
        forge_ml = mll.mod_loader.get_mod_loader("forge")
        forge_id = forge_ml.install(mc_ver, mc_dir, callback=callback)
        if "setStatus" in callback:
            callback["setStatus"](f"Скачивание OptiFine для {mc_ver}...")
        mods_dir = os.path.join(mc_dir, "mods")
        os.makedirs(mods_dir, exist_ok=True)
        info = _OPTIFINE_CACHE.get(mc_ver, {})
        fn = info.get("filename", f"OptiFine_{mc_ver}.jar")
        _download_optifine_jar(mc_ver, os.path.join(mods_dir, fn))
        return forge_id

    if kind == "optifine":
        mll.install.install_minecraft_version(mc_ver, mc_dir, callback=callback)
        if "setStatus" in callback:
            callback["setStatus"](f"Установка OptiFine {mc_ver}...")
        with tempfile.TemporaryDirectory() as tmp:
            of_jar = os.path.join(tmp, "optifine.jar")
            _download_optifine_jar(mc_ver, of_jar)
            java_exe = mll.utils.get_java_executable() or "java"
            helper_java = os.path.join(tmp, "RunOF.java")
            with open(helper_java, "w", encoding="utf-8") as f:
                f.write(
                    'import java.io.File;\n'
                    'public class RunOF {\n'
                    '  public static void main(String[] a) throws Exception {\n'
                    '    optifine.Installer.doInstall(new File(a[0]));\n'
                    '  }\n'
                    '}\n'
                )
            subprocess.check_call([java_exe, "-cp", of_jar, helper_java, mc_dir], cwd=tmp)
        resolved = resolve_installed_version_id(version_id, mc_dir)
        if not resolved:
            raise RuntimeError(f"OptiFine {mc_ver} не найден после установки")
        return resolved

    return version_id


def apply_gcraft_theme(
    mc_dir: str, version_id: str, enabled: bool, edition_label: str = "JAVA EDITION"
) -> None:
    if enabled:
        ensure_gcraft_pack(mc_dir, version_id, edition_label=edition_label)
    set_gcraft_enabled_in_options(mc_dir, enabled, version_id=version_id)


def _ensure_splash_agent_jar() -> str:
    """Copies bundled gcraft_agent.jar into %APPDATA%/G-Launcher and returns its path."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    src = os.path.join(base, "assets", "gcraft_agent.jar")
    dst = os.path.join(os.path.dirname(get_config_path()), "gcraft_agent.jar")
    if os.path.isfile(src):
        try:
            if not os.path.isfile(dst) or os.path.getsize(src) != os.path.getsize(dst):
                shutil.copy2(src, dst)
        except OSError:
            return src
    return dst if os.path.isfile(dst) else ""


def _resolve_java_executable(version_id: str, mc_dir: str) -> str | None:
    """Finds the matching Java runtime executable in .minecraft/runtime for the version."""
    comp = ""
    cur: str | None = version_id
    visited: set[str] = set()
    while cur and cur not in visited:
        visited.add(cur)
        jpath = os.path.join(mc_dir, "versions", cur, f"{cur}.json")
        if not os.path.isfile(jpath):
            break
        try:
            with open(jpath, "r", encoding="utf-8") as f:
                data = json.load(f)
            jv = data.get("javaVersion")
            if isinstance(jv, dict) and jv.get("component"):
                comp = str(jv["component"])
                break
            cur = data.get("inheritsFrom")
        except Exception:
            break

    if not comp:
        return None

    exe = mll.runtime.get_executable_path(comp, mc_dir)
    if exe and os.path.isfile(exe):
        return exe

    # TLauncher/Mojang stores runtimes under runtime/<comp>/windows/<comp>/bin/javaw.exe
    for os_dir in ("windows", "windows-x64", "windows-x86"):
        for bin_name in ("javaw.exe", "java.exe"):
            cand = os.path.join(mc_dir, "runtime", comp, os_dir, comp, "bin", bin_name)
            if os.path.isfile(cand):
                return cand

    # Fallback: install missing runtime automatically
    try:
        mll.runtime.install_jvm_runtime(comp, mc_dir)
        exe = mll.runtime.get_executable_path(comp, mc_dir)
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    return None


def start_microsoft_login(client_id: str, timeout_sec: int = 180) -> dict[str, str]:
    """Runs OAuth2 PKCE login in the system browser and catches the localhost callback."""
    cid = client_id.strip()
    if not cid:
        raise ValueError("Укажите Azure Client ID в настройках лаунчера")

    login_url, state, code_verifier = mll.microsoft_account.get_secure_login_data(cid, MS_REDIRECT_URI)
    result_box: dict[str, str] = {}
    done_ev = threading.Event()

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            qs = urllib.parse.parse_qs(parsed.query)
            if "error" in qs:
                result_box["error"] = qs.get("error_description", qs["error"])[0]
            elif "code" in qs:
                if qs.get("state", [""])[0] != state:
                    result_box["error"] = "Некорректный state авторизации"
                else:
                    result_box["code"] = qs["code"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                "<html><body style='background:#0E0B16;color:#F8FAFC;font-family:sans-serif;text-align:center;padding-top:60px'>"
                "<h2>G-Launcher: авторизация завершена</h2><p>Можете закрыть эту вкладку и вернуться в лаунчер.</p>"
                "</body></html>".encode("utf-8")
            )
            done_ev.set()

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 28945), CallbackHandler)
    server.timeout = 1.0

    def serve() -> None:
        deadline = threading.Event()
        while not done_ev.is_set() and not deadline.is_set():
            server.handle_request()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    webbrowser.open(login_url)

    if not done_ev.wait(timeout_sec):
        server.server_close()
        raise TimeoutError("Время ожидания входа в Microsoft истекло")
    server.server_close()

    if "error" in result_box:
        raise RuntimeError(result_box["error"])
    code = result_box.get("code", "")
    if not code:
        raise RuntimeError("Не получен код авторизации Microsoft")

    login_data = mll.microsoft_account.complete_login(cid, None, MS_REDIRECT_URI, code, code_verifier)
    return {
        "name": str(login_data["name"]),
        "id": str(login_data["id"]),
        "access_token": str(login_data["access_token"]),
        "refresh_token": str(login_data["refresh_token"]),
    }


def refresh_microsoft_session(cfg: LauncherConfig) -> tuple[str, str, str]:
    """Refreshes Microsoft token and returns (username, uuid, access_token)."""
    if not cfg.ms_client_id or not cfg.ms_refresh_token:
        raise RuntimeError("Требуется повторный вход в аккаунт Microsoft")
    data = mll.microsoft_account.complete_refresh(
        cfg.ms_client_id, None, MS_REDIRECT_URI, cfg.ms_refresh_token
    )
    cfg.ms_username = str(data["name"])
    cfg.ms_uuid = str(data["id"])
    cfg.ms_access_token = str(data["access_token"])
    cfg.ms_refresh_token = str(data["refresh_token"])
    cfg.username = cfg.ms_username
    save_config(cfg)
    return cfg.ms_username, cfg.ms_uuid, cfg.ms_access_token


def launch_minecraft(
    version_id: str,
    username: str,
    ram_mb: int,
    mc_dir: str,
    extra_jvm_args: str = "",
    use_gcraft_splash: bool = False,
    uuid_override: str = "",
    token_override: str = "0",
) -> subprocess.Popen[bytes]:
    clean_user = username.strip() or "Player"
    xms = min(1024, max(512, ram_mb // 2))
    jvm_list = [f"-Xmx{ram_mb}M", f"-Xms{xms}M"]
    agent_jar = _ensure_splash_agent_jar()
    if agent_jar:
        jvm_list.append(f"-javaagent:{agent_jar}")
    if use_gcraft_splash:
        splash_png = os.path.join(
            mc_dir, "resourcepacks", "G-Craft Theme", "assets", "minecraft", "textures", "gui", "title", "mojangstudios.png"
        )
        if os.path.isfile(splash_png):
            jvm_list.append(f"-Dgcraft.splash.png={splash_png}")
    if extra_jvm_args.strip():
        jvm_list.extend(extra_jvm_args.strip().split())

    options: dict[str, Any] = {
        "username": clean_user,
        "uuid": uuid_override or offline_uuid(clean_user),
        "token": token_override or "0",
        "jvmArguments": jvm_list,
        "launcherName": "G-Launcher",
        "launcherVersion": "1.0",
    }
    java_exe = _resolve_java_executable(version_id, mc_dir)
    if java_exe:
        options["executablePath"] = java_exe

    cmd = mll.command.get_minecraft_command(version_id, mc_dir, options)

    kwargs: dict[str, Any] = {"cwd": mc_dir}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    return subprocess.Popen(cmd, **kwargs)


def apply_patch_file(patch_path: str) -> str:
    """Applies a .zip or .exe patch to the running G-Launcher installation.

    Returns 'restarting' if a self-replace restart script was launched, or a status message.
    """
    if not os.path.isfile(patch_path):
        raise FileNotFoundError("Файл патча не найден")

    is_frozen = getattr(sys, "frozen", False)
    current_exe = sys.executable if is_frozen else os.path.abspath(__file__)
    install_dir = os.path.dirname(current_exe)
    appdata_dir = os.path.dirname(get_config_path())
    ext = os.path.splitext(patch_path)[1].lower()

    if ext == ".exe":
        if not is_frozen:
            raise RuntimeError("Самообновление .exe доступно при запуске из G-Launcher.exe")
        bat_path = os.path.join(appdata_dir, "apply_patch.bat")
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write(
                "@echo off\r\n"
                "timeout /t 2 /nobreak >nul\r\n"
                f'copy /y "{patch_path}" "{current_exe}" >nul\r\n'
                f'start "" "{current_exe}"\r\n'
                'del "%~f0"\r\n'
            )
        subprocess.Popen(["cmd", "/c", bat_path], creationflags=subprocess.CREATE_NO_WINDOW)
        return "restarting"

    if ext == ".zip":
        import zipfile

        staged_exe = ""
        updated_files = 0
        with zipfile.ZipFile(patch_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                rel = info.filename.replace("\\", "/").lstrip("/")
                if ".." in rel.split("/"):
                    continue
                if rel.lower() == "g-launcher.exe" and is_frozen:
                    staged_exe = os.path.join(appdata_dir, "G-Launcher.new.exe")
                    with zf.open(info, "r") as src, open(staged_exe, "wb") as dst:
                        dst.write(src.read())
                    updated_files += 1
                elif rel.lower().startswith("assets/"):
                    dest = os.path.join(appdata_dir, rel)
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with zf.open(info, "r") as src, open(dest, "wb") as dst:
                        dst.write(src.read())
                    updated_files += 1
                else:
                    dest = os.path.join(install_dir, rel)
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with zf.open(info, "r") as src, open(dest, "wb") as dst:
                        dst.write(src.read())
                    updated_files += 1

        if staged_exe and is_frozen:
            bat_path = os.path.join(appdata_dir, "apply_patch.bat")
            with open(bat_path, "w", encoding="utf-8") as f:
                f.write(
                    "@echo off\r\n"
                    "timeout /t 2 /nobreak >nul\r\n"
                    f'move /y "{staged_exe}" "{current_exe}" >nul\r\n'
                    f'start "" "{current_exe}"\r\n'
                    'del "%~f0"\r\n'
                )
            subprocess.Popen(["cmd", "/c", bat_path], creationflags=subprocess.CREATE_NO_WINDOW)
            return "restarting"
        return f"Патч применён (обновлено файлов: {updated_files})"

    raise ValueError("Поддерживаются только патчи формата .zip или .exe")


def prepare_major_update_uninstall() -> None:
    """Removes G-Launcher.exe while preserving .minecraft, Horizon (Rust Edition), and config.json."""
    is_frozen = getattr(sys, "frozen", False)
    if not is_frozen:
        return
    current_exe = sys.executable
    appdata_dir = os.path.dirname(get_config_path())
    bat_path = os.path.join(appdata_dir, "major_uninstall.bat")
    with open(bat_path, "w", encoding="utf-8") as f:
        f.write(
            "@echo off\r\n"
            "timeout /t 2 /nobreak >nul\r\n"
            f'del /f /q "{current_exe}" >nul 2>&1\r\n'
            'del "%~f0"\r\n'
        )
    subprocess.Popen(["cmd", "/c", bat_path], creationflags=subprocess.CREATE_NO_WINDOW)


def launch_horizon(horizon_dir: str, username: str) -> subprocess.Popen[bytes]:
    """Launches Minecraft Rust Edition (Horizon) with the given player name."""
    norm_dir = os.path.normpath(horizon_dir)
    exe_path = os.path.join(norm_dir, "horizon-client.exe")
    if not os.path.isfile(exe_path):
        raise FileNotFoundError(f"horizon-client.exe не найден в {norm_dir}")

    clean_user = username.strip() or "Player"
    cmd = [exe_path, "--name", clean_user]

    log_path = os.path.join(norm_dir, "horizon-glauncher.log")
    log_file = open(log_path, "w", encoding="utf-8")

    kwargs: dict[str, Any] = {
        "cwd": norm_dir,
        "stdin": subprocess.DEVNULL,
        "stdout": log_file,
        "stderr": subprocess.STDOUT,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS

    return subprocess.Popen(cmd, **kwargs)
