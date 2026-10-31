"""Copied Panorama source, reversible motion and existing event/audio owners.

Qt image tests are offline; audio voices are fake. No game/device is opened.
"""
from dataclasses import replace
import ast
import hashlib
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tests')]
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication
from rm_client.combat_events import CombatEvent
from rm_client.kill_fx import TriggerContext
from rm_client.model import RobotState, build_default_registry
from rm_client.ui.cs2_assets import Cs2Assets, CUE_GAINS
from rm_client.ui.cs2_kill_feedback import Cs2KillFeedback
from rm_client.ui.cs2_scoreboard import Cs2ScoreboardRenderer
from rm_client.ui.top_match_bar_controller import TopMatchBarController
import test_cs2_tab_scoreboard as board_fixture
from test_audio_replay_regressions import load_pool, FakeObject, FakeSignal, load_method

APP = QApplication.instance() or QApplication([])


def context(combo=1, now=10.):
    return TriggerContext('NORMAL', combo, 101, 'robot', 1., 0, (), now)


class SourceTests(unittest.TestCase):
    def test_snapshots_and_event_match_the_previously_copied_binary_hashes(self):
        root=ROOT/'assets/cs2_hud_source'
        provenance=json.loads((root/'provenance.json').read_text(encoding='utf8'))
        pack=json.loads((ROOT/'assets/cs2_ui_pack/manifest.json').read_text(encoding='utf8'))
        for name,entry in provenance['files'].items():
            self.assertEqual(hashlib.sha256((root/name).read_bytes()).hexdigest(),entry['sha256'])
            if entry['source'] in pack['style_hashes']:
                self.assertEqual(entry['compiled_sha256'],pack['style_hashes'][entry['source']])
        event=(root/'killcard_event.vsndevts').read_text(encoding='utf8')
        self.assertIn('UI.KillCard.1',event)
        self.assertIn('volume = 0.6',event)
        self.assertIn('pitch = 1.0',event)
        self.assertIn('block_matching_events = false',event)
        self.assertIn('"sounds/player/kill_doof_01.vsnd"',event)
        self.assertEqual(CUE_GAINS['kill'],.6)

    def test_source_extra_and_top_more_kill_materials_exist(self):
        root=ROOT/'assets/cs2_hud_source'
        self.assertIn('kill_extra.vsvg',(root/'hudhealthammocenter.xml').read_text(encoding='utf8'))
        css=(root/'hudhealthammocenter.css').read_text(encoding='utf8')
        self.assertIn('animation-duration: 0.7s',css)
        self.assertIn('transition-duration: 0.2s',css)
        self.assertIn('brightness: 6',css)
        top=(root/'hudteamcounter.css').read_text(encoding='utf8')
        self.assertIn('animation-duration: 0.3s',top)
        self.assertIn('.HTC__Avatar__MoreKills .HTC__kills__count',top)


class KillCardTests(unittest.TestCase):
    def test_sixth_kill_preserves_first_five_and_uses_extra(self):
        fan=Cs2KillFeedback(Cs2Assets(ROOT/'assets/cs2_ui_pack'))
        for i in range(1,6):fan.trigger(context(i,10+i),10+i)
        first=tuple(fan.cards);poses=fan.poses(16.)
        fan.trigger(context(6,16.),16.)
        self.assertEqual(tuple(fan.cards),first)
        self.assertEqual(fan.poses(16.),poses)
        self.assertEqual(fan.extra.combo,6)
        self.assertFalse(fan._art[('kill_extra','')].isNull())
        for i in range(7,100):fan.trigger(context(i,10+i),10+i)
        self.assertEqual(tuple(fan.cards),first)
        self.assertEqual(fan.extra.combo,99)
        self.assertEqual(len(fan._art),16)

    def test_reset_and_cold_attach_do_not_manufacture_missing_cards(self):
        fan=Cs2KillFeedback(Cs2Assets())
        fan.trigger(context(9),10)
        self.assertEqual(len(fan.cards),1)
        self.assertIsNone(fan.extra)
        for i in range(10,16):fan.trigger(context(i,11+i),11+i)
        self.assertIsNotNone(fan.extra)
        fan.trigger(context(1,30),30)
        self.assertEqual(len(fan.cards),1)
        self.assertIsNone(fan.extra)
        fan.clear();self.assertIsNone(fan._latest)

    def test_rapid_kill_poses_depend_on_time_not_paint_frequency(self):
        def run(hz):
            fan=Cs2KillFeedback(Cs2Assets());fan.trigger(context(),10.)
            for t in (10.07,10.14,10.21):
                for n in range(int(.07*hz)):fan.poses(t+n/hz)
                old=fan.poses(t)
                fan.trigger(context(len(fan.cards)+1,t),t)
                self.assertEqual(fan.poses(t)[:-1],old)
            return fan.poses(10.3)
        self.assertEqual(run(30),run(144))

    def test_art_is_warm_and_parent_opacity_survives_flash(self):
        fan=Cs2KillFeedback(Cs2Assets(ROOT/'assets/cs2_ui_pack'));fan.trigger(context(),10.)
        def render(opacity):
            image=QImage(300,360,QImage.Format_ARGB32_Premultiplied);image.fill(Qt.transparent)
            p=QPainter(image);p.setOpacity(opacity);transform=p.transform()
            with patch.object(fan.assets,'image',side_effect=AssertionError('paint fetched/rebuilt art')):
                fan.draw(p,QPointF(150,180),10.5,1.)
            self.assertEqual(p.opacity(),opacity);self.assertEqual(p.transform(),transform)
            p.end();return image
        full,half=render(1.),render(.5)
        self.assertNotEqual(full,half)
        self.assertEqual(len(fan._art),16)

    def test_latest_extra_kill_restarts_lifetime(self):
        fan=Cs2KillFeedback(Cs2Assets())
        for i in range(1,7):fan.trigger(context(i,10+i),10+i)
        image=QImage(300,360,QImage.Format_ARGB32_Premultiplied);image.fill(Qt.transparent)
        p=QPainter(image);fan.draw(p,QPointF(150,180),20.9,1.);p.end()
        self.assertTrue(any(image.pixelColor(x,y).alpha() for x in range(100,200) for y in range(100,250)))


