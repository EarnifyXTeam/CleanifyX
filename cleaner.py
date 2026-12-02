"""Core scanning, cleaning, persistence, and system helpers for Windows temp and cache files."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import asdict, dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import string
import subprocess
import sys
import time
from typing import Callable


@dataclass(frozen=True)
class CleanCategory:
    """Represents a cleanable temp or cache category."""

    id: str
    name: str
    description: str
    paths: tuple[Path, ...]
    default_enabled: bool = True
    requires_admin: bool = False
    is_recycle_bin: bool = False
    is_custom: bool = False
    file_patterns: tuple[str, ...] = ()


@dataclass
class ScanItem:
    """Represents a single file found during scanning."""

    path: Path
    size: int
    mtime: float
    category_id: str


@dataclass
class CategoryScanResult:
    """Scan summary for one category."""

    category: CleanCategory
    file_count: int = 0
    total_size: int = 0
    skipped_count: int = 0
    items: list[ScanItem] = field(default_factory=list)
    # Each entry: (display_name, size_bytes, target_path)
    largest_entries: list[tuple[str, int, Path | None]] = field(default_factory=list)
    error: str | None = None


@dataclass
class CleanResult:
    """Result summary after cleaning selected categories."""

    deleted_files: int = 0
    deleted_dirs: int = 0
    freed_bytes: int = 0
    skipped_files: int = 0
    recycle_bin_emptied: bool = False
    errors: list[str] = field(default_factory=list)


@dataclass
class CleanHistoryEntry:
    """Persisted record of a completed cleanup run."""

    timestamp: str
    freed_bytes: int
    deleted_files: int
    deleted_dirs: int
    skipped_files: int


@dataclass
class LargeFileEntry:
    """Represents a large file discovered by Large Files Finder."""

    path: Path
    size: int
    mtime: float


@dataclass
class AppConfig:
    """Persisted user settings, exclusions, custom folders, and lifetime stats."""

    theme: str = "Dark"
    age_label: str = "Older than 24 hours (Recommended)"
    auto_scan_on_start: bool = False
    auto_check_updates: bool = True
    alert_sounds: bool = True
    lifetime_freed_bytes: int = 0
    exclusions: list[str] = field(default_factory=list)
    custom_folders: list[str] = field(default_factory=list)
    history: list[CleanHistoryEntry] = field(default_factory=list)


def is_admin() -> bool:
    """Return True if the current process has Windows Administrator privileges."""
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except OSError:
        return False


def relaunch_as_admin(script_path: Path | None = None) -> bool:
    """Prompt UAC to relaunch the app with Administrator privileges."""
    if os.name != "nt":
        return False
    if getattr(sys, "frozen", False):
        exe_path = str(Path(sys.executable).resolve())
        params = ""
        work_dir = str(Path(sys.executable).resolve().parent)
    else:
        target_script = str(script_path or (Path(__file__).resolve().parent / "app.py"))
        exe_path = sys.executable
        params = f'"{target_script}"'
        work_dir = str(Path(target_script).parent)
    try:
        result = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", exe_path, params, work_dir, 1
        )
        return int(result) > 32
    except OSError:
        return False


def get_drive_usage(drive_path: str = "C:\\") -> tuple[int, int, int]:
    """Return (total_bytes, used_bytes, free_bytes) for the given drive."""
    try:
        usage = shutil.disk_usage(drive_path)
        return usage.total, usage.used, usage.free
    except OSError:
        home_usage = shutil.disk_usage(Path.home())
        return home_usage.total, home_usage.used, home_usage.free


def get_all_drives_usage() -> list[tuple[str, int, int, int]]:
    """Return [(drive_label, total, used, free), ...] for all fixed drives on Windows."""
    if os.name != "nt":
        t, u, f = get_drive_usage("/")
        return [("/", t, u, f)]
    drives: list[tuple[str, int, int, int]] = []
    try:
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for idx, letter in enumerate(string.ascii_uppercase):
            if not (bitmask & (1 << idx)):
                continue
            root = f"{letter}:\\"
            drive_type = ctypes.windll.kernel32.GetDriveTypeW(root)
            # DRIVE_FIXED (3)
            if drive_type == 3:
                try:
                    usage = shutil.disk_usage(root)
                    drives.append((f"{letter}:", usage.total, usage.used, usage.free))
                except OSError:
                    continue
    except OSError:
        pass
    if not drives:
        t, u, f = get_drive_usage("C:\\")
        drives.append(("C:", t, u, f))
    return drives


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", ctypes.c_uint),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_uint16),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def move_to_recycle_bin(target: Path) -> bool:
    """Move a file or directory to the Windows Recycle Bin safely."""
    if not target.exists():
        return False
    if os.name != "nt":
        return False
    fo_delete = 0x0003
    fof_silent = 0x0004
    fof_noconfirmation = 0x0010
    fof_allowundo = 0x0040
    fof_noerrorui = 0x0400

    op = _SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = fo_delete
    # pFrom must be double-null terminated
    op.pFrom = str(target.resolve(strict=False)) + "\0\0"
    op.pTo = None
    op.fFlags = fof_allowundo | fof_noconfirmation | fof_silent | fof_noerrorui
    try:
        res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        return res == 0 and not op.fAnyOperationsAborted
    except OSError:
        return False


def flush_dns_cache() -> tuple[bool, str]:
    """Flush the Windows DNS resolver cache via ipconfig /flushdns."""
    if os.name != "nt":
        return False, "DNS flush is only supported on Windows."
    try:
        proc = subprocess.run(
            ["ipconfig", "/flushdns"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        output = (proc.stdout or proc.stderr or "").strip()
        return proc.returncode == 0, output or "DNS cache flushed."
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def open_in_explorer(target: Path) -> bool:
    """Open or reveal a file or directory in Windows Explorer."""
    if os.name != "nt":
        return False
    try:
        if target.is_file():
            subprocess.Popen(["explorer", "/select,", str(target)])
            return True
        if target.is_dir():
            subprocess.Popen(["explorer", str(target)])
            return True
        if target.parent.exists():
            subprocess.Popen(["explorer", str(target.parent)])
            return True
    except OSError:
        pass
    return False


def get_default_config_path() -> Path:
    """Return the path where user settings and cleanup history are stored."""
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return local_app_data / "TempCacheCleaner" / "config.json"


def load_config(config_path: Path | None = None) -> AppConfig:
    """Load persisted AppConfig from disk, returning defaults if missing or invalid."""
    path = config_path or get_default_config_path()
    if not path.exists():
        return AppConfig()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        history_raw = raw.get("history", [])
        history = [
            CleanHistoryEntry(
                timestamp=str(item.get("timestamp", "")),
                freed_bytes=int(item.get("freed_bytes", 0)),
                deleted_files=int(item.get("deleted_files", 0)),
                deleted_dirs=int(item.get("deleted_dirs", 0)),
                skipped_files=int(item.get("skipped_files", 0)),
            )
            for item in history_raw
            if isinstance(item, dict)
        ]
        return AppConfig(
            theme=str(raw.get("theme", "Dark")),
            age_label=str(raw.get("age_label", "Older than 24 hours (Recommended)")),
            auto_scan_on_start=bool(raw.get("auto_scan_on_start", False)),
            auto_check_updates=bool(raw.get("auto_check_updates", True)),
            alert_sounds=bool(raw.get("alert_sounds", True)),
            lifetime_freed_bytes=max(0, int(raw.get("lifetime_freed_bytes", 0))),
            exclusions=[str(p) for p in raw.get("exclusions", []) if isinstance(p, str)],
            custom_folders=[str(p) for p in raw.get("custom_folders", []) if isinstance(p, str)],
            history=history[-50:],
        )
    except (OSError, ValueError, TypeError):
        return AppConfig()


def save_config(config: AppConfig, config_path: Path | None = None) -> None:
    """Persist AppConfig to disk."""
    path = config_path or get_default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(config)
    payload["history"] = payload["history"][-50:]
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def record_clean_run(
    config: AppConfig, clean_res: CleanResult, config_path: Path | None = None
) -> AppConfig:
    """Update lifetime freed stats and append a history entry when bytes were freed."""
    config.lifetime_freed_bytes += max(0, clean_res.freed_bytes)
    config.history.append(
        CleanHistoryEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            freed_bytes=clean_res.freed_bytes,
            deleted_files=clean_res.deleted_files,
            deleted_dirs=clean_res.deleted_dirs,
            skipped_files=clean_res.skipped_files,
        )
    )
    config.history = config.history[-50:]
    save_config(config, config_path=config_path)
    return config


def export_history_report(config: AppConfig, output_path: Path) -> None:
    """Write a readable cleanup history report to output_path."""
    lines = [
        "CleanifyX by EarnifyX Automation - Cleanup Report",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Total Lifetime Space Freed: {format_size(config.lifetime_freed_bytes)}",
        f"Total Recorded Runs: {len(config.history)}",
        "-" * 64,
    ]
    if not config.history:
        lines.append("No cleanup runs recorded yet.")
    else:
        for entry in reversed(config.history):
            lines.append(
                f"{entry.timestamp} | Freed: {format_size(entry.freed_bytes)} | "
                f"Files: {entry.deleted_files:,} | Folders: {entry.deleted_dirs:,} | "
                f"Skipped: {entry.skipped_files:,}"
            )
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def scan_large_files(
    root_dir: Path,
    min_size_mb: float = 50.0,
    extensions: tuple[str, ...] = (),
    exclusions: list[str] | None = None,
    limit: int = 100,
    progress_cb: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> list[LargeFileEntry]:
    """Find large files inside root_dir sorted by size descending."""
    if not root_dir.exists() or not root_dir.is_dir():
        return []
    min_bytes = int(max(0.0, min_size_mb) * 1024 * 1024)
    ext_set = {e.lower() for e in extensions}
    excluded_roots = _resolve_exclusions(exclusions)
    matches: list[LargeFileEntry] = []

    try:
        stack: list[Path] = [root_dir.resolve(strict=True)]
    except OSError:
        return []

    processed_dirs = 0
    while stack:
        if cancel_check and cancel_check():
            break
        current = stack.pop()
        processed_dirs += 1
        if _is_excluded(current, excluded_roots):
            continue
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    if cancel_check and cancel_check():
                        break
                    try:
                        if entry.is_symlink():
                            continue
                        epath = Path(entry.path)
                        if _is_excluded(epath, excluded_roots):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(epath)
                        elif entry.is_file(follow_symlinks=False):
                            if ext_set and epath.suffix.lower() not in ext_set:
                                continue
                            stat = entry.stat(follow_symlinks=False)
                            if stat.st_size >= min_bytes:
                                matches.append(
                                    LargeFileEntry(
                                        path=epath,
                                        size=stat.st_size,
                                        mtime=stat.st_mtime,
                                    )
                                )
                    except (PermissionError, OSError):
                        continue
        except (PermissionError, OSError):
            continue
        if progress_cb and (processed_dirs % 5 == 0 or not stack):
            total_known = processed_dirs + len(stack)
            progress_cb(processed_dirs, max(1, total_known), current.name)

    matches.sort(key=lambda item: item.size, reverse=True)
    return matches[:limit]


def format_size(num_bytes: int) -> str:
    """Return a human-readable file size string."""
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def _existing_paths(candidates: list[Path]) -> tuple[Path, ...]:
    """Deduplicate candidate paths using lowercase string representation."""
    seen: set[str] = set()
    unique: list[Path] = []
    for candidate in candidates:
        key = str(candidate).lower()
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return tuple(unique)


def get_default_categories() -> list[CleanCategory]:
    """Build the default list of Windows temp and cache categories."""
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    roaming_app_data = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    temp_dir = Path(os.environ.get("TEMP") or os.environ.get("TMP") or (local_app_data / "Temp"))
    win_dir = Path(os.environ.get("WINDIR", r"C:\Windows"))

    browser_cache_paths = [
        local_app_data / "Google" / "Chrome" / "User Data" / "Default" / "Cache",
        local_app_data / "Google" / "Chrome" / "User Data" / "Default" / "Code Cache",
        local_app_data / "Google" / "Chrome" / "User Data" / "Default" / "GPUCache",
        local_app_data / "Microsoft" / "Edge" / "User Data" / "Default" / "Cache",
        local_app_data / "Microsoft" / "Edge" / "User Data" / "Default" / "Code Cache",
        local_app_data / "Microsoft" / "Edge" / "User Data" / "Default" / "GPUCache",
        local_app_data / "BraveSoftware" / "Brave-Browser" / "User Data" / "Default" / "Cache",
        local_app_data / "BraveSoftware" / "Brave-Browser" / "User Data" / "Default" / "Code Cache",
    ]

    shader_cache_paths = [
        local_app_data / "D3DSCache",
        local_app_data / "NVIDIA" / "DXCache",
        local_app_data / "NVIDIA" / "GLCache",
        local_app_data / "AMD" / "DxCache",
    ]

    wer_dump_paths = [
        local_app_data / "CrashDumps",
        local_app_data / "Microsoft" / "Windows" / "WER" / "ReportArchive",
        local_app_data / "Microsoft" / "Windows" / "WER" / "ReportQueue",
    ]

    dev_cache_paths = [
        local_app_data / "pip" / "Cache",
        local_app_data / "pip" / "cache",
        local_app_data / "npm-cache",
        roaming_app_data / "npm-cache",
        local_app_data / "Yarn" / "Cache",
        local_app_data / "pnpm" / "store",
        local_app_data / "uv" / "cache",
    ]

    return [
        CleanCategory(
            id="user_temp",
            name="User Temp Files",
            description="Temporary installers, setup logs, and extracted app files (%TEMP%).",
            paths=_existing_paths([temp_dir]),
            default_enabled=True,
        ),
        CleanCategory(
            id="windows_temp",
            name="Windows Temp",
            description="System temporary files in C:\\Windows\\Temp (full clean needs Admin).",
            paths=_existing_paths([win_dir / "Temp"]),
            default_enabled=True,
            requires_admin=True,
        ),
        CleanCategory(
            id="browser_cache",
            name="Browser Cache (Chrome / Edge / Brave)",
            description="Cached images and scripts only. Passwords, cookies, and history stay safe.",
            paths=_existing_paths(browser_cache_paths),
            default_enabled=True,
        ),
        CleanCategory(
            id="shader_cache",
            name="DirectX & GPU Shader Cache",
            description="Compiled shader caches (D3DSCache / NVIDIA / AMD) regenerated as needed.",
            paths=_existing_paths(shader_cache_paths),
            default_enabled=True,
        ),
        CleanCategory(
            id="wer_dumps",
            name="Crash Dumps & Error Reports",
            description="Windows crash dump (.dmp) and WER diagnostic report files.",
            paths=_existing_paths(wer_dump_paths),
            default_enabled=True,
        ),
        CleanCategory(
            id="dev_cache",
            name="Developer Package Caches",
            description="pip, npm, yarn, pnpm, and uv download caches outside Temp.",
            paths=_existing_paths(dev_cache_paths),
            default_enabled=False,
        ),
        CleanCategory(
            id="thumb_cache",
            name="Windows Thumbnail & Icon Cache",
            description="Explorer thumbcache_*.db and iconcache_*.db files.",
            paths=_existing_paths([local_app_data / "Microsoft" / "Windows" / "Explorer"]),
            default_enabled=False,
            file_patterns=("thumbcache_", "iconcache_"),
        ),
        CleanCategory(
            id="win_update_cache",
            name="Windows Update Download Cache",
            description="Old Windows Update installer downloads (requires Administrator).",
            paths=_existing_paths([win_dir / "SoftwareDistribution" / "Download"]),
            default_enabled=False,
            requires_admin=True,
        ),
        CleanCategory(
            id="recycle_bin",
            name="Windows Recycle Bin",
            description="Empty files already moved to the Recycle Bin.",
            paths=(),
            default_enabled=False,
            is_recycle_bin=True,
        ),
    ]


def build_categories(custom_folders: list[str] | None = None) -> list[CleanCategory]:
    """Return default categories plus any user-configured custom cleanup folders."""
    categories = get_default_categories()
    for idx, folder_str in enumerate(custom_folders or ()):
        folder = Path(folder_str)
        categories.append(
            CleanCategory(
                id=f"custom_{idx}",
                name=f"Custom: {folder.name or folder_str}",
                description=f"User-added folder: {folder_str}",
                paths=(folder,),
                default_enabled=True,
                is_custom=True,
            )
        )
    return categories


class _SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("i64Size", ctypes.c_int64),
        ("i64NumItems", ctypes.c_int64),
    ]


def query_recycle_bin() -> tuple[int, int]:
    """Return (item_count, total_bytes) in the Windows Recycle Bin."""
    if os.name != "nt":
        return 0, 0
    try:
        info = _SHQUERYRBINFO()
        info.cbSize = ctypes.sizeof(_SHQUERYRBINFO)
        hr = ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
        if hr == 0:
            return max(0, int(info.i64NumItems)), max(0, int(info.i64Size))
    except OSError:
        pass
    return 0, 0


def empty_recycle_bin() -> bool:
    """Empty the Windows Recycle Bin without confirmation UI. Returns True on success."""
    if os.name != "nt":
        return False
    flags = 0x1 | 0x2 | 0x4
    try:
        hr = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)
        return hr in (0, -2147418113)
    except OSError:
        return False


def _matches_category_pattern(file_name: str, category: CleanCategory) -> bool:
    if not category.file_patterns:
        return True
    lowered = file_name.lower()
    return any(lowered.startswith(pat.lower()) for pat in category.file_patterns)


def _is_eligible_by_age(mtime: float, min_age_hours: float, now: float) -> bool:
    if min_age_hours <= 0:
        return True
    return (now - mtime) >= (min_age_hours * 3600.0)


def _is_within_root(path: Path, root: Path) -> bool:
    """Ensure path resolves inside root to avoid symlink/junction escapes."""
    try:
        resolved_path = path.resolve(strict=False)
        resolved_root = root.resolve(strict=False)
        resolved_path.relative_to(resolved_root)
        return True
    except (ValueError, OSError):
        return False


def _resolve_exclusions(exclusions: list[str] | None) -> list[Path]:
    resolved: list[Path] = []
    for raw in exclusions or ():
        try:
            resolved.append(Path(raw).resolve(strict=False))
        except OSError:
            continue
    return resolved


def _is_excluded(path: Path, excluded_roots: list[Path]) -> bool:
    if not excluded_roots:
        return False
    try:
        resolved = path.resolve(strict=False)
    except OSError:
        return False
    for ex in excluded_roots:
        if resolved == ex:
            return True
        try:
            resolved.relative_to(ex)
            return True
        except ValueError:
            continue
    return False


def scan_category(
    category: CleanCategory,
    min_age_hours: float = 24.0,
    exclusions: list[str] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> CategoryScanResult:
    """Scan a single category and return eligible files and size totals."""
    result = CategoryScanResult(category=category)
    now = time.time()
    excluded_roots = _resolve_exclusions(exclusions)

    if category.is_recycle_bin:
        count, size = query_recycle_bin()
        result.file_count = count
        result.total_size = size
        if count > 0:
            result.largest_entries = [("Windows Recycle Bin", size, None)]
        return result

    top_level_info: dict[str, tuple[int, Path]] = {}

    for root in category.paths:
        if cancel_check and cancel_check():
            break
        if not root.exists() or not root.is_dir():
            continue

        try:
            root_resolved = root.resolve(strict=True)
        except OSError as exc:
            result.error = str(exc)
            continue

        if _is_excluded(root_resolved, excluded_roots):
            continue

        stack: list[Path] = [root_resolved]
        while stack:
            if cancel_check and cancel_check():
                break
            current_dir = stack.pop()
            if _is_excluded(current_dir, excluded_roots):
                continue
            try:
                with os.scandir(current_dir) as entries:
                    for entry in entries:
                        if cancel_check and cancel_check():
                            break
                        try:
                            if entry.is_symlink():
                                continue
                            entry_path = Path(entry.path)
                            if _is_excluded(entry_path, excluded_roots):
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                stack.append(entry_path)
                            elif entry.is_file(follow_symlinks=False):
                                if not _matches_category_pattern(entry.name, category):
                                    continue
                                stat = entry.stat(follow_symlinks=False)
                                if not _is_eligible_by_age(stat.st_mtime, min_age_hours, now):
                                    result.skipped_count += 1
                                    continue
                                item = ScanItem(
                                    path=entry_path,
                                    size=stat.st_size,
                                    mtime=stat.st_mtime,
                                    category_id=category.id,
                                )
                                result.items.append(item)
                                result.file_count += 1
                                result.total_size += stat.st_size

                                try:
                                    rel_parts = entry_path.relative_to(root_resolved).parts
                                    top_name = rel_parts[0] if rel_parts else entry.name
                                    top_path = root_resolved / top_name
                                except ValueError:
                                    top_name = entry.name
                                    top_path = entry_path

                                prev_size, _ = top_level_info.get(top_name, (0, top_path))
                                top_level_info[top_name] = (prev_size + stat.st_size, top_path)
                        except (PermissionError, OSError):
                            result.skipped_count += 1
            except (PermissionError, OSError) as exc:
                if not result.error:
                    result.error = str(exc)
                result.skipped_count += 1

    ranked = sorted(top_level_info.items(), key=lambda pair: pair[1][0], reverse=True)[:20]
    result.largest_entries = [(name, info[0], info[1]) for name, info in ranked]
    return result


def scan_categories(
    categories: list[CleanCategory],
    min_age_hours: float = 24.0,
    exclusions: list[str] | None = None,
    progress_cb: Callable[[CleanCategory, CategoryScanResult], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> list[CategoryScanResult]:
    """Scan all provided categories in order."""
    results: list[CategoryScanResult] = []
    for cat in categories:
        if cancel_check and cancel_check():
            break
        res = scan_category(
            cat,
            min_age_hours=min_age_hours,
            exclusions=exclusions,
            cancel_check=cancel_check,
        )
        results.append(res)
        if progress_cb:
            progress_cb(cat, res)
    return results


def _prune_empty_dirs(
    root: Path,
    min_age_hours: float,
    now: float,
    touched_dirs: set[Path] | None = None,
    excluded_roots: list[Path] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> int:
    """Remove empty subdirectories inside root (never deletes root itself)."""
    removed_dirs = 0
    if not root.exists() or not root.is_dir():
        return 0
    try:
        root_resolved = root.resolve(strict=True)
    except OSError:
        return 0

    eligible_parents = set(touched_dirs or ())
    ex_roots = excluded_roots or []

    for dirpath, _dirnames, filenames in os.walk(root_resolved, topdown=False, followlinks=False):
        if cancel_check and cancel_check():
            break
        current = Path(dirpath)
        if current == root_resolved:
            continue
        if current.is_symlink() or not _is_within_root(current, root_resolved):
            continue
        if _is_excluded(current, ex_roots) or filenames:
            continue
        try:
            if any(os.scandir(current)):
                continue
            stat = current.stat(follow_symlinks=False)
            if current not in eligible_parents and not _is_eligible_by_age(
                stat.st_mtime, min_age_hours, now
            ):
                continue
            current.rmdir()
            removed_dirs += 1
            eligible_parents.add(current.parent)
        except (PermissionError, OSError):
            continue
    return removed_dirs


def _unlink_file_safe(path: Path) -> bool:
    """Attempt to delete a file, clearing read-only attribute if needed."""
    try:
        if path.is_symlink() or not path.exists():
            return False
        path.unlink()
        return True
    except PermissionError:
        try:
            os.chmod(path, 0o666)
            path.unlink()
            return True
        except (PermissionError, OSError):
            return False
    except OSError:
        return False


def delete_single_path(
    target: Path,
    allowed_roots: tuple[Path, ...],
    exclusions: list[str] | None = None,
) -> tuple[int, int, int]:
    """Delete a single previewed file or folder inside allowed_roots.

    Returns (deleted_files, freed_bytes, skipped_files).
    """
    excluded_roots = _resolve_exclusions(exclusions)
    resolved_roots: list[Path] = []
    for root in allowed_roots:
        try:
            if root.exists():
                resolved_roots.append(root.resolve(strict=True))
        except OSError:
            continue

    if not any(_is_within_root(target, r) for r in resolved_roots):
        return 0, 0, 1
    if _is_excluded(target, excluded_roots) or target.is_symlink():
        return 0, 0, 1

    if target.is_file():
        size = target.stat().st_size if target.exists() else 0
        if _unlink_file_safe(target):
            return 1, size, 0
        return 0, 0, 1

    if target.is_dir():
        deleted = 0
        freed = 0
        skipped = 0
        for dirpath, _dirnames, filenames in os.walk(target, topdown=False, followlinks=False):
            current = Path(dirpath)
            if _is_excluded(current, excluded_roots):
                continue
            for name in filenames:
                fpath = current / name
                if _is_excluded(fpath, excluded_roots) or fpath.is_symlink():
                    skipped += 1
                    continue
                try:
                    fsize = fpath.stat(follow_symlinks=False).st_size
                except OSError:
                    fsize = 0
                if _unlink_file_safe(fpath):
                    deleted += 1
                    freed += fsize
                else:
                    skipped += 1
            try:
                if not any(os.scandir(current)):
                    current.rmdir()
            except OSError:
                pass
        return deleted, freed, skipped

    return 0, 0, 0


def clean_scan_results(
    scan_results: list[CategoryScanResult],
    min_age_hours: float = 24.0,
    exclusions: list[str] | None = None,
    progress_cb: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> CleanResult:
    """Delete files listed in scan_results, skipping locked/in-use/excluded items safely."""
    clean_res = CleanResult()
    now = time.time()
    excluded_roots = _resolve_exclusions(exclusions)

    total_steps = sum(
        (1 if res.category.is_recycle_bin and res.file_count > 0 else len(res.items))
        for res in scan_results
    )
    processed = 0

    for res in scan_results:
        if cancel_check and cancel_check():
            break

        cat = res.category
        if cat.is_recycle_bin:
            if res.file_count > 0:
                if empty_recycle_bin():
                    clean_res.recycle_bin_emptied = True
                    clean_res.freed_bytes += res.total_size
                    clean_res.deleted_files += res.file_count
                else:
                    clean_res.errors.append("Could not empty Windows Recycle Bin.")
                processed += 1
                if progress_cb:
                    progress_cb(processed, max(1, total_steps), "Emptied Recycle Bin")
            continue

        resolved_roots: list[Path] = []
        for root in cat.paths:
            try:
                if root.exists() and root.is_dir():
                    resolved_roots.append(root.resolve(strict=True))
            except OSError:
                continue

        touched_dirs: set[Path] = set()

        for item in res.items:
            if cancel_check and cancel_check():
                break

            processed += 1
            if not any(_is_within_root(item.path, r) for r in resolved_roots):
                clean_res.skipped_files += 1
                continue
            if _is_excluded(item.path, excluded_roots):
                clean_res.skipped_files += 1
                continue

            if item.path.exists():
                if _unlink_file_safe(item.path):
                    clean_res.deleted_files += 1
                    clean_res.freed_bytes += item.size
                    touched_dirs.add(item.path.parent.resolve(strict=False))
                else:
                    clean_res.skipped_files += 1

            if progress_cb and (processed % 25 == 0 or processed == total_steps):
                progress_cb(processed, max(1, total_steps), item.path.name)

        if not cat.file_patterns and not (cancel_check and cancel_check()):
            for root in resolved_roots:
                clean_res.deleted_dirs += _prune_empty_dirs(
                    root,
                    min_age_hours=min_age_hours,
                    now=now,
                    touched_dirs=touched_dirs,
                    excluded_roots=excluded_roots,
                    cancel_check=cancel_check,
                )

    return clean_res
