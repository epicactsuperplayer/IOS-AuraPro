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
import threading
import urllib.parse
import urllib.request
from bisect import bisect_right

from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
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
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager, SlideTransition
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup, platform

IS_IOS = platform == "ios"
IS_ANDROID = platform == "android"


def hexc(h):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)) + (1,)


BG, ELEV, CARD = hexc("#121212"), hexc("#181818"), hexc("#282828")
WHITE, MUTED, GREEN = (1, 1, 1, 1), hexc("#b3b3b3"), hexc("#1db954")
CLEAR = (0, 0, 0, 0)
EXTS = ("*.mp3", "*.ogg", "*.wav", "*.flac", "*.m4a")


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
    # centre-crop a texture to a square so pictures are not stretched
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


# ---------- fonts for every language (Chinese, Japanese, Korean, Arabic, Thai, Hindi ...) ----------
MULTILANG = True      # set to False to switch the language fonts off completely

try:
    # Kivy's default font only has Latin/Greek/Cyrillic. Android ships Noto fonts for the rest, so
    # every label / text box switches to the right system font as soon as its text needs one.
    try:
        _HERE = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        _HERE = os.getcwd()
    _FONT_DIRS = ["/system/fonts", "/system/font", "/product/fonts", "/system_ext/fonts",
                  "/vendor/fonts", _HERE, os.getcwd()]
    _SCRIPTS = [
        ("cjk", [(0x1100, 0x11FF), (0x2E80, 0xA4CF), (0xAC00, 0xD7FF), (0xF900, 0xFAFF),
                 (0xFE30, 0xFE4F), (0xFF00, 0xFFEF), (0x20000, 0x2FA1F)],
         ["notosanscjk", "notosanssc", "notosansjp", "notosanskr", "notosanstc", "notosanshk",
          "sourcehansans", "droidsansfallback", "notoserifcjk", "miui", "hanyi"]),
        ("arabic", [(0x600, 0x6FF), (0x750, 0x77F), (0x8A0, 0x8FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)],
         ["notonaskharabic", "notosansarabic", "droidnaskh", "notokufiarabic"]),
        ("hebrew", [(0x590, 0x5FF)], ["notosanshebrew", "droidsanshebrew"]),
        ("armenian", [(0x530, 0x58F)], ["notosansarmenian"]),
        ("devanagari", [(0x900, 0x97F)], ["notosansdevanagari", "lohitdevanagari"]),
        ("bengali", [(0x980, 0x9FF)], ["notosansbengali"]),
        ("gurmukhi", [(0xA00, 0xA7F)], ["notosansgurmukhi"]),
        ("gujarati", [(0xA80, 0xAFF)], ["notosansgujarati"]),
        ("tamil", [(0xB80, 0xBFF)], ["notosanstamil"]),
        ("telugu", [(0xC00, 0xC7F)], ["notosanstelugu"]),
        ("kannada", [(0xC80, 0xCFF)], ["notosanskannada"]),
        ("malayalam", [(0xD00, 0xD7F)], ["notosansmalayalam"]),
        ("sinhala", [(0xD80, 0xDFF)], ["notosanssinhala"]),
        ("thai", [(0xE00, 0xE7F)], ["notosansthai", "droidsansthai"]),
        ("lao", [(0xE80, 0xEFF)], ["notosanslao"]),
        ("myanmar", [(0x1000, 0x109F)], ["notosansmyanmar"]),
        ("georgian", [(0x10A0, 0x10FF)], ["notosansgeorgian"]),
        ("ethiopic", [(0x1200, 0x139F)], ["notosansethiopic"]),
        ("khmer", [(0x1780, 0x17FF)], ["notosanskhmer"]),
    ]
    _BAD = ("bold", "italic", "thin", "light", "black", "condensed", "medium", "semibold")
    _FONTS = {}
    _FONT_FILES = []
    _FONT_MANAGED = set()
    _FONT_DEFAULT = getattr(Label.font_name, "defaultvalue", "Roboto")
    _FONT_CACHE = {}


    def _guard_dir():
        import tempfile
        for d in (_HERE, tempfile.gettempdir(), os.getcwd()):
            try:
                t = os.path.join(d, ".aura_probe")
                with open(t, "w") as f:
                    f.write("1")
                os.remove(t)
                return d
            except Exception:
                continue
        return None


    _GD = _guard_dir()
    _G_TRY = os.path.join(_GD, ".aura_font_try") if _GD else None
    _G_OFF = os.path.join(_GD, ".aura_font_off") if _GD else None
    _FONT_OFF = not MULTILANG
    try:
        if _G_OFF and os.path.exists(_G_OFF):
            _FONT_OFF = True                      # delete the .aura_font_off file to switch fonts back on
        elif _G_TRY and os.path.exists(_G_TRY):   # last run never reached "all fine" -> switch off
            open(_G_OFF, "w").write("fonts disabled after a crash")
            os.remove(_G_TRY)
            _FONT_OFF = True
    except Exception:
        pass


    def _guard_begin():
        try:
            if _G_TRY and not os.path.exists(_G_TRY):
                open(_G_TRY, "w").write("1")
                Clock.schedule_once(_guard_end, 8)   # survived 8 s with the font -> all good
        except Exception:
            pass


    def _guard_end(dt):
        try:
            if _G_TRY and os.path.exists(_G_TRY):
                os.remove(_G_TRY)
        except Exception:
            pass


    def _font_files():
        if not _FONT_FILES:
            for d in _FONT_DIRS:
                try:
                    for f in sorted(os.listdir(d)):
                        if f.lower().endswith((".ttf", ".otf", ".ttc")):
                            _FONT_FILES.append(os.path.join(d, f))
                except Exception:
                    pass
            _FONT_FILES.append("")           # marks "scanned"
        return _FONT_FILES


    def _font_ok(path):
        """only accept a font that really renders; a broken font must never stop the app"""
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
        for f in files:                       # your own font next to the script wins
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
        """path of a system font if `text` needs one, else None (= default font)"""
        if not text or _FONT_OFF:
            return None
        if text in _FONT_CACHE:
            return _FONT_CACHE[text]
        res = None
        for ch in text:
            o = ord(ch)
            if o < 0x530 or 0x1E00 <= o < 0x2C00 or o >= 0x1F000 and o < 0x20000:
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
                _guard_begin()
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


    _texture_update.__name__ = "texture_update"      # Kivy's clock looks the method up by name
    _texture_update.__qualname__ = "Label.texture_update"
    Label.texture_update = _texture_update


    def multilang_input(ti):
        """make a TextInput show/typed CJK etc. correctly"""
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
except Exception:      # the player must always start, whatever happens with fonts
    def font_for(text):
        return None

    def multilang_input(ti):
        return ti


