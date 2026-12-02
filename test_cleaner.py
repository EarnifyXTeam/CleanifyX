"""Unit tests for the temp and cache cleaning engine."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import urllib.error
import zipfile

from updater import (
    apply_zip_update,
    check_for_updates,
    is_newer_version,
    parse_version,
)

from cleaner import (
    AppConfig,
    CleanCategory,
    CleanResult,
    build_categories,
    clean_scan_results,
    delete_single_path,
    export_history_report,
    format_size,
    get_all_drives_usage,
    get_default_categories,
    get_drive_usage,
    load_config,
    record_clean_run,
    save_config,
    scan_category,
    scan_large_files,
)


class CleanerTests(unittest.TestCase):
    """Verify scanning, exclusions, config persistence, and safe deletion."""

    def test_format_size(self) -> None:
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(512), "512 B")
        self.assertEqual(format_size(1024), "1.00 KB")
        self.assertEqual(format_size(1024 * 1024 * 2), "2.00 MB")

    def test_scan_and_clean_respects_age_and_keeps_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_dir = root / "old_installer"
            old_dir.mkdir()
            old_file = old_dir / "setup.exe"
            old_file.write_bytes(b"x" * 2048)

            recent_file = root / "recent.log"
            recent_file.write_bytes(b"y" * 512)

            now = time.time()
            old_ts = now - (48 * 3600)
            os.utime(old_file, (old_ts, old_ts))
            os.utime(old_dir, (old_ts, old_ts))

            cat = CleanCategory(
                id="test_temp",
                name="Test Temp",
                description="Test category",
                paths=(root,),
            )

            scan_res = scan_category(cat, min_age_hours=24.0)
            self.assertEqual(scan_res.file_count, 1)
            self.assertEqual(scan_res.total_size, 2048)
            self.assertEqual(scan_res.skipped_count, 1)

            clean_res = clean_scan_results([scan_res], min_age_hours=24.0)
            self.assertEqual(clean_res.deleted_files, 1)
            self.assertEqual(clean_res.deleted_dirs, 1)
            self.assertEqual(clean_res.freed_bytes, 2048)
            self.assertFalse(old_file.exists())
            self.assertFalse(old_dir.exists())
            self.assertTrue(recent_file.exists())
            self.assertTrue(root.exists())

    def test_exclusions_protect_files_and_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            protected_dir = root / "keep_me"
            protected_dir.mkdir()
            protected_file = protected_dir / "important.dat"
            protected_file.write_bytes(b"keep" * 100)

            deletable_file = root / "trash.tmp"
            deletable_file.write_bytes(b"drop" * 50)

            cat = CleanCategory(
                id="ex_test",
                name="Exclusion Test",
                description="Exclusion test",
                paths=(root,),
            )
            exclusions = [str(protected_dir)]

            scan_res = scan_category(cat, min_age_hours=0.0, exclusions=exclusions)
            self.assertEqual(scan_res.file_count, 1)
            self.assertEqual(scan_res.total_size, 200)

            clean_res = clean_scan_results([scan_res], min_age_hours=0.0, exclusions=exclusions)
            self.assertEqual(clean_res.deleted_files, 1)
            self.assertTrue(protected_file.exists())
            self.assertFalse(deletable_file.exists())

    def test_delete_single_path_respects_roots_and_exclusions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sub = root / "folder_a"
            sub.mkdir()
            f1 = sub / "a.bin"
            f1.write_bytes(b"12345")

            deleted, freed, skipped = delete_single_path(sub, (root,))
            self.assertEqual((deleted, freed, skipped), (1, 5, 0))
            self.assertFalse(sub.exists())

            outside = Path(tmp).parent
            d2, fr2, sk2 = delete_single_path(outside, (root,))
            self.assertEqual((d2, fr2, sk2), (0, 0, 1))

    def test_file_patterns_filter_only_matching_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thumb = root / "thumbcache_256.db"
            keep = root / "important.db"
            thumb.write_bytes(b"a" * 100)
            keep.write_bytes(b"b" * 300)

            cat = CleanCategory(
                id="thumb_test",
                name="Thumb Test",
                description="Pattern test",
                paths=(root,),
                file_patterns=("thumbcache_", "iconcache_"),
            )

            scan_res = scan_category(cat, min_age_hours=0.0)
            self.assertEqual(scan_res.file_count, 1)
            self.assertEqual(scan_res.total_size, 100)

            clean_res = clean_scan_results([scan_res], min_age_hours=0.0)
            self.assertEqual(clean_res.deleted_files, 1)
            self.assertFalse(thumb.exists())
            self.assertTrue(keep.exists())

    def test_locked_file_is_skipped_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            locked_file = root / "in_use.tmp"
            locked_file.write_bytes(b"lock" * 10)

            cat = CleanCategory(
                id="lock_test",
                name="Lock Test",
                description="Locked file test",
                paths=(root,),
            )

            scan_res = scan_category(cat, min_age_hours=0.0)
            self.assertEqual(scan_res.file_count, 1)

            with patch.object(Path, "unlink", side_effect=PermissionError("locked")):
                clean_res = clean_scan_results([scan_res], min_age_hours=0.0)

            self.assertEqual(clean_res.deleted_files, 0)
            self.assertEqual(clean_res.skipped_files, 1)
            self.assertTrue(locked_file.exists())

    def test_config_and_history_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg = AppConfig(theme="Light", exclusions=[r"C:\Keep"], custom_folders=[r"C:\MyTemp"])
            save_config(cfg, config_path=cfg_path)
            record_clean_run(
                cfg,
                CleanResult(deleted_files=4, deleted_dirs=1, freed_bytes=4096, skipped_files=0),
                config_path=cfg_path,
            )

            loaded = load_config(config_path=cfg_path)
            self.assertEqual(loaded.theme, "Light")
            self.assertEqual(loaded.exclusions, [r"C:\Keep"])
            self.assertEqual(loaded.custom_folders, [r"C:\MyTemp"])
            self.assertEqual(loaded.lifetime_freed_bytes, 4096)
            self.assertEqual(len(loaded.history), 1)
            self.assertEqual(loaded.history[0].deleted_files, 4)

    def test_default_and_custom_categories(self) -> None:
        cats = get_default_categories()
        ids = [c.id for c in cats]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("user_temp", ids)
        self.assertIn("shader_cache", ids)
        self.assertIn("wer_dumps", ids)

        combined = build_categories([r"D:\ExtraTemp"])
        self.assertEqual(len(combined), len(cats) + 1)
        self.assertTrue(combined[-1].is_custom)

    def test_drive_usage_returns_positive_total(self) -> None:
        total, used, free = get_drive_usage("C:\\")
        self.assertGreater(total, 0)
        self.assertGreaterEqual(used, 0)
        self.assertGreaterEqual(free, 0)

        drives = get_all_drives_usage()
        self.assertGreaterEqual(len(drives), 1)
        self.assertGreater(drives[0][1], 0)

    def test_scan_large_files_filters_by_size_and_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            big_exe = root / "installer.exe"
            big_exe.write_bytes(b"a" * (2 * 1024 * 1024))
            big_txt = root / "notes.txt"
            big_txt.write_bytes(b"b" * (3 * 1024 * 1024))
            small_exe = root / "tiny.exe"
            small_exe.write_bytes(b"c" * 1024)

            progress_updates: list[tuple[int, int, str]] = []
            all_big = scan_large_files(
                root, min_size_mb=1.5, progress_cb=lambda d, t, n: progress_updates.append((d, t, n))
            )
            self.assertEqual([f.path.name for f in all_big], ["notes.txt", "installer.exe"])
            self.assertGreaterEqual(len(progress_updates), 1)

            only_exe = scan_large_files(root, min_size_mb=1.5, extensions=(".exe",))
            self.assertEqual([f.path.name for f in only_exe], ["installer.exe"])

    def test_export_history_report_and_autoscan_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "cfg.json"
            report_path = Path(tmp) / "report.txt"
            cfg = AppConfig(auto_scan_on_start=True)
            record_clean_run(
                cfg,
                CleanResult(deleted_files=3, deleted_dirs=1, freed_bytes=2048, skipped_files=0),
                config_path=cfg_path,
            )
            reloaded = load_config(config_path=cfg_path)
            self.assertTrue(reloaded.auto_scan_on_start)

            export_history_report(reloaded, report_path)
            text = report_path.read_text(encoding="utf-8")
            self.assertIn("2.00 KB", text)
            self.assertIn("Files: 3", text)

    def test_updater_version_comparison_and_manifest_fallback(self) -> None:
        self.assertEqual(parse_version("v2.1.3"), (2, 1, 3))
        self.assertTrue(is_newer_version("v2.1.0", "2.0.0"))
        self.assertFalse(is_newer_version("2.0.0", "2.0.0"))

        def fake_fetch(url: str) -> dict[str, object]:
            if "releases/latest" in url:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)  # type: ignore[arg-type]
            return {
                "version": "2.1.0",
                "notes": "Bug fixes",
                "release_url": "https://github.com/EarnifyXTeam/CleanifyX",
                "zip_url": "https://example.com/update.zip",
            }

        with patch("updater._fetch_json", side_effect=fake_fetch):
            info = check_for_updates("2.0.0", "EarnifyXTeam/CleanifyX")
        self.assertTrue(info.is_update_available)
        self.assertEqual(info.latest_version, "2.1.0")
        self.assertEqual(info.source, "version_manifest")

    def test_updater_apply_zip_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zip_file = tmp_path / "release.zip"
            target_dir = tmp_path / "app"
            target_dir.mkdir()

            with zipfile.ZipFile(zip_file, "w") as zf:
                zf.writestr("CleanifyX-main/app.py", "print('v2.1.0')\n")
                zf.writestr("CleanifyX-main/assets/cleanifyx_logo.png", b"png")
                zf.writestr("CleanifyX-main/.git/HEAD", "ignored")

            updated = apply_zip_update(zip_file, target_dir)
            self.assertEqual(updated, 2)
            self.assertEqual((target_dir / "app.py").read_text(encoding="utf-8"), "print('v2.1.0')\n")
            self.assertFalse((target_dir / ".git").exists())


if __name__ == "__main__":
    unittest.main()
