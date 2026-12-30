import io
import os
import re
import base64
import json
import math
import time
import zlib
import random
import shutil
import colorsys
import sys

# Set Kivy's metrics overrides BEFORE importing Kivy. On iOS, Kivy's default
# DPI detection imports the native `ios` module (PyObjus), which may be broken
# in some packaged builds. This keeps dp()/sp() from triggering that import.
if sys.platform == "ios":
    os.environ.setdefault("KIVY_METRICS_DENSITY", "3")
    os.environ.setdefault("KIVY_DPI", "480")
import threading
import urllib.parse
import urllib.request
import urllib.error
import hashlib
from bisect import bisect_right

from kivy.app import App
from kivy.base import ExceptionHandler, ExceptionManager
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window, WindowBase

# Keep Kivy's keyboard-height helper from importing the optional legacy `ios`
# module during touch dispatch. Native AVFoundation/MediaPlayer support is loaded
# separately by IOSMediaBridge below. Trade-off: Kivy cannot resize for the native
# keyboard height while this compatibility workaround is enabled.
if sys.platform == "ios":
    WindowBase._get_ios_kheight = lambda self: 0
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle, Triangle
from kivy.metrics import dp, sp
from kivy.properties import ListProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image as KImage
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager, SlideTransition
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup, platform as KIVY_PLATFORM


def hexc(h):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)) + (1,)


BG, ELEV, CARD = hexc("#000000"), hexc("#1c1c1e"), hexc("#2c2c2e")
WHITE, MUTED, GREEN = (1, 1, 1, 1), hexc("#8e8e93"), hexc("#fa2d48")  # GREEN is now the iOS accent
CLEAR = (0, 0, 0, 0)
EXTS = ("*.mp3", "*.ogg", "*.wav", "*.flac", "*.m4a", "*.aac", "*.opus", "*.mp4", "*.aiff", "*.aif", "*.caf", "*.m4b", "*.mp2")
IMG_EXTS = ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp", "*.gif")

# ---- native iOS media features ----
# Enable these only in the iOS app. IOSMediaBridge handles missing PyObjus or
# framework support without preventing the rest of Aura Pro from starting.
IS_IOS = (sys.platform == "ios" or KIVY_PLATFORM == "ios")
NATIVE_AUDIO_SESSION = IS_IOS     # AVAudioSession playback category / background audio
NATIVE_NOW_PLAYING = IS_IOS      # Lock Screen and Control Center metadata
NATIVE_REMOTE_COMMANDS = IS_IOS  # Lock Screen play, pause, next and previous
ENABLE_FONT_PATCH = False       # bundled-font fallback for CJK/Arabic etc.

_ERR_LOGGED = [0]


def log_error(tb):
    """Append to Documents/aura_error.txt (max 20 entries) so errors are visible, never fatal."""
    if _ERR_LOGGED[0] >= 20:
        return
    _ERR_LOGGED[0] += 1
    print(tb)
    for d in (os.path.join(os.path.expanduser("~"), "Documents"), os.getcwd()):
        try:
            if os.path.isdir(d):
                with open(os.path.join(d, "aura_error.txt"), "a", encoding="utf-8") as f:
                    f.write(time.strftime("%H:%M:%S ") + tb + "\n")
                return
        except Exception:
            continue


_CRUMB_FIRST = [True]