class ReversalTests(unittest.TestCase):
    image=board_fixture.ScoreboardTests.image
    draw=board_fixture.ScoreboardTests.draw

    def test_sort_reversal_samples_the_in_between_time_not_last_frame(self):
        renderer=Cs2ScoreboardRenderer();data=board_fixture.frame()
        a,b,*rest=data.left.cards
        data=replace(data,left=replace(data.left,cards=(replace(a,kills=1),replace(b,kills=4),*rest)))
        self.draw(renderer,data=data,now=10.)
        renderer.sort_key='kills';self.draw(renderer,data=data,now=11.)
        self.draw(renderer,data=data,now=11.04)
        stale=dict(renderer._row_positions)
        expected=renderer._positions_at(11.1)
        self.assertNotEqual(expected[a.robot_id],stale[a.robot_id])
        renderer.sort_key='damage';self.draw(renderer,data=data,now=11.1)
        self.assertEqual(renderer._row_positions,expected)
        self.draw(renderer,data=data,now=11.36)
        self.assertIsNone(renderer._sort_transition)

    def test_life_reversal_starts_at_current_wash(self):
        renderer=Cs2ScoreboardRenderer();data=board_fixture.frame();a=data.left.cards[0]
        self.draw(renderer,data=data,now=10.)
        dead=replace(data,left=replace(data.left,cards=(replace(a,life=type(a.life).DEAD,health=0),*data.left.cards[1:])))
        self.draw(renderer,data=dead,now=11.)
        expected=renderer._dead_amount(a.robot_id,type(a.life).DEAD,11.1)
        self.draw(renderer,data=data,now=11.1)
        self.assertEqual(renderer._changes[a.robot_id][1],expected)
        self.assertAlmostEqual(renderer._dead_amount(a.robot_id,a.life,11.1),expected)
        self.draw(renderer,data=data,now=11.36)
        self.assertFalse(renderer._changes)


