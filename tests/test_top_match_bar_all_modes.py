"""All supported formats share CS presentation, never each other's roster/state."""
from copy import deepcopy
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from rm_client.config_store import apply_registry_config
from rm_client.model import build_default_registry
from rm_client.top_match_bar import LifeState
from rm_client.ui.cs2_scoreboard import Cs2ScoreboardRenderer
from rm_client.ui.top_match_bar_controller import TopMatchBarController


# Explicit annual identities, not a duplicate call to the production selector.
ROSTERS = {
    (2026, "RMUC7v7"): ((1, 2, 3, 4, 6, 7), (8, 9)),
    (2026, "RMUL3v3"): ((1, 3, 7), ()),
    (2027, "RMUC7v7"): ((1, 3, 4, 6, 7), (8, 9)),
    (2027, "RMUL3v3"): ((1, 3, 7), ()),
    (2027, "RMUL1v1"): ((3,), ()),
}


def make_owner(year=2027, mode="RMUL3v3"):
    registry = build_default_registry()
    return NS(
        registry=registry,
        state=NS(rules_season=year, match_mode=mode, alliance_color="Red", robot_id=3),
        backend=NS(
            mqtt=NS(host="127.0.0.1", port=3333, disconnected_at=0., connected=True,
                    receive_generation=0),
            scenario_key="OfficialEvent", referee=NS(profile_id="rm2026-v1.3.1", year=2026)),
        home_visible=False, overlay_coordinator=NS(modal=None),
        dynamic_island_state=NS(y=12., height=42.),
        minecraft_hud_active=lambda: False, menu_overlay_active=lambda: False,
        tactical_map_rect=lambda w, h: QRectF(12, 58, 170, 118),
        setting_bool=lambda mod, key, default=False:
            bool(mod.get_setting(key).value) if mod and mod.get_setting(key) else default,
        setting_mode=lambda mod, key, default:
            str(mod.get_setting(key).value) if mod and mod.get_setting(key) else default,
    )


class AllMatchModesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_fresh_registry_defaults_to_all_modes(self):
        module = build_default_registry().get("TopMatchBar")
        self.assertTrue(module.enabled)
        self.assertEqual(module.get_setting("Match Scope").value, "All Match Modes")
        self.assertEqual(module.get_setting("Match Scope").options, ["All Match Modes"])

    def test_old_scope_migrates_without_mutating_loaded_profile_or_other_settings(self):
        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                registry = build_default_registry()
                saved = {"version": 1, "modules": {"TopMatchBar": {
                    "enabled": enabled, "settings": {"Match Scope": "RMUC Only", "Scale": .9}}}}
                original = deepcopy(saved)
                apply_registry_config(registry, saved)
                module = registry.get("TopMatchBar")
                self.assertEqual(module.get_setting("Match Scope").value, "All Match Modes")
                self.assertEqual(module.enabled, enabled)
                self.assertEqual(module.get_setting("Scale").value, .9)
                self.assertEqual(saved, original)

    def test_profile_without_topbar_or_scope_keeps_all_mode_default(self):
        for modules in ({}, {"TopMatchBar": {"settings": {"Scale": .8}}}):
            registry = build_default_registry()
            apply_registry_config(registry, {"version": 1, "modules": modules})
            module = registry.get("TopMatchBar")
            self.assertTrue(module.enabled)
            self.assertEqual(module.get_setting("Match Scope").value, "All Match Modes")

    def test_all_supported_modes_are_enabled_but_not_unreviewed_2026_challenge(self):
        owner = make_owner()
        controller = TopMatchBarController(owner)
        for year, mode in ROSTERS:
            owner.state.rules_season, owner.state.match_mode = year, mode
            self.assertTrue(controller.enabled(), (year, mode))
        owner.state.rules_season, owner.state.match_mode = 2026, "RMUL1v1"
        self.assertFalse(controller.enabled())
        owner.state.match_mode = "Unknown"
        self.assertFalse(controller.enabled())

    def test_exact_annual_rosters_and_unknown_telemetry_including_challenge(self):
        owner = make_owner()
        controller = TopMatchBarController(owner)
        for (year, mode), (cards, systems) in ROSTERS.items():
            with self.subTest(year=year, mode=mode):
                owner.state.rules_season, owner.state.match_mode = year, mode
                frame = controller._snapshot_frame(controller._ensure_feed(), 10., False)
                for team, offset in ((frame.left, 0), (frame.right, 100)):
                    self.assertEqual(tuple(c.robot_id for c in team.cards), tuple(n + offset for n in cards))
                    self.assertEqual(tuple(c.robot_id for c in team.systems), tuple(n + offset for n in systems))
                    self.assertTrue(all(c.life is LifeState.UNKNOWN and c.health is None
                                        for c in team.cards + team.systems))
                if year == 2027 and mode != "RMUL1v1":
                    self.assertEqual(frame.left.cards[0].label, "HEAVY")

    def test_mode_switch_clears_old_kills_score_and_roster(self):
        owner = make_owner(2026, "RMUC7v7")
        controller = TopMatchBarController(owner)
        controller.observe_referee("GameStatus", {"red_score": 4, "stage_countdown_sec": 50}, 10.)
        old = controller.feed
        self.assertTrue(old.record_confirmed_elimination(
            event_id="kill", killer_id=3, victim_id=103, confirmed=True, source="referee"))
        self.assertEqual(controller._snapshot_frame(old, 10., False).left.score, 4)
        owner.state.rules_season, owner.state.match_mode = 2027, "RMUL1v1"
        current = controller._ensure_feed()
        self.assertIsNot(current, old)
        frame = controller._snapshot_frame(current, 10., False)
        self.assertEqual(tuple(c.robot_id for c in frame.left.cards), (3,))
        self.assertIsNone(frame.left.score)
        self.assertIsNone(frame.countdown)
        self.assertTrue(all(c.kills is None for team in (frame.left, frame.right) for c in team.cards))

    def test_module_hud_and_modal_visibility_choices_still_apply(self):
        owner = make_owner()
        controller = TopMatchBarController(owner)
        self.assertTrue(controller.visible())
        owner.registry.get("TopMatchBar").enabled = False
        self.assertFalse(controller.visible())
        owner.registry.get("TopMatchBar").enabled = True
        owner.registry.get("HUD").enabled = False
        self.assertFalse(controller.visible())
        owner.registry.get("HUD").enabled = True
        owner.overlay_coordinator.modal = "economy"
        self.assertFalse(controller.visible())

    def test_2027_view_does_not_borrow_2026_protocol_authority(self):
        owner = make_owner(2027, "RMUL1v1")
        controller = TopMatchBarController(owner)
        controller.observe_referee("RobotDynamicStatus", {"current_health": 200}, 10.)
        frame = controller._snapshot_frame(controller.feed, 10., False)
        self.assertIsNone(frame.left.cards[0].health)
        self.assertIs(frame.left.cards[0].life, LifeState.UNKNOWN)

    def test_rmul_modes_never_draw_rmuc_base_progress(self):
        for year, mode in ROSTERS:
            if mode == "RMUC7v7":
                continue
            controller = TopMatchBarController(make_owner(year, mode))
            # Returns before touching a painter, base data or legacy progress.
            controller._paint_progress(None, None, 1280, 10., 0, 0, 0, 720)
            self.assertIsNone(controller.last_progress_bounds)

    def test_topbar_and_tab_fit_each_format_at_four_resolutions(self):
        owner = make_owner()
        controller = TopMatchBarController(owner)
        board = Cs2ScoreboardRenderer()
        for year, mode in ROSTERS:
            owner.state.rules_season, owner.state.match_mode = year, mode
            for width, height in ((1280, 720), (1600, 900), (1920, 1080), (2560, 1440)):
                with self.subTest(year=year, mode=mode, size=(width, height)):
                    image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
                    image.fill(Qt.transparent)
                    painter = QPainter(image)
                    try:
                        controller.paint(painter, width, height, 10.)
                        self.assertEqual(controller._last_error, "")
                        layout = controller.last_layout
                        self.assertIsNotNone(layout)
                        self.assertAlmostEqual(layout.center.x + layout.center.width / 2, width / 2)
                        self.assertGreaterEqual(layout.bounds.x, 0)
                        self.assertLessEqual(layout.bounds.right, width)
                        frame = controller._snapshot_frame(controller.feed, 10., False)
                        board.paint(painter, width, height, QRectF(12, 58, 520, 380), frame,
                                    1., chinese=True, season=year, mode=mode, now=10.)
                        self.assertIsNotNone(board.last_layout)
                        bounds = board.last_layout.bounds
                        self.assertGreaterEqual(bounds.left(), 0)
                        self.assertLessEqual(bounds.right(), width)
                        self.assertGreaterEqual(bounds.top(), 0)
                        self.assertLessEqual(bounds.bottom(), height)
                    finally:
                        painter.end()


if __name__ == "__main__":
    unittest.main()