def crumb(msg):
    """Writes Documents/aura_boot.txt line by line (fsync). After a crash, the LAST line shows where it died."""
    try:
        d = os.path.join(os.path.expanduser("~"), "Documents")
        if not os.path.isdir(d):
            d = os.getcwd()
        mode = "w" if _CRUMB_FIRST[0] else "a"
        _CRUMB_FIRST[0] = False
        with open(os.path.join(d, "aura_boot.txt"), mode, encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        pass


def fix_ios_metrics():
    """On iOS, Kivy's dp()/sp() do `import ios`, which loads pyobjus. If pyobjus is broken in the
    build (PyInit_pyobjus missing) every dp() call raises and the app dies. Here we hand Kivy the
    screen scale ourselves through its own env overrides, so dp()/sp() never touch pyobjus."""
    try:
        from kivy.utils import platform
        if platform != "ios":
            return
        if os.environ.get("KIVY_METRICS_DENSITY") and os.environ.get("KIVY_DPI"):
            return
        try:
            import ios  # noqa: F401
            return  # pyobjus works in this build: let Kivy do it
        except Exception:
            pass
        density = 3.0  # iPhone 13 and most modern iPhones
        try:
            m = float(min(Window.width, Window.height))
            if m <= 450:
                density = 1.0          # window already reported in points
            elif 320 <= m / 3.0 <= 440:
                density = 3.0
            elif 320 <= m / 2.0 <= 1100:
                density = 2.0
        except Exception:
            pass
        os.environ.setdefault("KIVY_METRICS_DENSITY", str(density))
        os.environ.setdefault("KIVY_DPI", str(int(160 * density)))
        crumb("metrics: pyobjus unusable, forced density %s" % density)
    except Exception:
        pass


fix_ios_metrics()


class SafeHandler(ExceptionHandler):
    """Keeps the app alive when a callback raises instead of closing it."""

    def handle_exception(self, inst):
        if isinstance(inst, (KeyboardInterrupt, SystemExit)):
            return ExceptionManager.RAISE
        import traceback
        log_error("".join(traceback.format_exception(type(inst), inst, inst.__traceback__)))
        return ExceptionManager.PASS


def art_color(name):
    h = (zlib.crc32(name.encode("utf-8")) % 360) / 360.0
    r, g, b = colorsys.hsv_to_rgb(h, 0.55, 0.60)
    return [r, g, b, 1]


LOGO_B64 = (
    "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"
)
_LOGO = {}
_TEX = {}


def logo_tex():
    if "t" not in _LOGO:
        _LOGO["t"] = CoreImage(io.BytesIO(base64.b64decode("".join(LOGO_B64))), ext="png").texture
    return _LOGO["t"]


def tex_of(path):
    if not path:
        return None
    if path not in _TEX:
        try:
            _TEX[path] = CoreImage(path).texture
        except Exception:
            _TEX[path] = None
    return _TEX[path]


def crop_coords(tex):
    w, h = tex.size
    cu0, cu1, cv0, cv1 = 0.0, 1.0, 0.0, 1.0
    if w and h:
        if w > h:
            cu0 = (1 - h / float(w)) / 2
            cu1 = 1 - cu0
        elif h > w:
            cv0 = (1 - w / float(h)) / 2
            cv1 = 1 - cv0
    b = tex.tex_coords
    out = []
    for i in range(0, 8, 2):
        out += [cu0 + b[i] * (cu1 - cu0), cv0 + b[i + 1] * (cv1 - cv0)]
    return out


# ---------- lyrics (.lrc synced or .txt plain, next to the song) ----------
LRC = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")


def parse_lrc(text):
    out = []
    for line in text.splitlines():
        stamps = LRC.findall(line)
        if not stamps:
            continue
        lyric = LRC.sub("", line).strip()
        for m, s in stamps:
            out.append((int(m) * 60 + float(s.replace(":", ".")), lyric))
    offset = re.search(r"\[offset:\s*([+-]?\d+)\s*\]", text, re.I)
    if offset:
        shift = int(offset.group(1)) / 1000.0
        out = [(max(0.0, t + shift), line) for t, line in out]
    out.sort(key=lambda x: x[0])
    return out


def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", "replace")
    for enc in ("utf-8-sig", "gb18030", "shift_jis", "euc-kr", "big5", "cp1251", "cp1252"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def fmt(sec):
    sec = int(max(0, sec))
    return "%d:%02d" % (sec // 60, sec % 60)


# ---------- iOS-safe font lookup ----------
MULTILANG = ENABLE_FONT_PATCH

try:
    if not MULTILANG:
        raise RuntimeError("font patch off")
    try:
        _HERE = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        _HERE = os.getcwd()
    # iOS does not allow loading its system font files; only fonts you bundle next to
    # this script (e.g. aura_font.ttf) are used for CJK/Arabic/etc.
    _FONT_DIRS = [_HERE]
    _SCRIPTS = [
        ("cjk", [(0x1100, 0x11FF), (0x2E80, 0xA4CF), (0xAC00, 0xD7FF), (0xF900, 0xFAFF),
                 (0xFE30, 0xFE4F), (0xFF00, 0xFFEF), (0x20000, 0x2FA1F)],
         ["pingfang", "hiraginosans", "applesdgothicneo", "notosanscjk", "notosanssc",
          "notosansjp", "notosanskr", "notosanstc", "sourcehansans"]),
        ("arabic", [(0x600, 0x6FF), (0x750, 0x77F), (0x8A0, 0x8FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)],
         ["geess", "damascus", "geeza", "baghdad", "albayann", "notonaskharabic", "notosansarabic"]),
        ("hebrew", [(0x590, 0x5FF)], ["corsivahebrew", "arialhebrew", "notosanshebrew"]),
        ("armenian", [(0x530, 0x58F)], ["notosansarmenian", "mshtakan"]),
        ("devanagari", [(0x900, 0x97F)], ["kohinoor", "devanagari", "notosansdevanagari"]),
        ("bengali", [(0x980, 0x9FF)], ["bangla", "notosansbengali"]),
        ("gurmukhi", [(0xA00, 0xA7F)], ["gurmukhi", "notosansgurmukhi"]),
        ("gujarati", [(0xA80, 0xAFF)], ["gujarati", "notosansgujarati"]),
        ("tamil", [(0xB80, 0xBFF)], ["tamil", "notosanstamil"]),
        ("telugu", [(0xC00, 0xC7F)], ["telugu", "notosanstelugu"]),
        ("kannada", [(0xC80, 0xCFF)], ["kannada", "notosanskannada"]),
        ("malayalam", [(0xD00, 0xD7F)], ["malayalam", "notosansmalayalam"]),
        ("sinhala", [(0xD80, 0xDFF)], ["sinhala", "notosanssinhala"]),
        ("thai", [(0xE00, 0xE7F)], ["thonburi", "sukhothai", "notosansthai"]),
        ("lao", [(0xE80, 0xEFF)], ["lao", "notosanslao"]),
        ("myanmar", [(0x1000, 0x109F)], ["myanmar", "notosansmyanmar"]),
        ("georgian", [(0x10A0, 0x10FF)], ["georgian", "notosansgeorgian"]),
        ("ethiopic", [(0x1200, 0x139F)], ["kefa", "notosansethiopic"]),
        ("khmer", [(0x1780, 0x17FF)], ["khmer", "notosanskhmer"]),
    ]
    _BAD = ("bold", "italic", "thin", "light", "black", "condensed", "medium", "semibold")
    _FONTS = {}
    _FONT_FILES = []
    _FONT_MANAGED = set()
    _FONT_DEFAULT = getattr(Label.font_name, "defaultvalue", "Roboto")
    _FONT_CACHE = {}

    def _font_files():
        if not _FONT_FILES:
            for d in _FONT_DIRS:
                try:
                    for f in sorted(os.listdir(d)):
                        if f.lower().endswith((".ttf", ".otf", ".ttc")):
                            _FONT_FILES.append(os.path.join(d, f))
                except Exception:
                    pass
            _FONT_FILES.append("")
        return _FONT_FILES

    def _font_ok(path):
        try:
            from kivy.core.text import Label as CoreLabel
            lab = CoreLabel(text="A", font_name=path, font_size=14)
            lab.refresh()
            return True
        except Exception:
            return False

    def _script_font(name, pats):
        if name in _FONTS:
            return _FONTS[name]
        found = None
        files = _font_files()
        cands = []
        for f in files:
            if f and os.path.basename(f).lower().startswith(("aura_font", "font.")):
                cands.append(f)
        for pat in pats:
            hits = []
            for f in files:
                if not f:
                    continue
                n = re.sub(r"[^a-z0-9]", "", os.path.basename(f).lower())
                if pat in n and not any(b in n for b in _BAD):
                    hits.append((f.lower().endswith(".ttc"), len(n), f))
            hits.sort()
            cands += [h[2] for h in hits]
        for f in cands:
            if _font_ok(f):
                found = f
                break
        _FONTS[name] = found
        return found

    def font_for(text):
        if not text or not MULTILANG:
            return None
        if text in _FONT_CACHE:
            return _FONT_CACHE[text]
        res = None
        for ch in text:
            o = ord(ch)
            if o < 0x530 or 0x1E00 <= o < 0x2C00 or 0x1F000 <= o < 0x20000:
                continue
            if 0x1DC0 <= o < 0x1E00:
                continue
            for name, ranges, pats in _SCRIPTS:
                if any(a <= o <= b for a, b in ranges):
                    res = _script_font(name, pats)
                    break
            else:
                res = _script_font("cjk", _SCRIPTS[0][2])
            if res:
                _FONT_MANAGED.add(res)
                break
        if len(_FONT_CACHE) > 400:
            _FONT_CACHE.clear()
        _FONT_CACHE[text] = res
        return res

    _orig_texture_update = Label.texture_update

    def _texture_update(self, *a):
        try:
            cur = self.font_name
            if cur == _FONT_DEFAULT or cur in _FONT_MANAGED:
                want = font_for(self.text) or _FONT_DEFAULT
                if want != cur:
                    self.font_name = want
        except Exception:
            pass
        return _orig_texture_update(self, *a)

    _texture_update.__name__ = "texture_update"
    _texture_update.__qualname__ = "Label.texture_update"
    Label.texture_update = _texture_update

    def multilang_input(ti):
        def upd(w, v):
            try:
                cur = w.font_name
                if cur == _FONT_DEFAULT or cur in _FONT_MANAGED:
                    want = font_for(v) or _FONT_DEFAULT
                    if want != cur:
                        w.font_name = want
            except Exception:
                pass
        ti.bind(text=upd)
        upd(ti, ti.text)
        return ti
except Exception:
    def font_for(text):
        return None

    def multilang_input(ti):
        return ti


# ---------- automatic lyrics (LRCLIB: free, synced, no account) ----------
_JUNK = re.compile(
    r"[\(\[\{][^\)\]\}]*[\)\]\}]|[\u3010\uff08\u300c\u300e\u300a\u3008][^\u3011\uff09\u300d\u300f\u300b\u3009]*[\u3011\uff09\u300d\u300f\u300b\u3009]|\b(official|lyrics?|video|audio|hd|hq|4k|slowed|reverb|sped up|nightcore)\b.*$",
    re.I,
)


def clean_name(t):
    t = _JUNK.sub(" ", t or "")
    t = re.sub(r"\s+-\s+topic$", "", t.strip(), flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" -_|")
    return t


def _http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "AuraPro-iOS/1.0 (Bytestorm music player)"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def find_lyrics(title, artist, duration):
    t = clean_name(title) or (title or "").strip()
    a = clean_name(artist)
    if not t:
        return None
    if a.lower() in ("unknown artist", "unknown", ""):
        a = ""
    base = "https://lrclib.net/api/"

    def pick(items):
        best, score = None, None
        for it in items or []:
            if not isinstance(it, dict) or it.get("instrumental"):
                continue
            has = 0 if it.get("syncedLyrics") else (1 if it.get("plainLyrics") else 2)
            if has == 2:
                continue
            diff = abs((it.get("duration") or 0) - duration) if duration else 0
            if duration and diff > 8:
                continue
            key = (has, diff)
            if score is None or key < score:
                best, score = it, key
        return best

    tries = []
    if a and duration:
        tries.append(lambda: [_http_json(base + "get?" + urllib.parse.urlencode(
            {"artist_name": a, "track_name": t, "duration": int(duration)}))])
    if a:
        tries.append(lambda: _http_json(base + "search?" + urllib.parse.urlencode(
            {"artist_name": a, "track_name": t})))
    tries.append(lambda: _http_json(base + "search?" + urllib.parse.urlencode(
        {"q": (a + " " + t).strip()})))
    if a:
        tries.append(lambda: _http_json(base + "search?" + urllib.parse.urlencode({"q": t})))
    last_err = None
    for fn in tries:
        try:
            res = fn()
        except Exception as e:
            last_err = e
            continue
        hit = pick(res if isinstance(res, list) else [res])
        if hit:
            if hit.get("syncedLyrics"):
                return "lrc", hit["syncedLyrics"]
            return "txt", hit["plainLyrics"]
    if last_err is not None and not isinstance(last_err, urllib.error.HTTPError):
        raise last_err
    return None


# ---------- iOS Audio Session + Lock Screen / Control Center (pyobjus) ----------
class IOSMediaBridge:
    """Optional native iOS features. Every call is guarded; if a previous launch died
    while initialising them (hard native crash), they switch themselves off next time."""

    def __init__(self, on_command=None, marker=""):
        self.on_command = on_command
        self.available = False
        self.session_ok = False
        self.status = "iOS media: starting"
        self._handlers = []
        self._marker = marker
        self._native_allowed = False
        self._session = None
        self._info_center = None
        self._cmd_center = None
        self._NSNumber = None
        self._NSMutableDictionary = None
        if not IS_IOS:
            self.status = "iOS media: available on iOS only"
            return
        if not (NATIVE_AUDIO_SESSION or NATIVE_NOW_PLAYING or NATIVE_REMOTE_COMMANDS):
            self.status = "iOS media: native features off"
            return
        if marker and os.path.exists(marker):
            self.status = "iOS media: off after an earlier crash (delete .native_media_trying to retry)"
            return
        try:
            if marker:
                open(marker, "w").close()
        except Exception:
            pass
        try:
            self._native_allowed = True
            self._init_native()
        except Exception as e:
            self.status = "iOS media fallback: " + str(e).replace("\n", " ")[:110]
        try:
            if marker and os.path.exists(marker):
                os.remove(marker)
        except Exception:
            pass

    def _init_native(self):
        from pyobjus import autoclass
        from pyobjus.dylib_manager import load_framework

        if NATIVE_AUDIO_SESSION:
            load_framework("/System/Library/Frameworks/AVFoundation.framework")
        if NATIVE_NOW_PLAYING or NATIVE_REMOTE_COMMANDS:
            load_framework("/System/Library/Frameworks/MediaPlayer.framework")

        parts = []
        if NATIVE_AUDIO_SESSION:
            self.activate_session()
            parts.append("background audio" if self.session_ok else "audio session unavailable")
        if NATIVE_NOW_PLAYING:
            self._info_center = autoclass("MPNowPlayingInfoCenter").defaultCenter()
            self._NSNumber = autoclass("NSNumber")
            self._NSMutableDictionary = autoclass("NSMutableDictionary")
            self.available = True
            parts.append("Lock Screen metadata")
        if NATIVE_REMOTE_COMMANDS:
            self._cmd_center = autoclass("MPRemoteCommandCenter").sharedCommandCenter()
            registered = self._bind_remote_commands()
            parts.append("Lock Screen controls" if registered else "Lock Screen controls unavailable")
        self.status = "iOS media: " + (", ".join(parts) if parts else "ready")

    def activate_session(self):
        if not NATIVE_AUDIO_SESSION or not self._native_allowed:
            return False
        try:
            from pyobjus import autoclass
            session = autoclass("AVAudioSession").sharedInstance()
            from pyobjus import objc_str
            category_ok = session.setCategory_error_(objc_str("AVAudioSessionCategoryPlayback"), None)
            active_ok = session.setActive_error_(True, None) if category_ok else False
            self.session_ok = bool(category_ok and active_ok)
            self._session = session if self.session_ok else None
        except Exception:
            self.session_ok = False
        return self.session_ok

    def _bind_remote_commands(self):
        if not self.on_command or self._cmd_center is None:
            return False
        try:
            from pyobjus import ObjCBlock
        except Exception as e:
            self.status = "iOS media: remote command bridge unavailable (" + str(e)[:70] + ")"
            return False

        registered = 0

        def reg(cmd, action_name):
            nonlocal registered
            try:
                def handler(event):
                    # on_command() schedules the actual player operation on Kivy's
                    # main thread, so the Objective-C callback never touches widgets.
                    self.on_command(action_name)
                    return 0  # MPRemoteCommandHandlerStatusSuccess

                block = ObjCBlock(handler, "q@")
                cmd.setEnabled_(True)
                cmd.addTargetWithHandler_(block)
                self._handlers.append(block)  # Keep the block alive for iOS.
                registered += 1
            except Exception as e:
                self.status = "iOS media: could not register " + action_name.lower() + " (" + str(e)[:55] + ")"

        reg(self._cmd_center.playCommand(), "PLAY")
        reg(self._cmd_center.pauseCommand(), "PAUSE")
        reg(self._cmd_center.togglePlayPauseCommand(), "TOGGLE")
        reg(self._cmd_center.nextTrackCommand(), "NEXT")
        reg(self._cmd_center.previousTrackCommand(), "PREV")
        return registered == 5

    def update_now_playing(self, title, artist, pos, length, playing, cover_path=""):
        if not self.available:
            return
        try:
            info = self._NSMutableDictionary.alloc().init()
            num = self._NSNumber.numberWithDouble_
            from pyobjus import objc_str
            info.setObject_forKey_(objc_str(title or "Aura Pro"), objc_str("title"))
            info.setObject_forKey_(objc_str(artist or "Unknown artist"), objc_str("artist"))
            info.setObject_forKey_(num(max(0.0, float(length or 0.0))), objc_str("playbackDuration"))
            info.setObject_forKey_(num(max(0.0, float(pos or 0.0))), objc_str("MPNowPlayingInfoPropertyElapsedPlaybackTime"))
            info.setObject_forKey_(num(1.0 if playing else 0.0), objc_str("MPNowPlayingInfoPropertyPlaybackRate"))
            self._info_center.setNowPlayingInfo_(info)
        except Exception as e:
            log_error("Fallback Now Playing: " + str(e))

    def clear_now_playing(self):
        if not self.available:
            return
        try:
            self._info_center.setNowPlayingInfo_(None)
        except Exception:
            pass


# ---------- Native queue bridge (compiled AuraNativePlayer.m on iOS) ----------
class NativeQueueClient:
    """The native player owns the queue and remote commands even when Kivy sleeps.
    Only JSON requests cross the Objective-C runtime bridge; no Python callbacks.
    """

    def __init__(self):
        import ctypes as C
        self.C = C
        try:
            self.objc = C.CDLL(None)
            self.objc.objc_getClass
        except (AttributeError, OSError):
            self.objc = C.CDLL("/usr/lib/libobjc.A.dylib")
        ptr = C.c_void_p
        self.objc.objc_getClass.argtypes = [C.c_char_p]
        self.objc.objc_getClass.restype = ptr
        self.objc.sel_registerName.argtypes = [C.c_char_p]
        self.objc.sel_registerName.restype = ptr
        # Fixed prototypes are important on arm64; never call objc_msgSend as variadic.
        address = C.cast(self.objc.objc_msgSend, ptr).value
        self.msg0 = C.CFUNCTYPE(ptr, ptr, ptr)(address)
        self.msg_obj = C.CFUNCTYPE(ptr, ptr, ptr, ptr)(address)
        self.msg_string = C.CFUNCTYPE(ptr, ptr, ptr, C.c_char_p)(address)
        self.msg_utf8 = C.CFUNCTYPE(C.c_char_p, ptr, ptr)(address)
        self.cls = self.objc.objc_getClass(b"AuraNativePlayer")
        self.nsstring = self.objc.objc_getClass(b"NSString")
        self.pool_class = self.objc.objc_getClass(b"NSAutoreleasePool")
        if not self.cls or not self.nsstring or not self.pool_class:
            raise RuntimeError("AuraNativePlayer.m is not linked into this IPA")
        self._selectors = {}
        self.status = "iOS: native audio queue + Lock Screen"
        self.available = True
        self.session_ok = True  # session activated by the native player when playback starts
        self.snapshot = {}
        response = self.request("status")
        if not response.get("ok"):
            raise RuntimeError(response.get("error") or "Native player did not initialise")

    def selector(self, name):
        if name not in self._selectors:
            self._selectors[name] = self.objc.sel_registerName(name.encode("ascii"))
        return self._selectors[name]

    def request(self, action, **data):
        # Kivy calls this on its UI thread. Native operations are serialized on iOS main.
        pool = self.msg0(self.pool_class, self.selector("new"))
        try:
            payload = json.dumps(dict(data, action=action), ensure_ascii=False).encode("utf-8")
            arg = self.msg_string(self.nsstring, self.selector("stringWithUTF8String:"), payload)
            reply = self.msg_obj(self.cls, self.selector("requestJSON:"), arg)
            raw = self.msg_utf8(reply, self.selector("UTF8String")) if reply else None
            if not raw:
                raise RuntimeError("No reply from native audio player")
            state = json.loads(raw.decode("utf-8"))
            if not isinstance(state, dict):
                raise RuntimeError("Invalid native audio response")
            if "id" in state:
                self.snapshot = state
            return state
        finally:
            if pool:
                # drain returns void; give it a correct ABI signature.
                self.C.CFUNCTYPE(None, self.C.c_void_p, self.C.c_void_p)(
                    self.C.cast(self.objc.objc_msgSend, self.C.c_void_p).value
                )(pool, self.selector("drain"))

    # Compatibility with existing UI. Native code owns session and Now Playing.
    def activate_session(self):
        return True

    def clear_now_playing(self):
        pass

    def update_now_playing(self, *args):
        pass


class NativeQueuePyObjus(NativeQueueClient):
    """Alternate transport if this Python build does not expose ctypes/libffi."""

    def __init__(self):
        from pyobjus import autoclass, objc_str
        self.cls = autoclass("AuraNativePlayer")
        self.objc_str = objc_str
        self.status = "iOS: native audio queue + Lock Screen"
        self.available = self.session_ok = True
        self.snapshot = {}
        state = self.request("status")
        if not state.get("ok"):
            raise RuntimeError(state.get("error") or "Native player did not initialise")

    def request(self, action, **data):
        payload = json.dumps(dict(data, action=action), ensure_ascii=False)
        result = self.cls.requestJSON_(self.objc_str(payload))
        raw = result.UTF8String()
        state = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        if not isinstance(state, dict):
            raise RuntimeError("Invalid native audio response")
        if "id" in state:
            self.snapshot = state
        return state


class NativeQueueSound:
    def __init__(self, client):
        self.client = client

    def pos(self):
        return max(0.0, float(self.client.snapshot.get("position", 0)))

    def length(self):
        return max(0.0, float(self.client.snapshot.get("duration", 0)))

    def playing(self):
        return bool(self.client.snapshot.get("playing"))


def detected_audio_suffix(path):
    """Recognise common audio containers that are frequently mislabeled .mp3."""
    try:
        with open(path, "rb") as f:
            head = f.read(16)
        if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
            return ".wav"
        if head[:4] == b"fLaC":
            return ".flac"
        if head[4:8] == b"ftyp":
            return ".m4a"
        if head[:4] == b"FORM" and head[8:12] in (b"AIFF", b"AIFC"):
            return ".aiff"
        if head[:4] == b"caff":
            return ".caf"
        if head[:4] == b"OggS":
            return ".ogg"
        if len(head) >= 2 and head[0] == 0xff and (head[1] & 0xf6) == 0xf0:
            return ".aac"
        # ID3 is metadata, not conclusive proof of an MP3 codec. Let AVFoundation probe it.
    except OSError:
        pass
    return ""


# ---------- fallback Audio Engine (Kivy SoundLoader) ----------
class IOSAudioEngine:
    """Thin wrapper. No callbacks from audio threads: the app polls ended()/interrupted()
    on the main thread instead, which avoids cross-thread crashes."""

    def __init__(self, path, loop=False):
        self.s = SoundLoader.load(path)
        if not self.s:
            raise RuntimeError("iOS can't open this file (format not supported?)")
        self.saved = 0.0
        self.is_paused = False
        self.finished = False
        self._loop = bool(loop)
        self._base = 0.0
        self._t0 = time.time()
        self.set_loop(loop)

    def _est(self):
        return self._base + (time.time() - self._t0)

    def set_loop(self, flag):
        self._loop = bool(flag)
        try:
            self.s.loop = self._loop
        except Exception:
            pass

    def start(self):
        self.is_paused = False
        self.saved = 0.0
        self._base = 0.0
        self._t0 = time.time()
        self.s.play()

    def pause(self):
        self.saved = self.pos()
        self.is_paused = True
        try:
            self.s.stop()
        except Exception:
            pass

    def resume(self):
        self.s.play()
        try:
            self.s.seek(self.saved)
        except Exception:
            pass
        self._base = self.saved
        self._t0 = time.time()
        self.is_paused = False

    def seek(self, sec):
        sec = max(0.0, float(sec))
        self.saved = sec
        self._base = sec
        self._t0 = time.time()
        try:
            self.s.seek(sec)
        except Exception:
            pass

    def pos(self):
        if self.is_paused:
            return self.saved
        try:
            p = self.s.get_pos() or 0.0
        except Exception:
            p = 0.0
        if p > 0:
            return p
        d = self.length()
        e = self._est()
        return min(e, d) if d > 0 else e

    def length(self):
        try:
            return float(self.s.length or 0.0)
        except Exception:
            return 0.0

    def playing(self):
        try:
            return self.s.state == "play"
        except Exception:
            return False

    def ended(self):
        if self.is_paused or self._loop or self.playing():
            return False
        d = self.length()
        return d <= 0 or self._est() >= d - 2.0

    def interrupted(self):
        return (not self.is_paused and not self._loop and not self.playing() and not self.ended())

    def release(self):
        self.is_paused = True
        try:
            self.s.stop()
        except Exception:
            pass
        try:
            self.s.unload()
        except Exception:
            pass


# ---------- small widgets ----------
class Card(BoxLayout):
    bg = ListProperty([0.16, 0.16, 0.16, 1])
    radius = NumericProperty(10)

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(*self.bg)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius])
        self.bind(pos=self._u, size=self._u, bg=self._u)

    def _u(self, *a):
        self._c.rgba = self.bg
        self._r.pos = self.pos
        self._r.size = self.size
        self._r.radius = [self.radius]


class TapCard(ButtonBehavior, Card):
    pass


class IOSButton(Button):
    """Rounded, flat iOS-style button."""

    def __init__(self, **kw):
        fill = kw.pop("background_color", CARD)
        radius = kw.pop("radius", dp(12))
        kw.update(background_normal="", background_down="", background_color=CLEAR)
        super().__init__(**kw)
        with self.canvas.before:
            self._fill = Color(*fill)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[radius])
        self.bind(pos=self._u, size=self._u)

    def _u(self, *a):
        self._r.pos, self._r.size = self.pos, self.size

    def set_fill(self, rgba):
        self._fill.rgba = rgba