class EventTests(unittest.TestCase):
    def setUp(self):
        self.state=RobotState(robot_id=3,alliance_color='Red')
        self.registry=build_default_registry()
        self.owner=NS(state=self.state,registry=self.registry,backend=NS(
            scenario_key='OfficialEvent',referee=NS(profile_id='rm2026-v1.3.1',year=2026),
            mqtt=NS(host='127.0.0.1',port=3333,receive_generation=1,disconnected_at=0.,connected=True)))
        self.controller=TopMatchBarController(self.owner)
        self.controller.observe_referee('GameStatus',{'current_round':1,'current_stage':4,
            '__present__':frozenset({1,5})},10.)
        self.event=CombatEvent('elimination','referee',True,10.1,victim_id=103,killer_id=3)

    def test_confirmed_attribution_updates_same_feed_once(self):
        self.assertTrue(self.controller.record_combat_event(self.event,now=10.1))
        self.assertFalse(self.controller.record_combat_event(self.event,now=10.2))
        snapshot=self.controller.scoreboard_snapshot(10.2)
        self.assertEqual(next(c.kills for c in snapshot.left.cards if c.robot_id==3),1)
        self.assertEqual(self.state.referee_kill_count,0)  # No gameplay counter write.

    def test_unknown_stale_preview_and_vision_cannot_create_frags(self):
        for e in (replace(self.event,source='vision'),replace(self.event,source='preview'),
                  replace(self.event,source='referee_health',killer_id=0),
                  replace(self.event,confirmed=False),replace(self.event,killer_id=0),
                  replace(self.event,killer_id=1,victim_id=3),replace(self.event,timestamp=1.)):
            self.assertFalse(self.controller.record_combat_event(e,now=10.2))
        self.assertFalse(self.controller.feed._kills)

    def test_source_reconnect_retires_old_frag_counts_and_stage(self):
        self.controller.record_combat_event(self.event,now=10.1)
        self.owner.backend.mqtt.receive_generation+=1
        self.assertFalse(self.controller.record_combat_event(self.event,now=10.2))
        self.assertFalse(self.controller.feed._kills)

    def test_actual_window_dispatch_feeds_topbar_even_with_kill_effect_disabled(self):
        method=load_method('rm_client/ui/polar/mixins/video_backend_mixin.py','accept_combat_event',
                           {'time':NS(perf_counter=lambda:10.1)})
        self.registry.get('EliminationFX').enabled=False
        self.registry.get('MatchChat').enabled=False
        owner=NS(state=self.state,registry=self.registry,top_match_bar=self.controller,
                 setting_mode=lambda module,name,default:default)
        method(owner,self.event)
        self.assertEqual(self.controller.feed._kills[3],1)


class Voice(FakeObject):
    class Status:
        Ready='Ready';Loading='Loading';Error='Error'
    cold=False
    def __init__(self,*args):
        self.statusChanged=FakeSignal();self._status=self.Status.Loading if self.cold else self.Status.Ready
        self.playing=False;self.plays=0
    def setAudioDevice(self,_):pass
    def setSource(self,_):pass
    def status(self):return self._status
    def setVolume(self,v):self.volume=v
    def isPlaying(self):return self.playing
    def stop(self):self.playing=False
    def play(self):self.playing=True;self.plays+=1


class AudioTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'kill.wav').write_bytes(b'offline fake PCM path')
        self.clock=10.;Voice.cold=False
        base=load_pool();base.play.__globals__['QSoundEffect']=Voice
        source=ROOT/'rm_client/cs2_audio.py';tree=ast.parse(source.read_text(encoding='utf8'))
        node=next(x for x in tree.body if isinstance(x,ast.ClassDef))
        ns={'ReliableAudioPool':base,'QSoundEffect':Voice,'time':NS(perf_counter=lambda:self.clock)}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),str(source),'exec'),ns)
        self.pool=ns['Cs2CuePool'](self.root)

    def test_five_quick_kills_use_distinct_voices_without_cutting_previous(self):
        for _ in range(5):self.assertTrue(self.pool.play('kill.wav',33.))
        voices=self.pool._effects['kill.wav']
        self.assertEqual(len(voices),5)
        self.assertEqual([v.plays for v in voices],[1]*5)
        self.assertTrue(all(v.isPlaying() and v.volume==.33 for v in voices))

    def test_cold_load_plays_only_latest_request_while_fresh(self):
        Voice.cold=True
        self.pool.play('kill.wav',20.);self.clock+=.05;self.pool.play('kill.wav',33.)
        self.assertEqual(self.pool._pending['kill.wav'],[33.])
        voice=self.pool._effects['kill.wav'][0];self.clock+=.05
        self.pool._on_status('kill.wav',voice,Voice.Status.Ready)
        self.assertEqual(voice.plays,1);self.assertEqual(voice.volume,.33)

    def test_stale_cold_ready_or_decode_error_does_not_replay_late_audio(self):
        Voice.cold=True
        for status in (Voice.Status.Ready,Voice.Status.Error):
            self.pool.play('kill.wav',33.);self.clock+=.3
            self.pool._on_status('kill.wav',self.pool._effects['kill.wav'][0],status)
            self.assertFalse(self.pool._pending['kill.wav'])
        self.assertTrue(all(v.plays==0 for v in self.pool._effects['kill.wav']))
        self.assertFalse(self.pool._fallback)

    def test_stop_discards_loading_requests_and_their_deadlines(self):
        Voice.cold=True;self.pool.play('kill.wav',33.);self.pool.stop()
        self.assertFalse(self.pool._pending);self.assertFalse(self.pool._queued_at)


if __name__=='__main__':unittest.main()
