"""Versioned CS substitute avatars shared by the strip and Tab scoreboard."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QImage
from PySide6.QtWidgets import QApplication
from rm_client.top_match_bar import RobotCard,LifeState
from rm_client.ui.cs2_assets import Cs2Assets,AVATAR_IDS,SCOREBOARD_ADDON_IDS
from rm_client.ui.top_match_bar import TopMatchBarRenderer,TopMatchBarOptions
from rm_client.ui.cs2_scoreboard import Cs2ScoreboardRenderer

APP=QApplication.instance() or QApplication([])


class AvatarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.assets=Cs2Assets(ROOT/'assets/cs2_ui_pack')

    def test_fifteen_original_substitutes_have_exact_source_and_export_hashes(self):
        pack=ROOT/'assets/cs2_ui_pack';manifest=json.loads((pack/'manifest.json').read_text(encoding='utf8'))
        self.assertEqual(len(AVATAR_IDS),15)
        for i,key in enumerate(AVATAR_IDS,1):
            entry=manifest['assets'][key]
            self.assertEqual(entry['source'],f'panorama/images/avatars/avatar_sub_{i:02}_psd.vtex_c')
            self.assertEqual(hashlib.sha256((pack/entry['file']).read_bytes()).hexdigest(),entry['sha256'])
            self.assertEqual(len(entry['source_sha256']),64)
            self.assertEqual(self.assets.image(key).size().width(),184)
            self.assertIn(key,SCOREBOARD_ADDON_IDS)  # Old personal packs get missing new defaults.

    def test_assignment_is_stable_and_not_a_member_or_role_name_lookup(self):
        renderer=TopMatchBarRenderer(self.assets)
        for robot in (1,3,7,101,103,107):
            card=RobotCard(robot,'INF',LifeState.ALIVE)
            first,_=renderer._portrait(card,None)
            renamed,_=renderer._portrait(replace(card,label='重装'),None,chinese=True)
            self.assertEqual(first,renamed)
            self.assertEqual(self.assets.avatar(robot),self.assets.avatar(robot))
        self.assertNotEqual(self.assets.avatar(3),self.assets.avatar(103))

    def test_top_strip_and_scoreboard_use_the_same_default_image(self):
        strip=TopMatchBarRenderer(self.assets)
        with patch('rm_client.ui.cs2_scoreboard.local_cs2_assets',return_value=self.assets):
            board=Cs2ScoreboardRenderer()
        card=RobotCard(3,'INF-1',LifeState.ALIVE)
        self.assertEqual(strip._portrait(card,None),board.portraits._portrait(card,None))

    def test_supplied_custom_portrait_still_takes_precedence(self):
        supplied=QImage(180,180,QImage.Format_ARGB32_Premultiplied);supplied.fill(QColor('#9234be'))
        renderer=TopMatchBarRenderer(self.assets)
        image,gray=renderer._portrait(RobotCard(3,'INF'),supplied)
        self.assertEqual(image.pixelColor(70,70),QColor('#9234be'))
        self.assertNotEqual(image,gray)

    def test_local_assets_switch_and_missing_pack_preserve_original_fallback(self):
        card=RobotCard(3,'INF',LifeState.ALIVE)
        renderer=TopMatchBarRenderer(self.assets)
        default,_=renderer._portrait(card,None)
        fallback,_=renderer._portrait(card,None,native_defaults=False)
        self.assertNotEqual(default,fallback)
        self.assertEqual(TopMatchBarRenderer(Cs2Assets())._portrait(card,None)[0],fallback)

    def test_unknown_state_keeps_pattern_without_claiming_a_live_robot(self):
        renderer=TopMatchBarRenderer(self.assets);renderer._native=True
        card=RobotCard(3,'INF',LifeState.UNKNOWN)
        options=TopMatchBarOptions(local_assets=True)
        image=renderer._avatar_layer(card,options,None,2.)
        self.assertNotEqual(image,renderer._avatar_layer(replace(card,life=LifeState.DEAD),options,None,2.))
        pixel=image.pixelColor(30,30)
        self.assertGreater(max(pixel.red(),pixel.green(),pixel.blue())-min(pixel.red(),pixel.green(),pixel.blue()),20)
        self.assertEqual(card.life,LifeState.UNKNOWN)

    def test_warm_portraits_do_not_read_files_or_grow_by_frame(self):
        renderer=TopMatchBarRenderer(self.assets);card=RobotCard(3,'INF',LifeState.ALIVE)
        first=renderer._portrait(card,None)
        with patch.object(Path,'read_bytes',side_effect=AssertionError('paint performed file I/O')):
            for _ in range(100):self.assertEqual(renderer._portrait(card,None),first)
        self.assertEqual(len(renderer._portraits),1)


if __name__=='__main__':unittest.main()
