"""Bundled ASCII wallpaper, migration and existing CPU/GPU/video ownership."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from rm_client.config_store import apply_registry_config, export_client_config
from rm_client.model import build_default_registry
from rm_client.startup_wallpaper import StartupWallpaperManager, VideoFrameSnapshot
from rm_client.wallpaper_profiles import DEFAULT_WALLPAPER_PROFILE, BUILTIN_WALLPAPER_PROFILES


class AsciiWallpaperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.manager = StartupWallpaperManager(ROOT, assets_dir=ROOT / "assets/wallpapers")
        self.addCleanup(self.manager.close)

    def test_full_animation_has_pinned_source_and_exact_runtime_asset_hashes(self):
        directory = ROOT / "assets/wallpapers/builtin"
        manifest = json.loads((directory / "ascii-bad-apple.manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["source_commit"], "e15402689a94cb6d3ea08b56bff535e14beae47a")
        self.assertEqual(manifest["source_sha256"], "c1f5c8440736070454575090a38335e3c00def0aa0eed92b9bba4cde0528246f")
        self.assertEqual((manifest["frame_count"], manifest["fps"], manifest["grid"]), (2181, 10, [100, 30]))
        self.assertAlmostEqual(manifest["duration_seconds"], 218.1)
        self.assertFalse(manifest["font"]["embedded"])
        for name, entry in manifest["assets"].items():
            data = (directory / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
            self.assertEqual(len(data), entry["bytes"])

    def test_default_registry_and_manager_use_same_builtin_first_choice(self):
        setting = build_default_registry().get("StartupVisual").get_setting("Wallpaper Profile")
        self.assertEqual(setting.value, "ASCIIBadApple")
        self.assertEqual(setting.value, DEFAULT_WALLPAPER_PROFILE)
        self.assertEqual(setting.options, list(BUILTIN_WALLPAPER_PROFILES))
        self.assertEqual(self.manager.profile_names()[:6], setting.options)
        self.assertEqual(self.manager.resolve_media_profile(setting.value), self.manager.ascii_bad_apple_video)
        self.assertEqual(self.manager.profile_kind(setting.value), "BUILT-IN MP4")
        self.assertFalse(self.manager.can_remove(setting.value))
        self.assertIn("BlackHole", setting.options)

    def test_old_default_migrates_but_explicit_video_and_nonmedia_choices_survive(self):
        cases = (
            (0, "TexasMP4", "VideoParallax", "ASCIIBadApple"),
            (0, "VendingMachine4K", "VideoParallax", "ASCIIBadApple"),
            (0, "BlackHole", "VideoParallax", "ASCIIBadApple"),
            (1, "BlackHole", "VideoParallax", "ASCIIBadApple"),
            (1, "TexasMP4", "VideoParallax", "TexasMP4"),
            (1, "VendingMachine4K", "VideoParallax", "VendingMachine4K"),
            (2, "BlackHole", "VideoParallax", "BlackHole"),
            (2, "ASCIIBadApple", "VideoParallax", "ASCIIBadApple"),
            (0, "User:mine", "VideoParallax", "User:mine"),
            (1, "BlackHole", "ParticleGrid", "BlackHole"),
            (0, "TexasMP4", "PkgScene", "TexasMP4"),
        )
        for revision, profile, mode, expected in cases:
            with self.subTest(revision=revision, profile=profile, mode=mode):
                registry = build_default_registry()
                setting = registry.get("StartupVisual").get_setting("Wallpaper Profile")
                setting.options.append("User:mine")
                saved = {"startup_wallpaper_revision": revision, "modules": {"StartupVisual": {
                    "settings": {"Wallpaper Profile": profile, "Background Mode": mode}}}}
                before = deepcopy(saved)
                apply_registry_config(registry, saved)
                self.assertEqual(setting.value, expected)
                self.assertEqual(registry.get("StartupVisual").get_setting("Background Mode").value, mode)
                self.assertEqual(saved, before)

    def test_export_keeps_new_revision_and_allows_deliberate_return_to_black_hole(self):
        registry = build_default_registry()
        registry.get("StartupVisual").get_setting("Wallpaper Profile").value = "BlackHole"
        saved = export_client_config(registry, gui_mode="JelloSigma", selected_category="System",
                                     selected_module="StartupVisual", module_expanded=set(),
                                     old_panels={}, new_panels={}, dropdown_panels={})
        self.assertEqual(saved["startup_wallpaper_revision"], 2)
        loaded = build_default_registry()
        apply_registry_config(loaded, saved)
        self.assertEqual(loaded.get("StartupVisual").get_setting("Wallpaper Profile").value, "BlackHole")

    def test_reset_uses_ascii_default_not_the_retired_default(self):
        from rm_client.ui.polar.mixins.persistence_mixin import PersistenceMixin
        host = NS(apply_wallpaper_profile=Mock(), wallpaper_picker_page=3)
        PersistenceMixin.reset_wallpaper_profile(host)
        host.apply_wallpaper_profile.assert_called_once_with("ASCIIBadApple")
        self.assertEqual(host.wallpaper_picker_page, 0)

    def test_source_ten_hz_does_not_limit_launcher_to_ten_hz(self):
        from rm_client.ui.polar.renderers.startup_scene import StartupSceneMixin
        host = NS(registry=build_default_registry(),
                  setting_mode=lambda module, key, default: module.get_setting(key).value)
        self.assertTrue(StartupSceneMixin.startup_needs_high_rate(host))

    def test_thumbnail_is_cached_without_video_or_async_decoder_work(self):
        with patch.object(self.manager.video_player, "load", side_effect=AssertionError("video opened")), \
                patch.object(self.manager.thumbnail_decoder, "load", side_effect=AssertionError("decoder opened")):
            first = self.manager.thumbnail("ASCIIBadApple")
            self.assertFalse(first.isNull())
            self.assertEqual(first.width(), 480)
            for _ in range(20):
                self.assertEqual(first.cacheKey(), self.manager.thumbnail("ASCIIBadApple").cacheKey())
        self.assertEqual(self.manager.thumbnail_futures, {})
        self.assertIsNone(self.manager.video_player._thread)

    def test_real_media_contains_full_timeline_and_distinct_ascii_frames(self):
        import cv2
        capture = cv2.VideoCapture(str(self.manager.ascii_bad_apple_video))
        try:
            self.assertTrue(capture.isOpened())
            self.assertEqual(int(capture.get(cv2.CAP_PROP_FRAME_COUNT)), 2181)
            self.assertAlmostEqual(capture.get(cv2.CAP_PROP_FPS), 10.)
            samples = []
            for frame in (0, 640, 2180):
                self.assertTrue(capture.set(cv2.CAP_PROP_POS_FRAMES, frame))
                ok, image = capture.read()
                self.assertTrue(ok)
                self.assertEqual(image.shape[:2], (720, 1280))
                samples.append(hashlib.sha256(image.tobytes()).hexdigest())
            self.assertEqual(len(set(samples)), 3)
            self.assertFalse(capture.read()[0])
            self.assertTrue(capture.set(cv2.CAP_PROP_POS_FRAMES, 0))
            self.assertTrue(capture.read()[0])
        finally:
            capture.release()

    def test_video_worker_advances_pauses_resumes_and_closes_without_subprocess(self):
        player = self.manager.video_player
        def wait_after(sequence):
            deadline = time.perf_counter() + 3
            while time.perf_counter() < deadline:
                frame = player.snapshot()
                if frame.sequence > sequence and not frame.image.isNull():
                    return frame
                time.sleep(.01)
            self.fail(f"Video failed to advance: {player.last_error}")
        with patch("rm_client.startup_wallpaper.subprocess.Popen", side_effect=AssertionError("external player launched")):
            self.assertTrue(player.load(self.manager.ascii_bad_apple_video))
            first = wait_after(0)
            self.assertEqual(first.source_fps, 10.)
            self.assertEqual(first.frame_interval, .1)
            wait_after(first.sequence)
            player.set_active(False)
            time.sleep(.2)  # Allow an already-admitted decode to finish.
            sequence = player.snapshot().sequence
            time.sleep(.2)
            self.assertEqual(player.snapshot().sequence, sequence)
            player.set_active(True)
            wait_after(sequence)
            worker = player._thread
            player.close()
            self.assertFalse(worker.is_alive())
            self.assertEqual(player._retired_threads, [])

    def test_cpu_gpu_preparation_share_snapshot_glass_and_safe_geometry(self):
        image = QImage(str(self.manager.ascii_bad_apple_poster))
        snapshot = VideoFrameSnapshot(self.manager.ascii_bad_apple_video.resolve(), image, image, image, 41, 10., 10., .1)
        with patch.object(self.manager.video_player, "load", return_value=True), \
                patch.object(self.manager.video_player, "snapshot", return_value=snapshot):
            for width, height in ((1280, 720), (1600, 900), (1920, 1080), (2560, 1440)):
                rect = QRectF(0, 0, width, height)
                for point in (QPointF(), QPointF(width, height)):
                    frame = self.manager.prepare_gpu_video(rect, point, 1 / 90, mode="VideoParallax",
                        profile="ASCIIBadApple", parallax=22, zoom=1., high_res=True, motion_quality="Smooth60")
                    self.assertIs(frame, snapshot)
                    self.assertTrue(self.manager.last_draw_rect.contains(rect))
                    target = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
                    painter = QPainter(target)
                    try:
                        self.assertTrue(self.manager.draw(painter, rect, point, 1 / 90, mode="VideoParallax",
                            profile="ASCIIBadApple", parallax=22, zoom=1., dim=.28, high_res=True))
                    finally:
                        painter.end()
                    self.assertEqual(self.manager.glass_frame.cacheKey(), image.cacheKey())

    def test_converter_rejects_unpinned_input_without_executing_it(self):
        from tools.build_ascii_bad_apple_wallpaper import source_frames
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "play.txt"
            source.write_text("unexpected data", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reviewed upstream commit"):
                source_frames(source)


if __name__ == "__main__":
    unittest.main()