class ArtBox(Label):
    bg = ListProperty([0.3, 0.3, 0.3, 1])
    tex = ObjectProperty(None, allownone=True)

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(*self.bg)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])
            self._ic = Color(1, 1, 1, 0)
            self._ir = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._u, size=self._u, bg=self._u, tex=self._u)

    def _u(self, *a):
        self._c.rgba = self.bg
        self._r.pos = self.pos
        self._r.size = self.size
        self._ir.pos = self.pos
        self._ir.size = self.size
        if self.tex is not None:
            self._ir.texture = self.tex
            self._ir.tex_coords = crop_coords(self.tex)
            self._ic.a = 1
        else:
            self._ic.a = 0


class ProgressLine(Widget):
    frac = NumericProperty(0)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self.d, size=self.d, frac=self.d)

    def d(self, *a):
        self.canvas.clear()
        with self.canvas:
            Color(1, 1, 1, 0.2)
            Rectangle(pos=self.pos, size=self.size)
            Color(*GREEN)
            Rectangle(pos=self.pos, size=(self.width * self.frac, self.height))


class Icon(ButtonBehavior, Widget):
    kind = StringProperty("play")
    color = ListProperty([1, 1, 1, 1])
    disc = ListProperty([])

    def __init__(self, kind="play", color=WHITE, disc=None, **kw):
        super().__init__(**kw)
        self.kind = kind
        self.color = list(color)
        self.disc = list(disc) if disc else []
        self.bind(pos=self.draw, size=self.draw, kind=self.draw, color=self.draw, disc=self.draw)
        self.draw()

    def draw(self, *a):
        self.canvas.clear()
        cx, cy = self.center
        r = min(self.size) / 2.0
        s = r * (0.42 if self.disc else 0.5)
        k = self.kind
        w = dp(1.8)
        with self.canvas:
            if self.disc:
                Color(*self.disc)
                Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
            Color(*self.color)
            if k == "play":
                Triangle(points=[cx - s * 0.6, cy - s, cx - s * 0.6, cy + s, cx + s, cy])
            elif k == "pause":
                Rectangle(pos=(cx - s * 0.75, cy - s), size=(s * 0.55, 2 * s))
                Rectangle(pos=(cx + s * 0.2, cy - s), size=(s * 0.55, 2 * s))
            elif k == "next":
                Triangle(points=[cx - s, cy - s, cx - s, cy + s, cx + s * 0.6, cy])
                Rectangle(pos=(cx + s * 0.7, cy - s), size=(s * 0.3, 2 * s))
            elif k == "prev":
                Triangle(points=[cx + s, cy - s, cx + s, cy + s, cx - s * 0.6, cy])
                Rectangle(pos=(cx - s, cy - s), size=(s * 0.3, 2 * s))
            elif k == "plus":
                Rectangle(pos=(cx - s, cy - w / 2), size=(2 * s, w))
                Rectangle(pos=(cx - w / 2, cy - s), size=(w, 2 * s))
            elif k == "x":
                t = s * 0.6
                Line(points=[cx - t, cy - t, cx + t, cy + t], width=w)
                Line(points=[cx - t, cy + t, cx + t, cy - t], width=w)
            elif k == "down":
                Line(points=[cx - s, cy + s * 0.35, cx, cy - s * 0.35, cx + s, cy + s * 0.35], width=dp(2.2))
            elif k == "up":
                Line(points=[cx - s, cy - s * 0.35, cx, cy + s * 0.35, cx + s, cy - s * 0.35], width=dp(2))
            elif k == "dots":
                for dx in (-s * 0.8, 0, s * 0.8):
                    Ellipse(pos=(cx + dx - dp(2), cy - dp(2)), size=(dp(4), dp(4)))
            elif k == "home":
                Line(points=[cx - s, cy, cx, cy + s, cx + s, cy], width=dp(1.8))
                Line(points=[cx - s * 0.7, cy + s * 0.25, cx - s * 0.7, cy - s * 0.8,
                             cx + s * 0.7, cy - s * 0.8, cx + s * 0.7, cy + s * 0.25], width=dp(1.8))
            elif k == "library":
                for dx in (-s * 0.7, 0):
                    Line(points=[cx + dx, cy - s * 0.8, cx + dx, cy + s * 0.8], width=dp(1.8))
                Line(points=[cx + s * 0.45, cy + s * 0.8, cx + s, cy - s * 0.8], width=dp(1.8))
            elif k == "more":
                for dy in (-s * 0.8, 0, s * 0.8):
                    Ellipse(pos=(cx - dp(2.2), cy + dy - dp(2.2)), size=(dp(4.4), dp(4.4)))
            elif k == "shuffle":
                Line(points=[cx - s, cy - s * 0.6, cx - s * 0.2, cy - s * 0.6,
                             cx + s * 0.4, cy + s * 0.6, cx + s * 0.8, cy + s * 0.6], width=w)
                Line(points=[cx - s, cy + s * 0.6, cx - s * 0.2, cy + s * 0.6,
                             cx + s * 0.4, cy - s * 0.6, cx + s * 0.8, cy - s * 0.6], width=w)
                Triangle(points=[cx + s * 0.8, cy + s * 0.9, cx + s * 0.8, cy + s * 0.3, cx + s * 1.2, cy + s * 0.6])
                Triangle(points=[cx + s * 0.8, cy - s * 0.3, cx + s * 0.8, cy - s * 0.9, cx + s * 1.2, cy - s * 0.6])
            elif k == "repeat":
                Line(rounded_rectangle=(cx - s, cy - s * 0.55, 2 * s, s * 1.1, dp(6)), width=w)
                Triangle(points=[cx + s * 0.1, cy + s * 0.9, cx + s * 0.1, cy + s * 0.2, cx + s * 0.6, cy + s * 0.55])