# ---------- automatic lyrics (LRCLIB: free, synced, no account) ----------
_JUNK = re.compile(r"[\(\[\{][^\)\]\}]*[\)\]\}]|[\u3010\uff08\u300c\u300e\u300a\u3008][^\u3011\uff09\u300d\u300f\u300b\u3009]*[\u3011\uff09\u300d\u300f\u300b\u3009]|\b(official|lyrics?|video|audio|hd|hq|4k|slowed|reverb|sped up|nightcore)\b.*$", re.I)


def clean_name(t):
    t = _JUNK.sub(" ", t or "")
    t = re.sub(r"\s+-\s+topic$", "", t.strip(), flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" -_|")
    return t


def _http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "AuraPro/1.0 (Bytestorm music player)"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def find_lyrics(title, artist, duration):
    """returns (kind, text) with kind 'lrc' or 'txt', or None"""
    t, a = clean_name(title), clean_name(artist)
    if a.lower() in ("unknown artist", "unknown", ""):
        a = ""
    base = "https://lrclib.net/api/"

    def pick(items):
        best, score = None, None
        for it in items or []:
            if it.get("instrumental"):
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
        except Exception as e:      # 404 = not found, network errors = try next / report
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


# ---------- audio engines: Android MediaPlayer first, Kivy audio as backup ----------
class AndroidEngine:
    def __init__(self, path, on_done=None, loop=False):
        from jnius import autoclass
        MediaPlayer = autoclass("android.media.MediaPlayer")
        self.mp = MediaPlayer()
        self.mp.setDataSource(path)
        self.mp.prepare()
        self.finished = False
        self._on_done = on_done
        self._done = None
        try:
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            self.mp.setWakeMode(act, 1)          # PARTIAL_WAKE_LOCK: keep playing with screen off
        except Exception:
            pass
        self.set_loop(loop)
        if on_done:
            try:
                from jnius import PythonJavaClass, java_method

                eng_ref = self

                class Done(PythonJavaClass):
                    __javainterfaces__ = ["android/media/MediaPlayer$OnCompletionListener"]

                    @java_method("(Landroid/media/MediaPlayer;)V")
                    def onCompletion(self, mp):
                        if eng_ref._on_done and not eng_ref.finished:
                            eng_ref._on_done(eng_ref)

                self._done = Done()
                self.mp.setOnCompletionListener(self._done)
            except Exception:
                self._done = None

    def set_loop(self, flag):
        # native looping: MediaPlayer restarts the track itself, no gap / no rebuild
        self.mp.setLooping(bool(flag))

    def start(self):
        self.mp.start()

    def pause(self):
        self.mp.pause()

    def resume(self):
        self.mp.start()

    def seek(self, sec):
        self.mp.seekTo(int(max(0.0, sec) * 1000))

    def pos(self):
        return self.mp.getCurrentPosition() / 1000.0

    def length(self):
        return self.mp.getDuration() / 1000.0

    def playing(self):
        return bool(self.mp.isPlaying())

    def release(self):
        self.finished = True
        self._on_done = None
        try:
            self.mp.stop()
        except Exception:
            pass
        self.mp.release()


class KivyEngine:
    def __init__(self, path, on_done=None, loop=False):
        self.s = SoundLoader.load(path)
        if not self.s:
            raise RuntimeError("Kivy can't load this file")
        self.saved = 0.0
        self.is_paused = False
        self.finished = False
        self._loop = bool(loop)
        self._on_done = on_done
        self.set_loop(self._loop)
        if on_done and hasattr(self.s, "bind"):
            try:
                self.s.bind(on_stop=self._handle_stop)
            except Exception:
                pass

    def _handle_stop(self, *_):
        if self.finished or self.is_paused or self._loop:
            return
        length = self.length()
        pos = self.pos()
        if length <= 0 or pos >= max(0.0, length - 0.8):
            if self._on_done:
                self._on_done(self)

    def set_loop(self, flag):
        self._loop = bool(flag)
        try:
            self.s.loop = self._loop
        except Exception:
            pass

    def start(self):
        self.is_paused = False
        self.s.play()

    def pause(self):
        self.saved = self.s.get_pos() or 0.0
        self.is_paused = True
        self.s.stop()

    def resume(self):
        self.is_paused = False
        self.s.play()
        try:
            self.s.seek(self.saved)
        except Exception:
            pass

    def seek(self, sec):
        sec = max(0.0, sec)
        self.saved = sec
        try:
            self.s.seek(sec)
        except Exception:
            pass

    def pos(self):
        return self.saved if self.is_paused else (self.s.get_pos() or 0.0)

    def length(self):
        return self.s.length or 0.0

    def playing(self):
        return self.s.state == "play"

    def release(self):
        self.finished = True
        self._on_done = None
        try:
            self.s.stop()
            self.s.unload()
        except Exception:
            pass


