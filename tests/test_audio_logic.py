"""Linux/macOS host tests. These test Python logic without Kivy or Apple frameworks."""
import ast
import hashlib
import os
import re
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / 'app' / 'main.py'
if not MAIN.exists():
    MAIN = ROOT / 'main.py'
TREE = ast.parse(MAIN.read_text(encoding='utf-8'))
NAMES = {'detected_audio_suffix', 'parse_lrc', 'NativeQueueSound', 'fmt'}
methods = {'_audio_path', '_native_sync_library', '_native_apply', '_native_request', 'seek', 'tick', 'flip_repeat', 'flip_shuffle', 'step_audio', 'play_audio', 'toggle_audio'}
module = ast.Module(body=[node for node in TREE.body if getattr(node, 'name', '') in NAMES], type_ignores=[])
app = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == 'AuraProIOSApp')
cls = ast.ClassDef(name='TestApp', bases=[], keywords=[], body=[n for n in app.body if getattr(n, 'name', '') in methods], decorator_list=[])
module.body.append(cls)
ns = dict(os=os, re=re, hashlib=hashlib, shutil=shutil, crumb=lambda *a: None, log_error=lambda *a: None, LRC=re.compile(r'\[(\d+):(\d+(?:[.:]\d+)?)\]'), GREEN=(0, 1, 0), MUTED=(.5, .5, .5))
exec(compile(ast.fix_missing_locations(module), str(MAIN), 'exec'), ns)


def state(path='', serial=0, position=0, duration=0, playing=False, seeking=False, error=''):
    return dict(ok=True, id=path, serial=serial, position=position, duration=duration, playing=playing, seeking=seeking, error=error)


class FakeNative:
    def __init__(self):
        self.snapshot = state()
        self.calls = []
        self.status = ''
        self.reply = None

    def request(self, action, **data):
        self.calls.append((action, data))
        if self.reply is not None:
            self.snapshot = self.reply
            self.reply = None
        return self.snapshot


class AudioLogic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = a = ns['TestApp']()
        a.native = FakeNative()
        a.songs = ['song1.mp3', 'song2.mp3']
        a.cur = -1
        a._native_path = None
        a._native_serial = -1
        a._native_playlist = None
        a._native_last_error = ''
        a._alias_cache = {}
        a.user_data_dir = self.tmp.name
        a.lock = threading.RLock()
        a.sound = None
        a.paused = False
        a.play_error = None
        a.repeat_on = a.shuffle_on = False
        a.lines, a.times, a.last_line = [], [], -1
        a.status = SimpleNamespace(text='')
        a.title_lbl = SimpleNamespace(text='')
        a.seekbar = SimpleNamespace(value=0, dragging=False)
        a.mini_line = SimpleNamespace(frac=0)
        a.t_cur = SimpleNamespace(text='')
        a.t_dur = SimpleNamespace(text='')
        a.b_rep = SimpleNamespace(color=[])
        a.b_shuf = SimpleNamespace(color=[])
        a.after_play = Mock()
        a.sync_ui = Mock()
        a.refresh = Mock()
        a.set_lyrics_text = Mock()
        a.sync_lyrics = Mock()
        a.info = lambda p: (p, 'Artist', '')

    def play_first(self):
        self.app.native.reply = state('song1.mp3', 1, 0, 120, True)
        self.app._native_request('play', id='song1.mp3')

    def test_native_track_change_after_background(self):
        self.play_first()
        self.app.native.reply = state('song2.mp3', 2, 15, 180, True)
        self.app._native_request('status')
        self.app.tick(0)
        self.assertEqual(self.app.cur, 1)
        self.assertEqual(self.app.after_play.call_count, 2)
        self.assertEqual(self.app.t_cur.text, '0:15')
        self.assertAlmostEqual(self.app.seekbar.value, 15/180)

    def test_repeat_same_track_serial(self):
        self.play_first()
        self.app.native.reply = state('song1.mp3', 2, 0, 120, True)
        self.app._native_request('status')
        self.assertEqual(self.app.cur, 0)
        self.assertEqual(self.app.after_play.call_count, 1)
        self.assertEqual(self.app.last_line, -2)

    def test_seek_fraction_maps_to_seconds(self):
        self.play_first()
        self.app.native.reply = state('song1.mp3', 1, 60, 120, True)
        self.app.seek(.5)
        self.assertEqual(self.app.native.calls[-1], ('seek', {'seconds': 60.0}))
        self.assertEqual(self.app.t_cur.text, '1:00')
        self.assertAlmostEqual(self.app.seekbar.value, .5)

    def test_seek_in_flight_does_not_snap_back(self):
        self.play_first()
        self.app.seekbar.value = .5
        self.app.native.reply = state('song1.mp3', 1, 3, 120, True, True)
        self.app.seek(.5)
        self.assertEqual(self.app.seekbar.value, .5)

    def test_paused_seek_updates_ui(self):
        self.play_first()
        self.app.native.reply = state('song1.mp3', 1, 60, 120, False)
        self.app.seek(.5)
        self.assertTrue(self.app.paused)
        self.assertEqual(self.app.t_cur.text, '1:00')
        self.app.sync_lyrics.assert_called_with(60)

    def test_stop_clears_state(self):
        self.play_first()
        self.app.native.reply = state(serial=2)
        self.app._native_request('stop')
        self.assertEqual(self.app.cur, -1)
        self.assertIsNone(self.app.sound)
        self.assertEqual(self.app.seekbar.value, 0)

    def test_repeat_and_shuffle_route_to_native(self):
        self.play_first()
        self.app.flip_repeat()
        self.app.flip_shuffle()
        self.assertEqual(self.app.native.calls[-2:], [('repeat', {'enabled': True}), ('shuffle', {'enabled': True})])

    def test_playlist_update_only_when_changed(self):
        self.app._audio_path = lambda p: p
        self.app._native_sync_library()
        self.app._native_sync_library()
        self.assertEqual(len(self.app.native.calls), 1)
        self.app.songs.append('song3.mp3')
        self.app._native_sync_library()
        self.assertEqual(len(self.app.native.calls), 2)
        self.assertEqual(len(self.app.native.calls[-1][1]['tracks']), 3)

    def test_mislabeled_mp4_keeps_original(self):
        p = Path(self.tmp.name) / 'track.mp3'
        data = b'\x00\x00\x00\x18ftypM4A ' + b'\x00' * 12
        p.write_bytes(data)
        alias = Path(self.app._audio_path(str(p)))
        self.assertEqual(alias.suffix, '.m4a')
        self.assertEqual(alias.read_bytes(), data)
        self.assertEqual(p.read_bytes(), data)
        self.assertEqual(self.app._audio_path(str(p)), str(alias))

    def test_lrc_offset(self):
        self.assertEqual(ns['parse_lrc']('[offset:+500]\n[00:01.00]Hi'), [(1.5, 'Hi')])

if __name__ == '__main__':
    unittest.main(verbosity=2)