class Aura(Widget):
    N = 16

    def __init__(self, **kw):
        super().__init__(**kw)
        self.rgb = list(GREEN[:3])
        self.target = list(GREEN[:3])
        self.active = False
        self.on_update = None
        self.rings = []
        with self.canvas:
            for _ in range(self.N):
                c = Color(1, 1, 1, 0.1)
                e = Ellipse()
                self.rings.append((c, e))
            self.core_c = Color(1, 1, 1, 1)
            self.core = Ellipse()
            Color(1, 1, 1, 1)
            self.img = Ellipse()
        self.set_image(None)
        Clock.schedule_interval(self.update, 1 / 30.0)

    def set_color(self, name):
        h = (zlib.crc32(name.encode("utf-8")) % 360) / 360.0
        self.target = list(colorsys.hsv_to_rgb(h, 0.62, 1.0))

    def set_image(self, tex):
        t = tex or logo_tex()
        self.img.texture = t
        self.img.tex_coords = crop_coords(t)

    def update(self, dt):
        for i in range(3):
            self.rgb[i] += (self.target[i] - self.rgb[i]) * 0.07
        w, h = self.size
        cx, cy = self.x + w / 2.0, self.y + h / 2.0
        base = min(w, h) * 0.2
        t = time.time()
        speed = 2.2 if self.active else 0.5
        amp = 0.10 if self.active else 0.03
        r0, g0, b0 = self.rgb
        for k, (c, e) in enumerate(self.rings):
            frac = k / float(self.N - 1)
            r = base * (2.7 - 1.75 * frac) * (1 + amp * math.sin(t * speed - k * 0.4))
            c.rgba = (r0, g0, b0, 0.10)
            e.pos = (cx - r, cy - r)
            e.size = (2 * r, 2 * r)
        rc = base * 0.78 * (1 + amp * 0.8 * math.sin(t * speed * 1.3))
        self.core_c.rgba = (r0 + (1 - r0) * 0.18, g0 + (1 - g0) * 0.18, b0 + (1 - b0) * 0.18, 1)
        self.core.pos = (cx - rc, cy - rc)
        self.core.size = (2 * rc, 2 * rc)
        ri = rc * 0.93
        self.img.pos = (cx - ri, cy - ri)
        self.img.size = (2 * ri, 2 * ri)
        if self.on_update:
            self.on_update(self.rgb)


class SeekBar(Slider):
    dragging = False

    def on_touch_down(self, touch):
        result = super().on_touch_down(touch)
        if result and self.collide_point(*touch.pos) and not self.disabled and not getattr(touch, "is_mouse_scrolling", False):
            self.dragging = True
            app = App.get_running_app()
            self._drag_track = app._current_path() if app else None
        return result

    def on_touch_up(self, touch):
        owned = touch.grab_current is self
        result = super().on_touch_up(touch)
        if owned and self.dragging:
            self.dragging = False
            app = App.get_running_app()
            if app and self._drag_track == app._current_path():
                app.seek(self.value)
        return result


def lbl(text, size=16, color=WHITE, bold=False, halign="left", **kw):
    l = Label(text=text, font_size=sp(size), color=color, bold=bold, halign=halign,
              valign="middle", shorten=True, shorten_from="right", **kw)
    l.bind(size=lambda w, s: setattr(w, "text_size", s))
    return l


def cell(widget, size):
    a = AnchorLayout()
    widget.size_hint = (None, None)
    widget.size = (dp(size), dp(size))
    a.add_widget(widget)
    return a