# ---------- notification with media buttons (like the Spotify one) ----------
class Notifier:
    ACTS = ("com.pocket.player.PREV", "com.pocket.player.PLAY", "com.pocket.player.NEXT")

    def __init__(self, on_action):
        self.ready = False
        self.buttons = False
        self.on_action = on_action
        self._bmp = {}
        self.status = "Notification: starting"
        if not IS_ANDROID:
            self.status = ""
            return
        try:
            self._setup()
        except Exception as e:
            self.status = "Notification unavailable: " + str(e).replace("\n", " ")[:90]

    def _setup(self):
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        self.act = PythonActivity.mActivity
        Context = autoclass("android.content.Context")
        self.nm = self.act.getSystemService(Context.NOTIFICATION_SERVICE)
        self.sdk = autoclass("android.os.Build$VERSION").SDK_INT
        if self.sdk >= 26:
            NC = autoclass("android.app.NotificationChannel")
            NM = autoclass("android.app.NotificationManager")
            self.nm.createNotificationChannel(NC("pocket_player", "Playback", NM.IMPORTANCE_LOW))
        self.ready = True
        self.status = "Notification: on (no buttons)"
        try:
            self._receiver()
            self.buttons = True
            self.status = "Notification buttons: on"
        except Exception as e:
            self.status = "Notification buttons unavailable: " + str(e).replace("\n", " ")[:240]

    def _receiver(self):
        errs = []
        for how in ("app", "context-loader", "default", "p4a"):
            try:
                self._make_receiver(how)
                return
            except Exception as e:
                errs.append("%s: %s" % (how, str(e).replace("\n", " ")[:70]))
                self._drop_receiver()
        raise RuntimeError(" | ".join(errs))

    def _drop_receiver(self):
        recv = getattr(self, "_recv", None)
        self._recv = None
        self._cb = None
        if recv is None:
            return
        try:
            if hasattr(recv, "stop"):
                recv.stop()
            else:
                self.act.unregisterReceiver(recv)
        except Exception:
            pass

    def _make_receiver(self, how):
        from jnius import autoclass, PythonJavaClass, java_method
        on_action = self.on_action
        IntentFilter = autoclass("android.content.IntentFilter")

        if how == "p4a":
            from android.broadcast import BroadcastReceiver
            self._recv = BroadcastReceiver(
                lambda context, intent: on_action(intent.getAction()),
                actions=list(self.ACTS))
            self._recv.start()
            return

        if how == "context-loader":
            Thread = autoclass("java.lang.Thread")
            Thread.currentThread().setContextClassLoader(self.act.getClass().getClassLoader())

        iface = "org/kivy/android/GenericBroadcastReceiverCallback"
        if how == "app":
            class Cb(PythonJavaClass):
                __javainterfaces__ = [iface]
                __javacontext__ = "app"

                @java_method("(Landroid/content/Context;Landroid/content/Intent;)V")
                def onReceive(self, context, intent):
                    on_action(intent.getAction())
        else:
            class Cb(PythonJavaClass):
                __javainterfaces__ = [iface]

                @java_method("(Landroid/content/Context;Landroid/content/Intent;)V")
                def onReceive(self, context, intent):
                    on_action(intent.getAction())

        GBR = autoclass("org.kivy.android.GenericBroadcastReceiver")
        self._cb = Cb()
        self._recv = GBR(self._cb)
        f = IntentFilter()
        for a in self.ACTS:
            f.addAction(a)
        try:
            if self.sdk >= 33:
                self.act.registerReceiver(self._recv, f, 4)   # 4 = RECEIVER_NOT_EXPORTED
            else:
                self.act.registerReceiver(self._recv, f)
        except Exception:
            self.act.registerReceiver(self._recv, f)

    def _bitmap(self, path):
        """cover picture (or the Aura logo) as a 256x256 square Bitmap for the notification"""
        key = path or "__logo__"
        if key in self._bmp:
            return self._bmp[key]
        bmp = None
        try:
            from jnius import autoclass
            BF = autoclass("android.graphics.BitmapFactory")
            Bitmap = autoclass("android.graphics.Bitmap")
            src = path
            if not (src and os.path.exists(src)):
                src = os.path.join(self.act.getCacheDir().getAbsolutePath(), "aura_logo.png")
                if not os.path.exists(src):
                    with open(src, "wb") as f:
                        f.write(base64.b64decode("".join(LOGO_B64)))
            opts = BF.Options()
            opts.inJustDecodeBounds = True
            BF.decodeFile(src, opts)
            side = min(opts.outWidth, opts.outHeight)
            opts2 = BF.Options()
            opts2.inSampleSize = max(1, side // 512)
            raw = BF.decodeFile(src, opts2)
            if raw is not None:
                w, h = raw.getWidth(), raw.getHeight()
                sq = min(w, h)
                crop = Bitmap.createBitmap(raw, (w - sq) // 2, (h - sq) // 2, sq, sq)
                bmp = Bitmap.createScaledBitmap(crop, 256, 256, True)
        except Exception as e:
            self.status = "Cover error: " + str(e).replace("\n", " ")[:120]
        if len(self._bmp) > 12:
            self._bmp.clear()
        self._bmp[key] = bmp
        return bmp

    def show(self, title, text, playing, cover=""):
        if not self.ready:
            return
        try:
            from jnius import autoclass
            Builder = autoclass("android.app.Notification$Builder")
            PI = autoclass("android.app.PendingIntent")
            Intent = autoclass("android.content.Intent")
            drawable = autoclass("android.R$drawable")
            flags = PI.FLAG_UPDATE_CURRENT
            if self.sdk >= 23:
                flags |= PI.FLAG_IMMUTABLE
            b = Builder(self.act, "pocket_player") if self.sdk >= 26 else Builder(self.act)
            b.setSmallIcon(drawable.ic_media_play)
            b.setContentTitle(title)
            b.setContentText(text)
            bmp = self._bitmap(cover)
            if bmp is not None:
                b.setLargeIcon(bmp)
            b.setOngoing(bool(playing))
            b.setOnlyAlertOnce(True)
            b.setVisibility(1)
            try:
                ci = Intent(self.act, self.act.getClass())
                ci.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_NEW_TASK)
                b.setContentIntent(PI.getActivity(self.act, 0, ci, flags))
            except Exception:
                pass
            if self.buttons:
                icons = (drawable.ic_media_previous,
                         drawable.ic_media_pause if playing else drawable.ic_media_play,
                         drawable.ic_media_next)
                labels = ("Previous", "Pause" if playing else "Play", "Next")
                JString = autoclass("java.lang.String")
                for n, act_name in enumerate(self.ACTS):
                    it = Intent(act_name)
                    it.setPackage(self.act.getPackageName())
                    pi = PI.getBroadcast(self.act, n + 1, it, flags)
                    self._add_action(b, int(icons[n]), JString(labels[n]), pi)
                try:
                    Style = autoclass("android.app.Notification$MediaStyle")
                    st = Style()
                    try:
                        st.setShowActionsInCompactView(0, 1, 2)
                    except Exception:
                        st.setShowActionsInCompactView([0, 1, 2])
                    b.setStyle(st)
                except Exception:
                    pass
            self.nm.notify(1, b.build())
        except Exception as e:
            self.status = "Notification error: " + str(e).replace("\n", " ")[:240]

    def _add_action(self, b, icon, label, pi):
        """pyjnius can't always pick the right addAction overload, so try several."""
        errs = []
        try:                                   # classic int-icon overload
            b.addAction(icon, label, pi)
            return
        except Exception as e:
            errs.append(str(e)[:60])
        try:                                   # modern overload: Icon + Notification.Action
            from jnius import autoclass
            Icon = autoclass("android.graphics.drawable.Icon")
            AB = autoclass("android.app.Notification$Action$Builder")
            ic = Icon.createWithResource(self.act, icon)
            b.addAction(AB(ic, label, pi).build())
            return
        except Exception as e:
            errs.append(str(e)[:60])
        raise RuntimeError("addAction failed: " + " | ".join(errs))

    def hide(self):
        if self.ready:
            try:
                self.nm.cancel(1)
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


class ArtBox(Label):
    bg = ListProperty([0.3, 0.3, 0.3, 1])
    tex = ObjectProperty(None, allownone=True)

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(*self.bg)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(4)])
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
            Rectangle(pos=self.pos, size=(self.width * max(0.0, min(1.0, self.frac)), self.height))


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
        if self.collide_point(*touch.pos):
            self.dragging = True
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        res = super().on_touch_up(touch)
        if self.dragging:
            self.dragging = False
            app = App.get_running_app()
            if app:
                app.seek(max(0.0, min(1.0, float(self.value))))
        return res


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


