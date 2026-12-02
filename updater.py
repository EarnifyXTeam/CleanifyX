"""GitHub release and manifest auto-updater for CleanifyX."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Callable
import urllib.error
import urllib.request
import zipfile

APP_VERSION = "2.0.0"
GITHUB_REPO = "EarnifyXTeam/CleanifyX"
REQUEST_TIMEOUT = 10

_ALLOWED_UPDATE_EXTENSIONS = {".py", ".bat", ".txt", ".md", ".json", ".png", ".ico"}


@dataclass(frozen=True)
class UpdateInfo:
    """Information about a remote CleanifyX release."""

    latest_version: str
    is_update_available: bool
    release_notes: str
    release_url: str
    zip_url: str
    exe_url: str = ""
    source: str = "github"


def parse_version(version_str: str) -> tuple[int, ...]:
    """Parse a semantic version string like 'v2.1.0' into an integer tuple."""
    cleaned = version_str.strip().lstrip("vV")
    parts: list[int] = []
    for token in cleaned.split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    """Return True if latest is strictly newer than current."""
    return parse_version(latest) > parse_version(current)


def _fetch_json(url: str) -> dict[str, object]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"CleanifyX/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_for_updates(
    current_version: str = APP_VERSION,
    repo: str = GITHUB_REPO,
) -> UpdateInfo:
    """Check GitHub Releases first, falling back to main/version.json."""
    releases_url = f"https://api.github.com/repos/{repo}/releases/latest"
    raw_manifest_url = f"https://raw.githubusercontent.com/{repo}/main/version.json"

    try:
        data = _fetch_json(releases_url)
        tag = str(data.get("tag_name") or "").strip()
        if tag:
            exe_url = ""
            for asset in data.get("assets", []) or ():
                if isinstance(asset, dict):
                    name = str(asset.get("name", "")).lower()
                    if name.endswith(".exe"):
                        exe_url = str(asset.get("browser_download_url", ""))
                        break
            zip_url = str(
                data.get("zipball_url")
                or f"https://github.com/{repo}/archive/refs/tags/{tag}.zip"
            )
            return UpdateInfo(
                latest_version=tag.lstrip("vV"),
                is_update_available=is_newer_version(tag, current_version),
                release_notes=str(data.get("body") or "New release available on GitHub."),
                release_url=str(data.get("html_url") or f"https://github.com/{repo}/releases"),
                zip_url=zip_url,
                exe_url=exe_url,
                source="github_release",
            )
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise RuntimeError(f"GitHub API error ({exc.code}).") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error while checking updates: {exc.reason}") from exc

    # Fallback to version.json on main branch when no GitHub Release is published yet
    try:
        manifest = _fetch_json(raw_manifest_url)
    except (urllib.error.HTTPError, urllib.error.URLError) as exc:
        raise RuntimeError(f"Could not check updates: {exc}") from exc

    latest = str(manifest.get("version") or current_version).strip().lstrip("vV")
    return UpdateInfo(
        latest_version=latest,
        is_update_available=is_newer_version(latest, current_version),
        release_notes=str(manifest.get("notes") or "Updated version available."),
        release_url=str(manifest.get("release_url") or f"https://github.com/{repo}"),
        zip_url=str(
            manifest.get("zip_url")
            or f"https://github.com/{repo}/archive/refs/heads/main.zip"
        ),
        exe_url=str(manifest.get("exe_url") or ""),
        source="version_manifest",
    )


def _download_file(
    url: str,
    dest: Path,
    progress_cb: Callable[[int, int], None] | None = None,
) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": f"CleanifyX/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=30) as resp, dest.open("wb") as fh:
        total_header = resp.headers.get("Content-Length") if resp.headers else None
        total_bytes = int(total_header) if total_header and total_header.isdigit() else 0
        downloaded = 0
        while True:
            chunk = resp.read(32768)
            if not chunk:
                break
            fh.write(chunk)
            downloaded += len(chunk)
            if progress_cb:
                progress_cb(downloaded, total_bytes)


def apply_zip_update(zip_path: Path, target_dir: Path) -> int:
    """Extract a GitHub source/release zip safely into target_dir.

    Returns the number of updated files.
    """
    target_resolved = target_dir.resolve()
    updated_count = 0

    with tempfile.TemporaryDirectory() as extract_tmp:
        extract_root = Path(extract_tmp)
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.infolist():
                member_path = (extract_root / member.filename).resolve()
                try:
                    member_path.relative_to(extract_root.resolve())
                except ValueError as exc:
                    raise RuntimeError("Unsafe zip archive entry detected.") from exc
            zf.extractall(extract_root)

        # GitHub archives wrap files in a single top-level folder (e.g. CleanifyX-main/)
        top_entries = list(extract_root.iterdir())
        source_root = (
            top_entries[0]
            if len(top_entries) == 1 and top_entries[0].is_dir()
            else extract_root
        )

        for src_file in source_root.rglob("*"):
            if not src_file.is_file():
                continue
            rel = src_file.relative_to(source_root)
            if rel.parts and rel.parts[0] in (".git", "__pycache__", ".venv", "venv"):
                continue
            if src_file.suffix.lower() not in _ALLOWED_UPDATE_EXTENSIONS:
                continue
            dest_file = (target_resolved / rel).resolve()
            try:
                dest_file.relative_to(target_resolved)
            except ValueError:
                continue
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dest_file)
            updated_count += 1

    return updated_count


def download_and_install_update(
    info: UpdateInfo,
    app_dir: Path | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
) -> tuple[bool, str]:
    """Download and apply an available update.

    Returns (needs_restart, status_message).
    """
    install_dir = (app_dir or Path(__file__).resolve().parent).resolve()
    is_frozen = bool(getattr(sys, "frozen", False))

    if is_frozen and info.exe_url:
        tmp_dir = Path(tempfile.mkdtemp(prefix="cleanifyx_upd_"))
        new_exe = tmp_dir / "CleanifyX_new.exe"
        _download_file(info.exe_url, new_exe, progress_cb=progress_cb)
        current_exe = Path(sys.executable).resolve()
        bat_path = tmp_dir / "swap_update.bat"
        bat_content = (
            "@echo off\n"
            "ping 127.0.0.1 -n 3 > nul\n"
            f'move /y "{new_exe}" "{current_exe}"\n'
            f'start "" "{current_exe}"\n'
            'del "%~f0"\n'
        )
        bat_path.write_text(bat_content, encoding="utf-8")
        subprocess.Popen(
            ["cmd", "/c", str(bat_path)],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return True, f"Updated to v{info.latest_version}! Restarting..."

    if not info.zip_url:
        raise RuntimeError("No update download URL available.")

    with tempfile.TemporaryDirectory(prefix="cleanifyx_zip_") as tmp_dir:
        zip_path = Path(tmp_dir) / "update.zip"
        _download_file(info.zip_url, zip_path, progress_cb=progress_cb)
        count = apply_zip_update(zip_path, install_dir)

    return True, f"Updated {count} files to v{info.latest_version}. Restarting CleanifyX..."


def restart_application(app_script: Path | None = None) -> None:
    """Launch a fresh instance of CleanifyX."""
    if getattr(sys, "frozen", False):
        subprocess.Popen([sys.executable])
    else:
        target = str(app_script or (Path(__file__).resolve().parent / "app.py"))
        subprocess.Popen([sys.executable, target], cwd=str(Path(target).parent))
    os._exit(0)