class AuraProIOSApp(App):
    AUDIO = tuple(pattern[1:] for pattern in EXTS)

    def build(self):
        try:
            return self._build()
        except Exception:
            import traceback
            tb = traceback.format_exc()
            print(tb)
            log_error(tb)
            return Label(text=tb, font_size=14, color=(1, 0.5, 0.5, 1),
                         halign="left", valign="top", markup=False,
                         text_size=(Window.width - 20, None))

    def _build(self):
        crumb("build: start")
        self.title = "Aura Pro Music Player by Bytestorm"
        Window.clearcolor = BG
        self.songs, self.cur = [], -1
        self.meta = {}
        self.folders = []
        self.page, self.tab, self.editing = "home", "songs", False
        self.open_folder = None  # folder on screen
        self.queue = None        # folder being played (None = all songs)
        self.removed = set()
        self._img_cb = None
        self.sound, self.paused = None, False
        self.lock = threading.RLock()
        self._lyr_miss = set()
        self._lyr_pending = set()
        self._lyr_memory = {}
        self.play_error = None
        self.shuffle_on = self.repeat_on = False
        self.lines, self.times, self.last_line = [], [], -1
        self.started = 0.0
        self.native = None
        self._native_serial = -1
        self._native_path = None
        self._native_playlist = None
        self._native_last_error = ""
        self._alias_cache = {}

        self.sm = ScreenManager(transition=SlideTransition(duration=0.22))
        lib = Screen(name="library")
        lib.add_widget(self.build_library())
        crumb("build: library screen ok")
        ply = Screen(name="player")
        ply.add_widget(self.build_player())
        crumb("build: player screen ok")
        self.sm.add_widget(lib)
        self.sm.add_widget(ply)

        if IS_IOS:
            try:
                self.native = NativeQueueClient()
            except Exception as e:
                crumb("ctypes audio bridge unavailable: " + str(e)[:150])
                try:
                    self.native = NativeQueuePyObjus()
                except Exception as e2:
                    log_error("Native queue unavailable: " + str(e) + " / " + str(e2))
                    crumb("native queue unavailable: " + str(e2)[:150])
        self.media = self.native or IOSMediaBridge(self.remote, os.path.join(self.user_data_dir, ".native_media_trying"))
        if IS_IOS and not self.native:
            self.media.status = "Fallback audio: rebuild IPA with AuraNativePlayer.m"
        self.status.text = self.media.status
        crumb("build: media bridge ok (%s)" % self.media.status)

        self.load_lib()
        crumb("build: library file loaded")
        self.scan_ios_music_folder()
        self._native_sync_library()
        crumb("build: folder scanned, %d songs" % len(self.songs))
        self.refresh()
        crumb("build: song list drawn")
        Clock.schedule_interval(self.tick, 0.3)
        Clock.schedule_interval(self.watch, 0.5)
        crumb("build: done")
        return self.sm

    def on_start(self):
        crumb("on_start")
        try:
            crumb("audio providers: " + ", ".join(c.__name__ for c in SoundLoader._classes))
        except Exception:
            pass
        Clock.schedule_once(lambda dt: crumb("first frame drawn"), 0.6)
        self.media.activate_session()
        self.scan_ios_music_folder()
        self.refresh()

    def on_pause(self):
        # Returning True lets Kivy remain alive in the background. The iOS audio
        # session and UIBackgroundModes=audio (in Info.plist) are also required.
        try:
            self.media.activate_session()
            self.refresh_now_playing()
        except Exception as e:
            crumb("background media update failed: " + str(e)[:100])
        return True

    def on_stop(self):
        try:
            self.drop_sound()
        except Exception:
            pass

    def on_resume(self):
        try:
            if self.native:
                self._native_request("status")
                self.tick(0)
                n = len(self.songs)
                self.scan_ios_music_folder()
                if len(self.songs) != n:
                    self.refresh()
            else:
                self.media.activate_session()
                self.refresh_now_playing()
        except Exception as e:
            crumb("resume media update failed: " + str(e)[:100])

    def show(self, name, direction):
        self.sm.transition.direction = direction
        self.sm.current = name

    # ----- iOS Sandbox Folders -----
    def ios_documents_dir(self):
        docs = os.path.join(os.path.expanduser("~"), "Documents")
        if os.path.isdir(docs):
            return docs
        return self.user_data_dir

    def ios_music_dir(self):
        d = os.path.join(self.ios_documents_dir(), "Music")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            return self.ios_documents_dir()
        return d

    def ios_covers_dir(self):
        d = os.path.join(self.user_data_dir, "covers")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            return self.user_data_dir
        return d

    def scan_ios_music_folder(self):
        added = False
        folders = []
        for f in (self.ios_documents_dir(), self.ios_music_dir()):
            if f not in folders:
                folders.append(f)
        have = set(os.path.normpath(p) for p in self.songs)
        for folder in folders:
            try:
                names = sorted(os.listdir(folder))
            except Exception:
                continue
            for fn in names:
                if fn.startswith(".") or not fn.lower().endswith(self.AUDIO):
                    continue
                full = os.path.join(folder, fn)
                n = os.path.normpath(full)
                if n in have or n in self.removed or not os.path.isfile(full):
                    continue
                self.songs.append(full)
                have.add(n)
                added = True
        if added:
            self.save_lib()

    def has_audio_files(self):
        for folder in (self.ios_documents_dir(), self.ios_music_dir()):
            try:
                for fn in os.listdir(folder):
                    if not fn.startswith(".") and fn.lower().endswith(self.AUDIO):
                        return True
            except Exception:
                pass
        return False

    # ----- stable paths (the app folder path changes on iOS updates) -----
    def _roots(self):
        return [("D", self.ios_documents_dir()), ("U", self.user_data_dir)]

    def enc(self, p):
        try:
            for tag, root in self._roots():
                r = root.rstrip("/") + "/"
                if p.startswith(r):
                    return "~%s/%s" % (tag, p[len(r):])
        except Exception:
            pass
        return p

    def dec(self, s):
        try:
            if s.startswith("~") and len(s) > 3 and s[2] == "/":
                for tag, root in self._roots():
                    if s[1] == tag:
                        return os.path.join(root, s[3:])
        except Exception:
            pass
        return s

    # ----- Library screen -----
    def build_library(self):
        box = BoxLayout(orientation="vertical", padding=(dp(16), dp(54), dp(16), dp(30)), spacing=dp(6))
        nav = BoxLayout(size_hint_y=None, height=dp(36))
        self.back_btn = self.text_btn("", self.close_folder, "left")
        self.edit_btn = self.text_btn("Edit", self.toggle_edit, "right")
        plus = Icon("plus", color=GREEN, size_hint_x=None, width=dp(40))
        plus.bind(on_release=lambda *_: self.add_music())
        self.plus_btn = plus
        for w in (self.back_btn, Widget(), self.edit_btn, plus):
            nav.add_widget(w)
        box.add_widget(nav)

        self.head_lbl = lbl("Library", 32, WHITE, True, size_hint_y=None, height=dp(44))
        box.add_widget(self.head_lbl)

        seg = Card(size_hint_y=None, height=dp(36), padding=dp(2), bg=ELEV, radius=dp(10))
        self.seg = {}
        for key, text in (("songs", "Songs"), ("folders", "Folders")):
            b = IOSButton(text=text, bold=True, font_size=sp(14), radius=dp(8))
            b.bind(on_release=lambda *_, k=key: self.set_tab(k))
            self.seg[key] = b
            seg.add_widget(b)
        box.add_widget(seg)
        self.seg_card = seg

        self.count_lbl = lbl("", 13, MUTED, size_hint_y=None, height=dp(22))
        box.add_widget(self.count_lbl)

        self.list_scroll = ScrollView()
        self.grid = GridLayout(cols=1, size_hint_y=None, spacing=0)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.list_scroll.add_widget(self.grid)
        box.add_widget(self.list_scroll)

        self.status = lbl("", 10, MUTED, size_hint_y=None, height=dp(16))
        box.add_widget(self.status)

        self.mini = TapCard(orientation="vertical", size_hint_y=None, height=0, opacity=0,
                            bg=ELEV, radius=dp(16), disabled=True)
        row = BoxLayout(padding=(dp(8), dp(8)), spacing=dp(10))
        self.mini_art = ArtBox(text="", bold=True, font_size=sp(18), size_hint_x=None, width=dp(48))
        col = BoxLayout(orientation="vertical")
        self.mini_title = lbl("", 15, WHITE, True)
        self.mini_sub = lbl("Your music", 12, MUTED)
        col.add_widget(self.mini_title)
        col.add_widget(self.mini_sub)
        self.mini_play = Icon("play", size_hint_x=None, width=dp(44))
        self.mini_play.bind(on_release=lambda *_: self.toggle())
        row.add_widget(self.mini_art)
        row.add_widget(col)
        row.add_widget(self.mini_play)
        self.mini_line = ProgressLine(size_hint_y=None, height=dp(2))
        self.mini.add_widget(row)
        self.mini.add_widget(self.mini_line)
        self.mini.bind(on_release=lambda *_: self.show("player", "up"))
        box.add_widget(self.mini)

        bar = BoxLayout(size_hint_y=None, height=dp(54))
        self.nav = {}
        for key, text in (("home", "Home"), ("library", "Library"), ("about", "Aura Pro")):
            item = TapCard(orientation="vertical", bg=CLEAR, spacing=dp(2))
            go = lambda *_, k=key: self.set_page(k)
            if key == "about":
                pic = KImage(texture=logo_tex())
            else:
                pic = Icon(key, color=MUTED)
                pic.bind(on_release=go)
            text_lbl = lbl(text, 11, MUTED, halign="center", size_hint_y=None, height=dp(16))
            item.add_widget(pic)
            item.add_widget(text_lbl)
            item.bind(on_release=go)
            self.nav[key] = (pic, text_lbl)
            bar.add_widget(item)
        box.add_widget(bar)
        return box

    def set_mini(self, on):
        if on:
            self.mini.height, self.mini.opacity, self.mini.disabled = dp(66), 1, False
        else:
            self.mini.height, self.mini.opacity, self.mini.disabled = 0, 0, True

    def text_btn(self, text, cb, align):
        b = IOSButton(text=text, color=GREEN, font_size=sp(16), background_color=CLEAR,
                      size_hint_x=None, width=dp(84), halign=align, valign="middle")
        b.bind(size=lambda w, v: setattr(w, "text_size", v), on_release=lambda *_: cb())
        return b

    def make_row(self, i, path):
        nm, artist, cover = self.info(path)
        tex = tex_of(cover)
        row = TapCard(size_hint_y=None, height=dp(62), spacing=dp(12), padding=(0, dp(7)),
                      bg=CLEAR, radius=dp(8))
        art = ArtBox(text="" if tex else (nm[:1].upper() or "?"), bold=True, font_size=sp(20),
                     bg=art_color(nm), tex=tex, size_hint_x=None, width=dp(48))
        col = BoxLayout(orientation="vertical")
        col.add_widget(lbl(nm, 16, GREEN if i == self.cur else WHITE))
        col.add_widget(lbl(artist, 13, MUTED))
        row.add_widget(art)
        row.add_widget(col)

        def icon(kind, cb, color=GREEN):
            w = Icon(kind, color=color, size_hint_x=None, width=dp(36))
            w.bind(on_release=lambda *_: cb())
            row.add_widget(w)

        if self.editing:
            icon("up", lambda: self.move(path, -1))
            icon("down", lambda: self.move(path, 1))
            if self.open_folder:
                icon("x", lambda: self.remove_from_folder(path), MUTED)
            else:
                icon("x", lambda: self.remove(self.songs.index(path)), MUTED)
        else:
            icon("dots", lambda: self.song_menu(path), MUTED)
            row.bind(on_release=lambda *_: self.play_from(path))
        with row.canvas.after:
            Color(1, 1, 1, 0.1)
            line = Rectangle()
        row.bind(pos=lambda w, v: (setattr(line, "pos", (w.x + dp(60), w.y)),
                                   setattr(line, "size", (w.width - dp(60), 1))))
        return row

    def plain_row(self, text, cb, color=GREEN):
        b = IOSButton(text=text, color=color, font_size=sp(16), background_color=ELEV,
                      size_hint_y=None, height=dp(46))
        b.bind(on_release=lambda *_: cb())
        return b

    def folder_tile(self, folder):
        tile = TapCard(orientation="vertical", size_hint_y=None, height=dp(180),
                       padding=dp(10), spacing=dp(2), bg=ELEV, radius=dp(16))
        name = folder["name"] if folder else "New Folder"
        tex = tex_of(self.info(folder["songs"][0])[2]) if folder and folder["songs"] else None
        tile.add_widget(ArtBox(text="" if tex else ("+" if not folder else name[:1].upper()),
                               font_size=sp(40), bold=True, tex=tex,
                               bg=art_color(name) if folder else CARD))
        tile.add_widget(lbl(name, 15, WHITE, True, size_hint_y=None, height=dp(24)))
        n = len(folder["songs"]) if folder else 0
        tile.add_widget(lbl("%d song%s" % (n, "" if n == 1 else "s") if folder else "Create", 12, MUTED,
                            size_hint_y=None, height=dp(18)))
        tile.bind(on_release=lambda *_: self.enter_folder(folder) if folder else self.ask_name())
        return tile

    def set_page(self, page):
        self.page, self.open_folder, self.editing = page, None, False
        self.list_scroll.scroll_y = 1
        self.refresh()

    def show_widget_if(self, w, on, height):
        w.height, w.opacity, w.disabled = (height if on else 0), (1 if on else 0), not on

    def draw_home(self):
        hour = time.localtime().tm_hour
        self.head_lbl.text = "Good morning" if hour < 12 else ("Good afternoon" if hour < 18 else "Good evening")
        self.grid.cols, self.grid.spacing = 1, dp(8)
        if self.folders:
            self.grid.add_widget(lbl("Your folders", 20, WHITE, True, size_hint_y=None, height=dp(34)))
            tiles = GridLayout(cols=2, spacing=dp(12), size_hint_y=None)
            tiles.bind(minimum_height=tiles.setter("height"))
            for f in self.folders[:4]:
                tiles.add_widget(self.folder_tile(f))
            self.grid.add_widget(tiles)
        if self.songs:
            self.grid.add_widget(lbl("Your songs", 20, WHITE, True, size_hint_y=None, height=dp(34)))
            for i, path in enumerate(self.songs[:6]):
                self.grid.add_widget(self.make_row(i, path))
        else:
            self.grid.add_widget(self.plain_row("Add Music", self.add_music))

    def draw_about(self):
        self.head_lbl.text = "Aura Pro"
        self.grid.cols, self.grid.spacing = 1, dp(8)
        self.grid.add_widget(KImage(texture=logo_tex(), size_hint_y=None, height=dp(160)))
        self.grid.add_widget(lbl("Music Player by Bytestorm", 15, MUTED, halign="center",
                                 size_hint_y=None, height=dp(30)))

    def refresh(self):
        self.grid.clear_widgets()
        for key, (pic, text_lbl) in self.nav.items():
            text_lbl.color = WHITE if key == self.page else MUTED
            if key != "about":
                pic.color = list(WHITE if key == self.page else MUTED)
        in_library = self.page == "library"
        self.show_widget_if(self.seg_card, in_library, dp(36))
        self.show_widget_if(self.count_lbl, in_library, dp(22))
        self.plus_btn.opacity, self.plus_btn.disabled = (1 if in_library else 0), not in_library
        if not in_library:
            self.back_btn.text = self.edit_btn.text = ""
            self.back_btn.disabled = self.edit_btn.disabled = True
            self.draw_home() if self.page == "home" else self.draw_about()
            return
        folder = self.open_folder
        tiles = self.tab == "folders" and not folder
        self.grid.cols = 2 if tiles else 1
        self.grid.spacing = dp(12) if tiles else 0
        self.head_lbl.text = folder["name"] if folder else "Library"
        self.back_btn.text = "\u2039 Folders" if folder else ""
        self.back_btn.disabled = not folder
        self.edit_btn.text = "" if tiles else ("Done" if self.editing else "Edit")
        self.edit_btn.disabled = tiles
        for key, b in self.seg.items():
            b.set_fill(CARD if key == self.tab else CLEAR)
        if tiles:
            self.grid.add_widget(self.folder_tile(None))
            for f in self.folders:
                self.grid.add_widget(self.folder_tile(f))
            self.count_lbl.text = "%d folder%s" % (len(self.folders), "" if len(self.folders) == 1 else "s")
            return
        paths = folder["songs"] if folder else self.songs
        if folder:
            self.grid.add_widget(self.plain_row("Add Songs", self.add_songs_menu))
        for p in paths:
            self.grid.add_widget(self.make_row(self.songs.index(p), p))
        if folder and self.editing:
            self.grid.add_widget(self.plain_row("Rename Folder", lambda: self.ask_name(folder)))
            self.grid.add_widget(self.plain_row("Delete Folder", self.delete_folder))
        n = len(paths)
        self.count_lbl.text = ("%d song%s" % (n, "" if n == 1 else "s")) if n else (
            "This folder is empty" if folder else "No songs yet. Tap + to add music")

    def set_tab(self, tab):
        self.tab, self.open_folder, self.editing = tab, None, False
        self.refresh()

    def enter_folder(self, folder):
        self.page, self.tab = "library", "folders"
        self.open_folder, self.editing = folder, False
        self.refresh()

    def close_folder(self):
        self.set_tab("folders")

    def toggle_edit(self):
        self.editing = not self.editing
        self.refresh()

    def play_from(self, path):
        self.queue = self.open_folder
        self.play(self.songs.index(path))

    def queue_paths(self):
        return (self.queue["songs"] if self.queue else None) or self.songs

    def move(self, path, d):
        seq = self.open_folder["songs"] if self.open_folder else self.songs
        i = seq.index(path)
        j = i + d
        if not 0 <= j < len(seq):
            return
        with self.lock:
            current = self._current_path()
            seq[i], seq[j] = seq[j], seq[i]
            if current:
                self.cur = self.songs.index(current)
        self.save_lib()
        self.refresh()

    def add_to_folder(self, folder, path):
        if path not in folder["songs"]:
            folder["songs"].append(path)
            self.save_lib()
        self.refresh()

    def remove_from_folder(self, path):
        folder = self.open_folder
        folder["songs"].remove(path)
        if self.queue is folder and path == self._current_path():
            self.queue = None
        self.save_lib()
        self.refresh()

    def delete_folder(self):
        if self.queue is self.open_folder:
            self.queue = None
        self.folders = [f for f in self.folders if f is not self.open_folder]
        self.save_lib()
        self.close_folder()

    def sheet(self, title, actions, extra=None, anchor="bottom"):
        """iOS-style action sheet. actions = [(text, callback)]."""
        view = ModalView(size_hint=(1, 1), background="", background_color=CLEAR)
        wrap = AnchorLayout(anchor_y=anchor, padding=(dp(10), dp(54), dp(10), dp(30)))
        body = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        body.bind(minimum_height=body.setter("height"))
        body.add_widget(lbl(title, 14, MUTED, True, halign="center", size_hint_y=None, height=dp(30)))
        if extra:
            body.add_widget(extra)
        items = GridLayout(cols=1, size_hint_y=None, spacing=dp(2))
        items.bind(minimum_height=items.setter("height"))
        for text, cb in actions:
            items.add_widget(self.plain_row(text, lambda cb=cb: (view.dismiss(), cb()), WHITE))
        scroll = ScrollView(size_hint_y=None, height=min(len(actions), 7) * dp(48))
        scroll.add_widget(items)
        body.add_widget(scroll)
        body.add_widget(self.plain_row("Cancel", view.dismiss))
        wrap.add_widget(body)
        view.add_widget(wrap)
        view.open()
        return view

    def song_menu(self, path):
        def pick_folder():
            actions = [(f["name"], lambda f=f: self.add_to_folder(f, path)) for f in self.folders]
            actions.append(("New Folder", lambda: self.ask_name(first=path)))
            self.sheet("Add to Folder", actions)

        actions = [("Add to Folder", pick_folder)]
        if self.open_folder:
            actions.append(("Remove from Folder", lambda: self.remove_from_folder(path)))
        actions.append(("Delete from Library", lambda: self.remove(self.songs.index(path))))
        self.sheet(self.info(path)[0], actions)

    def add_songs_menu(self):
        folder = self.open_folder
        actions = [(self.info(p)[0], lambda p=p: self.add_to_folder(folder, p))
                   for p in self.songs if p not in folder["songs"]]
        actions.append(("Import from Files", self.add_music))
        self.sheet("Add Songs", actions)

    def ask_name(self, folder=None, first=None):
        field = multilang_input(TextInput(
            text=folder["name"] if folder else "", hint_text="Folder name", multiline=False,
            size_hint_y=None, height=dp(48), font_size=sp(16), padding=(dp(12), dp(13)),
            background_normal="", background_active="", background_color=CARD,
            foreground_color=WHITE, hint_text_color=MUTED, cursor_color=GREEN))

        def save():
            name = field.text.strip() or "New Folder"
            if folder:
                folder["name"] = name
            else:
                self.folders.append({"name": name, "songs": [first] if first else []})
            self.save_lib()
            self.refresh()

        self.sheet("Rename Folder" if folder else "New Folder", [("Save", save)], field, "top")

    # ----- Now Playing screen -----
    def build_player(self):
        box = BoxLayout(orientation="vertical", padding=(dp(22), dp(54), dp(22), dp(34)), spacing=dp(8))

        top = BoxLayout(size_hint_y=None, height=dp(44))
        back = Icon("down", size_hint_x=None, width=dp(44))
        back.bind(on_release=lambda *_: self.show("library", "down"))
        top.add_widget(back)
        top.add_widget(lbl("Now Playing", 13, MUTED, True, halign="center"))
        edit = Icon("more", size_hint_x=None, width=dp(44))
        edit.bind(on_release=lambda *_: self.open_editor())
        top.add_widget(edit)
        box.add_widget(top)

        self.aura = Aura(size_hint_y=0.32)
        box.add_widget(self.aura)

        self.title_lbl = lbl("Nothing playing", 22, WHITE, True, size_hint_y=None, height=dp(34))
        self.sub_lbl = lbl("Your music", 14, MUTED, size_hint_y=None, height=dp(22))
        box.add_widget(self.title_lbl)
        box.add_widget(self.sub_lbl)

        self.seekbar = SeekBar(min=0, max=1, value=0, size_hint_y=None, height=dp(30),
                               value_track=True, value_track_color=GREEN,
                               value_track_width=dp(3), cursor_size=(dp(14), dp(14)))
        box.add_widget(self.seekbar)
        times = BoxLayout(size_hint_y=None, height=dp(18))
        self.t_cur = lbl("0:00", 12, MUTED)
        self.t_dur = lbl("0:00", 12, MUTED, halign="right")
        times.add_widget(self.t_cur)
        times.add_widget(self.t_dur)
        box.add_widget(times)

        self.lyr_card = Card(orientation="vertical", size_hint_y=0.24, padding=dp(4),
                             bg=[0.2, 0.3, 0.2, 1], radius=dp(14))
        self.lyr_scroll = ScrollView(bar_width=dp(2))
        self.lyr = Label(markup=True, halign="center", valign="top", color=(1, 1, 1, 0.55),
                         font_size=sp(16), size_hint_y=None, padding=(dp(10), dp(10)))
        self.lyr.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        self.lyr.bind(texture_size=self._lyr_height)
        self.lyr_scroll.bind(height=self._lyr_height)
        self.lyr_scroll.add_widget(self.lyr)
        self.lyr_card.add_widget(self.lyr_scroll)
        box.add_widget(self.lyr_card)
        self.set_lyrics_text("No lyrics yet.\nPut a .lrc or .txt file with the\nsame name next to the song.")
        self.aura.on_update = self._tint_card

        ctl = BoxLayout(size_hint_y=None, height=dp(74))
        self.b_shuf = Icon("shuffle", color=MUTED)
        self.b_shuf.bind(on_release=lambda *_: self.flip_shuffle())
        prev = Icon("prev")
        prev.bind(on_release=lambda *_: self.step(-1))
        self.big_play = Icon("play", color=BG, disc=WHITE)
        self.big_play.bind(on_release=lambda *_: self.toggle())
        nxt = Icon("next")
        nxt.bind(on_release=lambda *_: self.step(1))
        self.b_rep = Icon("repeat", color=MUTED)
        self.b_rep.bind(on_release=lambda *_: self.flip_repeat())
        for w, sz in ((self.b_shuf, 38), (prev, 44), (self.big_play, 66), (nxt, 44), (self.b_rep, 38)):
            ctl.add_widget(cell(w, sz))
        box.add_widget(ctl)
        return box

    def _tint_card(self, rgb):
        self.lyr_card.bg = [rgb[0] * 0.45, rgb[1] * 0.45, rgb[2] * 0.45, 1]

    # ----- library storage -----
    def lib_path(self):
        return os.path.join(self.user_data_dir, "library.json")

    def save_lib(self):
        try:
            meta = {}
            for k, v in self.meta.items():
                v = dict(v)
                if v.get("cover"):
                    v["cover"] = self.enc(v["cover"])
                meta[self.enc(k)] = v
            data = {"songs": [self.enc(p) for p in self.songs], "meta": meta,
                    "removed": [self.enc(p) for p in self.removed],
                    "folders": [{"name": f["name"], "songs": [self.enc(p) for p in f["songs"]]}
                                for f in self.folders]}
            tmp = self.lib_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.lib_path())
        except Exception as e:
            log_error("Save library: " + str(e))
        self._native_sync_library()

    def load_lib(self):
        self.removed = set()
        try:
            with open(self.lib_path(), encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                data = {"songs": data, "meta": {}}
            songs = [self.dec(p) for p in data.get("songs", [])]
            self.songs = [p for p in songs if os.path.exists(p)]
            self.folders = [{"name": f["name"],
                             "songs": [p for p in map(self.dec, f["songs"]) if p in self.songs]}
                            for f in data.get("folders", [])]
            self.meta = {}
            for k, v in (data.get("meta") or {}).items():
                v = dict(v)
                if v.get("cover"):
                    v["cover"] = self.dec(v["cover"])
                    if not os.path.exists(v["cover"]):
                        v.pop("cover")
                self.meta[self.dec(k)] = v
            self.removed = set(os.path.normpath(self.dec(p)) for p in data.get("removed", []))
        except Exception:
            self.songs, self.meta, self.folders = [], {}, []

    def info(self, path):
        m = self.meta.get(path, {})
        title = m.get("title") or os.path.splitext(os.path.basename(path))[0]
        artist = m.get("artist") or "Unknown artist"
        return title, artist, m.get("cover", "")

    def remove(self, i):
        if not (0 <= i < len(self.songs)):
            return
        with self.lock:
            if i == self.cur:
                self.drop_sound()
                self.cur, self.paused = -1, False
            elif i < self.cur:
                self.cur -= 1
            self.removed.add(os.path.normpath(self.songs[i]))
            path = self.songs.pop(i)
            for f in self.folders:
                if path in f["songs"]:
                    f["songs"].remove(path)
        self.save_lib()
        self.refresh()
        self.sync_ui()

    # ----- File / Cover Picker (built-in browser, no native delegate needed) -----
    def add_music(self):
        self.scan_ios_music_folder()
        self.refresh()
        if self.has_audio_files() or self.songs:
            self._folder_browser_popup(image=False)
        else:
            self._hint_popup()

    def pick_image(self, cb):
        self._img_cb = cb
        self._folder_browser_popup(image=True)

    def _img_done(self, path):
        cb, self._img_cb = self._img_cb, None
        if cb:
            cb(path)

    def _hint_popup(self):
        msg = ("No audio files found yet.\n\n"
               "Copy your songs into the Aura Pro folder:\n"
               "Files app > On My iPhone > Aura Pro\n"
               "(or Finder / iTunes file sharing), then tap + again.\n\n"
               "Formats iOS can play: mp3, m4a, aac, wav, flac.")
        box = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(10))
        l = Label(text=msg, font_size=sp(14), halign="center", valign="middle")
        l.bind(size=lambda w, s: setattr(w, "text_size", s))
        box.add_widget(l)
        b = IOSButton(text="OK", size_hint_y=None, height=dp(48), bold=True, background_normal="",
                   background_down="", background_color=GREEN, color=WHITE)
        box.add_widget(b)
        pop = Popup(title="Add music", content=box, size_hint=(0.92, 0.55),
                    background="", background_color=ELEV, separator_color=GREEN)
        b.bind(on_release=lambda *_: pop.dismiss())
        pop.open()

    def _folder_browser_popup(self, image=False):
        start = self.ios_documents_dir()
        filters = list(IMG_EXTS) if image else list(EXTS) + ["*.lrc", "*.txt"]
        fc = FileChooserListView(path=start, rootpath=start, multiselect=not image, filters=filters)
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        box.add_widget(fc)
        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
        pop = Popup(title="Choose picture" if image else "Choose music", content=box, size_hint=(0.96, 0.9),
                    background="", background_color=ELEV, separator_color=GREEN)

        def confirm():
            if fc.selection:
                if image:
                    p = self._copy_into_ios_folder(fc.selection[0], self.ios_covers_dir(), is_cover=True)
                    if p:
                        self._img_done(p)
                else:
                    copied = []
                    for src in fc.selection:
                        dst = self._copy_into_ios_folder(src, self.ios_music_dir(), is_cover=False)
                        if dst and dst.lower().endswith(self.AUDIO):
                            copied.append(dst)
                    self.picked(copied)
            pop.dismiss()

        for text, cb, bg, fg in (("Cancel", pop.dismiss, CARD, WHITE), ("Use" if image else "Add", confirm, GREEN, WHITE)):
            b = IOSButton(text=text, bold=True, background_normal="", background_down="",
                       background_color=bg, color=fg)
            b.bind(on_release=lambda *_, cb=cb: cb())
            row.add_widget(b)
        box.add_widget(row)
        pop.open()

    def _copy_into_ios_folder(self, src_path, target_dir, is_cover=False):
        try:
            if not src_path or not os.path.exists(src_path):
                return ""
            os.makedirs(target_dir, exist_ok=True)
            if is_cover:
                ext = os.path.splitext(src_path)[1].lower()
                if ext not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
                    ext = ".jpg"
                dst = os.path.join(target_dir, "cover_%d%s" % (int(time.time() * 1000), ext))
            else:
                safe_name = re.sub(r'[\\/:*?"<>|]', "_", os.path.basename(src_path))
                dst = os.path.join(target_dir, safe_name)
                if os.path.abspath(src_path) != os.path.abspath(dst) and os.path.exists(dst):
                    # Keep distinct songs with the same basename without overwriting existing music.
                    try:
                        same = os.path.samefile(src_path, dst)
                    except OSError:
                        same = False
                    if not same:
                        stem, ext = os.path.splitext(safe_name)
                        token = hashlib.sha256(os.path.abspath(src_path).encode("utf-8")).hexdigest()[:10]
                        dst = os.path.join(target_dir, stem + "_" + token + ext)
            if os.path.abspath(src_path) != os.path.abspath(dst):
                try:
                    same = os.path.exists(dst) and os.path.samefile(src_path, dst)
                except OSError:
                    same = False
                if not same:
                    shutil.copy2(src_path, dst)
            # Copy matching sidecar .lrc / .txt lyrics file if next to the audio track
            if not is_cover:
                src_base = os.path.splitext(src_path)[0]
                dst_base = os.path.splitext(dst)[0]
                for side_ext in (".lrc", ".txt"):
                    if os.path.exists(src_base + side_ext) and src_base != dst_base:
                        try:
                            shutil.copy2(src_base + side_ext, dst_base + side_ext)
                        except Exception:
                            pass
            return dst
        except Exception:
            return ""

    def picked(self, sel):
        if not sel:
            return
        for p in sel:
            if p:
                self.removed.discard(os.path.normpath(p))
            if p and p not in self.songs:
                self.songs.append(p)
            if p and self.open_folder and p not in self.open_folder["songs"]:
                self.open_folder["songs"].append(p)
        self.save_lib()
        self.refresh()
        if self.cur < 0 and self.songs:
            self.play(0)

    # ----- edit picture / name / creator -----
    def apply_info(self):
        if not (0 <= self.cur < len(self.songs)):
            return
        t, a, c = self.info(self.songs[self.cur])
        tex = tex_of(c)
        self.title_lbl.text = t
        self.sub_lbl.text = a
        self.mini_title.text = t
        self.mini_sub.text = a
        self.mini_art.tex = tex
        self.mini_art.text = "" if tex else (t[:1].upper() or "?")
        self.mini_art.bg = art_color(t)
        self.aura.set_color(t)
        self.aura.set_image(tex)

    def open_editor(self):
        if not (0 <= self.cur < len(self.songs)):
            return
        path = self.songs[self.cur]
        title, artist, cover = self.info(path)
        m = self.meta.get(path, {})
        state = {"cover": cover}
        default_name = os.path.splitext(os.path.basename(path))[0]

        def mk(text, cb, bg=CARD, fg=WHITE):
            b = IOSButton(text=text, bold=True, background_normal="", background_down="",
                       background_color=bg, color=fg)
            b.bind(on_release=lambda *_: cb())
            return b

        def field(text, hint):
            return multilang_input(TextInput(
                text=text, hint_text=hint, multiline=False, size_hint_y=None,
                height=dp(48), font_size=sp(16), padding=(dp(12), dp(13)),
                background_normal="", background_active="", background_color=CARD,
                foreground_color=WHITE, hint_text_color=MUTED, cursor_color=GREEN))

        box = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(14))
        top = BoxLayout(size_hint_y=None, height=dp(112), spacing=dp(12))
        prev = ArtBox(text="", bold=True, font_size=sp(34), bg=art_color(title), size_hint_x=None, width=dp(112))

        def show_cover():
            t = tex_of(state["cover"])
            prev.tex = t
            prev.text = "" if t else (title[:1].upper() or "?")

        def set_cover(p):
            state["cover"] = p
            show_cover()

        def clear_cover():
            set_cover("")

        btns = BoxLayout(orientation="vertical", spacing=dp(8))
        btns.add_widget(mk("Change picture", lambda: self.pick_image(set_cover)))
        btns.add_widget(mk("Remove picture", clear_cover))
        top.add_widget(prev)
        top.add_widget(btns)
        box.add_widget(top)
        show_cover()

        f_title = field(m.get("title") or default_name, "Music name")
        f_artist = field(m.get("artist", ""), "Music creator")
        box.add_widget(lbl("Music name", 12, MUTED, size_hint_y=None, height=dp(18)))
        box.add_widget(f_title)
        box.add_widget(lbl("Music creator", 12, MUTED, size_hint_y=None, height=dp(18)))
        box.add_widget(f_artist)
        box.add_widget(Widget())

        pop = Popup(title="Edit song", content=box, size_hint=(0.94, 0.82), background="",
                    background_color=ELEV, separator_color=GREEN)

        def save():
            t, a = f_title.text.strip(), f_artist.text.strip()
            entry = {}
            if t and t != default_name:
                entry["title"] = t
            if a:
                entry["artist"] = a
            if state["cover"]:
                entry["cover"] = state["cover"]
            if entry:
                self.meta[path] = entry
            else:
                self.meta.pop(path, None)
            self.save_lib()
            self._lyr_miss.discard(path)
            self.refresh()
            if self._current_path() == path:
                self.apply_info()
                if not self.lines:
                    self.load_lyrics(path)
                self.sync_ui()
            pop.dismiss()

        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        row.add_widget(mk("Cancel", pop.dismiss))
        row.add_widget(mk("Save", save, GREEN, WHITE))
        box.add_widget(row)
        pop.open()

    # ----- native queue (UI is a view of native playback state) -----
    def _audio_path(self, path):
        try:
            st = os.stat(path)
            key = (path, st.st_size, st.st_mtime_ns)
            if key in self._alias_cache:
                return self._alias_cache[key]
            detected = detected_audio_suffix(path)
            ext = os.path.splitext(path)[1].lower()
            compatible = ({".m4a", ".m4b", ".mp4"}, {".aiff", ".aif"}, {".ogg", ".opus"})
            if not detected or detected == ext or any(ext in group and detected in group for group in compatible):
                result = path
            else:
                # Hardlink preferred: avoids copying large files and keeps the original safe.
                folder = os.path.join(self.user_data_dir, "audio_aliases")
                os.makedirs(folder, exist_ok=True)
                name = hashlib.sha256(repr(key).encode("utf-8")).hexdigest() + detected
                result = os.path.join(folder, name)
                if not os.path.exists(result):
                    try:
                        os.link(path, result)
                    except OSError:
                        # Some file systems do not permit hardlinks; atomic copy as fallback.
                        tmp = result + ".tmp"
                        try:
                            shutil.copyfile(path, tmp)
                            os.replace(tmp, result)
                        finally:
                            if os.path.exists(tmp):
                                os.unlink(tmp)
                crumb("audio container corrected: " + os.path.basename(path) + " -> " + detected)
            self._alias_cache[key] = result
            return result
        except Exception as e:
            log_error("Audio format check: " + str(e))
            return path

    def _native_sync_library(self):
        if not getattr(self, "native", None):
            return
        tracks = []
        queue = getattr(self, "queue", None)
        for path in (queue["songs"] if queue else None) or self.songs:
            t, a, c = self.info(path)
            tracks.append({"id": path, "file": self._audio_path(path), "title": t, "artist": a, "cover": c or ""})
        if tracks != self._native_playlist:
            state = self._native_request("playlist", tracks=tracks)
            if state and state.get("ok"):
                self._native_playlist = tracks

    def _native_request(self, action, **kwargs):
        try:
            state = self.native.request(action, **kwargs)
            # Bridge exceptions may only return ok/error, not a playback snapshot.
            if "id" in state:
                self._native_apply(state)
            error = str(state.get("error") or "")
            if not state.get("ok") and not error:
                error = "Audio command could not complete: " + action
            if error and error != self._native_last_error:
                log_error("Native audio: " + error)
            self._native_last_error = error
            self.native.status = ("Audio: " + error[:140]) if error else "iOS: native audio queue + Lock Screen"
            self.status.text = self.native.status
            if error and not self.sound:
                self.title_lbl.text = "Can't play this file"
                self.set_lyrics_text(error)
            return state
        except Exception as e:
            log_error("Native audio request " + action + ": " + str(e))
            self.status.text = "Native audio error: " + str(e)[:120]
            return None

    def _native_apply(self, state):
        ident = state.get("id")
        path = ident if ident in self.songs else None
        serial = state.get("serial", -1)
        changed = path != self._native_path
        restarted = serial != self._native_serial
        self._native_path, self._native_serial = path, serial
        old_paused = self.paused
        self.cur = self.songs.index(path) if path else -1
        self.paused = bool(path) and not bool(state.get("playing"))
        if path:
            if not isinstance(self.sound, NativeQueueSound):
                self.sound = NativeQueueSound(self.native)
            if changed:
                self.play_error = None
                self.after_play()
                self.seekbar.value = 0
                self.mini_line.frac = 0
            elif restarted:
                self.last_line = -2
                self.seekbar.value = 0
                self.mini_line.frac = 0
                self.sync_ui()
            elif old_paused != self.paused:
                self.sync_ui()
        elif self.sound is not None or changed:
            self.sound = None
            self.lines, self.times, self.last_line = [], [], -1
            self.seekbar.value, self.mini_line.frac = 0, 0
            self.t_cur.text = self.t_dur.text = "0:00"
            self.set_lyrics_text("No song playing.")
            self.refresh()
            self.sync_ui()

    # ----- playback -----
    def drop_sound(self):
        if self.native:
            self._native_request("stop")
            self.sound = None
            return
        with self.lock:
            if self.sound:
                try:
                    self.sound.release()
                except Exception:
                    pass
            self.sound = None

    def make_engine(self, path):
        errs = []
        try:
            eng = IOSAudioEngine(path, loop=self.repeat_on)
            return eng, errs
        except Exception as e:
            errs.append("IOSAudioEngine: %s" % str(e).replace("\n", " ")[:160])
        return None, errs

    def play_audio(self, i):
        if self.queue and 0 <= i < len(self.songs) and self.songs[i] not in self.queue["songs"]:
            self.queue = None
        if self.native:
            if not 0 <= i < len(self.songs):
                return False
            self._native_sync_library()
            state = self._native_request("play", id=self.songs[i])
            return bool(state and state.get("ok"))
        with self.lock:
            if not (0 <= i < len(self.songs)):
                return False
            p = self.songs[i]
            self.play_error = None
            if not os.path.exists(p):
                self.play_error = ("File not found", p)
                return False
            self.drop_sound()
            self.media.activate_session()
            crumb("play: loading " + os.path.basename(p))
            eng, errs = self.make_engine(p)
            crumb("play: engine ready" if eng else "play: engine failed")
            if not eng:
                self.cur, self.paused = -1, False
                self.play_error = ("Can't play this file", "\n".join(errs))
                return False
            self.sound, self.cur, self.paused = eng, i, False
            try:
                eng.start()
            except Exception as e:
                self.drop_sound()
                self.cur, self.paused = -1, False
                self.play_error = ("Can't play this file", str(e).replace("\n", " ")[:160])
                return False
            self.started = time.time()
            crumb("play: started")
            return True

    def toggle_audio(self):
        if self.native:
            self._native_sync_library()
            state = self._native_request("pause" if self.sound and not self.paused else "resume")
            return bool(state and state.get("ok"))
        with self.lock:
            if not self.sound:
                return bool(self.songs) and self.play_audio(0)
            if self.paused:
                self.media.activate_session()
                self.sound.resume()
                self.started = time.time()
                self.paused = False
            else:
                self.sound.pause()
                self.paused = True
            return False

    def step_audio(self, d):
        if self.native:
            self._native_sync_library()
            state = self._native_request("next" if d > 0 else "prev")
            return bool(state and state.get("ok"))
        with self.lock:
            if not self.songs:
                return False
            q = [self.songs.index(p) for p in self.queue_paths()]
            n = len(q)
            if self.shuffle_on:
                order = [i for i in q if i != self.cur]
                random.shuffle(order)
                if self.cur in q:
                    order.append(self.cur)
            else:
                first = q.index(self.cur) + d if self.cur in q else (0 if d > 0 else n - 1)
                order = [q[(first + j * d) % n] for j in range(n)]
            for i in order:
                if self.play_audio(i):
                    return True
            return False

    def refresh_now_playing(self):
        if self.native:
            return  # native player publishes metadata even while Python is suspended
        with self.lock:
            if self.sound is None or not (0 <= self.cur < len(self.songs)):
                self.media.clear_now_playing()
                return
            t, a, c = self.info(self.songs[self.cur])
            playing = not self.paused
            try:
                pos = self.sound.pos()
                length = self.sound.length()
            except Exception:
                pos, length = 0.0, 0.0
        self.media.update_now_playing(t, a, pos, length, playing, c)

    def after_play(self):
        if self.play_error:
            self.sync_ui()
            self.title_lbl.text = self.play_error[0]
            self.set_lyrics_text(self.play_error[1])
            return
        if not (0 <= self.cur < len(self.songs)):
            return
        self.apply_info()
        self.load_lyrics(self.songs[self.cur])
        self.refresh()
        self.sync_ui()

    def play(self, i):
        if self.native:
            self.play_audio(i)
            return
        if self.play_audio(i) or self.play_error:
            self.after_play()

    def toggle(self):
        if self.native:
            self.toggle_audio()
            return
        changed = self.toggle_audio()
        if changed:
            self.after_play()
        else:
            self.sync_ui()

    def step(self, d):
        if self.native:
            self.step_audio(d)
            return
        if self.step_audio(d) or self.play_error:
            self.after_play()

    def seek(self, frac):
        frac = max(0.0, min(1.0, float(frac)))
        if self.native:
            if self.sound and self.sound.length() > 0:
                self._native_request("seek", seconds=frac * self.sound.length())
                self.tick(0)
            return
        with self.lock:
            if self.sound and self.sound.length() > 0:
                try:
                    self.sound.seek(frac * self.sound.length())
                except Exception as e:
                    log_error("Seek failed: " + str(e))
                    self.status.text = "This audio provider could not seek"
        self.tick(0)
        self.refresh_now_playing()

    def on_track_end(self, eng):
        with self.lock:
            if eng is None or eng is not self.sound or eng.finished or self.paused:
                return
            if self.repeat_on:
                if time.time() - self.started < 1.0:
                    return
                try:
                    eng.seek(0)
                    eng.start()
                except Exception:
                    self.play_audio(self.cur)
                    Clock.schedule_once(lambda dt: self.after_play(), 0)
                    return
                self.started = time.time()
                Clock.schedule_once(lambda dt: self._after_restart(), 0)
                return
            eng.finished = True
            ok = self.step_audio(1)
            if ok or self.play_error:
                Clock.schedule_once(lambda dt: self.after_play(), 0)

    def _after_restart(self):
        self.last_line = -1
        self.seekbar.value = 0
        self.mini_line.frac = 0
        self.refresh_now_playing()

    def watch(self, dt):
        """UI state poll; native iOS playback does not depend on it."""
        if self.native:
            self._native_request("status")
            return
        changed = False
        try:
            with self.lock:
                s = self.sound
                if not s or self.paused or time.time() - self.started <= 1.0:
                    return
                if s.ended():
                    self.on_track_end(s)
                elif s.interrupted():
                    s.saved = s.pos()
                    s.is_paused = True
                    self.paused = True
                    changed = True
        except Exception:
            pass
        if changed:
            self.sync_ui()

    def remote(self, action):
        Clock.schedule_once(lambda dt: self._remote_main(action), 0)

    def _remote_main(self, action):
        try:
            with self.lock:
                changed = False
                if action == "PREV":
                    changed = self.step_audio(-1)
                elif action == "NEXT":
                    changed = self.step_audio(1)
                elif action == "PLAY":
                    if self.paused:
                        changed = self.toggle_audio()
                elif action == "PAUSE":
                    if not self.paused and self.sound:
                        changed = self.toggle_audio()
                elif action == "TOGGLE":
                    changed = self.toggle_audio()
            if changed:
                self.after_play()
            else:
                self.sync_ui()
        except Exception as e:
            self.media.status = "Remote command error: " + str(e)[:120]

    def flip_shuffle(self):
        self.shuffle_on = not self.shuffle_on
        self.b_shuf.color = list(GREEN if self.shuffle_on else MUTED)
        if self.native:
            self._native_request("shuffle", enabled=self.shuffle_on)

    def flip_repeat(self):
        self.repeat_on = not self.repeat_on
        self.b_rep.color = list(GREEN if self.repeat_on else MUTED)
        if self.native:
            self._native_request("repeat", enabled=self.repeat_on)
            return
        with self.lock:
            if self.sound:
                try:
                    self.sound.set_loop(self.repeat_on)
                except Exception:
                    pass

    def sync_ui(self):
        with self.lock:
            has = self.sound is not None and self.cur >= 0
            playing = has and not self.paused
        kind = "pause" if playing else "play"
        self.big_play.kind = kind
        self.mini_play.kind = kind
        self.aura.active = playing
        self.set_mini(has)
        if has:
            self.refresh_now_playing()
        else:
            self.media.clear_now_playing()
            self.title_lbl.text = "Nothing playing"
            self.sub_lbl.text = "Your music"
            self.t_cur.text = self.t_dur.text = "0:00"
            self.seekbar.value = self.mini_line.frac = 0
        self.status.text = self.media.status

    def tick(self, dt):
        with self.lock:
            s = self.sound
            if not s or (self.native and self.native.snapshot.get("seeking")):
                return
            try:
                pos, length = s.pos(), s.length()
            except Exception:
                return
        self.t_cur.text = fmt(pos)
        self.t_dur.text = fmt(length)
        if length > 0:
            self.mini_line.frac = min(1.0, pos / length)
            if not self.seekbar.dragging:
                self.seekbar.value = min(1.0, pos / length)
        self.sync_lyrics(pos)

    # ----- lyrics -----
    def _lyr_height(self, *a):
        self.lyr.height = max(self.lyr.texture_size[1] + dp(16), self.lyr_scroll.height)

    def set_lyrics_text(self, text):
        self.lyr.text = escape_markup(text)

    def lyr_cache_base(self, path):
        d = os.path.join(self.user_data_dir, "lyrics")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
        key = "%08x" % (zlib.crc32(self.enc(path).encode("utf-8")) & 0xffffffff)
        old = os.path.join(d, "%08x" % (zlib.crc32(path.encode("utf-8")) & 0xffffffff))
        new = os.path.join(d, key)
        for suffix in (".lrc", ".txt"):
            if old != new and os.path.exists(old + suffix) and not os.path.exists(new + suffix):
                try:
                    shutil.copyfile(old + suffix, new + suffix)
                except OSError:
                    pass
        return new

    def _read_lyrics_files(self, bases):
        for base in bases:
            try:
                if os.path.exists(base + ".lrc"):
                    parsed = parse_lrc(read_text(base + ".lrc"))
                    if parsed:
                        return [t for t, _ in parsed], [l or "..." for _, l in parsed]
                if os.path.exists(base + ".txt"):
                    lines = read_text(base + ".txt").splitlines()
                    if lines:
                        return [], lines
            except Exception:
                pass
        return [], []

    def load_lyrics(self, path):
        self.lines, self.times, self.last_line = [], [], -1
        self.times, self.lines = self._read_lyrics_files(
            [os.path.splitext(path)[0], self.lyr_cache_base(path)])
        self.lyr_scroll.scroll_y = 1
        if self.times:
            self.render_synced(-1)
        elif self.lines:
            self.set_lyrics_text("\n".join(self.lines))
        elif path in self._lyr_memory:
            self._apply_downloaded_lyrics(path, self._lyr_memory[path])
        elif path in self._lyr_miss:
            self.set_lyrics_text("No lyrics found for this song.\nPut a .lrc or .txt file with the\nsame name next to it.")
        else:
            self.set_lyrics_text("Searching lyrics...")
            self.fetch_lyrics(path)

    def fetch_lyrics(self, path):
        if path in self._lyr_pending:
            return
        self._lyr_pending.add(path)
        title, artist, _ = self.info(path)
        with self.lock:
            try:
                dur = self.sound.length() if self.sound else 0
            except Exception:
                dur = 0
        base = self.lyr_cache_base(path)

        def work():
            try:
                res = find_lyrics(title, artist, dur)
            except Exception:
                Clock.schedule_once(lambda dt: self._lyrics_failed(path, True), 0)
                return
            if not res:
                Clock.schedule_once(lambda dt: self._lyrics_failed(path, False), 0)
                return
            try:
                with open(base + "." + res[0], "w", encoding="utf-8") as f:
                    f.write(res[1])
            except Exception:
                pass
            Clock.schedule_once(lambda dt: self._lyrics_ready(path, res), 0)

        threading.Thread(target=work, daemon=True).start()

    def _current_path(self):
        return self.songs[self.cur] if 0 <= self.cur < len(self.songs) else None

    def _lyrics_ready(self, path, result):
        self._lyr_pending.discard(path)
        self._lyr_memory[path] = result
        if self._current_path() == path:
            self._apply_downloaded_lyrics(path, result)

    def _apply_downloaded_lyrics(self, path, result):
        kind, text = result
        parsed = parse_lrc(text) if kind == "lrc" else []
        self.last_line = -1
        self.times = [t for t, _ in parsed]
        self.lines = [line or "..." for _, line in parsed] if parsed else text.splitlines()
        if self.times:
            self.render_synced(-1)
        else:
            self.set_lyrics_text("\n".join(self.lines))

    def _lyrics_failed(self, path, offline):
        self._lyr_pending.discard(path)
        if not offline:
            self._lyr_miss.add(path)
        if self._current_path() == path and not self.lines:
            self.set_lyrics_text("Can't load lyrics (no internet?)." if offline
                                 else "No lyrics found for this song.\nPut a .lrc or .txt file with the\nsame name next to it.")

    def render_synced(self, idx):
        start = max(0, idx - 1)
        parts = []
        for j in range(start, min(len(self.lines), start + 6)):
            t = escape_markup(self.lines[j])
            if j == idx:
                parts.append("[b][size=%d][color=ffffff]%s[/color][/size][/b]" % (int(sp(20)), t))
            else:
                parts.append(t)
        self.lyr.text = "\n".join(parts)

    def sync_lyrics(self, sec):
        if not self.times:
            return
        idx = bisect_right(self.times, sec) - 1
        if idx != self.last_line:
            self.last_line = idx
            self.render_synced(idx)


if __name__ == "__main__":
    try:
        crumb("main: module loaded, starting app")
        ExceptionManager.add_handler(SafeHandler())
        AuraProIOSApp().run()
    except Exception:
        import traceback
        log_error(traceback.format_exc())
        raise