class PocketPlayer(App):
    AUDIO = (".mp3", ".ogg", ".wav", ".flac", ".m4a", ".aac", ".opus")
    REQ = 4242
    REQ_IMG = 4243
    IFACE = "org/kivy/android/PythonActivity$ActivityResultListener"

    def build(self):
        try:
            return self._build()
        except Exception:
            import traceback
            tb = traceback.format_exc()
            print(tb)
            return Label(text=tb, font_size=sp(12), color=(1, 0.5, 0.5, 1),
                         halign="left", valign="top", markup=False,
                         text_size=(Window.width - dp(20), None))

    def _build(self):
        self.title = "Aura Pro Music Player by Bytestorm"
        Window.clearcolor = BG
        self.songs, self.cur = [], -1
        self.meta = {}
        self._img_cb = None
        self.sound, self.paused = None, False
        self.lock = threading.RLock()
        self._lyr_miss = set()
        self.play_error = None
        self.shuffle_on = self.repeat_on = False
        self.lines, self.times, self.last_line = [], [], -1
        self.started = 0.0

        self.sm = ScreenManager(transition=SlideTransition(duration=0.22))
        lib = Screen(name="library")
        lib.add_widget(self.build_library())
        ply = Screen(name="player")
        ply.add_widget(self.build_player())
        self.sm.add_widget(lib)
        self.sm.add_widget(ply)

        self.notifier = Notifier(self.remote)
        self.status.text = self.notifier.status

        self.load_lib()
        self.refresh()
        Clock.schedule_interval(self.tick, 0.3)
        threading.Thread(target=self.watchdog, daemon=True).start()
        return self.sm

    def on_start(self):
        if not IS_ANDROID:
            return
        try:
            from android.permissions import request_permissions
            request_permissions(["android.permission.READ_EXTERNAL_STORAGE",
                                 "android.permission.READ_MEDIA_AUDIO",
                                 "android.permission.POST_NOTIFICATIONS"])
        except Exception:
            pass

    def on_pause(self):
        return True      # keep running (and playing) when you switch apps

    def on_resume(self):
        pass

    def show(self, name, direction):
        self.sm.transition.direction = direction
        self.sm.current = name

    # ----- Library screen -----
    def build_library(self):
        box = BoxLayout(orientation="vertical", padding=(dp(16), dp(28), dp(16), dp(10)), spacing=dp(6))
        head = BoxLayout(size_hint_y=None, height=dp(52))
        head.add_widget(KImage(texture=logo_tex(), size_hint_x=None, width=dp(44)))
        titles = BoxLayout(orientation="vertical", padding=(dp(10), dp(6), 0, dp(6)))
        titles.add_widget(lbl("Aura Pro", 20, WHITE, True))
        titles.add_widget(lbl("Music Player by Bytestorm", 11, MUTED))
        head.add_widget(titles)
        plus = Icon("plus", size_hint_x=None, width=dp(46))
        plus.bind(on_release=lambda *_: self.add_music())
        head.add_widget(plus)
        box.add_widget(head)

        self.count_lbl = lbl("No songs yet. Tap + to add music", 13, MUTED, size_hint_y=None, height=dp(22))
        box.add_widget(self.count_lbl)

        self.list_scroll = ScrollView()
        self.grid = GridLayout(cols=1, size_hint_y=None, spacing=dp(2))
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.list_scroll.add_widget(self.grid)
        box.add_widget(self.list_scroll)

        self.status = lbl("", 10, MUTED, size_hint_y=None, height=dp(16))
        box.add_widget(self.status)

        # mini player
        self.mini = TapCard(orientation="vertical", size_hint_y=None, height=0, opacity=0,
                            bg=CARD, radius=dp(8), disabled=True)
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
        return box

    def set_mini(self, on):
        if on:
            self.mini.height, self.mini.opacity, self.mini.disabled = dp(66), 1, False
        else:
            self.mini.height, self.mini.opacity, self.mini.disabled = 0, 0, True

    def make_row(self, i, path):
        nm, artist, cover = self.info(path)
        tex = tex_of(cover)
        with self.lock:
            on = (i == self.cur)
        row = TapCard(orientation="horizontal", size_hint_y=None, height=dp(64),
                      spacing=dp(12), padding=(0, dp(6)), bg=CLEAR, radius=dp(6))
        art = ArtBox(text="" if tex else (nm[:1].upper() or "?"), bold=True, font_size=sp(20),
                     bg=art_color(nm), tex=tex, size_hint_x=None, width=dp(52))
        col = BoxLayout(orientation="vertical")
        col.add_widget(lbl(nm, 16, GREEN if on else WHITE))
        col.add_widget(lbl(artist, 13, MUTED))
        x = Icon("x", color=MUTED, size_hint_x=None, width=dp(36))
        x.bind(on_release=lambda *_, i=i: self.remove(i))
        row.add_widget(art)
        row.add_widget(col)
        row.add_widget(x)
        row.bind(on_release=lambda *_, i=i: self.play(i))
        return row

    def refresh(self):
        self.grid.clear_widgets()
        with self.lock:
            songs = list(self.songs)
        for i, p in enumerate(songs):
            self.grid.add_widget(self.make_row(i, p))
        n = len(songs)
        self.count_lbl.text = ("%d song%s" % (n, "" if n == 1 else "s")) if n else "No songs yet. Tap + to add music"

    # ----- Now Playing screen -----
    def build_player(self):
        box = BoxLayout(orientation="vertical", padding=(dp(22), dp(28), dp(22), dp(20)), spacing=dp(8))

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
            with self.lock:
                payload = {"songs": list(self.songs), "meta": dict(self.meta)}
            with open(self.lib_path(), "w", encoding="utf-8") as f:
                json.dump(payload, f)
        except Exception:
            pass

    def load_lib(self):
        try:
            with open(self.lib_path(), encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                data = {"songs": data, "meta": {}}
            with self.lock:
                self.songs = [p for p in data.get("songs", []) if os.path.exists(p)]
                self.meta = data.get("meta", {})
        except Exception:
            with self.lock:
                self.songs, self.meta = [], {}

    def info(self, path):
        with self.lock:
            m = dict(self.meta.get(path, {}))
        title = m.get("title") or os.path.splitext(os.path.basename(path))[0]
        artist = m.get("artist") or "Unknown artist"
        return title, artist, m.get("cover", "")

    def remove(self, i):
        with self.lock:
            if not (0 <= i < len(self.songs)):
                return
            if i == self.cur:
                self.drop_sound()
                self.cur, self.paused = -1, False
            elif i < self.cur:
                self.cur -= 1
            self.songs.pop(i)
        self.save_lib()
        self.refresh()
        self.sync_ui()

    # ----- picking music with the Android Files picker -----
    def add_music(self):
        errors = []
        try:
            if not IS_ANDROID:
                raise RuntimeError("not Android")
            self.system_picker()
            return
        except Exception as e:
            errors.append("direct: %s" % str(e).replace("\n", " ")[:600])
        try:
            from plyer import filechooser
            filechooser.open_file(
                on_selection=lambda sel: Clock.schedule_once(lambda dt: self.picked(sel)),
                multiple=True, filters=[["Audio"] + list(EXTS)], title="Choose music")
            return
        except Exception as e:
            errors.append("plyer: %s" % str(e).replace("\n", " ")[:200])
        self.fallback_picker("\n".join(errors))

    def _make_listener(self, ctx):
        from jnius import PythonJavaClass, java_method
        cb = self._on_result
        iface = self.IFACE
        if ctx == "app":
            class Listener(PythonJavaClass):
                __javainterfaces__ = [iface]
                __javacontext__ = "app"

                @java_method("(IILandroid/content/Intent;)V")
                def onActivityResult(self, requestCode, resultCode, data):
                    cb(requestCode, resultCode, data)
        else:
            class Listener(PythonJavaClass):
                __javainterfaces__ = [iface]

                @java_method("(IILandroid/content/Intent;)V")
                def onActivityResult(self, requestCode, resultCode, data):
                    cb(requestCode, resultCode, data)
        return Listener()

    def _register_listener(self, PythonActivity, act):
        from jnius import autoclass
        errs = []
        for ctx in ("app", "context-loader", "default"):
            try:
                if ctx == "context-loader":
                    Thread = autoclass("java.lang.Thread")
                    Thread.currentThread().setContextClassLoader(act.getClass().getClassLoader())
                listener = self._make_listener("app" if ctx == "app" else None)
                try:
                    PythonActivity.registerActivityResultListener(listener)
                except Exception:
                    act.registerActivityResultListener(listener)
                self._listener = listener
                return
            except Exception as e:
                errs.append("%s: %s" % (ctx, str(e).replace("\n", " ")[:150]))
        raise RuntimeError(" | ".join(errs))

    def system_picker(self, image=False):
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Intent = autoclass("android.content.Intent")
        act = PythonActivity.mActivity
        intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        if image:
            intent.setType("image/*")
        else:
            intent.setType("*/*")   # lets you also tick a .lrc lyrics file next to the song
            intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, True)
        if not getattr(self, "_listener", None):
            self._register_listener(PythonActivity, act)
        act.startActivityForResult(intent, self.REQ_IMG if image else self.REQ)

    def _on_result(self, request, result, data):
        if request not in (self.REQ, self.REQ_IMG):
            return
        if result != -1 or data is None:      # -1 = RESULT_OK
            return
        uris = []
        clip = data.getClipData()
        if clip is not None:
            for i in range(clip.getItemCount()):
                uris.append(clip.getItemAt(i).getUri())
        elif data.getData() is not None:
            uris.append(data.getData())
        if not uris:
            return
        if request == self.REQ_IMG:
            threading.Thread(target=self._copy_image, args=(uris[0],), daemon=True).start()
        else:
            threading.Thread(target=self._copy_uris, args=(uris,), daemon=True).start()

    def _copy_image(self, uri):
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            cr = PythonActivity.mActivity.getContentResolver()
            name = None
            cur = cr.query(uri, None, None, None, None)
            if cur is not None:
                if cur.moveToFirst():
                    idx = cur.getColumnIndex("_display_name")
                    if idx >= 0:
                        name = cur.getString(idx)
                cur.close()
            ext = os.path.splitext(name or "")[1].lower()
            if ext not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
                ext = ".jpg"
            folder = os.path.join(self.user_data_dir, "covers")
            os.makedirs(folder, exist_ok=True)
            dst = os.path.join(folder, "cover_%d%s" % (int(time.time() * 1000), ext))
            pfd = cr.openFileDescriptor(uri, "r")
            fd = pfd.detachFd()
            with os.fdopen(fd, "rb") as src, open(dst, "wb") as out:
                shutil.copyfileobj(src, out, 1024 * 256)
            Clock.schedule_once(lambda dt: self._img_done(dst))
        except Exception:
            pass

    def _img_done(self, path):
        cb, self._img_cb = self._img_cb, None
        if cb:
            cb(path)

    def pick_image(self, cb):
        self._img_cb = cb
        try:
            if not IS_ANDROID:
                raise RuntimeError("not Android")
            self.system_picker(image=True)
        except Exception:
            self.fallback_image_picker()

    def start_dir(self):
        if IS_IOS:
            # app sandbox: Documents is where Files-app / iTunes-shared audio lands
            d = os.path.join(os.path.expanduser("~"), "Documents")
            return d if os.path.isdir(d) else self.user_data_dir
        start = "/storage/emulated/0"
        return start if os.path.exists(start) else os.path.expanduser("~")

    def fallback_image_picker(self):
        start = self.start_dir()
        fc = FileChooserListView(path=start, filters=["*.png", "*.jpg", "*.jpeg", "*.webp"])
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        box.add_widget(fc)
        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
        pop = Popup(title="Choose picture", content=box, size_hint=(0.96, 0.9))

        def use():
            if fc.selection:
                self._img_done(fc.selection[0])
            pop.dismiss()

        for text, cb, bg, fg in (("Cancel", pop.dismiss, CARD, WHITE), ("Use", use, GREEN, BG)):
            b = Button(text=text, bold=True, background_normal="", background_down="",
                       background_color=bg, color=fg)
            b.bind(on_release=lambda *_, cb=cb: cb())
            row.add_widget(b)
        box.add_widget(row)
        pop.open()

    def _copy_uris(self, uris):
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        cr = PythonActivity.mActivity.getContentResolver()
        folder = os.path.join(self.user_data_dir, "music")
        os.makedirs(folder, exist_ok=True)
        added = []
        for uri in uris:
            try:
                name = None
                cur = cr.query(uri, None, None, None, None)
                if cur is not None:
                    if cur.moveToFirst():
                        idx = cur.getColumnIndex("_display_name")
                        if idx >= 0:
                            name = cur.getString(idx)
                    cur.close()
                name = re.sub(r'[\\/:*?"<>|]', "_", name or "track_%d.mp3" % len(added))
                dst = os.path.join(folder, name)
                pfd = cr.openFileDescriptor(uri, "r")
                fd = pfd.detachFd()
                with os.fdopen(fd, "rb") as src, open(dst, "wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 256)
                if name.lower().endswith(self.AUDIO):
                    added.append(dst)
            except Exception:
                continue
        Clock.schedule_once(lambda dt: self.picked(added))

    def picked(self, sel):
        if not sel:
            return
        with self.lock:
            for p in sel:
                if p and p not in self.songs:
                    self.songs.append(p)
            should_autoplay = self.cur < 0 and bool(self.songs)
        self.save_lib()
        self.refresh()
        if should_autoplay:
            self.play(0)

    def fallback_picker(self, why=""):
        start = self.start_dir()
        fc = FileChooserListView(path=start, multiselect=True, filters=list(EXTS))
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        if why:
            note = Label(text="File picker failed:\n" + why, font_size=sp(10),
                         color=(1, 0.6, 0.5, 1), size_hint_y=None, height=dp(170),
                         halign="left", valign="top")
            note.bind(size=lambda w, s: setattr(w, "text_size", (s[0], s[1])))
            box.add_widget(note)
        box.add_widget(fc)
        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
        pop = Popup(title="Choose music", content=box, size_hint=(0.96, 0.9))

        def add():
            self.picked(fc.selection)
            pop.dismiss()

        for text, cb, bg, fg in (("Cancel", pop.dismiss, CARD, WHITE), ("Add", add, GREEN, BG)):
            b = Button(text=text, bold=True, background_normal="", background_down="",
                       background_color=bg, color=fg)
            b.bind(on_release=lambda *_, cb=cb: cb())
            row.add_widget(b)
        box.add_widget(row)
        pop.open()

    # ----- edit picture / name / creator -----
    def apply_info(self):
        with self.lock:
            idx = self.cur
            songs = list(self.songs)
        if not (0 <= idx < len(songs)):
            return
        t, a, c = self.info(songs[idx])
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
        with self.lock:
            idx = self.cur
            songs = list(self.songs)
        if not (0 <= idx < len(songs)):
            return
        path = songs[idx]
        title, artist, cover = self.info(path)
        with self.lock:
            m = dict(self.meta.get(path, {}))
        state = {"cover": cover}
        default_name = os.path.splitext(os.path.basename(path))[0]

        def mk(text, cb, bg=CARD, fg=WHITE):
            b = Button(text=text, bold=True, background_normal="", background_down="",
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
            with self.lock:
                if entry:
                    self.meta[path] = entry
                else:
                    self.meta.pop(path, None)
            self.save_lib()
            self.refresh()
            self.apply_info()
            self.sync_ui()
            pop.dismiss()

        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        row.add_widget(mk("Cancel", pop.dismiss))
        row.add_widget(mk("Save", save, GREEN, BG))
        box.add_widget(row)
        pop.open()

    # ----- playback -----
    def drop_sound(self):
        with self.lock:
            s = self.sound
            self.sound = None
        if s:
            try:
                s.release()
            except Exception:
                pass

    def make_engine(self, path):
        errs = []
        with self.lock:
            loop_flag = self.repeat_on
        for cls in ((AndroidEngine, KivyEngine) if IS_ANDROID else (KivyEngine,)):
            try:
                eng = cls(path, loop=loop_flag, on_done=self.on_track_end)
                return eng, errs
            except Exception as e:
                errs.append("%s: %s" % (cls.__name__, str(e).replace("\n", " ")[:160]))
        return None, errs

    # ---- audio-only operations (safe from any thread, never touch widgets) ----
    def play_audio(self, i):
        with self.lock:
            if not (0 <= i < len(self.songs)):
                return False
            p = self.songs[i]
            self.play_error = None
            if not os.path.exists(p):
                self.play_error = ("File not found", p)
                return False
            old_sound = self.sound
            self.sound = None
        if old_sound:
            try:
                old_sound.release()
            except Exception:
                pass
        eng, errs = self.make_engine(p)
        if not eng:
            with self.lock:
                self.play_error = ("Can't play this file", "\n".join(errs))
            return False
        with self.lock:
            if not (0 <= i < len(self.songs)) or self.songs[i] != p:
                eng.release()
                return False
            self.sound, self.cur, self.paused = eng, i, False
            eng.start()
            self.started = time.time()
        return True

    def toggle_audio(self):
        """returns True if a different track was started"""
        with self.lock:
            if not self.sound:
                has_songs = bool(self.songs)
            else:
                has_songs = False
        if not self.sound and has_songs:
            return self.play_audio(0)
        with self.lock:
            if not self.sound:
                return False
            if self.paused:
                self.sound.resume()
                self.started = time.time()
                self.paused = False
            else:
                self.sound.pause()
                self.paused = True
            return False

    def step_audio(self, d):
        with self.lock:
            n = len(self.songs)
            if not n:
                return False
            if self.shuffle_on:
                idx = random.randrange(n)
            else:
                idx = (self.cur + d) % n
        return self.play_audio(idx)

    def notify_now(self):
        with self.lock:
            s = self.sound
            idx = self.cur
            songs = list(self.songs)
            paused = self.paused
        if s is None or not (0 <= idx < len(songs)):
            return
        t, a, c = self.info(songs[idx])
        self.notifier.show(t, "Aura Pro - " + a, not paused, c)

    # ---- UI-side wrappers (main thread) ----
    def after_play(self):
        with self.lock:
            err = self.play_error
            idx = self.cur
            songs = list(self.songs)
        if err:
            self.title_lbl.text = err[0]
            self.set_lyrics_text(err[1])
            return
        if not (0 <= idx < len(songs)):
            return
        self.apply_info()
        self.load_lyrics(songs[idx])
        self.refresh()
        self.sync_ui()

    def play(self, i):
        if self.play_audio(i) or self.play_error:
            self.after_play()

    def toggle(self):
        changed = self.toggle_audio()
        self.notify_now()
        if changed:
            self.after_play()
        else:
            self.sync_ui()

    def step(self, d):
        if self.step_audio(d):
            self.notify_now()
            self.after_play()

    def seek(self, frac):
        frac = max(0.0, min(1.0, float(frac)))
        with self.lock:
            s = self.sound
        if s:
            length = s.length()
            if length > 0:
                s.seek(frac * length)

    # ---- track end (Java listener thread, Kivy stop callback, watchdog thread) ----
    def on_track_end(self, eng):
        need_ui_restart = False
        need_ui_after_play = False
        with self.lock:
            if eng is None or eng is not self.sound or eng.finished or self.paused:
                return
            if self.repeat_on:
                if time.time() - self.started < 1.0:
                    return
                try:
                    eng.seek(0)
                    eng.start()
                    self.started = time.time()
                    need_ui_restart = True
                except Exception:
                    eng.finished = True
                    if self.play_audio(self.cur):
                        need_ui_after_play = True
            else:
                eng.finished = True
                if self.step_audio(1):
                    need_ui_after_play = True

        if need_ui_restart:
            self.notify_now()
            Clock.schedule_once(lambda dt: self._after_restart(), 0)
        elif need_ui_after_play:
            self.notify_now()
            Clock.schedule_once(lambda dt: self.after_play(), 0)

    def _after_restart(self):
        self.last_line = -1
        self.seekbar.value = 0
        self.mini_line.frac = 0

    def watchdog(self):
        # independent of Kivy's clock, so next song / repeat also work with the screen off
        while True:
            time.sleep(0.5)
            try:
                with self.lock:
                    s = self.sound
                    paused = self.paused
                    started = self.started
                if s and not paused and not s.finished and time.time() - started > 1.0 and not s.playing():
                    self.on_track_end(s)
            except Exception:
                pass

    def remote(self, action):
        """notification buttons: handled directly, no waiting for the UI"""
        try:
            if not action:
                return
            changed = False
            if action.endswith("PREV"):
                changed = self.step_audio(-1)
            elif action.endswith("NEXT"):
                changed = self.step_audio(1)
            elif action.endswith("PLAY"):
                changed = self.toggle_audio()
            self.notify_now()
            Clock.schedule_once(lambda dt: self.after_play() if changed else self.sync_ui(), 0)
        except Exception as e:
            self.notifier.status = "Button error: " + str(e)[:120]

    def flip_shuffle(self):
        with self.lock:
            self.shuffle_on = not self.shuffle_on
            on = self.shuffle_on
        self.b_shuf.color = list(GREEN if on else MUTED)

    def flip_repeat(self):
        with self.lock:
            self.repeat_on = not self.repeat_on
            on = self.repeat_on
            s = self.sound
        self.b_rep.color = list(GREEN if on else MUTED)
        if s:
            try:
                s.set_loop(on)     # takes effect instantly, no interruption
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
            self.notify_now()
        else:
            self.notifier.hide()
            self.title_lbl.text = "Nothing playing"
        self.status.text = self.notifier.status

    def tick(self, dt):
        with self.lock:
            s = self.sound
            paused = self.paused
        if not s or paused:
            return
        try:
            pos, length = s.pos(), s.length()
            self.t_cur.text = fmt(pos)
            self.t_dur.text = fmt(length)
            if length > 0:
                frac = max(0.0, min(1.0, pos / length))
                self.mini_line.frac = frac
                if not self.seekbar.dragging:
                    self.seekbar.value = frac
            self.sync_lyrics(pos)
        except Exception:
            pass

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
        key = "%08x" % (zlib.crc32(path.encode("utf-8")) & 0xffffffff)
        return os.path.join(d, key)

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
        # 1) your own .lrc/.txt next to the song, 2) lyrics downloaded earlier
        self.times, self.lines = self._read_lyrics_files(
            [os.path.splitext(path)[0], self.lyr_cache_base(path)])
        self.lyr_scroll.scroll_y = 1
        if self.times:
            self.render_synced(-1)
        elif self.lines:
            self.set_lyrics_text("\n".join(self.lines))
        elif path in self._lyr_miss:
            self.set_lyrics_text("No lyrics found for this song.\nPut a .lrc or .txt file with the\nsame name next to it.")
        else:
            self.set_lyrics_text("Searching lyrics...")
            self.fetch_lyrics(path)

    def fetch_lyrics(self, path):
        title, artist, _ = self.info(path)
        try:
            with self.lock:
                s = self.sound
            dur = s.length() if s else 0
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
            Clock.schedule_once(lambda dt: self._lyrics_ready(path), 0)

        threading.Thread(target=work, daemon=True).start()

    def _current_path(self):
        with self.lock:
            return self.songs[self.cur] if 0 <= self.cur < len(self.songs) else None

    def _lyrics_ready(self, path):
        if self._current_path() == path:       # ignore if you already skipped to another song
            self.load_lyrics(path)

    def _lyrics_failed(self, path, offline):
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
        PocketPlayer().run()
    except Exception:
        import traceback
        tb = traceback.format_exc()
        print(tb)
        dirs = [os.getcwd()]
        try:
            dirs.insert(0, os.path.dirname(os.path.abspath(__file__)))
        except Exception:
            pass
        for d in dirs:
            try:
                with open(os.path.join(d, "aura_error.txt"), "w", encoding="utf-8") as f:
                    f.write(tb)
                break
            except Exception:
                continue
        raise
