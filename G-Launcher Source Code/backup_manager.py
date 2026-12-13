"""Ultra-fast multi-threaded backup & restore manager for Minecraft worlds and configs."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
import shutil
import time
import zipfile
from typing import Callable

# Minecraft region files (.mca/.mcr) and media are already compressed;
# storing them directly avoids wasting CPU and makes backups 5-15x faster.
_ALREADY_COMPRESSED_EXTS = {
    ".mca",
    ".mcr",
    ".png",
    ".jpg",
    ".jpeg",
    ".ogg",
    ".gz",
    ".zip",
    ".jar",
    ".xz",
}


@dataclass
class BackupTarget:
    name: str
    source_path: str
    edition: str  # "Java" | "Rust"
    mtime: float


@dataclass
class BackupInfo:
    filename: str
    filepath: str
    size_bytes: int
    created_ts: float


def get_backups_dir(mc_dir: str) -> str:
    bdir = os.path.join(mc_dir, "glauncher_backups")
    os.makedirs(bdir, exist_ok=True)
    return bdir


def _world_change_stamp(world_dir: str) -> float:
    """Returns latest modification timestamp of key world state files (level.dat / region)."""
    best = 0.0
    for candidate in ("level.dat", "level.dat_old"):
        p = os.path.join(world_dir, candidate)
        if os.path.isfile(p):
            try:
                best = max(best, os.path.getmtime(p))
            except OSError:
                pass
    region_dir = os.path.join(world_dir, "region")
    if os.path.isdir(region_dir):
        try:
            best = max(best, os.path.getmtime(region_dir))
        except OSError:
            pass
    if best == 0.0:
        try:
            best = os.path.getmtime(world_dir)
        except OSError:
            pass
    return best


def _load_backup_state(mc_dir: str) -> dict[str, float]:
    state_path = os.path.join(get_backups_dir(mc_dir), ".backup_state.json")
    if os.path.isfile(state_path):
        try:
            with open(state_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return {str(k): float(v) for k, v in data.items()}
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    return {}


def _save_backup_state(mc_dir: str, state: dict[str, float]) -> None:
    state_path = os.path.join(get_backups_dir(mc_dir), ".backup_state.json")
    try:
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except OSError:
        pass


def needs_auto_backup(mc_dir: str, world: BackupTarget) -> bool:
    """Returns True only if the world has changed since its last recorded backup."""
    state = _load_backup_state(mc_dir)
    key = f"{world.edition}:{world.name}"
    last_stamp = state.get(key, 0.0)
    current_stamp = _world_change_stamp(world.source_path)
    return current_stamp > last_stamp + 0.5


def mark_worlds_backed_up(mc_dir: str, worlds: list[BackupTarget]) -> None:
    state = _load_backup_state(mc_dir)
    for w in worlds:
        state[f"{w.edition}:{w.name}"] = _world_change_stamp(w.source_path)
    _save_backup_state(mc_dir, state)


def list_worlds(mc_dir: str, horizon_dir: str = "") -> list[BackupTarget]:
    """Lists worlds instantly using os.scandir without walking region subdirectories."""
    targets: list[BackupTarget] = []
    for edition, base_dir in [("Java", mc_dir), ("Rust", horizon_dir)]:
        if not base_dir:
            continue
        saves_dir = os.path.join(base_dir, "saves")
        if not os.path.isdir(saves_dir):
            continue
        try:
            with os.scandir(saves_dir) as it:
                entries = [e for e in it if e.is_dir()]
            entries.sort(key=lambda e: e.stat().st_mtime, reverse=True)
            for e in entries:
                targets.append(
                    BackupTarget(
                        name=e.name,
                        source_path=e.path,
                        edition=edition,
                        mtime=e.stat().st_mtime,
                    )
                )
        except OSError:
            pass
    return targets


def list_backups(mc_dir: str) -> list[BackupInfo]:
    bdir = get_backups_dir(mc_dir)
    out: list[BackupInfo] = []
    try:
        with os.scandir(bdir) as it:
            for e in it:
                if e.is_file() and e.name.lower().endswith(".zip"):
                    st = e.stat()
                    out.append(BackupInfo(e.name, e.path, st.st_size, st.st_mtime))
    except OSError:
        pass
    out.sort(key=lambda b: b.created_ts, reverse=True)
    return out


def _read_file_bytes(item: tuple[str, str]) -> tuple[str, bytes, int]:
    abs_path, arc_name = item
    with open(abs_path, "rb") as f:
        data = f.read()
    ext = os.path.splitext(abs_path)[1].lower()
    method = zipfile.ZIP_STORED if ext in _ALREADY_COMPRESSED_EXTS else zipfile.ZIP_DEFLATED
    return arc_name, data, method


def create_fast_backup(
    mc_dir: str,
    worlds: list[BackupTarget],
    include_configs: bool = True,
    horizon_dir: str = "",
    progress_cb: Callable[[float, str], None] | None = None,
) -> tuple[str, float, int]:
    """Creates a timestamped backup zip using parallel reads and smart compression.

    Returns (zip_path, elapsed_seconds, zip_size_bytes).
    """
    t0 = time.perf_counter()
    bdir = get_backups_dir(mc_dir)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    if len(worlds) == 1:
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in worlds[0].name)
        zip_name = f"world_{worlds[0].edition}_{safe_name}_{stamp}.zip"
    else:
        zip_name = f"glauncher_backup_{stamp}.zip"
    zip_path = os.path.join(bdir, zip_name)

    file_items: list[tuple[str, str]] = []
    for w in worlds:
        prefix = f"{w.edition}/saves/{w.name}"
        for root, _dirs, files in os.walk(w.source_path):
            for fn in files:
                if fn == "session.lock":
                    continue
                abs_p = os.path.join(root, fn)
                rel = os.path.relpath(abs_p, w.source_path).replace("\\", "/")
                file_items.append((abs_p, f"{prefix}/{rel}"))

    if include_configs:
        for edition, base_dir in [("Java", mc_dir), ("Rust", horizon_dir)]:
            if not base_dir or not os.path.isdir(base_dir):
                continue
            for cfg_name in ("options.txt", "optionsof.txt", "servers.dat", "horizon-extras.txt"):
                p = os.path.join(base_dir, cfg_name)
                if os.path.isfile(p):
                    file_items.append((p, f"{edition}/{cfg_name}"))

    total = max(1, len(file_items))
    workers = min(8, max(2, (os.cpu_count() or 4)))

    with zipfile.ZipFile(
        zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True
    ) as zf:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for idx, (arc_name, data, method) in enumerate(
                pool.map(_read_file_bytes, file_items, chunksize=16), start=1
            ):
                zf.writestr(arc_name, data, compress_type=method)
                if progress_cb and (idx % 16 == 0 or idx == total):
                    progress_cb(idx / total, f"Бэкап: {idx}/{total} файлов")

    elapsed = time.perf_counter() - t0
    size_bytes = os.path.getsize(zip_path) if os.path.exists(zip_path) else 0
    mark_worlds_backed_up(mc_dir, worlds)
    prune_old_backups(mc_dir)
    return zip_path, elapsed, size_bytes


def prune_old_backups(mc_dir: str, max_bytes: int = 2 * 1024 * 1024 * 1024) -> None:
    """Removes oldest backups if total backup folder size exceeds max_bytes (default 2 GB)."""
    backups = list_backups(mc_dir)
    total = sum(b.size_bytes for b in backups)
    while total > max_bytes and len(backups) > 1:
        oldest = backups.pop()
        try:
            os.remove(oldest.filepath)
            total -= oldest.size_bytes
        except OSError:
            break


def restore_backup(zip_path: str, mc_dir: str, horizon_dir: str = "") -> int:
    """Restores worlds and configs from a G-Launcher backup zip cleanly (replacing old world files)."""
    count = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        # Clear target world directories first so corrupted/extra .mca files don't remain
        cleared_worlds: set[str] = set()
        for info in zf.infolist():
            parts = info.filename.replace("\\", "/").split("/")
            if len(parts) >= 3 and parts[1] == "saves":
                edition, world_name = parts[0], parts[2]
                base = mc_dir if edition == "Java" else (horizon_dir if edition == "Rust" else "")
                if base:
                    wdir = os.path.normpath(os.path.join(base, "saves", world_name))
                    if wdir not in cleared_worlds and os.path.isdir(wdir):
                        shutil.rmtree(wdir, ignore_errors=True)
                    cleared_worlds.add(wdir)

        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = info.filename.replace("\\", "/").split("/", 1)
            if len(parts) != 2:
                continue
            edition, rel_path = parts
            if edition == "Java":
                target_base = mc_dir
            elif edition == "Rust" and horizon_dir:
                target_base = horizon_dir
            else:
                continue
            dest_path = os.path.normpath(os.path.join(target_base, rel_path))
            if not dest_path.startswith(os.path.normpath(target_base)):
                continue
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            with zf.open(info, "r") as src, open(dest_path, "wb") as dst:
                dst.write(src.read())
            count += 1
    return count
