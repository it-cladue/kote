# =====================================================================
# WEB YONETIM PANELI — Telegram Kampanya Botu
# Bot ile AYNI surecte, ayri is parcaciginda calisir (bot.py post_init'ten
# baslatilir). Harici kutuphane gerektirmez (yalnizca Python standart kutuphanesi).
#
# Guvenlik modeli (ozet):
#   - Varsayilan olarak yalnizca 127.0.0.1 dinler (disaridan erisim icin SSH
#     tuneli / HTTPS ters vekil onerilir; PANEL_HOST=0.0.0.0 + PANEL_ALLOWED_IPS
#     ile sinirlandirilabilir, PANEL_TLS_CERT/KEY ile dogrudan HTTPS acilir).
#   - Giris: kullanici adi + PBKDF2-SHA256 parola ozeti (+ istege bagli Telegram
#     2. adim dogrulama kodu: kod, admins.txt'deki yoneticilere bot uzerinden gider).
#   - Deneme siniri: IP ve kullanici basina kilitleme; genel istek hiz siniri.
#   - Oturum: sunucu tarafinda tutulur; HttpOnly + SameSite=Strict (+Secure) cerez,
#     bosta kalma ve mutlak sure asimi, IP/istemci degisiminde oturum dusurme.
#   - CSRF: her POST'ta oturuma bagli tek kullanimlik olmayan ama oturuma ozel
#     belirtec + Origin/Sec-Fetch-Site denetimi.
#   - Basliklar: CSP (yalnizca 'self'), X-Frame-Options DENY, nosniff, Referrer-Policy,
#     Cache-Control no-store, HSTS (TLS'de).
#   - Tum girdiler bot.py'deki ayni temizleyicilerden gecer; dosya yollari
#     is_safe_path ile sinirlanir; yukleme boyutu sinirlidir.
#   - Her yonetim islemi admin_logs tablosuna "panel:" on ekiyle yazilir.
# =====================================================================

import asyncio
import base64
import hashlib
import hmac
import html
import io
import json
import logging
import mimetypes
import os
import re
import secrets
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse
from collections import defaultdict, deque
from datetime import datetime, timedelta
from http import cookies as http_cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

logger = logging.getLogger("web_panel")

PANEL_VERSION = "1.2"
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel_static")
MAX_BODY = 1 * 1024 * 1024          # normal form istekleri
MAX_UPLOAD = 20 * 1024 * 1024       # medya yukleme (Bot API siniri)
SESSION_COOKIE = "kp_oturum"
PBKDF2_ITERATIONS = 600_000

# Roller ve yetkiler. Her rol tum sayfalari GOREBILIR (entegrasyon haric);
# DEGISTIRME islemleri (POST) asagidaki yetki kumesine gore sinirlanir.
ROLES = {
    "yonetici": "Yönetici — tam yetki (kullanıcı ve entegrasyon yönetimi dahil)",
    "editor": "Editör — bildirim, açılış ekranı, menü, linkler, medya, kampanya/duyuru/SSS",
    "destek": "Destek — kullanıcılar, Site ID, şikayetler, ekran görüntüleri",
    "izleyici": "İzleyici — yalnızca görüntüleme",
}
ROLE_PERMS = {
    "yonetici": {"bildirim", "icerik", "kullanici", "sistem", "entegrasyon", "guvenlik_yonetim"},
    "editor": {"bildirim", "icerik"},
    "destek": {"kullanici"},
    "izleyici": set(),
}
# (yol oneki, gereken yetki, yalnizca-yonetici-gorur)
PATH_PERMS = [
    ("/bildirim", "bildirim", False), ("/sabitle", "bildirim", False),
    ("/acilis", "icerik", False), ("/menu", "icerik", False), ("/ayarlar", "icerik", False),
    ("/medya", "icerik", False), ("/icerik", "icerik", False), ("/telegram-uygula", "icerik", False),
    ("/kullanicilar", "kullanici", False), ("/siteid", "kullanici", False),
    ("/sikayetler", "kullanici", False), ("/ekranlar", "kullanici", False),
    ("/loglar", "sistem", False), ("/yedek", "sistem", False),
    ("/entegrasyon", "entegrasyon", True),
]
USERNAME_RE = re.compile(r"^[a-z0-9_.\-]{3,32}$")
TOKEN_RE = re.compile(r"^\d{6,12}:[A-Za-z0-9_\-]{30,}$")
RESTART_EXIT_CODE = 75   # baslat.sh / hitbet_bot.ps1 bu kodu gorunce botu yeniden baslatir


def telegram_get_me(token, timeout=15):
    """Token'i Telegram'da dogrular. (ok, bilgi|hata) dondurur; hicbir sey kaydetmez."""
    import urllib.request
    import urllib.error
    url = f"https://api.telegram.org/bot{token}/getMe"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "KampanyaBotu-Panel/1.1"}), timeout=timeout) as resp:
            data = json.loads(resp.read(200_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 404):
            return False, "Telegram bu token'i tanimiyor (HTTP %d). BotFather'dan aldiginiz degeri tam olarak yapistirin." % exc.code
        return False, f"Telegram HTTP {exc.code}"
    except Exception as exc:
        return False, f"Telegram'a ulasilamadi: {str(exc)[:120]}"
    if not data.get("ok"):
        return False, str(data.get("description") or "Telegram 'ok:false' dondurdu")[:160]
    r = data.get("result") or {}
    return True, {"id": r.get("id"), "username": r.get("username") or "", "name": r.get("first_name") or ""}


def mask_token(token):
    token = (token or "").strip()
    if ":" not in token:
        return "(yok)"
    bot_id, _, gizli = token.partition(":")
    return f"{bot_id}:{gizli[:3]}{'*' * 10}{gizli[-3:] if len(gizli) > 6 else ''}"

_E = html.escape


def _h(value, quote=True):
    """HTML kacisi; None guvenli."""
    return _E("" if value is None else str(value), quote=quote)


# ---------------------------------------------------------------------
# Parola ozeti (sifre_hash_olustur.py ile ayni bicim)
# ---------------------------------------------------------------------
def make_password_hash(password, iterations=PBKDF2_ITERATIONS):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256${}${}${}".format(iterations, base64.b64encode(salt).decode("ascii"),
                                           base64.b64encode(digest).decode("ascii"))


def verify_password_hash(stored, entered):
    try:
        scheme, it_text, salt_b64, dig_b64 = str(stored or "").split("$", 3)
        iterations = int(it_text)
        if scheme != "pbkdf2_sha256" or not (200_000 <= iterations <= 2_000_000):
            return False
        salt = base64.b64decode(salt_b64.encode("ascii"), validate=True)
        expected = base64.b64decode(dig_b64.encode("ascii"), validate=True)
        actual = hashlib.pbkdf2_hmac("sha256", str(entered or "").encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, base64.binascii.Error):
        return False


# ---------------------------------------------------------------------
# Google Authenticator (TOTP, RFC 6238): 30 sn adim, 6 hane, SHA1
# ---------------------------------------------------------------------
TOTP_STEP = 30


def totp_new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(secret, counter):
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    mac = hmac.new(key, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    val = (int.from_bytes(mac[off:off + 4], "big") & 0x7FFFFFFF) % 1_000_000
    return f"{val:06d}"


def totp_verify(secret, code, last_counter=0, now=None):
    """Kod +-1 adim toleransla dogrulanir; daha once kullanilan sayac tekrar kabul edilmez.
    Dogruysa kullanilan sayaci, degilse None dondurur."""
    code = re.sub(r"\D", "", str(code or ""))
    if len(code) != 6 or not secret:
        return None
    counter = int((now if now is not None else time.time()) // TOTP_STEP)
    for c in (counter, counter - 1, counter + 1):
        if c > int(last_counter or 0) and hmac.compare_digest(totp_code(secret, c), code):
            return c
    return None


def totp_uri(secret, account, issuer):
    from urllib.parse import quote
    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"


def totp_qr_svg(uri):
    """QR kodu satir ici SVG olarak dondurur; segno kurulu degilse bos (anahtar elle girilir)."""
    try:
        import segno
    except ImportError:
        return ""
    try:
        return segno.make(uri, error="m").svg_inline(scale=5, dark="#111827", light=None)
    except Exception:
        return ""


def password_strength_error(pw):
    if len(pw) < 14:
        return "Parola en az 14 karakter olmali."
    classes = [any(c.islower() for c in pw), any(c.isupper() for c in pw),
               any(c.isdigit() for c in pw), any(not c.isalnum() for c in pw)]
    if sum(classes) < 3:
        return "Buyuk/kucuk harf, rakam ve ozel karakter siniflarindan en az ucunu kullanin."
    return ""


# ---------------------------------------------------------------------
# Hiz siniri / kilitleme
# ---------------------------------------------------------------------
class RateLimiter:
    """Anahtar (IP, kullanici) basina pencere icinde deneme sayar; asimda kilitler."""

    def __init__(self, max_attempts, window_sec, lock_sec):
        self.max_attempts, self.window, self.lock_for = max_attempts, window_sec, lock_sec
        self._hits = defaultdict(deque)
        self._locked = {}
        self._lock = threading.Lock()

    def _temizle(self, now):
        if len(self._hits) > 5000:
            for k in [k for k, dq in self._hits.items() if not dq or now - dq[-1] > self.window]:
                self._hits.pop(k, None)
        for k in [k for k, t in self._locked.items() if t <= now]:
            self._locked.pop(k, None)

    def locked_for(self, key):
        with self._lock:
            until = self._locked.get(key, 0)
            return max(0, int(until - time.time()))

    def hit(self, key):
        """Bir deneme kaydeder. Kilitlendiyse kalan saniye, degilse 0 doner."""
        now = time.time()
        with self._lock:
            self._temizle(now)
            if self._locked.get(key, 0) > now:
                return int(self._locked[key] - now)
            dq = self._hits[key]
            dq.append(now)
            while dq and now - dq[0] > self.window:
                dq.popleft()
            if len(dq) >= self.max_attempts:
                self._locked[key] = now + self.lock_for
                dq.clear()
                return self.lock_for
            return 0

    def reset(self, key):
        with self._lock:
            self._hits.pop(key, None)
            self._locked.pop(key, None)


# ---------------------------------------------------------------------
# Oturumlar
# ---------------------------------------------------------------------
class SessionStore:
    def __init__(self, idle_minutes, absolute_hours=12):
        self.idle = max(5, idle_minutes) * 60
        self.absolute = absolute_hours * 3600
        self._s = {}
        self._lock = threading.Lock()

    def create(self, user, ip, ua, role="yonetici"):
        sid = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            # Ayni kullanicinin en fazla 5 oturumu olsun (unutulan sekmeler birikmesin).
            ayni = sorted([(v["created"], k) for k, v in self._s.items() if v["user"] == user])
            for _, k in ayni[:-4]:
                self._s.pop(k, None)
            self._s[sid] = {"user": user, "role": role, "ip": ip, "ua": ua, "created": now, "last": now,
                            "csrf": secrets.token_urlsafe(32), "flash": []}
        return sid

    def get(self, sid, ip, ua):
        if not sid:
            return None
        now = time.time()
        with self._lock:
            s = self._s.get(sid)
            if not s:
                return None
            if now - s["last"] > self.idle or now - s["created"] > self.absolute:
                self._s.pop(sid, None)
                return None
            # Oturum cerezi baska bir istemciden/IP'den kullanilirsa oturumu dusur.
            if s["ua"] != ua or s["ip"] != ip:
                self._s.pop(sid, None)
                return None
            s["last"] = now
            return s

    def destroy(self, sid):
        with self._lock:
            self._s.pop(sid, None)

    def destroy_user(self, user, keep=None):
        with self._lock:
            for k in [k for k, v in self._s.items() if v["user"] == user and k != keep]:
                self._s.pop(k, None)

    def list_for(self, user):
        with self._lock:
            return [dict(v, sid=k) for k, v in self._s.items() if v["user"] == user]

    def count(self):
        with self._lock:
            return len(self._s)


# ---------------------------------------------------------------------
# Istek sarmalayici
# ---------------------------------------------------------------------
class Request:
    def __init__(self, handler, panel):
        self.h = handler
        self.method = handler.command
        parsed = urllib.parse.urlsplit(handler.path)
        self.path = urllib.parse.unquote(parsed.path) or "/"
        self.query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        self.headers = handler.headers
        self.ip = panel.client_ip(handler)
        self.ua = hashlib.sha256((handler.headers.get("User-Agent", "") or "")[:300].encode()).hexdigest()
        self.form = {}
        self.files = {}
        self.session = None
        self.sid = None
        raw_cookie = handler.headers.get("Cookie", "")
        self.cookies = http_cookies.SimpleCookie()
        try:
            self.cookies.load(raw_cookie)
        except http_cookies.CookieError:
            pass

    def q(self, key, default=""):
        v = self.query.get(key)
        return v[0] if v else default

    def f(self, key, default=""):
        v = self.form.get(key)
        if isinstance(v, list):
            return v[0] if v else default
        return default if v is None else v

    def flist(self, key):
        v = self.form.get(key)
        if v is None:
            return []
        return v if isinstance(v, list) else [v]

    def cookie(self, name):
        m = self.cookies.get(name)
        return m.value if m else None

    def read_body(self, limit):
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length < 0 or length > limit:
            raise ValueError("istek govdesi cok buyuk")
        return self.h.rfile.read(length) if length else b""

    def parse_form(self, limit=MAX_BODY):
        ctype = self.headers.get("Content-Type", "")
        body = self.read_body(limit)
        if ctype.startswith("application/x-www-form-urlencoded"):
            self.form = urllib.parse.parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)
        elif ctype.startswith("multipart/form-data"):
            m = re.search(r'boundary="?([^";]+)"?', ctype)
            if not m:
                raise ValueError("boundary yok")
            self._parse_multipart(body, m.group(1).encode())
        elif ctype.startswith("application/json"):
            try:
                data = json.loads(body.decode("utf-8", "replace") or "{}")
            except ValueError:
                raise ValueError("gecersiz JSON")
            if isinstance(data, dict):
                self.form = {k: (v if isinstance(v, (str, list)) else json.dumps(v)) for k, v in data.items()}
        else:
            self.form = {}

    def _parse_multipart(self, body, boundary):
        sep = b"--" + boundary
        parts = body.split(sep)
        for part in parts[1:]:
            if part.startswith(b"--"):
                break
            part = part.lstrip(b"\r\n")
            if b"\r\n\r\n" not in part:
                continue
            head, data = part.split(b"\r\n\r\n", 1)
            if data.endswith(b"\r\n"):
                data = data[:-2]
            disp = ""
            ctype = ""
            for line in head.decode("utf-8", "replace").split("\r\n"):
                low = line.lower()
                if low.startswith("content-disposition:"):
                    disp = line
                elif low.startswith("content-type:"):
                    ctype = line.split(":", 1)[1].strip()
            name_m = re.search(r'name="([^"]*)"', disp)
            if not name_m:
                continue
            name = name_m.group(1)
            file_m = re.search(r'filename="([^"]*)"', disp)
            if file_m:
                self.files[name] = {"filename": os.path.basename(file_m.group(1)), "data": data, "type": ctype}
            else:
                self.form.setdefault(name, []).append(data.decode("utf-8", "replace"))


class Response:
    def __init__(self, body=b"", status=200, ctype="text/html; charset=utf-8", headers=None):
        self.body = body.encode("utf-8") if isinstance(body, str) else body
        self.status = status
        self.ctype = ctype
        self.headers = headers or []

    @staticmethod
    def redirect(location, status=303):
        return Response(b"", status, "text/plain", [("Location", location)])

    @staticmethod
    def json(data, status=200):
        return Response(json.dumps(data, ensure_ascii=False), status, "application/json; charset=utf-8")


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


# ---------------------------------------------------------------------
# PANEL
# ---------------------------------------------------------------------
class Panel:
    def __init__(self, bot_module, app, loop):
        self.bot = bot_module           # bot.py modulu (db, yardimcilar, sabitler)
        self.app = app                  # python-telegram-bot Application
        self.loop = loop                # botun asyncio dongusu
        self.db = bot_module.db
        cfg = bot_module.config
        self.cfg = cfg
        self.host = (cfg.get("PANEL_HOST", "127.0.0.1") or "127.0.0.1").strip()
        try:
            self.port = int(cfg.get("PANEL_PORT", "8088"))
        except ValueError:
            self.port = 8088
        self.user = (cfg.get("PANEL_USER", "admin") or "admin").strip()[:40]
        try:
            idle = int(cfg.get("PANEL_SESSION_MINUTES", "30"))
        except ValueError:
            idle = 30
        self.sessions = SessionStore(idle)
        self.allowed_ips = [x.strip() for x in cfg.get("PANEL_ALLOWED_IPS", "").split(",") if x.strip()]
        self.trust_proxy = cfg.get("PANEL_TRUST_PROXY", "0").strip() == "1"
        self.totp_required_all = cfg.get("PANEL_2FA_REQUIRED", "0").strip() == "1"   # herkes ilk giriste Google Authenticator kurar
        self.tls_cert = cfg.get("PANEL_TLS_CERT", "").strip()
        self.tls_key = cfg.get("PANEL_TLS_KEY", "").strip()
        self.public_url = cfg.get("PANEL_PUBLIC_URL", "").strip().rstrip("/")
        self.login_limit_ip = RateLimiter(5, 900, 900)        # 5 deneme / 15 dk -> 15 dk kilit
        self.login_limit_user = RateLimiter(8, 900, 1800)     # kullanici adi basina
        self.req_limit = RateLimiter(240, 60, 60)             # genel: 240 istek/dk/IP
        self.api_limit = RateLimiter(120, 60, 60)             # REST API: 120 istek/dk/anahtar
        self.config_path = os.path.join(bot_module.BASE_DIR, "config.txt")
        self.token_checker = telegram_get_me                  # testlerde sahte ile degistirilir
        self.restart_fn = self.restart_process                # testlerde sahte ile degistirilir
        self.restart_pending = False
        self.ai = getattr(bot_module, "AI", None)
        self.webhook = getattr(bot_module, "WEBHOOK", None)
        if self.ai is None or self.webhook is None:
            import entegrasyon as _ent
            self.ai = self.ai or _ent.AIBridge(lambda k: self.db.get_setting(k))
            self.webhook = self.webhook or _ent.Webhook(lambda k: self.db.get_setting(k))
        self.twofa = {}                                       # ip -> {until, tries, user, acct, ua, next, setup_secret}
        self._twofa_lock = threading.Lock()
        self.started_at = time.time()
        self.cache_dir = os.path.join(bot_module.BASE_DIR, "panel_cache")
        try:
            self.static_ver = str(int(max(os.path.getmtime(os.path.join(STATIC_DIR, n)) for n in ("panel.css", "panel.js"))))
        except OSError:
            self.static_ver = "1"
        os.makedirs(self.cache_dir, exist_ok=True)
        try:
            os.chmod(self.cache_dir, 0o700)
        except OSError:
            pass
        self.routes = {}
        self._register_routes()

    # ---- genel yardimcilar -------------------------------------------------
    @property
    def tls(self):
        return bool(self.tls_cert and self.tls_key)

    @property
    def url(self):
        if self.public_url:
            return self.public_url
        host = "127.0.0.1" if self.host in ("0.0.0.0", "::", "") else self.host
        return f"{'https' if self.tls else 'http'}://{host}:{self.port}/"

    def client_ip(self, handler):
        ip = handler.client_address[0]
        if self.trust_proxy:
            fwd = handler.headers.get("X-Forwarded-For", "")
            if fwd:
                ip = fwd.split(",")[0].strip()[:64]
        return ip

    def _cfg_panel_hash(self):
        """config.txt: PANEL_PASSWORD_HASH (hazir ozet) veya PANEL_PASSWORD (duz yazi, bellekte ozetlenir)."""
        h = self.cfg.get("PANEL_PASSWORD_HASH", "").strip()
        if h.startswith("pbkdf2_sha256$"):
            return h
        plain = self.cfg.get("PANEL_PASSWORD", "").strip()
        if plain:
            cached = getattr(self, "_plain_panel_hash", None)
            if not cached or cached[0] != plain:
                cached = (plain, make_password_hash(plain))
                self._plain_panel_hash = cached
            return cached[1]
        return ""

    def password_hash(self):
        return self.db.get_setting("panel_password_hash") or self._cfg_panel_hash() or self.bot.ADMIN_PASSWORD_HASH

    def uses_bot_password(self):
        return not (self.db.get_setting("panel_password_hash") or self._cfg_panel_hash())

    def run(self, coro, timeout=60):
        """Bot dongusunde bir coroutine calistirir ve sonucunu bekler."""
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        return fut.result(timeout=timeout)

    def fire(self, coro):
        """Sonucu beklemeden bot dongusune is birakir (uzun toplu gonderimler)."""
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def audit(self, req, action, details=""):
        who = f"{req.session['user']}:{req.session.get('role', '?')}" if req.session else "-"
        try:
            self.db.admin_log(0, "panel:" + action, f"[{who}@{req.ip}] {str(details)[:180]}")
        except Exception as exc:
            logger.warning(f"panel audit yazilamadi: {exc}")

    def security_event(self, etype, req, details=""):
        # bot.log'a da yazilir: fail2ban bu satirla IP'yi aglardan engelleyebilir (kilavuz 2.7).
        logger.warning("[PANEL GUVENLIK] %s ip=%s %s", etype, req.ip, str(details)[:80])
        try:
            self.db.security_event("panel_" + etype, 0, f"{req.ip} {details}"[:200])
        except Exception:
            pass

    def flash(self, req, text, kind="ok"):
        if req.session is not None:
            req.session["flash"].append((kind, text))

    # ---- sunucu ------------------------------------------------------------
    def make_server(self):
        panel = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "Panel"
            sys_version = ""
            protocol_version = "HTTP/1.1"
            timeout = 30

            def log_message(self, fmt, *args):
                logger.debug("%s - %s", self.client_address[0], fmt % args)

            def version_string(self):
                return "Panel"

            def do_GET(self):
                panel.handle(self)

            def do_POST(self):
                panel.handle(self)

            def do_HEAD(self):
                panel.handle(self)

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

            def handle_error(self, request, client_address):
                # Baglanti kopmalari (BrokenPipe vb.) konsolu kirletmesin; ayrinti debug logda.
                logger.debug("panel baglanti hatasi: %s", client_address[0], exc_info=True)

        server = Server((self.host, self.port), Handler)
        if self.tls:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(self.tls_cert, self.tls_key)
            server.socket = ctx.wrap_socket(server.socket, server_side=True)
        return server

    def security_headers(self, req, resp):
        base = [
            ("X-Content-Type-Options", "nosniff"),
            ("X-Frame-Options", "DENY"),
            ("Referrer-Policy", "no-referrer"),
            ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
            ("Cross-Origin-Opener-Policy", "same-origin"),
            ("Cross-Origin-Resource-Policy", "same-origin"),
            ("Content-Security-Policy",
             "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
             "media-src 'self' blob:; font-src 'self'; connect-src 'self'; form-action 'self'; "
             "frame-ancestors 'none'; base-uri 'none'"),
        ]
        if self.tls:
            base.append(("Strict-Transport-Security", "max-age=31536000"))
        if not req.path.startswith("/static/"):
            base.append(("Cache-Control", "no-store"))
        return base

    def handle(self, handler):
        req = Request(handler, self)
        try:
            resp = self._dispatch(req)
        except HttpError as e:
            resp = self._error_page(req, e.status, e.message)
        except ValueError as e:
            resp = self._error_page(req, 400, f"Gecersiz istek: {_h(e)}")
        except Exception:
            logger.exception("panel istegi basarisiz")
            resp = self._error_page(req, 500, "Beklenmeyen hata. Ayrintilar bot.log dosyasinda.")
        try:
            handler.send_response(resp.status)
            handler.send_header("Content-Type", resp.ctype)
            handler.send_header("Content-Length", str(len(resp.body)))
            for k, v in self.security_headers(req, resp) + resp.headers:
                handler.send_header(k, v)
            handler.end_headers()
            if req.method != "HEAD":
                handler.wfile.write(resp.body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _dispatch(self, req):
        # IP beyaz listesi
        if self.allowed_ips and req.ip not in self.allowed_ips:
            self.security_event("ip_reddedildi", req)
            raise HttpError(403, "Bu adresten erisime izin verilmiyor.")
        # Genel hiz siniri
        if self.req_limit.hit(req.ip):
            raise HttpError(429, "Cok fazla istek. Bir dakika bekleyin.")
        if req.method not in ("GET", "POST", "HEAD"):
            raise HttpError(405, "Yontem desteklenmiyor.")
        if req.path.startswith("/static/"):
            return self._static(req)
        if req.path.startswith("/api/"):
            return self._api_dispatch(req)

        # Oturum
        req.sid = req.cookie(SESSION_COOKIE)
        req.session = self.sessions.get(req.sid, req.ip, req.ua)

        if req.method == "POST":
            # CSRF: ayni kaynak denetimi (tarayici basliklari) + oturum belirteci
            self._check_same_origin(req)
            if req.path.startswith("/medya/yukle"):
                req.parse_form(MAX_UPLOAD)
            else:
                req.parse_form(MAX_BODY)

        route = self.routes.get((req.method if req.method != "HEAD" else "GET", req.path))
        if not route:
            # dinamik yollar: /medya/goster/12, /ekranlar/dosya/5 ...
            for (m, pattern), fn in self.dyn_routes:
                if m == (req.method if req.method != "HEAD" else "GET"):
                    mt = pattern.match(req.path)
                    if mt:
                        route = (fn, True)
                        req.params = mt.groupdict()
                        break
        if not route:
            raise HttpError(404, "Sayfa bulunamadi.")
        fn, needs_auth = route
        if needs_auth:
            if not req.session:
                if req.method == "POST":
                    raise HttpError(401, "Oturum suresi doldu. Yeniden giris yapin.")
                return Response.redirect("/login?sonraki=" + urllib.parse.quote(req.path))
            if req.method == "POST":
                tok = req.f("csrf")
                if not tok or not hmac.compare_digest(tok, req.session["csrf"]):
                    self.security_event("csrf", req, req.path)
                    raise HttpError(403, "Guvenlik belirteci gecersiz (CSRF). Sayfayi yenileyip tekrar deneyin.")
            self._check_permission(req)
        return fn(req)

    # ---- rol / yetki ---------------------------------------------------------
    @staticmethod
    def perms_of(role):
        return ROLE_PERMS.get(role, set())

    def can(self, req, perm):
        return perm in self.perms_of((req.session or {}).get("role", ""))

    def _perm_for(self, path):
        for prefix, perm, admin_only in PATH_PERMS:
            if path == prefix or path.startswith(prefix + "/"):
                return perm, admin_only
        return None, False

    def can_view(self, role, path):
        perm, admin_only = self._perm_for(path)
        return (not admin_only) or perm in self.perms_of(role)

    def _check_permission(self, req):
        role = req.session.get("role", "izleyici")
        perm, admin_only = self._perm_for(req.path)
        if admin_only and perm not in self.perms_of(role):
            self.security_event("yetki_reddi", req, f"{role} {req.path}")
            raise HttpError(403, "Bu sayfa yalnizca yoneticilere aciktir.")
        if req.method == "POST":
            if req.path == "/logout":
                return
            if req.path == "/guvenlik":
                if req.f("islem") in ("parola", "digerlerini_kapat"):
                    return
                perm = "guvenlik_yonetim"
            if perm is None:
                return
            if perm not in self.perms_of(role):
                self.security_event("yetki_reddi", req, f"{role} POST {req.path}")
                raise HttpError(403, f"Bu islem icin yetkiniz yok (rol: {ROLES.get(role, role).split(' — ')[0]}).")
        elif req.path == "/siteid/indir" and "kullanici" not in self.perms_of(role):
            self.security_event("yetki_reddi", req, f"{role} {req.path}")
            raise HttpError(403, "Site ID disa aktarimi icin yetkiniz yok.")

    def _check_same_origin(self, req):
        host = req.headers.get("Host", "")
        origin = req.headers.get("Origin") or ""
        sfs = req.headers.get("Sec-Fetch-Site", "")
        if sfs and sfs not in ("same-origin", "none"):
            self.security_event("cross_site", req, sfs)
            raise HttpError(403, "Capraz kaynakli istek reddedildi.")
        if origin:
            o_host = urllib.parse.urlsplit(origin).netloc
            if o_host and host and o_host != host:
                self.security_event("origin", req, origin[:80])
                raise HttpError(403, "Kaynak eslesmiyor.")

    def _static(self, req):
        name = req.path[len("/static/"):]
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name) or ".." in name:
            raise HttpError(404, "yok")
        path = os.path.join(STATIC_DIR, name)
        if not self.bot.is_safe_path(STATIC_DIR, path) or not os.path.isfile(path):
            raise HttpError(404, "yok")
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if ctype.startswith("text/"):
            ctype += "; charset=utf-8"
        with open(path, "rb") as f:
            data = f.read()
        return Response(data, 200, ctype, [("Cache-Control", "public, max-age=3600")])

    def _error_page(self, req, status, message):
        body = f'<div class="card err"><h2>{status}</h2><p>{message}</p><p><a href="/">Ana sayfa</a></p></div>'
        if req.headers.get("Accept", "").startswith("application/json"):
            return Response.json({"hata": message}, status)
        return Response(self.layout(req, f"Hata {status}", body, bare=not req.session), status)

    # ---- rotalar -----------------------------------------------------------
    def _register_routes(self):
        R = self.routes
        self.dyn_routes = []

        def add(method, path, fn, auth=True):
            R[(method, path)] = (fn, auth)

        def dyn(method, pattern, fn):
            self.dyn_routes.append(((method, re.compile(pattern)), fn))

        add("GET", "/login", self.page_login, auth=False)
        add("POST", "/login", self.post_login, auth=False)
        add("GET", "/login/kod", self.page_2fa, auth=False)
        add("POST", "/login/kod", self.post_2fa, auth=False)
        add("GET", "/login/kurulum", self.page_2fa_setup, auth=False)
        add("POST", "/login/kurulum", self.post_2fa_setup, auth=False)
        add("POST", "/logout", self.post_logout)
        add("GET", "/", self.page_dashboard)
        add("GET", "/durum", self.api_status)
        # Bildirim
        add("GET", "/bildirim", self.page_broadcast)
        add("POST", "/bildirim/gonder", self.post_broadcast)
        add("GET", "/bildirim/gecmis", self.page_broadcast_history)
        add("GET", "/bildirim/zamanli", self.page_scheduled)
        add("POST", "/bildirim/zamanli", self.post_scheduled)
        add("GET", "/bildirim/sablonlar", self.page_templates)
        add("POST", "/bildirim/sablonlar", self.post_templates)
        # Acilis ekrani
        add("GET", "/acilis", self.page_start_screen)
        add("POST", "/acilis", self.post_start_screen)
        add("POST", "/telegram-uygula", self.post_apply_telegram)
        # Menu editoru
        add("GET", "/menu", self.page_menu)
        add("POST", "/menu", self.post_menu)
        # Ayarlar (linkler, metinler)
        add("GET", "/ayarlar", self.page_settings)
        add("POST", "/ayarlar", self.post_settings)
        # Medya
        add("GET", "/medya", self.page_media)
        add("POST", "/medya", self.post_media)
        add("POST", "/medya/yukle", self.post_media_upload)
        dyn("GET", r"^/medya/goster/(?P<pk>\d{1,9})$", self.media_file)
        # Icerik (kampanya/duyuru/sss)
        add("GET", "/icerik", self.page_content)
        add("POST", "/icerik", self.post_content)
        # Sabitleme ve deneme ekrani
        add("GET", "/sabitle", self.page_pins)
        add("POST", "/sabitle", self.post_pins)
        add("GET", "/deneme", self.page_sim)
        add("POST", "/deneme/adim", self.post_sim_step)
        # Kullanicilar
        add("GET", "/kullanicilar", self.page_users)
        add("POST", "/kullanicilar", self.post_users)
        add("GET", "/siteid", self.page_siteid)
        add("GET", "/siteid/indir", self.siteid_download)
        add("GET", "/sikayetler", self.page_complaints)
        add("POST", "/sikayetler", self.post_complaints)
        add("GET", "/ekranlar", self.page_screenshots)
        add("POST", "/ekranlar", self.post_screenshots)
        dyn("GET", r"^/ekranlar/dosya/(?P<sid>\d{1,9})$", self.screenshot_file)
        # Loglar / yedek / guvenlik
        add("GET", "/loglar", self.page_logs)
        add("GET", "/yedek", self.page_backup)
        add("POST", "/yedek", self.post_backup)
        add("GET", "/guvenlik", self.page_security)
        add("POST", "/guvenlik", self.post_security)
        # Entegrasyonlar (yapay zeka, webhook, API anahtarlari)
        add("GET", "/entegrasyon", self.page_integrations)
        add("POST", "/entegrasyon", self.post_integrations)

    # ---- sablon ------------------------------------------------------------
    NAV = [
        ("/", "📊", "Özet"),
        ("/deneme", "🧪", "Deneme Ekranı"),
        ("/bildirim", "📣", "Bildirim Gönder"),
        ("/bildirim/zamanli", "📅", "Zamanlı & Geçmiş"),
        ("/acilis", "🚀", "Açılış Ekranı"),
        ("/menu", "📱", "Telefon Menüsü"),
        ("/ayarlar", "🔗", "Linkler & Metinler"),
        ("/medya", "🖼", "Medya Kütüphanesi"),
        ("/icerik", "🎯", "Kampanya / Duyuru / SSS"),
        ("/sabitle", "📌", "Sabitle"),
        ("/kullanicilar", "👥", "Kullanıcılar"),
        ("/siteid", "🆔", "Site ID Kayıtları"),
        ("/sikayetler", "📨", "Şikayetler"),
        ("/ekranlar", "📸", "Ekran Görüntüleri"),
        ("/loglar", "🧾", "Loglar"),
        ("/yedek", "💾", "Yedekler"),
        ("/entegrasyon", "🔌", "Entegrasyonlar"),
        ("/guvenlik", "🔐", "Güvenlik"),
    ]

    def layout(self, req, title, body, bare=False, active=None, extra_head=""):
        flashes = ""
        if req.session is not None and req.session.get("flash"):
            items = req.session["flash"]
            req.session["flash"] = []
            flashes = "".join(
                (f'<div class="flash ok key">{_h(t)}</div>' if k == "key" else f'<div class="flash {k}">{_h(t)}</div>')
                for k, t in items)
        csrf = req.session["csrf"] if req.session else ""
        if bare:
            return f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{_h(title)} — Bot Paneli</title>
<link rel="stylesheet" href="/static/panel.css?v={self.static_ver}"></head>
<body class="bare"><main class="bare-main">{flashes}{body}</main></body></html>"""
        role = req.session.get("role", "izleyici") if req.session else "izleyici"
        nav = ""
        for href, ico, label in self.NAV:
            if not self.can_view(role, href):
                continue
            cls = ' class="active"' if (active or req.path) == href else ""
            nav += f'<a href="{href}"{cls}><span class="ico">{ico}</span><span>{_h(label)}</span></a>'
        rol_adi = ROLES.get(role, role).split(" — ")[0]
        kim = (f'<span class="pill who" title="{_h(ROLES.get(role, role))}">👤 {_h(req.session["user"])} · {_h(rol_adi)}</span>'
               if req.session else "")
        uyari = ""
        if req.session and not self.perms_of(role):
            uyari = '<div class="flash warn">İzleyici rolündesiniz: sayfaları görebilir, değişiklik yapamazsınız.</div>'
        if req.session and req.session.get("must_change") and req.path != "/guvenlik":
            uyari += ('<div class="flash warn">Geçici parola ile giriş yaptınız. '
                      '<a href="/guvenlik">Güvenlik</a> sayfasından parolanızı değiştirin.</div>')
        if self.host in ("0.0.0.0", "::") and not self.tls and not self.trust_proxy:
            uyari += ('<div class="flash warn">Panel tüm ağ arayüzlerinde HTTPS olmadan dinliyor. '
                      'PANEL_TLS_CERT/KEY tanımlayın veya HTTPS ters vekil / SSH tüneli kullanın.</div>')
        return f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{_h(title)} — Bot Paneli</title>
<link rel="stylesheet" href="/static/panel.css?v={self.static_ver}">{extra_head}</head>
<body data-csrf="{_h(csrf)}">
<header class="top"><button class="menu-toggle" id="menuToggle" aria-label="Menü">☰</button>
<div class="brand">🤖 {_h(self.bot.BOT_NAME)}</div>
<div class="top-right">{kim}<span id="botDurum" class="pill">…</span>
<form method="post" action="/logout" class="inline"><input type="hidden" name="csrf" value="{_h(csrf)}">
<button class="btn ghost small">Çıkış</button></form></div></header>
<div class="shell"><nav class="side" id="sideNav">{nav}</nav>
<main class="content"><h1>{_h(title)}</h1>{uyari}{flashes}{body}</main></div>
<script src="/static/panel.js?v={self.static_ver}"></script></body></html>"""

    @staticmethod
    def csrf_field(req):
        return f'<input type="hidden" name="csrf" value="{_h(req.session["csrf"])}">'

    # ---- ortak dogrulama ---------------------------------------------------
    def clean_text(self, raw, max_len=700, allow_empty=True):
        val = self.bot.sanitize_input(self.bot._CTRL_CHARS.sub("", str(raw or "")).replace("\r\n", "\n"), max_len)
        if not val and not allow_empty:
            raise ValueError("Bu alan bos olamaz.")
        return val

    def clean_url(self, raw, https_only=False, allow_empty=True):
        val = str(raw or "").strip()
        if not val:
            if allow_empty:
                return ""
            raise ValueError("Link bos olamaz.")
        if not self.bot.is_valid_url(val):
            raise ValueError(f"Gecersiz link: {val[:60]}")
        if https_only and not val.lower().startswith("https://"):
            raise ValueError("Bu link https:// ile baslamali.")
        return val

    def set_setting(self, key, value):
        self.db.set_setting(key, value)

    def telegram_status(self):
        try:
            me = self.run(self.app.bot.get_me(), timeout=10)
            return {"ok": True, "username": me.username, "name": me.first_name, "id": me.id}
        except Exception as exc:
            return {"ok": False, "hata": str(exc)[:120]}

    # =====================================================================
    # GIRIS / 2FA / CIKIS
    # =====================================================================
    def _login_form(self, req, error="", next_path="/"):
        kilit = self.login_limit_ip.locked_for(req.ip)
        err = f'<div class="flash err">{_h(error)}</div>' if error else ""
        if kilit:
            err += f'<div class="flash warn">Cok fazla basarisiz deneme. {kilit // 60 + 1} dakika sonra tekrar deneyin.</div>'
        durum = self.telegram_status()
        bot_line = (f'<span class="pill ok">Bot bağlı: @{_h(durum.get("username"))}</span>' if durum["ok"]
                    else f'<span class="pill bad">Telegram bağlantısı yok</span>')
        body = f"""<div class="login-card">
<h1>🤖 {_h(self.bot.BOT_NAME)}</h1><p class="muted">Web yönetim paneli</p>{err}
<form method="post" action="/login" autocomplete="off">
<input type="hidden" name="sonraki" value="{_h(next_path)}">
<label>Kullanıcı adı<input name="kullanici" required maxlength="40" autofocus autocomplete="username"></label>
<label>Parola<input type="password" name="parola" required maxlength="200" autocomplete="current-password"></label>
<button class="btn primary wide">Giriş</button></form>
<p class="muted small">{bot_line}</p></div>"""
        return Response(self.layout(req, "Giriş", body, bare=True))

    def page_login(self, req):
        if req.session:
            return Response.redirect("/")
        nxt = req.q("sonraki", "/")
        if not nxt.startswith("/") or nxt.startswith("//"):
            nxt = "/"
        return self._login_form(req, next_path=nxt)

    def post_login(self, req):
        nxt = req.f("sonraki", "/")
        if not nxt.startswith("/") or nxt.startswith("//"):
            nxt = "/"
        user = req.f("kullanici", "").strip()[:40]
        pw = req.f("parola", "")[:200]
        if self.login_limit_ip.locked_for(req.ip) or self.login_limit_user.locked_for(user.lower()):
            self.security_event("login_kilitli", req, user[:20])
            return self._login_form(req, "Hesap gecici olarak kilitli.", nxt)
        acct = self._user_lookup(user)
        if acct is None or not acct["active"]:
            # Zamanlama esitligi: kullanici yokken de ayni maliyette ozet dogrulamasi yap
            verify_password_hash(self.password_hash(), pw)
            ok_pw = False
        else:
            ok_pw = verify_password_hash(acct["hash"], pw)
        if not ok_pw:
            self.login_limit_ip.hit(req.ip)
            self.login_limit_user.hit(user.lower())
            self.security_event("login_basarisiz", req, user[:20])
            self.db.admin_log(0, "panel:login_basarisiz", f"[{req.ip}] {user[:20]}")
            time.sleep(0.4)  # kaba kuvveti yavaslat
            return self._login_form(req, "Kullanıcı adı veya parola hatalı.", nxt)
        self.login_limit_ip.reset(req.ip)
        self.login_limit_user.reset(user.lower())
        secret, _last = self._totp_get(acct)
        if secret:
            # Hesapta Google Authenticator kurulu: 2. adim
            with self._twofa_lock:
                self.twofa[req.ip] = {"until": time.time() + 300, "tries": 0, "user": user, "acct": acct, "ua": req.ua, "next": nxt}
            return Response.redirect("/login/kod")
        if acct.get("totp_required") or self.totp_required_all:
            # Yonetici zorunlu kilmis ama henuz kurulmamis: ilk giriste kurulum
            with self._twofa_lock:
                self.twofa[req.ip] = {"until": time.time() + 600, "tries": 0, "user": user, "acct": acct, "ua": req.ua, "next": nxt,
                                      "setup_secret": totp_new_secret()}
            return Response.redirect("/login/kurulum")
        return self._finish_login(req, acct, nxt)

    def _user_lookup(self, username):
        """Panel hesabi: once veritabani (panel_users), yoksa config.txt'deki ana yonetici."""
        username = (username or "").strip()
        if not username:
            return None
        try:
            rows = self.db.exe("SELECT * FROM panel_users WHERE username=?", (username.lower(),))
        except Exception:
            rows = []
        if rows:
            r = rows[0]
            return {"user": r["username"], "hash": r["password_hash"] or "", "role": r["role"] if r["role"] in ROLES else "izleyici",
                    "active": bool(r["active"]), "tg_id": int(r["tg_id"] or 0), "db": True,
                    "must_change": bool(r["must_change"]), "id": r["id"], "totp_required": bool(r.get("totp_required"))}
        if hmac.compare_digest(username.encode(), self.user.encode()):
            return {"user": self.user, "hash": self.password_hash(), "role": "yonetici", "active": True,
                    "tg_id": 0, "db": False, "must_change": False, "id": 0, "totp_required": False}
        return None

    # --- Google Authenticator kayitlari: DB kullanicisi panel_users'ta, config yoneticisi settings'te
    def _totp_get(self, acct):
        if acct.get("db"):
            rows = self.db.exe("SELECT totp_secret, totp_last FROM panel_users WHERE id=?", (acct["id"],))
            if rows:
                return (rows[0].get("totp_secret") or "", int(rows[0].get("totp_last") or 0))
            return ("", 0)
        return (self.db.get_setting("panel_totp_admin_secret") or "", int(self.db.get_setting("panel_totp_admin_last") or 0))

    def _totp_set(self, acct, secret, last=0):
        if acct.get("db"):
            self.db.exe("UPDATE panel_users SET totp_secret=?, totp_last=? WHERE id=?", (secret, int(last), acct["id"]))
        else:
            self.set_setting("panel_totp_admin_secret", secret)
            self.set_setting("panel_totp_admin_last", str(int(last)))

    def _totp_check(self, acct, kod):
        """Kodu dogrular ve tekrar kullanimi engellemek icin sayaci kaydeder."""
        secret, last = self._totp_get(acct)
        c = totp_verify(secret, kod, last)
        if c is None:
            return False
        self._totp_set(acct, secret, c)
        return True

    def list_panel_users(self):
        try:
            return self.db.exe("SELECT * FROM panel_users ORDER BY role='yonetici' DESC, username ASC")
        except Exception:
            return []

    @staticmethod
    def generate_password():
        alfabe = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
        while True:
            pw = "".join(secrets.choice(alfabe) for _ in range(14)) + "-" + "".join(secrets.choice("23456789") for _ in range(3))
            if not password_strength_error(pw):
                return pw

    def _twofa_state(self, req):
        with self._twofa_lock:
            st = self.twofa.get(req.ip)
            if not st or st["until"] < time.time() or st["ua"] != req.ua:
                self.twofa.pop(req.ip, None)
                return None
            return st

    def page_2fa(self, req, error=""):
        st = self._twofa_state(req)
        if not st or st.get("setup_secret"):
            return Response.redirect("/login")
        err = f'<div class="flash err">{_h(error)}</div>' if error else ""
        body = f"""<div class="login-card"><h1>🔐 Google Authenticator</h1>
<p class="muted">Telefonunuzdaki Google Authenticator (veya benzeri) uygulamasında <b>{_h(self.bot.BOT_NAME)}</b> için görünen 6 haneli kodu girin.</p>{err}
<form method="post" action="/login/kod" autocomplete="off">
<label>Kod<input name="kod" inputmode="numeric" pattern="[0-9]{{6}}" maxlength="6" required autofocus autocomplete="one-time-code"></label>
<button class="btn primary wide">Doğrula</button></form>
<p class="small"><a href="/login">Vazgeç</a></p></div>"""
        return Response(self.layout(req, "Doğrulama", body, bare=True))

    def post_2fa(self, req):
        st = self._twofa_state(req)
        if not st or st.get("setup_secret"):
            return Response.redirect("/login")
        acct = st.get("acct") or self._user_lookup(st["user"])
        if acct is None or not acct["active"]:
            with self._twofa_lock:
                self.twofa.pop(req.ip, None)
            return self._login_form(req, "Hesap bulunamadi veya pasif.")
        if not self._totp_check(acct, req.f("kod", "")):
            st["tries"] += 1
            self.security_event("2fa_hatali", req)
            if st["tries"] >= 5:
                with self._twofa_lock:
                    self.twofa.pop(req.ip, None)
                self.login_limit_ip.hit(req.ip)
                return self._login_form(req, "Kod 5 kez hatali girildi. Bastan baslayin.")
            return self.page_2fa(req, "Kod hatalı. Telefonun saati doğru mu?")
        with self._twofa_lock:
            self.twofa.pop(req.ip, None)
        return self._finish_login(req, acct, st.get("next") or "/")

    def _totp_setup_html(self, secret, account, action, csrf="", islem_hidden="", cancel_html=""):
        """QR + elle giris anahtari + dogrulama kutusu (giris kurulumu ve Guvenlik sayfasi ortak)."""
        uri = totp_uri(secret, account, self.bot.BOT_NAME)
        qr = totp_qr_svg(uri)
        qr_html = f'<div class="qr">{qr}</div>' if qr else '<p class="hint">QR üretilemedi (segno paketi yok); anahtarı uygulamaya elle girin.</p>'
        grup = " ".join(secret[i:i + 4] for i in range(0, len(secret), 4))
        return f"""<ol class="steps"><li>Telefona <b>Google Authenticator</b> (ya da Microsoft Authenticator / Authy) kurun.</li>
<li>Uygulamada <b>+</b> → <b>QR kodu tara</b> deyip bu kareyi okutun:</li></ol>
{qr_html}
<p class="small muted">Tarayamıyorsanız "Kurulum anahtarı gir" seçin ve şunu yazın:<br><code class="key">{grup}</code></p>
<form method="post" action="{action}" autocomplete="off" class="form">{csrf}{islem_hidden}
<label>3. Uygulamada görünen 6 haneli kod<input name="kod" inputmode="numeric" pattern="[0-9]{{6}}" maxlength="6" required autofocus autocomplete="one-time-code"></label>
<div class="btnrow"><button class="btn primary">Doğrula ve etkinleştir</button> {cancel_html}</div></form>"""

    def page_2fa_setup(self, req, error=""):
        st = self._twofa_state(req)
        if not st or not st.get("setup_secret"):
            return Response.redirect("/login")
        err = f'<div class="flash err">{_h(error)}</div>' if error else ""
        body = f"""<div class="login-card wide"><h1>🔐 Google Authenticator kurulumu</h1>
<p class="muted">Yönetici bu hesap için ikinci adımı zorunlu kıldı. Bir kez kurulur; sonraki girişlerde yalnızca kod sorulur.</p>{err}
{self._totp_setup_html(st["setup_secret"], st["user"], "/login/kurulum", cancel_html='<a class="btn" href="/login">Vazgeç</a>')}</div>"""
        return Response(self.layout(req, "2FA kurulumu", body, bare=True))

    def post_2fa_setup(self, req):
        st = self._twofa_state(req)
        if not st or not st.get("setup_secret"):
            return Response.redirect("/login")
        acct = st.get("acct") or self._user_lookup(st["user"])
        if acct is None or not acct["active"]:
            return self._login_form(req, "Hesap bulunamadi veya pasif.")
        c = totp_verify(st["setup_secret"], req.f("kod", ""), 0)
        if c is None:
            st["tries"] += 1
            if st["tries"] >= 5:
                with self._twofa_lock:
                    self.twofa.pop(req.ip, None)
                return self._login_form(req, "Kod 5 kez hatali girildi. Bastan baslayin.")
            return self.page_2fa_setup(req, "Kod eşleşmedi. QR'ı yeniden okutup uygulamadaki güncel kodu girin.")
        self._totp_set(acct, st["setup_secret"], c)
        with self._twofa_lock:
            self.twofa.pop(req.ip, None)
        self.db.admin_log(0, "panel:2fa_kuruldu", acct["user"])
        return self._finish_login(req, acct, st.get("next") or "/")

    def _finish_login(self, req, acct, nxt):
        sid = self.sessions.create(acct["user"], req.ip, req.ua, acct["role"])
        req.session = self.sessions.get(sid, req.ip, req.ua)
        req.session["must_change"] = bool(acct.get("must_change"))
        req.session["db_user"] = bool(acct.get("db"))
        req.sid = sid
        if acct.get("db"):
            try:
                self.db.exe("UPDATE panel_users SET last_login=? WHERE id=?",
                            (datetime.now().isoformat(timespec="seconds"), acct["id"]))
            except Exception:
                pass
        self.audit(req, "login", "basarili")
        self.flash(req, "Hoş geldiniz. Oturum açıldı.")
        if acct.get("must_change"):
            nxt = "/guvenlik"
        return Response(b"", 303, "text/plain", [("Location", nxt), ("Set-Cookie", self._cookie(sid))])

    def _cookie(self, sid, expire=False):
        c = f"{SESSION_COOKIE}={sid}; Path=/; HttpOnly; SameSite=Strict"
        if self.tls:
            c += "; Secure"
        if expire:
            c += "; Max-Age=0"
        return c

    def post_logout(self, req):
        if req.session:
            self.audit(req, "logout")
            self.sessions.destroy(req.sid)
        return Response(b"", 303, "text/plain", [("Location", "/login"), ("Set-Cookie", self._cookie("x", expire=True))])

    # =====================================================================
    # OZET / DURUM
    # =====================================================================
    def api_status(self, req):
        hb = self.db.get_setting("bot_heartbeat") or ""
        return Response.json({"telegram": self.telegram_status(), "heartbeat": hb,
                              "uptime_sn": int(time.time() - self.started_at),
                              "oturumlar": self.sessions.count()})

    def page_dashboard(self, req):
        b = self.bot
        s = self.db.get_stats()
        yeni_sik = self.db.count_new_complaints()
        yeni_ss = self.db.count_screenshots(only_new=True)
        bekleyen = self.db.get_pending_scheduled()
        gecmis = self.db.list_broadcast_logs(8)
        siteid = self.db.count_site_id_records()
        medya = self.db.count_campaign_media()
        hb = self.db.get_setting("bot_heartbeat") or "-"

        def tile(label, val, href=None, tone=""):
            inner = f'<div class="tile {tone}"><div class="val">{_h(val)}</div><div class="lbl">{_h(label)}</div></div>'
            return f'<a class="tile-link" href="{href}">{inner}</a>' if href else inner

        tiles = "".join([
            tile("Toplam kullanıcı", s["total"], "/kullanicilar"),
            tile("Son 24 saat aktif", s["active24"]),
            tile("Bugün katılan", s["today"]),
            tile("Bu hafta katılan", s["week"]),
            tile("Engelli", s["banned"], "/kullanicilar?f=banli", "warn" if s["banned"] else ""),
            tile("Site ID kayıtlı", siteid, "/siteid"),
            tile("Yeni şikayet", yeni_sik, "/sikayetler", "warn" if yeni_sik else ""),
            tile("Yeni ekran görüntüsü", yeni_ss, "/ekranlar", "warn" if yeni_ss else ""),
            tile("Bekleyen zamanlı mesaj", len(bekleyen), "/bildirim/zamanli"),
            tile("📌 Sabit mesaj", self.db.count_pins(), "/sabitle"),
            tile("Medya kütüphanesi", medya, "/medya"),
            tile("Giriş butonu görüntülenme", s.get("giris_views", 0)),
            tile("Toplam mesaj", s["total_msgs"]),
        ])
        seg = "".join(f"<li>{_h(b.SEGMENTS[k])}: <b>{v}</b></li>" for k, v in s["seg"].items())
        rows = "".join(
            f"<tr><td>{_h(str(r['created_at'])[:16].replace('T', ' '))}</td><td>{_h(r['kind'])}</td>"
            f"<td>{_h(b.target_label(r['target'] or 'all'))}</td><td class='ok'>{r['ok']}</td><td class='bad'>{r['fail']}</td></tr>"
            for r in gecmis) or "<tr><td colspan=5 class=muted>Henüz gönderim yok.</td></tr>"
        hizli = f"""<div class="card"><h3>Hızlı işlemler</h3><div class="btnrow">
<a class="btn primary" href="/bildirim">📣 Bildirim gönder</a>
<a class="btn" href="/acilis">🚀 Açılış ekranını düzenle</a>
<a class="btn" href="/menu">📱 Telefon menüsü</a>
<form method="post" action="/telegram-uygula" class="inline">{self.csrf_field(req)}<input type="hidden" name="geri" value="/">
<button class="btn ghost">🔄 Menü/komutları Telegram'a yeniden uygula</button></form></div></div>"""
        body = f"""<div class="tiles">{tiles}</div>{hizli}
<div class="grid2"><div class="card"><h3>Son gönderimler</h3><table class="tbl"><thead><tr><th>Zaman</th><th>Tür</th><th>Hedef</th><th>✅</th><th>❌</th></tr></thead><tbody>{rows}</tbody></table>
<p><a href="/bildirim/gecmis">Tüm geçmiş →</a></p></div>
<div class="card"><h3>Segmentler</h3><ul class="clean">{seg}</ul>
<h3>Bot durumu</h3><p class="small muted">Son zamanlayıcı kalp atışı: {_h(hb.replace('T', ' ')[:19])}<br>
Yöneticiler (admins.txt): {_h(', '.join(str(a) for a in b.ADMIN_IDS))}<br>
Panel: {_h(self.url)} · Oturum: {self.sessions.count()} aktif<br>
Yapay zeka: {'açık (' + _h(self.ai.settings()['ai_model']) + ', bugün ' + str(self.db.count_ai_logs(datetime.now().strftime('%Y-%m-%d'))) + ' cevap)' if self.ai.enabled() else 'kapalı'} ·
Webhook: {'açık' if self.webhook.settings()['webhook_url'] else 'kapalı'} ·
API anahtarı: {len([k for k in self.db.exe('SELECT id FROM api_keys WHERE active=1')])} aktif</p></div></div>"""
        return Response(self.layout(req, "Özet", body))

    # =====================================================================
    # BILDIRIM (TOPLU MESAJ) SISTEMI
    # =====================================================================
    def _audience_options(self, selected="all"):
        b = self.bot
        opts = [("all", "👥 Herkes"), ("active24", "🕐 Son 24 saat aktif"), ("siteid", "🆔 Site ID bağlı üyeler")]
        opts += [(k, v) for k, v in b.AUTO_SEGMENTS.items()]
        opts += [(k, v) for k, v in b.SEGMENTS.items()]
        opts += [("ids", "🆔 Site ID listesi (aşağıya yazın)"), ("tgids", "👤 Telegram ID listesi (aşağıya yazın)")]
        return "".join(f'<option value="{_h(k)}"{" selected" if k == selected else ""}>{_h(v)}</option>' for k, v in opts)

    def _media_options(self, selected=""):
        rows = self.db.list_campaign_media()
        out = ['<option value="">— medya yok (yalnızca metin) —</option>']
        for r in rows:
            ad = r["name"] or f"#{r['id']}"
            sel = " selected" if str(r["id"]) == str(selected) else ""
            out.append(f'<option value="{r["id"]}" data-type="{_h(r["media_type"])}"{sel}>#{r["id"]} · {_h(ad)} ({_h(r["media_type"])})</option>')
        return "".join(out)

    @staticmethod
    def _fmt_bar(target):
        """Metin alani icin bicimlendirme arac cubugu (panel.js data-wrap ile sarar)."""
        btn = lambda wrap, label, title: f'<button type="button" class="fmt" data-wrap="{wrap}" title="{title}">{label}</button>'
        return (f'<div class="fmt-bar" data-target="{target}">'
                + btn("**", "<b>B</b>", "Kalın") + btn("__", "<i>I</i>", "İtalik") + btn("++", "<u>U</u>", "Altı çizili")
                + btn("~~", "<s>S</s>", "Üstü çizili") + btn("||", "👁 Gizli", "Gizli (spoiler): dokununca görünür")
                + btn("`", "⧉ Kod", "Kopyalanabilir metin (kod, adres...)")
                + '<button type="button" class="fmt" data-link="1" title="Tıklanabilir yazı">🔗 Link</button></div>')

    def _device_picker(self):
        return """<div class="device-bar"><label>Önizleme cihazı
<select class="device-select" data-target="onizleme"><option value="phone">📱 Telefon</option>
<option value="tablet">📟 Tablet</option><option value="pc">🖥 PC (Telegram Desktop)</option></select></label>
<label class="small"><input type="checkbox" class="dark-toggle" data-target="onizleme"> Koyu tema</label></div>"""

    def page_broadcast(self, req):
        b = self.bot
        pre = {}
        sablon = req.q("sablon")
        if sablon.isdigit():
            t = self.db.get_template(int(sablon))
            if t:
                try:
                    pre = json.loads(t["payload"])
                except ValueError:
                    pre = {}
        hizli = req.q("hizli")
        if hizli == "giris":
            link = self.db.get_setting("giris_link") or b.DEFAULT_GIRIS_LINK
            pre = {"title": "🔗 GÜNCEL GİRİŞ ADRESİ", "text": "Giriş adresimiz güncellendi! Aşağıdaki butondan yeni adrese ulaşabilirsin 👇",
                   "btn_text": self.db.get_setting("giris_btn_text") or b.DEFAULT_GIRIS_BTN, "btn_url": link}
        elif hizli == "miniapp":
            link = self.db.get_setting("miniapp_link") or ""
            pre = {"title": "📱 MİNİ APP GÜNCELLENDİ", "text": "Mini uygulamamız yenilendi. Hemen dene 👇",
                   "btn_text": "📱 Mini App", "btn_url": link}
        codes_text = "\n".join(pre.get("codes") or ([pre["code"]] if pre.get("code") else []))
        media_pk = ""
        if pre.get("media_id"):
            for r in self.db.list_campaign_media():
                if r["media_id"] == pre["media_id"]:
                    media_pk = r["id"]
        yarin = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%dT%H:00")
        admin_ids = ",".join(str(a) for a in b.ADMIN_IDS)
        body = f"""<div class="split">
<form method="post" action="/bildirim/gonder" class="card form" id="bcForm">{self.csrf_field(req)}
<h3>Mesaj içeriği</h3>
<label>Başlık (kalın görünür)<input name="baslik" maxlength="120" value="{_h(pre.get('title', ''))}" data-prev="title"></label>
<label>Metin{self._fmt_bar("metin")}<textarea name="metin" rows="6" maxlength="3000" data-prev="text">{_h(pre.get('text', ''))}</textarea>
<span class="hint">Vurgu: **kalın** __italik__ ++altı çizili++ ~~üstü çizili~~ ||gizli|| `kopyalanabilir` · Tıklanabilir yazı: [[TIKLA|https://site.com]]</span></label>
<div class="row2"><label>Promosyon kodları (her satıra bir kod)<textarea name="kodlar" rows="2" maxlength="600" data-prev="codes">{_h(codes_text)}</textarea></label>
<label>Kod görünümü<select name="kod_stili" data-prev="code_style"><option value="copy"{' selected' if pre.get('code_style', 'copy') == 'copy' else ''}>Kopyalanabilir</option><option value="spoiler"{' selected' if pre.get('code_style') == 'spoiler' else ''}>Gizli (dokununca açılır)</option></select></label></div>
<label>Medya (kütüphaneden)<select name="medya" data-prev="media">{self._media_options(media_pk)}</select>
<span class="hint">Yeni foto/video eklemek için <a href="/medya">Medya Kütüphanesi</a>.</span></label>
<div class="row2"><label>1. buton yazısı<input name="btn1_text" maxlength="40" value="{_h(pre.get('btn_text', ''))}" data-prev="btn1_text"></label>
<label>1. buton linki<input name="btn1_url" maxlength="300" value="{_h(pre.get('btn_url', ''))}" data-prev="btn1_url" placeholder="https://"></label></div>
<div class="row2"><label>2. buton yazısı<input name="btn2_text" maxlength="40" value="{_h(pre.get('btn2_text', ''))}" data-prev="btn2_text"></label>
<label>2. buton linki<input name="btn2_url" maxlength="300" value="{_h(pre.get('btn2_url', ''))}" data-prev="btn2_url" placeholder="https://"></label></div>
<h3>Hedef kitle</h3>
<label>Kime gidecek?<select name="hedef" id="hedefSec">{self._audience_options(pre.get('target') if pre.get('target') in ('all','active24','siteid') else 'all')}</select></label>
<label class="hedef-ek" data-for="ids" hidden>Site ID listesi (virgül veya satır)<textarea name="siteid_liste" rows="3" maxlength="20000"></textarea></label>
<label class="hedef-ek" data-for="tgids" hidden>Telegram ID listesi (virgül veya satır)<textarea name="tgid_liste" rows="3" maxlength="20000"></textarea></label>
<h3>Ne yapılsın?</h3>
<label class="switch-row"><span class="sw-ico">📌</span><span class="sw-text"><b>Sohbette sabitle</b><small>Mesaj her kullanıcının sohbetinde üstte sabit kalır</small></span>
<span class="switch"><input type="checkbox" name="sabitle" value="1" id="bcPin" data-prev="pin"><i></i></span></label>
<div class="radios">
<label><input type="radio" name="eylem" value="simdi" checked> Şimdi gönder</label>
<label><input type="radio" name="eylem" value="test"> Önce bana test gönder (yöneticiler: {_h(admin_ids)})</label>
<label><input type="radio" name="eylem" value="zamanla"> Zamanla → <input type="datetime-local" name="zaman" value="{yarin}"></label>
<label><input type="radio" name="eylem" value="sablon"> Şablon olarak kaydet → <input name="sablon_adi" maxlength="30" placeholder="Şablon adı"></label>
</div>
<div class="btnrow"><button class="btn primary" data-confirm="Gönderim başlatılsın mı?">Uygula</button>
<a class="btn ghost" href="/bildirim/sablonlar">Şablonlar</a><a class="btn ghost" href="/bildirim?hizli=giris">Hızlı: giriş adresi değişti</a>
<a class="btn ghost" href="/bildirim?hizli=miniapp">Hızlı: Mini App güncellendi</a></div>
</form>
<div class="card preview-card"><h3>Canlı önizleme</h3>{self._device_picker()}
<div class="device phone" id="onizleme" data-botname="{_h(self.bot.BOT_NAME)}"><div class="screen"><div class="chat" id="bcPreview"></div></div></div>
<p class="hint">Önizleme yaklaşık görünümdür; Telegram istemcisi ve yazı tipi ayarlarına göre küçük farklar olabilir.</p></div></div>"""
        return Response(self.layout(req, "Bildirim Gönder", body, active="/bildirim"))

    def _payload_from_form(self, req):
        b = self.bot
        title = self.clean_text(req.f("baslik"), 120)
        text = self.clean_text(req.f("metin"), b.MAX_BROADCAST_LENGTH)
        codes = []
        for c in re.split(r"[\n,]", req.f("kodlar", "")):
            c = b._CTRL_CHARS.sub("", c).strip()
            if c:
                if len(c) > b.MAX_CODE_LENGTH or not re.fullmatch(r"[A-Za-z0-9_\-]+", c):
                    raise ValueError(f"Gecersiz kod: {c[:30]} (harf/rakam/-/_ ve en fazla {b.MAX_CODE_LENGTH} karakter)")
                codes.append(c)
        codes = codes[:10]
        style = req.f("kod_stili", "copy")
        if style not in ("copy", "spoiler"):
            style = "copy"
        media_id = media_type = ""
        mpk = req.f("medya", "")
        if mpk.isdigit():
            row = self.db.get_campaign_media(int(mpk))
            if not row:
                raise ValueError("Secilen medya kutuphanede yok.")
            media_id, media_type = row["media_id"], row["media_type"]
        btn1_t = b._plain_label(self.clean_text(req.f("btn1_text"), 40), 40)
        btn1_u = self.clean_url(req.f("btn1_url"))
        btn2_t = b._plain_label(self.clean_text(req.f("btn2_text"), 40), 40)
        btn2_u = self.clean_url(req.f("btn2_url"))
        if (btn1_t and not btn1_u) or (btn1_u and not btn1_t):
            raise ValueError("1. buton icin hem yazi hem link gerekli.")
        if (btn2_t and not btn2_u) or (btn2_u and not btn2_t):
            raise ValueError("2. buton icin hem yazi hem link gerekli.")
        if btn2_t and not btn1_t:
            btn1_t, btn1_u, btn2_t, btn2_u = btn2_t, btn2_u, "", ""
        if not (title or text or media_id):
            raise ValueError("Baslik, metin veya medyadan en az biri gerekli.")
        if media_id and codes:
            typ = "full"
        elif media_id and btn1_t:
            typ = "photobtn"
        elif media_id:
            typ = "photo"
        elif codes:
            typ = "promocode"
        else:
            typ = "text"
        payload = {"type": typ, "title": title, "text": text, "codes": codes, "code_style": style,
                   "media_id": media_id, "media_type": media_type, "btn_text": btn1_t, "btn_url": btn1_u,
                   "btn2_text": btn2_t, "btn2_url": btn2_u}
        govde = b.build_payload_text(payload)
        if media_id and len(re.sub(r"<[^>]+>", "", govde)) > 1024:
            raise ValueError("Medyali mesajlarda aciklama 1024 karakteri asamaz; metni kisaltin.")
        if not media_id and len(govde) > 4096:
            raise ValueError("Mesaj 4096 karakteri asiyor.")
        return payload

    def _target_from_form(self, req):
        b = self.bot
        hedef = req.f("hedef", "all")
        if hedef == "ids":
            ids = []
            for x in re.split(r"[\s,;]+", req.f("siteid_liste", "")):
                x = x.strip()
                if x:
                    if not b.SITE_ID_PATTERN.fullmatch(x) or len(x) > b.MAX_SITE_ID_LENGTH:
                        raise ValueError(f"Gecersiz Site ID: {x[:30]}")
                    ids.append(x)
            if not ids:
                raise ValueError("Site ID listesi bos.")
            return "ids:" + ",".join(ids[:2000])
        if hedef == "tgids":
            ids = [x for x in re.split(r"[\s,;]+", req.f("tgid_liste", "")) if x]
            for x in ids:
                if not b.is_valid_id(x):
                    raise ValueError(f"Gecersiz Telegram ID: {x[:20]}")
            if not ids:
                raise ValueError("Telegram ID listesi bos.")
            return "tgids:" + ",".join(ids[:2000])
        gecerli = {"all", "active24", "siteid"} | set(b.AUTO_SEGMENTS) | set(b.SEGMENTS)
        if hedef not in gecerli:
            raise ValueError("Gecersiz hedef.")
        return hedef

    async def _panel_deliver(self, payload, target, who, kind="\U0001f310 Panel"):
        b = self.bot
        ctx = SimpleNamespace(bot=self.app.bot)
        try:
            ok, fail, total, ozet = await b.deliver_payload(ctx, payload, target)
        except Exception as exc:
            logger.exception("panel gonderimi basarisiz")
            ok, fail, total, ozet = 0, 0, 0, f"Hata: {exc}"
        b._log_broadcast(kind, target, ok, fail, total, payload, 0)
        try:
            self.db.admin_log(0, "panel:broadcast", f"[{who}] {payload.get('type')} {target[:40]} ok:{ok} fail:{fail}")
        except Exception:
            pass
        rapor = (f"Panelden gonderim ({who}).\nHedef: {b.target_label(target)}\n"
                 f"\u2705 Basarili: {ok}\n\u274c Basarisiz: {fail}" + (f"\n\n{ozet}" if ozet else ""))
        for aid in b.ADMIN_IDS:
            try:
                await self.app.bot.send_message(chat_id=aid, text=b.box_message("PANEL GONDERIMI TAMAMLANDI", rapor, "\U0001f389"),
                                                parse_mode="HTML")
            except Exception:
                pass
        return ok, fail, total

    def post_broadcast(self, req):
        b = self.bot
        try:
            payload = self._payload_from_form(req)
            eylem = req.f("eylem", "simdi")
            if eylem == "test":
                if not b.ADMIN_IDS:
                    raise ValueError("admins.txt bos; test gonderilecek yonetici yok.")
                target = "tgids:" + ",".join(str(a) for a in b.ADMIN_IDS)
            else:
                target = self._target_from_form(req)
            payload["target"] = target
        except ValueError as e:
            self.flash(req, str(e), "err")
            return Response.redirect("/bildirim")
        who = req.session["user"]
        if req.f("sabitle") == "1":
            payload["pin"] = 1
            payload["pin_grup"] = int(time.time())
        if eylem == "sablon":
            ad = self.clean_text(req.f("sablon_adi"), 30) or (payload.get("title") or payload.get("text") or "Sablon")[:30]
            tid = self.db.add_template(ad, json.dumps(payload, ensure_ascii=False))
            self.audit(req, "sablon_kaydet", f"#{tid} {ad}")
            self.flash(req, f"Şablon kaydedildi: #{tid} {ad}")
            return Response.redirect("/bildirim/sablonlar")
        if eylem == "zamanla":
            try:
                when = datetime.strptime(req.f("zaman", ""), "%Y-%m-%dT%H:%M")
            except ValueError:
                self.flash(req, "Gecersiz tarih/saat.", "err")
                return Response.redirect("/bildirim")
            if when <= datetime.now() + timedelta(minutes=1):
                self.flash(req, "Zaman gelecekte olmali (en az 1 dakika sonra).", "err")
                return Response.redirect("/bildirim")
            sid = self.db.add_scheduled(json.dumps(payload, ensure_ascii=False), target, when.isoformat(timespec="seconds"))
            self.audit(req, "zamanla", f"#{sid} {target[:40]} {when:%d.%m.%Y %H:%M}")
            self.flash(req, f"Zamanlı mesaj #{sid} kaydedildi: {when:%d.%m.%Y %H:%M} · {b.target_label(target)}")
            return Response.redirect("/bildirim/zamanli")
        # simdi / test
        kitle = len(b.resolve_audience(target))
        if kitle == 0:
            self.flash(req, "Hedef kitlede kimse yok (banlilar ve bota hic /start yazmayanlar kapsam disidir).", "err")
            return Response.redirect("/bildirim")
        self.fire(self._panel_deliver(payload, target, who, "\U0001f9ea Test" if eylem == "test" else "\U0001f310 Panel"))
        self.audit(req, "gonder" if eylem != "test" else "test_gonder", f"{payload['type']} {target[:40]} kitle:{kitle}")
        self.flash(req, f"Gönderim başlatıldı: {kitle} alıcı · {b.target_label(target)}. Sonuç Telegram'da yöneticilere ve Geçmiş sayfasında görünür.")
        return Response.redirect("/bildirim/gecmis")

    def _payload_summary(self, raw):
        try:
            p = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except ValueError:
            return _h(str(raw)[:120])
        body = re.sub(r"<[^>]+>", "", self.bot.build_payload_text(p))
        body = html.unescape(body)
        ek = []
        if p.get("media_id"):
            ek.append("🖼 medya")
        if p.get("btn_text"):
            ek.append(f"🔘 {p['btn_text']}")
        if p.get("btn2_text"):
            ek.append(f"🔘 {p['btn2_text']}")
        return _h(body[:160] + ("…" if len(body) > 160 else "")) + (f'<br><span class="muted small">{_h(" · ".join(ek))}</span>' if ek else "")

    def page_broadcast_history(self, req):
        b = self.bot
        rows = self.db.list_broadcast_logs(200)
        tr = "".join(
            f"<tr><td>#{r['id']}</td><td>{_h(str(r['created_at'])[:16].replace('T', ' '))}</td><td>{_h(r['kind'])}</td>"
            f"<td>{_h(b.target_label(r['target'] or 'all'))}</td><td class='ok'>{r['ok']}</td><td class='bad'>{r['fail']}</td>"
            f"<td>{r['total']}</td><td class='small'>{self._payload_summary(r['payload'])}</td><td>{self._preview_btn(r['payload'])}</td></tr>" for r in rows
        ) or "<tr><td colspan=9 class=muted>Kayıt yok.</td></tr>"
        body = f"""<div class="card"><p class="muted">Son 200 gönderim. 👁 ile mesajın telefonda nasıl göründüğünü açın.</p>
<table class="tbl"><thead><tr><th>#</th><th>Zaman</th><th>Tür</th><th>Hedef</th><th>✅</th><th>❌</th><th>Toplam</th><th>İçerik</th><th></th></tr></thead><tbody>{tr}</tbody></table></div>{self._preview_modal()}"""
        return Response(self.layout(req, "Gönderim Geçmişi", body, active="/bildirim/zamanli"))

    def page_scheduled(self, req):
        b = self.bot
        rows = self.db.get_pending_scheduled()
        csrf = self.csrf_field(req)
        tr = ""
        for r in rows:
            run = str(r["run_at"])[:16]
            tr += f"""<tr><td>#{r['id']}</td><td>{_h(run.replace('T', ' '))}</td><td>{_h(b.target_label(r['target'] or 'all'))}</td>
<td class="small">{self._payload_summary(r['payload'])}</td>
<td class="actions"><form method="post" action="/bildirim/zamanli" class="inline">{csrf}<input type="hidden" name="id" value="{r['id']}">
<input type="datetime-local" name="zaman" value="{_h(run)}"><button class="btn small" name="islem" value="zaman">Saati değiştir</button>
<button class="btn small" name="islem" value="simdi" data-confirm="#{r['id']} şimdi gönderilsin mi?">Şimdi gönder</button>
<button class="btn small danger" name="islem" value="iptal" data-confirm="#{r['id']} iptal edilsin mi?">İptal</button></form> {self._preview_btn(r['payload'])}</td></tr>"""
        tr = tr or "<tr><td colspan=5 class=muted>Bekleyen zamanlı mesaj yok.</td></tr>"
        planli = ""
        for p in self.db.planned_publishes():
            etiket = "🎯 Kampanya" if p["tur"] == "kampanya" else "📢 Duyuru"
            hedef = b.CAMPAIGN_SEGMENT_LABEL(p["segment"]) if p.get("segment") else "Herkes"
            planli += f"""<tr><td>{etiket} #{p['id']}</td><td>{_h(str(p['publish_at'])[:16].replace('T', ' '))}</td><td>{_h(hedef)}</td>
<td>{_h(html.unescape(p['title']))}{' <span class="badge pin" title="Sohbette sabitlenecek">📌</span>' if p.get('pin') else ''}</td>
<td class="actions"><form method="post" action="/bildirim/zamanli" class="inline">{csrf}<input type="hidden" name="tur" value="{p['tur']}"><input type="hidden" name="id" value="{p['id']}">
<button class="btn small" name="islem" value="yayin_simdi" data-confirm="Şimdi yayınlansın mı?">Şimdi yayınla</button>
<button class="btn small danger" name="islem" value="yayin_iptal" data-confirm="Yayın planı iptal edilsin mi? (kayıt menüde kalır)">Planı iptal et</button></form>
<a class="btn small ghost" href="/icerik?duzenle={p['tur']}:{p['id']}#duzenle">Düzenle</a></td></tr>"""
        planli = planli or "<tr><td colspan=5 class=muted>Planlı yayın yok. Kampanya/duyuru formunda <b>📣 Yayınla → şu zamanda</b> seçin.</td></tr>"
        gecmis = self.db.exe("SELECT * FROM scheduled WHERE status!='bekliyor' ORDER BY id DESC LIMIT 30")
        g = "".join(f"<tr><td>#{r['id']}</td><td>{_h(str(r['run_at'])[:16].replace('T', ' '))}</td><td>{_h(r['status'])}</td>"
                    f"<td>{_h(b.target_label(r['target'] or 'all'))}</td><td class='small'>{self._payload_summary(r['payload'])}</td></tr>" for r in gecmis) \
            or "<tr><td colspan=5 class=muted>Yok.</td></tr>"
        body = f"""<div class="card"><h3>📣 Planlı kampanya / duyuru yayınları</h3>
<table class="tbl"><thead><tr><th>Kayıt</th><th>Yayın zamanı</th><th>Hedef</th><th>Başlık</th><th>İşlem</th></tr></thead><tbody>{planli}</tbody></table></div>
<div class="card"><h3>📅 Bekleyen zamanlı mesajlar</h3>
<table class="tbl"><thead><tr><th>#</th><th>Gönderim zamanı</th><th>Hedef</th><th>İçerik</th><th>İşlem</th></tr></thead><tbody>{tr}</tbody></table>
<p class="hint">Zamanlayıcı her dakika kontrol eder; gönderimden {b.SCHED_NOTIFY_MINUTES} dk önce yöneticilere Telegram'dan hatırlatma gider.</p></div>{self._preview_modal()}
<div class="card"><h3>Tamamlanan / iptal edilen zamanlı mesajlar</h3>
<table class="tbl"><thead><tr><th>#</th><th>Zaman</th><th>Durum</th><th>Hedef</th><th>İçerik</th></tr></thead><tbody>{g}</tbody></table></div>
<p><a class="btn" href="/bildirim/gecmis">📜 Tüm gönderim geçmişi</a> <a class="btn" href="/bildirim/sablonlar">📋 Şablonlar</a></p>"""
        return Response(self.layout(req, "Zamanlı Mesajlar", body, active="/bildirim/zamanli"))

    def post_scheduled(self, req):
        sid = req.f("id", "")
        if not sid.isdigit():
            raise ValueError("id")
        sid = int(sid)
        islem = req.f("islem")
        if islem in ("yayin_simdi", "yayin_iptal"):
            tur = req.f("tur")
            if tur not in ("kampanya", "duyuru"):
                raise ValueError("tur")
            row = self.db.get_campaign(sid) if tur == "kampanya" else self.db.get_announcement(sid)
            if not row or row.get("published") or not row.get("publish_at"):
                self.flash(req, "Planli yayin bulunamadi (yayinlanmis veya iptal edilmis olabilir).", "err")
                return Response.redirect("/bildirim/zamanli")
            if islem == "yayin_iptal":
                self.db.set_plan(tur, sid, publish_at="")
                self.audit(req, "yayin_iptal", f"{tur} #{sid}")
                self.flash(req, f"{tur.capitalize()} #{sid} yayın planı iptal edildi; kayıt menüde görünmeye devam eder.")
            else:
                self.fire(self.bot.publish_content(SimpleNamespace(bot=self.app.bot), tur, sid, req.session["user"]))
                self.audit(req, "yayin_simdi", f"{tur} #{sid}")
                self.flash(req, f"{tur.capitalize()} #{sid} yayınlanıyor; sonuç Telegram'da yöneticilere ve Geçmiş sayfasında görünür.")
            return Response.redirect("/bildirim/zamanli")
        sc = self.db.get_scheduled(sid)
        if not sc or sc["status"] != "bekliyor":
            self.flash(req, "Kayit bulunamadi ya da artik beklemiyor.", "err")
            return Response.redirect("/bildirim/zamanli")
        islem = req.f("islem")
        if islem == "iptal":
            if self.db.claim_scheduled(sid):
                self.db.set_scheduled_status(sid, "iptal")
                self.audit(req, "zamanli_iptal", f"#{sid}")
                self.flash(req, f"#{sid} iptal edildi.")
            else:
                self.flash(req, "Kayit tam o anda gonderime girdi; iptal edilemedi.", "err")
        elif islem == "zaman":
            try:
                when = datetime.strptime(req.f("zaman", ""), "%Y-%m-%dT%H:%M")
            except ValueError:
                self.flash(req, "Gecersiz tarih.", "err")
                return Response.redirect("/bildirim/zamanli")
            if when <= datetime.now():
                self.flash(req, "Zaman gelecekte olmali.", "err")
                return Response.redirect("/bildirim/zamanli")
            self.db.update_scheduled_time(sid, when.isoformat(timespec="seconds"))
            self.audit(req, "zamanli_saat", f"#{sid} {when:%d.%m.%Y %H:%M}")
            self.flash(req, f"#{sid} yeni zaman: {when:%d.%m.%Y %H:%M}")
        elif islem == "simdi":
            if self.db.claim_scheduled(sid):
                try:
                    p = json.loads(sc["payload"])
                except ValueError:
                    p = {}
                self.db.set_scheduled_status(sid, "gonderildi")

                async def _git():
                    await self._panel_deliver(p, sc["target"] or "all", req.session["user"], f"\U0001f4c5 Zamanli #{sid} (panel)")
                self.fire(_git())
                self.audit(req, "zamanli_simdi", f"#{sid}")
                self.flash(req, f"#{sid} gonderimi baslatildi.")
            else:
                self.flash(req, "Kayit zaten gonderiliyor.", "err")
        return Response.redirect("/bildirim/zamanli")

    def page_templates(self, req):
        rows = self.db.get_templates()
        csrf = self.csrf_field(req)
        tr = "".join(f"""<tr><td>#{r['id']}</td><td>{_h(r['name'])}</td><td class="small">{self._payload_summary(r['payload'])}</td>
<td class="actions"><a class="btn small" href="/bildirim?sablon={r['id']}">Düzenle & gönder</a>
<form method="post" action="/bildirim/sablonlar" class="inline">{csrf}<input type="hidden" name="id" value="{r['id']}">
<button class="btn small danger" name="islem" value="sil" data-confirm="Şablon silinsin mi?">Sil</button></form></td></tr>""" for r in rows) \
            or "<tr><td colspan=4 class=muted>Şablon yok. Bildirim sayfasında “Şablon olarak kaydet” ile ekleyin.</td></tr>"
        body = f"""<div class="card"><table class="tbl"><thead><tr><th>#</th><th>Ad</th><th>İçerik</th><th>İşlem</th></tr></thead><tbody>{tr}</tbody></table></div>"""
        return Response(self.layout(req, "Şablonlar", body, active="/bildirim/zamanli"))

    def post_templates(self, req):
        tid = req.f("id", "")
        if req.f("islem") == "sil" and tid.isdigit():
            self.db.del_template(int(tid))
            self.audit(req, "sablon_sil", f"#{tid}")
            self.flash(req, f"Şablon #{tid} silindi.")
        return Response.redirect("/bildirim/sablonlar")

    # =====================================================================
    # ONIZLEME DURUMU (JS tarafina verilir)
    # =====================================================================
    def _media_pk_for(self, media_id):
        if not media_id:
            return ""
        for r in self.db.list_campaign_media():
            if r["media_id"] == media_id:
                return r["id"]
        return ""

    def _preview_state(self):
        b, g = self.bot, self.db.get_setting
        cfg = self.cfg
        camp_pk = g("active_campaign_media_library_id") or self._media_pk_for(g("campaign_media_id"))
        welcome_pk = self._media_pk_for(g("welcome_media_id"))
        reply_raw = b._live("reply_menu_buttons", b.REPLY_MENU_BUTTONS) or ""
        cmds = [{"cmd": c.command, "desc": c.description} for c in b._parse_user_commands()]
        layout = b.main_menu_layout()
        return {
            "bot_name": b._live("bot_name", "") or b.BOT_NAME,
            "bot_description": b._live("bot_description", cfg.get("BOT_DESCRIPTION", "")).replace("\\n", "\n"),
            "bot_short_description": b._live("bot_short_description", cfg.get("BOT_SHORT_DESCRIPTION", "")),
            "welcome_text": html.unescape(g("welcome_text") or b.DEFAULT_WELCOME),
            "welcome_media": f"/medya/goster/{welcome_pk}" if welcome_pk else (g("welcome_media_url") or b.DEFAULT_WELCOME_MEDIA_URL or ""),
            "welcome_media_type": g("welcome_media_type") or "photo",
            "register_btn": g("register_btn_text") or b.DEFAULT_REGISTER_BTN,
            "register_link": g("register_link") or b.DEFAULT_REGISTER_LINK,
            "giris_btn": g("giris_btn_text") or b.DEFAULT_GIRIS_BTN,
            "giris_link": g("giris_link") or b.DEFAULT_GIRIS_LINK,
            "console_btn": g("console_btn_text") or "💻 Konsol",
            "console_link": g("console_link") or "",
            "channel_link": g("channel_link") or b.DEFAULT_CHANNEL_LINK,
            "channel_text": html.unescape(g("channel_text") or b.DEFAULT_CHANNEL_TEXT),
            "campaign_title": html.unescape(g("campaign_title") or b.DEFAULT_CAMPAIGN_TITLE),
            "promo_caption": html.unescape(g("promo_caption") or b.DEFAULT_PROMO_CAP),
            "caption_link_text": html.unescape(g("caption_link_text") or b.DEFAULT_CAPTION_LINK_TEXT),
            "caption_link_url": g("caption_link_url") or b.DEFAULT_CAPTION_LINK_URL,
            "campaign_code": g("campaign_code") or b.DEFAULT_CAMPAIGN_CODE,
            "campaign_code_style": g("campaign_code_style") or b.DEFAULT_CAMPAIGN_CODE_STYLE,
            "campaign_media": f"/medya/goster/{camp_pk}" if camp_pk else (g("campaign_media_url") or b.DEFAULT_PROMO_IMAGE or ""),
            "campaign_media_type": g("campaign_media_type") or "photo",
            "bonus_btn": g("bonus_btn_text") or b.DEFAULT_BONUS_BTN,
            "bonus_link": g("bonus_link") or b.DEFAULT_BONUS_LINK,
            "site_id_on_start": b._flag("site_id_on_start", b.SITE_ID_ON_START),
            "site_id_prompt": html.unescape(g("site_id_prompt") or b.DEFAULT_SITE_ID_PROMPT),
            "send_main_menu_on_start": b._flag("send_main_menu_on_start", b.SEND_MAIN_MENU_ON_START),
            "main_menu_title": html.unescape(b._live("main_menu_title", b.MAIN_MENU_TITLE)),
            "main_menu_text": html.unescape(b._live("main_menu_text", b.MAIN_MENU_TEXT)),
            "main_menu_layout": layout,
            "main_menu_items": {k: v[0] for k, v in b.MAIN_MENU_ITEMS.items()},
            "screenshots_enabled": b.screenshots_enabled(),
            "reply_menu": [[x.strip()[:40] for x in row.split("|") if x.strip()] for row in reply_raw.split(",") if row.strip()],
            "reply_menu_prompt": b._live("reply_menu_prompt", b.REPLY_MENU_PROMPT),
            "reply_menu_mode": b._reply_menu_mode(),
            "menu_button_mode": b._menu_button_mode(),
            "menu_button_text": g("menu_button_text") or b.PLAY_MENU_TEXT,
            "commands": cmds,
        }

    def _state_script(self):
        data = json.dumps(self._preview_state(), ensure_ascii=False).replace("</", "<\\/")
        return f'<script type="application/json" id="previewState">{data}</script>'

    # =====================================================================
    # ACILIS EKRANI (Start oncesi profil + /start akisi)
    # =====================================================================
    def page_start_screen(self, req):
        st = self._preview_state()
        g = self.db.get_setting
        csrf = self.csrf_field(req)
        camp_pk = g("active_campaign_media_library_id") or ""
        welcome_pk = self._media_pk_for(g("welcome_media_id"))

        def chk(flag):
            return " checked" if flag else ""

        def sel(a, b_):
            return " selected" if a == b_ else ""
        body = f"""{self._state_script()}<div class="split">
<form method="post" action="/acilis" class="card form" id="startForm">{csrf}
<h3>1) Start'a basmadan önce görünen (bot profili)</h3>
<label>Bot adı <span class="hint">(Telegram günde sınırlı değişikliğe izin verir; boş bırakılırsa BotFather'daki ad kalır)</span>
<input name="bot_name" maxlength="64" value="{_h(st['bot_name'] if self.bot._live('bot_name','') else '')}" placeholder="{_h(st['bot_name'])}" data-prev="bot_name"></label>
<label>Kısa tanıtım (profilde, 120 kr.)<input name="bot_short_description" maxlength="120" value="{_h(st['bot_short_description'])}" data-prev="bot_short_description"></label>
<label>“Bu bot ne yapabilir?” metni (START öncesi boş sohbette, 512 kr.)<textarea name="bot_description" rows="3" maxlength="512" data-prev="bot_description">{_h(st['bot_description'])}</textarea></label>

<h3>2) /start sonrası karşılama</h3>
<label>Karşılama metni <span class="hint">{{name}} = kullanıcının adı · satır atlamak için Enter</span>
<textarea name="welcome_text" rows="3" maxlength="700" data-prev="welcome_text">{_h(st['welcome_text'])}</textarea></label>
<div class="row2"><label>Karşılama medyası (kütüphane)<select name="welcome_media_pk" data-prev="welcome_media_pk">{self._media_options(welcome_pk)}</select></label>
<label>…veya medya URL (https)<input name="welcome_media_url" maxlength="300" value="{_h(g('welcome_media_url') or '')}" data-prev="welcome_media_url" placeholder="boş = kütüphane seçimi"></label></div>
<div class="row2"><label>Üye Ol butonu yazısı<input name="register_btn_text" maxlength="40" value="{_h(html.unescape(st['register_btn']))}" data-prev="register_btn"></label>
<label>Üye Ol linki<input name="register_link" maxlength="300" value="{_h(st['register_link'])}" data-prev="register_link"></label></div>
<div class="row2"><label>Giriş butonu yazısı<input name="giris_btn_text" maxlength="40" value="{_h(html.unescape(st['giris_btn']))}" data-prev="giris_btn"></label>
<label>Güncel giriş linki (https)<input name="giris_link" maxlength="300" value="{_h(st['giris_link'])}" data-prev="giris_link"></label></div>
<div class="row2"><label>Konsol butonu yazısı (isteğe bağlı)<input name="console_btn_text" maxlength="40" value="{_h(html.unescape(st['console_btn']))}" data-prev="console_btn"></label>
<label>Konsol linki (boş = buton yok)<input name="console_link" maxlength="300" value="{_h(st['console_link'])}" data-prev="console_link"></label></div>
<div class="row2"><label>Kanal linki (boş = kanal mesajı yok)<input name="channel_link" maxlength="300" value="{_h(st['channel_link'])}" data-prev="channel_link"></label>
<label>Kanal mesajı yazısı<input name="channel_text" maxlength="120" value="{_h(st['channel_text'])}" data-prev="channel_text"></label></div>

<h3>3) Günün kampanyası (karşılamanın ardından gelir)</h3>
<div class="row2"><label>Kampanya başlığı<input name="campaign_title" maxlength="80" value="{_h(st['campaign_title'])}" data-prev="campaign_title"></label>
<label>Kampanya medyası (kütüphane)<select name="campaign_media_pk" data-prev="campaign_media_pk">{self._media_options(camp_pk)}</select></label></div>
<label>Kampanya açıklaması<textarea name="promo_caption" rows="3" maxlength="700" data-prev="promo_caption">{_h(st['promo_caption'])}</textarea></label>
<div class="row2"><label>Tıklanabilir yazı<input name="caption_link_text" maxlength="80" value="{_h(st['caption_link_text'])}" data-prev="caption_link_text"></label>
<label>Yazının linki<input name="caption_link_url" maxlength="300" value="{_h(st['caption_link_url'])}" data-prev="caption_link_url"></label></div>
<div class="row3"><label>Kampanya kodu<input name="campaign_code" maxlength="60" value="{_h(st['campaign_code'])}" data-prev="campaign_code"></label>
<label>Kod görünümü<select name="campaign_code_style" data-prev="campaign_code_style"><option value="copy"{sel(st['campaign_code_style'],'copy')}>Kopyalanabilir</option><option value="spoiler"{sel(st['campaign_code_style'],'spoiler')}>Gizli</option></select></label>
<label>…veya kampanya medya URL<input name="campaign_media_url" maxlength="300" value="{_h(g('campaign_media_url') or '')}" data-prev="campaign_media_url"></label></div>
<div class="row2"><label>Aktif Et butonu yazısı<input name="bonus_btn_text" maxlength="40" value="{_h(html.unescape(st['bonus_btn']))}" data-prev="bonus_btn"></label>
<label>Aktif Et linki<input name="bonus_link" maxlength="300" value="{_h(st['bonus_link'])}" data-prev="bonus_link"></label></div>

<h3>4) Açılış akışı seçenekleri</h3>
<label class="check"><input type="checkbox" name="site_id_on_start" value="1"{chk(st['site_id_on_start'])} data-prev="site_id_on_start"> Kayıtsız kullanıcıya açılışta Site ID sor (kapalıysa Site ID yalnızca Profil menüsünden girilir)</label>
<label>Site ID istek mesajı<input name="site_id_prompt" maxlength="300" value="{_h(st['site_id_prompt'])}" data-prev="site_id_prompt"></label>
<label class="check"><input type="checkbox" name="send_main_menu_on_start" value="1"{chk(st['send_main_menu_on_start'])} data-prev="send_main_menu_on_start"> Açılışta büyük ANA MENÜ mesajını da gönder</label>
<div class="btnrow"><button class="btn primary">Kaydet</button>
<button class="btn" name="uygula" value="1">Kaydet + Telegram profilini güncelle</button></div>
<p class="hint">Karşılama/kampanya metinleri anında geçerlidir. Bot adı ve tanıtım yazıları Telegram'a “profilini güncelle” ile gönderilir.</p>
</form>
<div class="card preview-card sticky"><h3>Kullanıcının göreceği</h3>{self._device_picker()}
<div class="tabs" data-tabs="startPrev"><button type="button" class="tab active" data-tab="before">START öncesi</button><button type="button" class="tab" data-tab="after">START sonrası</button></div>
<div class="device phone" id="onizleme" data-botname="{_h(st['bot_name'])}"><div class="screen"><div class="chat" id="startPreview" data-mode="before"></div></div></div></div></div>"""
        return Response(self.layout(req, "Açılış Ekranı", body, active="/acilis"))

    def post_start_screen(self, req):
        b = self.bot
        try:
            texts = {"welcome_text": 700, "channel_text": 120, "campaign_title": 80, "promo_caption": 700,
                     "caption_link_text": 80, "site_id_prompt": 300, "register_btn_text": 40, "giris_btn_text": 40,
                     "console_btn_text": 40, "bonus_btn_text": 40, "bot_short_description": 120, "bot_description": 512}
            for key, mx in texts.items():
                val = self.clean_text(req.f(key), mx)
                if key in ("bot_short_description", "bot_description"):
                    val = html.unescape(val)  # Telegram profil alanlari duz metindir
                self.set_setting(key, val)
            ad = b._CTRL_CHARS.sub("", req.f("bot_name", "")).strip()[:64]
            self.set_setting("bot_name", ad)
            for key, https in (("register_link", False), ("giris_link", True), ("console_link", False),
                               ("channel_link", False), ("caption_link_url", False), ("bonus_link", False)):
                self.set_setting(key, self.clean_url(req.f(key), https_only=https))
            if not req.f("giris_link"):
                raise ValueError("Giris linki bos olamaz.")
            code = b._CTRL_CHARS.sub("", req.f("campaign_code", "")).strip()[:b.MAX_CODE_LENGTH]
            if code and not re.fullmatch(r"[A-Za-z0-9_\-]+", code):
                raise ValueError("Kampanya kodu yalnizca harf, rakam, - ve _ icerebilir.")
            self.set_setting("campaign_code", code)
            self.set_setting("campaign_code_style", "spoiler" if req.f("campaign_code_style") == "spoiler" else "copy")
            # Karsilama medyasi: URL oncelikli, degilse kutuphane
            w_url = self.clean_url(req.f("welcome_media_url"))
            w_pk = req.f("welcome_media_pk")
            if w_url:
                self.set_setting("welcome_media_url", w_url)
                self.set_setting("welcome_media_id", "")
                self.set_setting("welcome_media_type", "")
            elif w_pk.isdigit() and self.db.get_campaign_media(int(w_pk)):
                row = self.db.get_campaign_media(int(w_pk))
                self.set_setting("welcome_media_url", "")
                self.set_setting("welcome_media_id", row["media_id"])
                self.set_setting("welcome_media_type", row["media_type"])
            else:
                self.set_setting("welcome_media_url", "")
                self.set_setting("welcome_media_id", "")
                self.set_setting("welcome_media_type", "")
            # Kampanya medyasi
            c_url = self.clean_url(req.f("campaign_media_url"))
            c_pk = req.f("campaign_media_pk")
            if c_url:
                self.set_setting("campaign_media_url", c_url)
                self.set_setting("campaign_media_id", "")
                self.set_setting("campaign_media_file", "")
                self.set_setting("promo_image_file", "")
                self.set_setting("campaign_media_type", b._media_kind(c_url))
                self.set_setting("active_campaign_media_library_id", "")
            elif c_pk.isdigit() and self.db.get_campaign_media(int(c_pk)):
                b.activate_campaign_media_record(self.db.get_campaign_media(int(c_pk)))
            elif not c_pk:
                for k in ("campaign_media_id", "campaign_media_type", "campaign_media_url", "active_campaign_media_library_id"):
                    self.set_setting(k, "")
            self.set_setting("site_id_on_start", "1" if req.f("site_id_on_start") == "1" else "0")
            self.set_setting("send_main_menu_on_start", "1" if req.f("send_main_menu_on_start") == "1" else "0")
        except ValueError as e:
            self.flash(req, str(e), "err")
            return Response.redirect("/acilis")
        self.audit(req, "acilis_kaydet")
        self.flash(req, "Açılış ekranı ayarları kaydedildi.")
        if req.f("uygula") == "1":
            return self._apply_telegram(req, "/acilis")
        return Response.redirect("/acilis")

    def _apply_telegram(self, req, geri="/"):
        try:
            sonuc = self.run(self.bot._apply_commands(self.app.bot), timeout=90)
            self.audit(req, "telegram_uygula", "; ".join(sonuc)[:150])
            for satir in sonuc:
                self.flash(req, satir, "ok" if satir.startswith("✅") else "warn")
        except Exception as exc:
            self.flash(req, f"Telegram'a uygulanamadi: {exc}", "err")
        return Response.redirect(geri)

    def post_apply_telegram(self, req):
        geri = req.f("geri", "/")
        if not geri.startswith("/") or geri.startswith("//"):
            geri = "/"
        return self._apply_telegram(req, geri)

    # =====================================================================
    # TELEFON MENUSU (A-Z): alt klavye, komutlar, sol alt buton, ana menu
    # =====================================================================
    def page_menu(self, req):
        b = self.bot
        st = self._preview_state()
        csrf = self.csrf_field(req)
        taninan = sorted(set(b._MENU_LABEL_ACTIONS.keys()))
        body = f"""{self._state_script()}<div class="split">
<form method="post" action="/menu" class="card form" id="menuForm">{csrf}
<h3>A) Sol alt buton (yazı alanının yanı)</h3>
<div class="row3"><label>Mod<select name="menu_button_mode" data-prev="menu_button_mode">
<option value="menu"{' selected' if st['menu_button_mode']=='menu' else ''}>⌘ Komut menüsü</option>
<option value="play"{' selected' if st['menu_button_mode']=='play' else ''}>🎮 PLAY (web-app butonu)</option></select></label>
<label>PLAY yazısı<input name="menu_button_text" maxlength="64" value="{_h(st['menu_button_text'])}" data-prev="menu_button_text"></label>
<label>PLAY linki (https; boş = giriş linki)<input name="play_link" maxlength="300" value="{_h(self.db.get_setting('play_link') or '')}"></label></div>
<p class="hint">PLAY modunda Telegram ⌘ komut simgesini gizler; komutlar “/” yazınca yine açılır.</p>

<h3>B) Alt klavye (buton menüsü)</h3>
<label>Alt klavye davranışı <span class="help" data-tip="Telegram, gönderilen bir alt klavyeyi ilk seferde kendisi açar. 'Katlanır' modda klavye kanal mesajına iliştirilir (ayrı mesaj gitmez), ilk dokunuştan sonra kapanır ve yazı alanındaki klavye simgesine dokununca geri gelir.">?</span>
<select name="reply_menu_mode" id="replyMenuMode" data-prev="reply_menu_mode">
<option value="katlanir"{' selected' if st['reply_menu_mode'] == 'katlanir' else ''}>⌨ Katlanır — ilk dokunuştan sonra kapanır, simgeyle açılır (önerilen)</option>
<option value="acik"{' selected' if st['reply_menu_mode'] == 'acik' else ''}>⬆ Hep açık — /start sonrası ekranda açık kalır</option>
<option value="kapali"{' selected' if st['reply_menu_mode'] == 'kapali' else ''}>✕ Kapalı — alt klavye gönderilmez; ☰ komutlar ve Ana Menü butonları kullanılır</option></select></label>
<div id="replyEditor" class="kb-editor" data-prev="reply_menu"></div>
<div class="btnrow"><button type="button" class="btn small" id="addRow">+ Satır ekle</button></div>
<input type="hidden" name="reply_menu_buttons" id="replyMenuRaw" value="{_h(b._live('reply_menu_buttons', b.REPLY_MENU_BUTTONS))}">
<label>Klavyeyle giden kısa mesaj <span class="hint">"hep açık" modda her /start'ta; "katlanır" modda yalnızca kanal linki boşsa</span><input name="reply_menu_prompt" maxlength="120" value="{_h(st['reply_menu_prompt'])}" data-prev="reply_menu_prompt"></label>
<details><summary class="hint">Buton yazısı serbesttir; botun tanıması için şu kelimelerden biri geçmeli (tıkla)</summary><p class="small muted">{_h(', '.join(taninan))}</p></details>

<h3>C) Komut menüsü (“/” listesi ve ⌘)</h3>
<div id="cmdEditor" class="cmd-editor" data-prev="commands"></div>
<div class="btnrow"><button type="button" class="btn small" id="addCmd">+ Komut ekle</button></div>
<input type="hidden" name="user_commands" id="cmdRaw" value="{_h(b._live('user_commands', self.cfg.get('USER_COMMANDS','')))}">
<p class="hint">Komut adı: küçük harf/rakam/_ (en fazla 32). Yalnızca botta tanımlı komutlar çalışır: start, menu, giris, miniapp, bonuslar, yeniuye, slot, spor, banaozel, turnuvalar, parayatir, paracek, duyurular, sss, destek, profil, ekran, iptal.</p>

<h3>D) Ana menü (inline buton ızgarası)</h3>
<div class="row2"><label>Başlık<input name="main_menu_title" maxlength="60" value="{_h(st['main_menu_title'])}" data-prev="main_menu_title"></label>
<label>Açıklama<input name="main_menu_text" maxlength="200" value="{_h(st['main_menu_text'])}" data-prev="main_menu_text"></label></div>
<div id="mainMenuEditor" class="kb-editor" data-prev="main_menu_layout"></div>
<div class="btnrow"><button type="button" class="btn small" id="addMainRow">+ Satır ekle</button></div>
<input type="hidden" name="main_menu_layout" id="mainMenuRaw" value="{_h(json.dumps(st['main_menu_layout'], ensure_ascii=False))}">
<p class="hint">Her satırda en fazla 3 buton. Yazıyı değiştirebilir, sırayı ok tuşlarıyla düzenleyebilir, istemediğiniz butonu kaldırabilirsiniz. 📸 Ekran Görüntüsü butonu özellik kapalıysa gösterilmez.</p>
<div class="btnrow"><button class="btn primary">Kaydet</button><button class="btn" name="uygula" value="1">Kaydet + Telegram'a uygula</button>
<button class="btn ghost" name="varsayilan" value="1" data-confirm="Tüm menü ayarları config.txt varsayılanlarına dönsün mü?">Varsayılanlara dön</button></div>
<p class="hint">Alt klavye ve ana menü yeni mesajlarda anında geçerlidir (kullanıcı /start veya /menu yazınca). Komut listesi ve sol alt buton Telegram'a “uygula” ile gönderilir.</p>
</form>
<div class="card preview-card sticky"><h3>Telefonda görünüm</h3>{self._device_picker()}
<div class="tabs" data-tabs="menuPrev"><button type="button" class="tab active" data-tab="keyboard">Alt klavye</button><button type="button" class="tab" data-tab="commands">“/” komutları</button><button type="button" class="tab" data-tab="mainmenu">Ana menü</button></div>
<div class="device phone" id="onizleme" data-botname="{_h(st['bot_name'])}"><div class="screen"><div class="chat" id="menuPreview" data-mode="keyboard"></div></div></div></div></div>"""
        return Response(self.layout(req, "Telefon Menüsü", body, active="/menu"))

    def post_menu(self, req):
        b = self.bot
        if req.f("varsayilan") == "1":
            for k in ("menu_button_mode", "menu_button_text", "reply_menu_buttons", "reply_menu_prompt", "reply_menu_mode",
                      "user_commands", "main_menu_title", "main_menu_text", "main_menu_layout"):
                self.set_setting(k, "")
            self.audit(req, "menu_varsayilan")
            self.flash(req, "Menü ayarları config.txt varsayılanlarına döndü.")
            return self._apply_telegram(req, "/menu")
        uyarilar = []
        try:
            mode = req.f("menu_button_mode", "menu")
            if mode not in ("menu", "play"):
                raise ValueError("Gecersiz mod.")
            self.set_setting("menu_button_mode", mode)
            self.set_setting("menu_button_text", b._plain_label(self.clean_text(req.f("menu_button_text"), 64), 64) or b.PLAY_MENU_TEXT)
            self.set_setting("play_link", self.clean_url(req.f("play_link"), https_only=True))
            # Alt klavye
            raw = re.sub(r"\s+", " ", b._CTRL_CHARS.sub("", req.f("reply_menu_buttons", ""))).strip()
            rows = []
            for row in raw.split(","):
                btns = [x.strip()[:40] for x in row.split("|") if x.strip()]
                if btns:
                    if len(btns) > 4:
                        raise ValueError("Alt klavyede bir satirda en fazla 4 buton olabilir.")
                    rows.append(btns)
                    for bt in btns:
                        if any(ch in bt for ch in "<>&"):
                            raise ValueError("Buton yazisinda <, > ve & kullanilamaz.")
                        if not b._match_menu_label(bt.lower()):
                            uyarilar.append(f"“{bt}” butonu bot tarafindan taninmayacak (bilinen kelimelerden biri gecmeli).")
            if len(rows) > 12:
                raise ValueError("Alt klavye en fazla 12 satir olabilir.")
            self.set_setting("reply_menu_buttons", ",".join("|".join(r) for r in rows))
            self.set_setting("reply_menu_prompt", self.clean_text(req.f("reply_menu_prompt"), 120))
            rk_mode = req.f("reply_menu_mode", "katlanir")
            if rk_mode not in b.REPLY_MENU_MODES:
                raise ValueError("Gecersiz alt klavye davranisi.")
            self.set_setting("reply_menu_mode", rk_mode)
            # Komutlar
            cmd_raw = b._CTRL_CHARS.sub("", req.f("user_commands", "")).strip()
            parcalar = []
            gorulen = set()
            for part in cmd_raw.split(","):
                if ":" not in part:
                    continue
                name, desc = part.split(":", 1)
                name = name.strip().lstrip("/").lower()
                desc = re.sub(r"\s+", " ", desc).strip()[:256]
                if not re.fullmatch(r"[a-z0-9_]{1,32}", name):
                    raise ValueError(f"Gecersiz komut adi: {name[:20]}")
                if not desc:
                    raise ValueError(f"/{name} icin aciklama bos.")
                if name in gorulen:
                    continue
                gorulen.add(name)
                parcalar.append(f"{name}:{desc}")
            if len(parcalar) > 25:
                raise ValueError("Telegram en fazla 25 komut kabul eder.")
            self.set_setting("user_commands", ", ".join(parcalar))
            # Ana menu
            self.set_setting("main_menu_title", self.clean_text(req.f("main_menu_title"), 60))
            self.set_setting("main_menu_text", self.clean_text(req.f("main_menu_text"), 200))
            layout_raw = req.f("main_menu_layout", "")
            duzen = b.parse_main_menu_layout(layout_raw) if layout_raw.strip() else None
            if layout_raw.strip() and duzen is None:
                raise ValueError("Ana menu duzeni gecersiz.")
            self.set_setting("main_menu_layout", json.dumps(duzen, ensure_ascii=False) if duzen else "")
        except ValueError as e:
            self.flash(req, str(e), "err")
            return Response.redirect("/menu")
        for u in uyarilar[:6]:
            self.flash(req, u, "warn")
        self.audit(req, "menu_kaydet")
        self.flash(req, "Menü ayarları kaydedildi.")
        if req.f("uygula") == "1":
            return self._apply_telegram(req, "/menu")
        # Sol alt buton aninda guncellensin (mod/yazi/link degismis olabilir)
        try:
            self.run(b._apply_play_menu_buttons(self.app.bot), timeout=30)
        except Exception as exc:
            self.flash(req, f"Sol alt buton guncellenemedi: {exc}", "warn")
        return Response.redirect("/menu")

    # =====================================================================
    # LINKLER & METINLER (SETTING_DEFS) + ozellik anahtarlari
    # =====================================================================
    # Her alanin botta NEREDE gorundugu (sayfada rozet olarak gosterilir)
    WHERE_HINTS = {
        "giris_link": "Ana menü 🏠 Siteye Giriş · karşılama altındaki Giriş butonu · /giris",
        "register_link": "Karşılama Kayıt Ol butonu · Site ID isteme ekranı",
        "bonus_link": "Açılıştaki günün kampanyası görselinin altındaki buton",
        "support_link": "💬 Canlı Destek butonu (boşsa bot içi destek menüsü açılır)",
        "miniapp_link": "Ana menü 📱 Mini App · /miniapp",
        "deposit_link": "Ana menü 💰 Para Yatır · /parayatir (boşsa giriş linki)",
        "withdraw_link": "Ana menü 💸 Para Çek · /paracek (boşsa giriş linki)",
        "console_link": "Karşılama altındaki Konsol butonu (boşsa buton çıkmaz)",
        "deposit_support_link": "Kullanıcı 'yatırdım geçmedi' yazınca çıkan buton · destek menüsü",
        "withdraw_support_link": "Kullanıcı 'param gelmedi' yazınca çıkan buton · destek menüsü",
        "bonus_support_link": "Kullanıcı 'bonus alamadım' yazınca çıkan buton · destek menüsü",
        "giris_title": "/giris ekranının başlığı", "giris_text": "/giris ekranının metni",
        "giris_btn_text": "Giriş butonunun üzerindeki yazı", "register_btn_text": "Kayıt butonunun yazısı",
        "bonus_btn_text": "Günün kampanyası butonunun yazısı", "support_btn_text": "Destek butonunun yazısı",
        "console_btn_text": "Konsol butonunun yazısı", "destek_text": "💬 Destek menüsünün açıklama metni",
        "screenshot_categories": "📸 Ekran görüntüsü gönderirken seçilen kategoriler",
        "screenshot_name_format": "Kaydedilen dosyanın adı", "screenshot_prompt": "Görsel istenirken gösterilen yazı",
    }
    SETTINGS_GROUPS = [
        ("Linkler", ["giris_link", "register_link", "bonus_link", "support_link", "miniapp_link", "deposit_link",
                     "withdraw_link", "console_link"]),
        ("Akıllı destek yönlendirme kanalları", ["deposit_support_link", "withdraw_support_link", "bonus_support_link"]),
        ("Buton yazıları ve mesajlar", ["giris_title", "giris_text", "giris_btn_text", "register_btn_text", "bonus_btn_text",
                                        "support_btn_text", "console_btn_text", "destek_text"]),
        ("Ekran görüntüsü kaydı", ["screenshot_categories", "screenshot_name_format", "screenshot_prompt"]),
    ]

    def page_settings(self, req):
        b, g = self.bot, self.db.get_setting
        csrf = self.csrf_field(req)
        out = []
        for grup, keys in self.SETTINGS_GROUPS:
            alanlar = ""
            for k in keys:
                title, desc, typ = b.SETTING_DEFS[k]
                val = g(k) or ""
                shown = html.unescape(val) if typ not in ("url",) else val
                if typ in ("sscats", "ssfmt") or k in ("destek_text", "giris_text"):
                    inp = f'<textarea name="{k}" rows="3" maxlength="1500">{_h(shown)}</textarea>'
                else:
                    inp = f'<input name="{k}" maxlength="{300 if typ == "url" else 700}" value="{_h(shown)}" placeholder="{_h(desc[:60])}">'
                nerede = self.WHERE_HINTS.get(k, "")
                rozet = f'<span class="where">📍 {_h(nerede)}</span>' if nerede else ""
                alanlar += f'<label>{_h(title)} {rozet}<span class="hint">{_h(desc)}</span>{inp}</label>'
            out.append(f"<h3>{_h(grup)}</h3>{alanlar}")
        ss = b.screenshots_enabled()
        sup = (g("support_enabled") or "0") == "1"
        cmp_ = (g("complaints_enabled") or "0") == "1"
        body = f"""<form method="post" action="/ayarlar" class="card form">{csrf}
<h3>Özellik anahtarları</h3>
<label class="check"><input type="checkbox" name="screenshots_enabled" value="1"{' checked' if ss else ''}> 📸 Ekran görüntüsü kaydı açık</label>
<label class="check"><input type="checkbox" name="support_enabled" value="1"{' checked' if sup else ''}> 💬 Destek modu açık</label>
<label class="check"><input type="checkbox" name="complaints_enabled" value="1"{' checked' if cmp_ else ''}> 📨 Şikayet sistemi açık</label>
{''.join(out)}
<div class="btnrow"><button class="btn primary">Kaydet</button></div>
<p class="hint">Boş bırakılan alan config.txt'deki varsayılana döner. Linkler https:// ile başlamalı (giriş ve PLAY için zorunlu).</p></form>"""
        return Response(self.layout(req, "Linkler & Metinler", body, active="/ayarlar"))

    def post_settings(self, req):
        b = self.bot
        try:
            for grup, keys in self.SETTINGS_GROUPS:
                for k in keys:
                    title, desc, typ = b.SETTING_DEFS[k]
                    raw = req.f(k, "")
                    if typ == "url":
                        val = self.clean_url(raw, https_only=(k == "giris_link"))
                        if k == "giris_link" and not val:
                            raise ValueError("Giris linki bos olamaz.")
                    elif typ in ("sscats", "ssfmt"):
                        val = re.sub(r"\s+", " ", b._CTRL_CHARS.sub("", raw)).strip()[:1500 if typ == "sscats" else 150]
                        if any(ch in val for ch in "<>&"):
                            raise ValueError(f"{title}: <, > ve & kullanilamaz.")
                        if val and typ == "sscats" and not b.parse_screenshot_categories(val):
                            raise ValueError(f"{title}: gecerli kategori bulunamadi.")
                        if val and typ == "ssfmt" and ("{" not in val or not b.build_screenshot_filename(
                                {"key": "ornek", "label": "Ornek", "fields": ["Site ID"]}, ["ABC123"], 1, datetime.now(), fmt=val)):
                            raise ValueError(f"{title}: sablonda en az bir yer tutucu olmali.")
                    else:
                        val = self.clean_text(raw, 1500 if k in ("destek_text",) else 700)
                    self.set_setting(k, val)
            self.set_setting("screenshots_enabled", "1" if req.f("screenshots_enabled") == "1" else "0")
            self.set_setting("support_enabled", "1" if req.f("support_enabled") == "1" else "0")
            self.set_setting("complaints_enabled", "1" if req.f("complaints_enabled") == "1" else "0")
        except ValueError as e:
            self.flash(req, str(e), "err")
            return Response.redirect("/ayarlar")
        self.audit(req, "ayarlar_kaydet")
        self.flash(req, "Ayarlar kaydedildi.")
        try:
            self.run(b._apply_play_menu_buttons(self.app.bot), timeout=30)
        except Exception:
            pass
        return Response.redirect("/ayarlar")

    # =====================================================================
    # MEDYA KUTUPHANESI
    # =====================================================================
    def page_media(self, req):
        b, g = self.bot, self.db.get_setting
        csrf = self.csrf_field(req)
        aktif = g("active_campaign_media_library_id") or ""
        welcome_pk = str(self._media_pk_for(g("welcome_media_id")) or "")
        rows = self.db.list_campaign_media()
        cards = ""
        for r in rows:
            pk = str(r["id"])
            etiket = []
            if pk == str(aktif):
                etiket.append('<span class="pill ok">Aktif kampanya</span>')
            if pk == welcome_pk:
                etiket.append('<span class="pill ok">Karşılama</span>')
            onizleme = (f'<video src="/medya/goster/{pk}" controls preload="none"></video>' if r["media_type"] == "video"
                        else f'<img src="/medya/goster/{pk}" alt="" loading="lazy">')
            cards += f"""<div class="media-card"><div class="thumb">{onizleme}</div>
<div class="meta"><b>#{pk}</b> {_h(r['name'] or '')}<br><span class="muted small">{_h(r['media_type'])} · {_h(str(r['created_at'])[:16].replace('T',' '))}</span><br>{' '.join(etiket)}</div>
<form method="post" action="/medya" class="actions">{csrf}<input type="hidden" name="id" value="{pk}">
<button class="btn small" name="islem" value="kampanya">Kampanya medyası yap</button>
<button class="btn small" name="islem" value="karsilama">Karşılama medyası yap</button>
<button class="btn small danger" name="islem" value="sil" data-confirm="#{pk} silinsin mi?"{' disabled' if pk == str(aktif) else ''}>Sil</button></form></div>"""
        cards = cards or "<p class=\"muted\">Kütüphane boş. Aşağıdan foto/video yükleyin ya da Telegram'da yönetici olarak bota foto gönderin.</p>"
        admin_ops = "".join(f'<option value="{a}">{a}</option>' for a in b.ADMIN_IDS)
        body = f"""<div class="card"><h3>Yeni medya yükle</h3>
<form method="post" action="/medya/yukle" enctype="multipart/form-data" class="form">{csrf}
<div class="row3"><label>Dosya (jpg/png/webp/mp4, en fazla 20 MB)<input type="file" name="dosya" accept=".jpg,.jpeg,.png,.webp,.gif,.mp4,.mov,.m4v" required></label>
<label>Ad<input name="ad" maxlength="60" placeholder="örn. Hafta sonu bonusu"></label>
<label>Telegram'a hangi yönetici sohbeti üzerinden yüklensin<select name="admin">{admin_ops}</select></label></div>
<div class="btnrow"><button class="btn primary">Yükle</button></div>
<p class="hint">Dosya, seçilen yöneticinin Telegram sohbetine gönderilerek Telegram'da saklanır (file_id); kütüphaneye otomatik eklenir. Önerilen görsel: 1280×720 veya 1080×1080.</p></form></div>
<div class="card"><h3>Kütüphane ({len(rows)})</h3><div class="media-grid">{cards}</div></div>"""
        return Response(self.layout(req, "Medya Kütüphanesi", body, active="/medya"))

    def post_media(self, req):
        b = self.bot
        pk = req.f("id", "")
        if not pk.isdigit():
            raise ValueError("id")
        row = self.db.get_campaign_media(int(pk))
        if not row:
            self.flash(req, "Kayit yok.", "err")
            return Response.redirect("/medya")
        islem = req.f("islem")
        if islem == "kampanya":
            b.activate_campaign_media_record(row)
            self.flash(req, f"#{pk} aktif kampanya medyasi yapildi.")
        elif islem == "karsilama":
            self.set_setting("welcome_media_id", row["media_id"])
            self.set_setting("welcome_media_type", row["media_type"])
            self.set_setting("welcome_media_url", "")
            self.flash(req, f"#{pk} karsilama medyasi yapildi.")
        elif islem == "sil":
            if str(self.db.get_setting("active_campaign_media_library_id") or "") == pk:
                self.flash(req, "Aktif kampanya medyasi silinemez; once baska bir medyayi aktif edin.", "err")
                return Response.redirect("/medya")
            self.db.delete_campaign_media(int(pk))
            for ext in ("jpg", "mp4"):
                try:
                    os.remove(os.path.join(self.cache_dir, f"{pk}.{ext}"))
                except OSError:
                    pass
            self.flash(req, f"#{pk} silindi.")
        self.audit(req, "medya_" + islem, f"#{pk}")
        return Response.redirect("/medya")

    def post_media_upload(self, req):
        b = self.bot
        f = req.files.get("dosya")
        if not f or not f["data"]:
            self.flash(req, "Dosya secilmedi.", "err")
            return Response.redirect("/medya")
        if len(f["data"]) > MAX_UPLOAD:
            self.flash(req, "Dosya 20 MB sinirini asiyor.", "err")
            return Response.redirect("/medya")
        ext = os.path.splitext(f["filename"])[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".mov", ".m4v"):
            self.flash(req, "Desteklenmeyen dosya turu.", "err")
            return Response.redirect("/medya")
        # Icerik imzasi kontrolu (uzanti sahteciligine karsi)
        head = f["data"][:16]
        is_video = ext in (".mp4", ".mov", ".m4v")
        if is_video:
            if b"ftyp" not in f["data"][:64]:
                self.flash(req, "Video dosyasi gecersiz gorunuyor.", "err")
                return Response.redirect("/medya")
        elif not (head.startswith(b"\xff\xd8") or head.startswith(b"\x89PNG") or head.startswith(b"RIFF") or head.startswith(b"GIF8")):
            self.flash(req, "Gorsel dosyasi gecersiz gorunuyor.", "err")
            return Response.redirect("/medya")
        admin = req.f("admin", "")
        if not admin.isdigit() or int(admin) not in b.ADMIN_IDS:
            self.flash(req, "Gecersiz yonetici secimi.", "err")
            return Response.redirect("/medya")
        ad = b._CTRL_CHARS.sub("", req.f("ad", "")).strip()[:60] or f"{'Video' if is_video else 'Foto'} {datetime.now():%d.%m.%Y %H:%M}"
        data = bytes(f["data"])

        async def _yukle():
            bio = io.BytesIO(data)
            bio.name = "medya" + (".mp4" if is_video else ".jpg")
            if is_video:
                msg = await self.app.bot.send_video(chat_id=int(admin), video=bio, caption=f"\U0001f4e5 Panelden yuklendi: {ad}")
                return "video", msg.video.file_id
            msg = await self.app.bot.send_photo(chat_id=int(admin), photo=bio, caption=f"\U0001f4e5 Panelden yuklendi: {ad}")
            return "photo", msg.photo[-1].file_id
        try:
            mtype, file_id = self.run(_yukle(), timeout=120)
        except Exception as exc:
            self.flash(req, f"Telegram'a yuklenemedi: {exc}", "err")
            return Response.redirect("/medya")
        pk = self.db.add_campaign_media(mtype, file_id, ad, 0)
        # Onbellege yaz: onizleme icin yeniden indirmeye gerek kalmasin
        try:
            with open(os.path.join(self.cache_dir, f"{pk}.{'mp4' if is_video else 'jpg'}"), "wb") as out:
                out.write(data)
        except OSError:
            pass
        self.audit(req, "medya_yukle", f"#{pk} {ad}")
        self.flash(req, f"Yuklendi ve kutuphaneye eklendi: #{pk} {ad}")
        return Response.redirect("/medya")

    def media_file(self, req):
        pk = int(req.params["pk"])
        row = self.db.get_campaign_media(pk)
        if not row:
            raise HttpError(404, "medya yok")
        is_video = row["media_type"] == "video"
        path = os.path.join(self.cache_dir, f"{pk}.{'mp4' if is_video else 'jpg'}")
        if not self.bot.is_safe_path(self.cache_dir, path):
            raise HttpError(404, "medya yok")
        if not os.path.isfile(path):
            async def _indir():
                tf = await self.app.bot.get_file(row["media_id"])
                if tf.file_size and tf.file_size > MAX_UPLOAD:
                    raise ValueError("dosya cok buyuk")
                return bytes(await tf.download_as_bytearray())
            try:
                data = self.run(_indir(), timeout=120)
                with open(path, "wb") as out:
                    out.write(data)
            except Exception as exc:
                logger.warning(f"[PANEL MEDYA] #{pk} indirilemedi: {exc}")
                raise HttpError(502, "Medya Telegram'dan alinamadi.")
        with open(path, "rb") as fh:
            data = fh.read()
        ctype = "video/mp4" if is_video else ("image/png" if data[:4] == b"\x89PNG" else "image/jpeg")
        return Response(data, 200, ctype, [("Cache-Control", "private, max-age=600"), ("Content-Disposition", "inline")])

    # =====================================================================
    # ICERIK: KAMPANYA / DUYURU / SSS (listele, aktif/pasif, sil)
    # =====================================================================
    def _plan_fields(self, row, hatirlat):
        """Kampanya/duyuru formunun 'ne zaman duyurulsun / hatirlat / sabitle' bolumu (gorsel, az yazili)."""
        b = self.bot
        row = row or {}
        pub = str(row.get("publish_at") or "")
        yayin = "" if not pub or row.get("published") else "zaman"
        yayinlandi = f'<span class="badge ok" title="Yayın tarihi">✅ yayınlandı</span>' if row.get("published") else ""
        secili = b.parse_remind_hours(row.get("remind_hours")) if row else []
        chips = "".join(
            f'<span class="chip sel"><input type="hidden" name="hatirlat" value="{b._fmt_hours(h)}"><span>{_h(b.remind_label(h))} kala <b class="chip-x" title="Kaldır">×</b></span></span>'
            for h in secili)
        hat = f"""<div class="plan-opt"><span class="ico">⏰</span><div class="plan-body"><b>Hatırlat</b> <span class="help" data-tip="Bitişe ne kadar kala 'kaçırma' mesajı gitsin? Sayı + birim yazıp Ekle'ye basın; istediğiniz kadar ekleyin. Bitiş tarihi yoksa gönderilmez.">?</span>
<div class="plan-line hat-add"><span class="muted">Bitişe</span> <input type="number" class="hat-deger" min="1" max="999" step="1" placeholder="örn. 2" aria-label="Süre"> <select class="hat-birim" aria-label="Birim"><option value="60">saat</option><option value="1440">gün</option><option value="1">dakika</option></select> <span class="muted">kala</span> <button type="button" class="btn small hat-ekle">+ Ekle</button></div>
<div class="chips hat-list">{chips}</div><p class="hint hat-bos"{' hidden' if chips else ''}>Henüz hatırlatma yok; eklemezseniz yalnızca yayın mesajı gider.</p><input type="hidden" name="hatirlat_var" value="1"></div></div>""" if hatirlat else ""
        return f"""<div class="plan"><div class="plan-opt"><span class="ico">📣</span><div class="plan-body"><b>Yayınla</b> {yayinlandi} <span class="help" data-tip="Kayıt menüde her zaman görünür. Burada ayrıca hedef kitleye mesaj olarak gönderilmesini seçersiniz.">?</span>
<div class="plan-line"><select name="yayin" class="yayin-sec"><option value="">Gönderme, yalnızca menüde görünsün</option><option value="simdi">Kaydedince hemen gönder</option><option value="zaman"{' selected' if yayin == 'zaman' else ''}>Şu zamanda gönder →</option></select>
<input type="datetime-local" name="yayin_zaman" class="yayin-zaman" value="{_h(pub[:16])}"{'' if yayin == 'zaman' else ' hidden'}></div></div></div>
{hat}<label class="plan-opt switch-row"><span class="ico">📌</span><span class="plan-body sw-text"><b>Sohbette sabitle</b><small>Gönderilen mesaj kullanıcının sohbetinde üstte kalır; kampanya bitince veya pasife alınınca kaldırılır</small></span>
<span class="switch"><input type="checkbox" name="sabitle" value="1"{' checked' if row.get('pin') else ''}><i></i></span></label></div>"""

    def _content_edit_form(self, req, tur, row):
        """Kampanya / duyuru / SSS icin ortak ekleme-duzenleme formu."""
        b = self.bot
        csrf = self.csrf_field(req)
        row = dict(row) if row else None
        rid = row["id"] if row else ""
        u = lambda k: html.unescape(str(row.get(k) or "")) if row else ""
        baslik = ("Düzenle" if row else "Yeni") + " — " + {"kampanya": "kampanya / turnuva", "duyuru": "duyuru", "sss": "SSS"}[tur]
        media_pk = self._media_pk_for(row.get("media_id")) if row else ""
        ipucu = '<span class="hint">**kalın** __italik__ ||gizli|| `kopyalanabilir kod` [[TIKLA|https://...]] — araç çubuğu seçili metni sarar</span>'
        if tur == "sss":
            alanlar = f"""<label>Soru<input name="soru" maxlength="200" required value="{_h(u('question'))}"></label>
<label>Cevap{self._fmt_bar("cevap")}<textarea name="cevap" rows="5" maxlength="1500" required>{_h(u('answer'))}</textarea>{ipucu}</label>"""
        elif tur == "duyuru":
            alanlar = f"""<label>Başlık<input name="baslik" maxlength="120" required value="{_h(u('title'))}"></label>
<label>Metin{self._fmt_bar("metin")}<textarea name="metin" rows="5" maxlength="3000">{_h(u('body'))}</textarea>{ipucu}</label>
<label>Medya (kütüphane)<select name="medya">{self._media_options(media_pk)}</select></label>{self._plan_fields(row, hatirlat=False)}"""
        else:
            kat = "".join(f'<option value="{k}"{" selected" if row and row["category"] == k else ""}>{_h(v)}</option>' for k, v in b.CAMPAIGN_CATEGORIES.items())
            seg_ops = '<option value="">🌍 Herkes</option>' + "".join(
                f'<option value="{k}"{" selected" if row and row["segment"] == k else ""}>{_h(v)}</option>'
                for k, v in list(b.AUTO_SEGMENTS.items()) + list(b.SEGMENTS.items()))
            exp = (row["expires_at"] or "")[:16] if row else ""
            alanlar = f"""<div class="row2"><label>Kategori<select name="kategori">{kat}</select></label>
<label>Hedef kitle<select name="segment">{seg_ops}</select></label></div>
<label>Başlık<input name="baslik" maxlength="120" required value="{_h(u('title'))}"></label>
<label>Açıklama{self._fmt_bar("metin")}<textarea name="metin" rows="4" maxlength="3000">{_h(u('body'))}</textarea>{ipucu}</label>
<div class="row2"><label>Medya (kütüphane)<select name="medya">{self._media_options(media_pk)}</select></label>
<label>Bitiş (boş = süresiz)<input type="datetime-local" name="bitis" value="{_h(exp)}"></label></div>
<div class="row2"><label>Buton yazısı<input name="btn_text" maxlength="40" value="{_h(u('btn_text'))}"></label>
<label>Buton linki<input name="btn_url" maxlength="300" value="{_h(row['btn_url'] if row else '')}" placeholder="https://"></label></div>
<div class="row2"><label>Ödül havuzu<input name="odul" maxlength="100" value="{_h(u('prize_pool'))}"></label>
<label>Katılım şartları<textarea name="sartlar" rows="2" maxlength="1000">{_h(u('conditions'))}</textarea></label></div>
{self._plan_fields(row, hatirlat=True)}"""
        kat_json = _h(json.dumps(b.CAMPAIGN_CATEGORIES, ensure_ascii=False))
        return f"""<div class="split"><div class="card form"><h3>{_h(baslik)}</h3><form method="post" action="/icerik" id="contentForm" data-tur="{tur}" data-kategoriler="{kat_json}">{csrf}
<input type="hidden" name="tur" value="{tur}"><input type="hidden" name="islem" value="kaydet"><input type="hidden" name="id" value="{rid}">
{alanlar}<div class="btnrow"><button class="btn primary">{'Güncelle' if row else 'Ekle'}</button>{'<a class="btn ghost" href="/icerik">Vazgeç</a>' if row else ''}</div></form></div>
<div class="card preview-card"><h3>Kullanıcı nasıl görecek?</h3>{self._device_picker()}
<div class="device phone" id="onizleme" data-botname="{_h(self.bot.BOT_NAME)}"><div class="screen"><div class="chat" id="contentPreview"></div></div></div>
<p class="hint">Kullanıcının menüden bu kaydı açtığında göreceği ekran. Gizli yazı ||…|| dokununca açılır; `…` tek dokunuşla kopyalanır.</p></div></div>"""

    # ---- onizleme yardimcilari (gecmis / zamanli / deneme) ---------------
    @staticmethod
    def _tg_preview_html(text):
        """Telegram HTML'ini panel onizleme isaretlemesine cevirir."""
        t = str(text or "")
        t = re.sub(r"<tg-spoiler>(.*?)</tg-spoiler>", r'<span class="tg-spoiler">\1</span>', t, flags=re.S)
        t = re.sub(r"<code>(.*?)</code>", r'<span class="tg-code">\1</span>', t, flags=re.S)
        t = re.sub(r'<a\s+href="([^"]*)"[^>]*>(.*?)</a>', r'<span class="tg-link" data-url="\1">\2</span>', t, flags=re.S)
        t = re.sub(r"</?(?!(?:b|i|u|s|span)\b)[a-zA-Z][^>]*>", "", t)
        return t

    def _media_url(self, media_id):
        if not media_id:
            return ""
        if media_id == "__promo__":
            return "__promo__"
        pk = self._media_pk_for(media_id)
        return f"/medya/goster/{pk}" if pk else ""

    def _payload_preview(self, raw):
        b = self.bot
        try:
            p = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except ValueError:
            p = {}
        kb = b.build_payload_kb(p)
        return {"html": self._tg_preview_html(b.build_payload_text(p)), "kb": b._sim_kb(kb),
                "media": self._media_url(p.get("media_id") or p.get("image_id") or ""), "media_type": p.get("media_type") or "photo",
                "pin": 1 if p.get("pin") else 0}

    def _preview_btn(self, raw):
        return f'<button type="button" class="btn small ghost" data-preview="{_h(json.dumps(self._payload_preview(raw), ensure_ascii=False))}" title="Telefonda nasıl göründü?">👁</button>'

    def _preview_modal(self):
        return (f'<div class="modal" id="previewModal" hidden><div class="modal-box"><button type="button" class="modal-close" aria-label="Kapat">✕</button>'
                f'<div class="device phone" id="modalDevice" data-botname="{_h(self.bot.BOT_NAME)}"><div class="screen"><div class="chat" id="modalChat"></div></div></div></div></div>')

    def _plan_badges(self, r):
        out = ""
        if r.get("pin"):
            out += ' <span class="badge pin" title="Sohbette sabitlenir">📌</span>'
        if r.get("publish_at") and not r.get("published"):
            out += f' <span class="badge plan" title="Planlı yayın">📣 {_h(str(r["publish_at"])[5:16].replace("T", " "))}</span>'
        elif r.get("published"):
            out += ' <span class="badge ok" title="Hedef kitleye gönderildi">📣✓</span>'
        return out

    # ---- Sabitle sayfasi --------------------------------------------------
    def page_pins(self, req):
        csrf = self.csrf_field(req)
        gruplar = self.db.pin_groups()
        ad = {"kampanya": "🎯 Kampanya", "duyuru": "📢 Duyuru", "bildirim": "📣 Bildirim", "sabit": "📌 Sabit mesaj"}
        rows = ""
        for g in gruplar:
            etiket = html.unescape(g["label"] or "")
            if g["source"] in ("kampanya", "duyuru"):
                r = self.db.get_campaign(g["source_id"]) if g["source"] == "kampanya" else self.db.get_announcement(g["source_id"])
                if r:
                    etiket = html.unescape(r["title"])
            rows += f"""<tr><td>{ad.get(g['source'], g['source'])}{' #' + str(g['source_id']) if g['source'] in ('kampanya', 'duyuru') else ''}</td>
<td>{_h(etiket[:80])}</td><td><b>{g['adet']}</b> kişi</td><td>{_h(str(g['created_at'])[:16].replace('T', ' '))}</td>
<td class="actions"><form method="post" action="/sabitle" class="inline">{csrf}<input type="hidden" name="islem" value="kaldir">
<input type="hidden" name="kaynak" value="{_h(g['source'])}"><input type="hidden" name="kaynak_id" value="{g['source_id']}">
<button class="btn small danger" data-confirm="Bu sabit {g['adet']} kullanıcıdan kaldırılsın mı?">Sabiti kaldır</button></form></td></tr>"""
        rows = rows or "<tr><td colspan=5 class=muted>Şu an sabitlenmiş mesaj yok.</td></tr>"
        body = f"""<div class="split"><form method="post" action="/sabitle" class="card form">{csrf}<input type="hidden" name="islem" value="sabitle">
<h3>📌 Hızlı sabit mesaj</h3>
<p class="hint">Kısa bir duyuru yazın; hedef kitleye gönderilir ve her sohbette <b>üstte sabitlenir</b>. Yeni sabit, eskisinin yerine geçer.</p>
<label>Mesaj{self._fmt_bar("metin")}<textarea name="metin" rows="4" maxlength="1000" required placeholder="örn. 🎁 Hafta sonu %50 yatırım bonusu aktif! Kod: ||HAFTA50||"></textarea></label>
<label>Kime<select name="hedef" id="hedefSec">{self._audience_options('all')}</select></label>
<label class="hedef-ek" data-for="ids" hidden>Site ID listesi<textarea name="siteid_liste" rows="2" maxlength="20000"></textarea></label>
<label class="hedef-ek" data-for="tgids" hidden>Telegram ID listesi<textarea name="tgid_liste" rows="2" maxlength="20000"></textarea></label>
<div class="btnrow"><button class="btn primary" data-confirm="Mesaj gönderilip sabitlensin mi?">📌 Gönder ve sabitle</button></div>
<div class="callout"><span>💡</span><div>Kampanya veya duyuruyu sabitlemek için <a href="/icerik">Kampanya / Duyuru</a> formundaki <b>📌 Sohbette sabitle</b> anahtarını açın. Bildirim gönderirken de aynı anahtar var.</div></div></form>
<div class="card"><h3>Sabitlenmiş mesajlar</h3>
<table class="tbl"><thead><tr><th>Kaynak</th><th>Başlık</th><th>Kaç kişide</th><th>Tarih</th><th></th></tr></thead><tbody>{rows}</tbody></table>
{'<form method="post" action="/sabitle" class="inline">' + csrf + '<input type="hidden" name="islem" value="tumunu_kaldir"><button class="btn danger" data-confirm="Tüm sabitler herkesten kaldırılsın mı?">Tümünü kaldır</button></form>' if gruplar else ''}
<p class="hint">Telegram özel sohbette tek sabit mesaj gösterir; kullanıcı sabiti kendisi de kaldırabilir. Kampanya süresi dolunca veya pasife alınınca sabiti bot otomatik kaldırır.</p></div></div>"""
        return Response(self.layout(req, "Sabitle", body, active="/sabitle"))

    def post_pins(self, req):
        b = self.bot
        islem = req.f("islem")
        ctx = SimpleNamespace(bot=self.app.bot)
        if islem == "sabitle":
            metin = self.clean_text(req.f("metin"), 1000, allow_empty=False)
            try:
                target = self._target_from_form(req)
            except ValueError as e:
                self.flash(req, str(e), "err")
                return Response.redirect("/sabitle")
            text_html = b.build_payload_text({"type": "text", "text": metin})
            kitle = len(b.resolve_audience(target))
            if kitle == 0:
                self.flash(req, "Hedef kitlede kimse yok.", "err")
                return Response.redirect("/sabitle")
            self.fire(b.pin_text_to_audience(ctx, text_html, target))
            self.audit(req, "sabitle", f"{target[:40]} kitle:{kitle}")
            self.flash(req, f"Gönderim ve sabitleme başlatıldı: {kitle} kişi · {b.target_label(target)}. Sayfayı birkaç saniye sonra yenileyin.")
        elif islem == "kaldir":
            kaynak, kid = req.f("kaynak"), req.f("kaynak_id", "0")
            if kaynak not in ("kampanya", "duyuru", "bildirim", "sabit") or not kid.isdigit():
                raise ValueError("kaynak")
            n, toplam = self.run(b.unpin_source(self.app.bot, kaynak, int(kid)), timeout=300)
            self.audit(req, "sabit_kaldir", f"{kaynak} #{kid} {n}/{toplam}")
            self.flash(req, f"Sabit kaldırıldı: {n}/{toplam} kullanıcı.")
        elif islem == "tumunu_kaldir":
            self.fire(b.unpin_all(self.app.bot))
            self.audit(req, "sabit_tumunu_kaldir")
            self.flash(req, "Tüm sabitler kaldırılıyor; sayfayı birkaç saniye sonra yenileyin.")
        else:
            raise ValueError("islem")
        return Response.redirect("/sabitle")

    # ---- Deneme ekrani ---------------------------------------------------
    def page_sim(self, req):
        b = self.bot
        seg_ops = '<option value="">👤 Sıradan üye (herkes)</option>' + "".join(
            f'<option value="{_h(k)}">{_h(v)}</option>' for k, v in list(b.AUTO_SEGMENTS.items()) + list(b.SEGMENTS.items()))
        reply_btns = [bt.strip() for row in (b._live("reply_menu_buttons", b.REPLY_MENU_BUTTONS) or "").split(",") for bt in row.split("|") if bt.strip()]
        hizli = "".join(f'<button type="button" class="chipbtn" data-send="{_h(x)}">{_h(x)}</button>' for x in ["/start", "/menu", "/profil"] + reply_btns[:8])
        body = f"""<div class="split sim">
<div><div class="card form">
<h3>🧪 Deneme Ekranı</h3>
<p class="hint">Sağdaki telefon gerçek bir kullanıcının göreceği ekrandır: <b>/start</b> yazın, butonlara dokunun. Gerçek kullanıcılara hiçbir şey gitmez, kayıt tutulmaz.</p>
<div class="row2"><label>Kim olarak bakıyorsun? <span class="help" data-tip="Segmente özel kampanyalar yalnızca o segmentteki üyeye görünür.">?</span><select id="simSeg">{seg_ops}</select></label>
<label>Adı (karşılamada {{name}})<input id="simName" value="Ahmet" maxlength="40"></label></div>
<label class="switch-row"><span class="sw-ico">🆔</span><span class="sw-text"><b>Site ID kayıtlı</b><small>Kapalıysa ve 'Site ID açılışta istensin' açıksa kayıt akışı görünür</small></span><span class="switch"><input type="checkbox" id="simSite" checked><i></i></span></label>
<h3>Hızlı dene</h3><div class="chipbtns">{hizli}</div>
<h3>Serbest yaz</h3>
<div class="form-inline"><input id="simText" class="grow" placeholder="örn. param gelmedi" maxlength="300"><button type="button" class="btn primary" id="simSend">Gönder</button><button type="button" class="btn ghost" id="simClear">Temizle</button></div>
<div class="callout"><span>💡</span><div>Mavi butonlar bot içinde ekran açar (tıklanabilir). Link butonları gerçek Telegram'da siteye gider; burada adresi gösterir. Gizli yazıya dokununca açılır, kod kopyalanır.</div></div>
</div></div>
<div class="card preview-card"><h3>Kullanıcının telefonu</h3>{self._device_picker()}
<div class="device phone" id="onizleme" data-botname="{_h(b.BOT_NAME)}"><div class="screen"><div class="chat sim-chat" id="simChat"></div></div></div></div></div>"""
        return Response(self.layout(req, "Deneme Ekranı", body, active="/deneme"))

    def post_sim_step(self, req):
        b = self.bot
        girdi = b._CTRL_CHARS.sub("", req.f("girdi", ""))[:300]
        persona = {"name": req.f("ad", "Ahmet")[:40], "site_id": req.f("site_id", "1") == "1",
                   "segments": [s for s in [req.f("segment", "")] if s]}
        try:
            mesajlar = b.simulate_step(girdi, persona)
        except Exception as exc:
            logger.exception("deneme adimi")
            return Response.json({"ok": False, "hata": f"Hesaplanamadi: {exc}"[:200]}, 500)
        out = []
        for m in mesajlar:
            d = {"html": self._tg_preview_html(m["html"]), "kb": m.get("kb") or [],
                 "media": self._media_url(m.get("media_id") or ""), "media_type": m.get("media_type") or "photo"}
            if "reply_kb" in m:
                d["reply_kb"] = m["reply_kb"]
                if m.get("reply_collapsed"):
                    d["reply_collapsed"] = True
            out.append(d)
        return Response.json({"ok": True, "mesajlar": out})

    def page_content(self, req):
        b = self.bot
        csrf = self.csrf_field(req)
        camps = self.db.list_campaigns_admin()
        anns = self.db.list_announcements(only_active=False, limit=100)
        faqs = self.db.list_faqs(only_active=False)
        duzenle = req.q("duzenle", "")
        edit_form = ""
        if ":" in duzenle:
            tur, cid = duzenle.split(":", 1)
            if cid.isdigit() and tur in ("kampanya", "duyuru", "sss"):
                row = {"kampanya": self.db.get_campaign, "duyuru": self.db.get_announcement, "sss": self.db.get_faq}[tur](int(cid))
                if row:
                    row = dict(row)
                    edit_form = self._content_edit_form(req, tur, row)

        def btns(tur, cid, aktif):
            return (f'<a class="btn small" href="/icerik?duzenle={tur}:{cid}#duzenle">Düzenle</a> '
                    f'<form method="post" action="/icerik" class="inline">{csrf}<input type="hidden" name="tur" value="{tur}"><input type="hidden" name="id" value="{cid}">'
                    + (f'<button class="btn small" name="islem" value="pasif">Pasife al</button>' if aktif else f'<button class="btn small" name="islem" value="aktif">Aktif et</button>')
                    + f'<button class="btn small danger" name="islem" value="sil" data-confirm="Silinsin mi?">Sil</button></form>')
        c_rows = "".join(
            f"<tr><td>#{c['id']}</td><td>{_h(b.CAMPAIGN_CATEGORIES.get(c['category'], c['category']))}</td><td>{_h(html.unescape(c['title']))}</td>"
            f"<td>{_h(b.CAMPAIGN_SEGMENT_LABEL(c['segment']) if c['segment'] else 'Herkes')}</td><td>{_h((c['expires_at'] or '-')[:16].replace('T',' '))}</td>"
            f"<td>{'🖼' if c['media_id'] else ''} {'✅' if c['active'] else '⏸'}{self._plan_badges(c)}</td><td class='actions'>{btns('kampanya', c['id'], c['active'])}</td></tr>" for c in camps
        ) or "<tr><td colspan=7 class=muted>Kampanya yok. Aşağıdaki formdan ekleyin.</td></tr>"
        a_rows = "".join(
            f"<tr><td>#{a['id']}</td><td>{_h(html.unescape(a['title']))}</td><td class='small'>{_h(html.unescape(a['body'] or '')[:120])}</td>"
            f"<td>{'🖼' if a['media_id'] else ''} {'✅' if a['active'] else '⏸'}{self._plan_badges(a)}</td><td class='actions'>{btns('duyuru', a['id'], a['active'])}</td></tr>" for a in anns
        ) or "<tr><td colspan=5 class=muted>Duyuru yok.</td></tr>"
        f_rows = "".join(
            f"<tr><td>#{q['id']}</td><td>{_h(html.unescape(q['question']))}</td><td class='small'>{_h(html.unescape(q['answer'])[:160])}</td>"
            f"<td>{'✅' if q['active'] else '⏸'}</td><td class='actions'>{btns('sss', q['id'], q['active'])}</td></tr>" for q in faqs
        ) or "<tr><td colspan=5 class=muted>SSS yok.</td></tr>"
        yeni = req.q("yeni", "kampanya")
        if yeni not in ("kampanya", "duyuru", "sss"):
            yeni = "kampanya"
        sekme = "".join(f'<a class="btn {"primary" if yeni == k else "ghost"}" href="/icerik?yeni={k}#duzenle">{v}</a> '
                        for k, v in (("kampanya", "➕ Yeni kampanya / turnuva"), ("duyuru", "📢 Yeni duyuru"), ("sss", "❓ Yeni SSS")))
        body = f"""<div class="card"><h3>Kampanyalar ({len(camps)})</h3><table class="tbl"><thead><tr><th>#</th><th>Kategori</th><th>Başlık</th><th>Hedef</th><th>Bitiş</th><th>Durum</th><th></th></tr></thead><tbody>{c_rows}</tbody></table>
<p class="hint">Kampanyalar ana menüdeki kategori butonlarında (Güncel Bonuslar, Slot, Spor, Turnuvalar…) listelenir; hedef kitle seçilirse yalnızca o segment görür.</p></div>
<div class="card"><h3>Duyurular ({len(anns)})</h3><table class="tbl"><thead><tr><th>#</th><th>Başlık</th><th>Metin</th><th>Durum</th><th></th></tr></thead><tbody>{a_rows}</tbody></table>
<p class="hint">Duyurular ana menüdeki 📢 Duyurular ekranında görünür. Herkese anında bildirim göndermek için <a href="/bildirim">Bildirim Gönder</a> sayfasını kullanın.</p></div>
<div class="card"><h3>SSS ({len(faqs)})</h3><table class="tbl"><thead><tr><th>#</th><th>Soru</th><th>Cevap</th><th>Durum</th><th></th></tr></thead><tbody>{f_rows}</tbody></table></div>
<div id="duzenle"></div>{edit_form or (f'<div class="btnrow">{sekme}</div>' + self._content_edit_form(req, yeni, None))}"""
        return Response(self.layout(req, "Kampanya / Duyuru / SSS", body, active="/icerik"))

    def _media_from_value(self, mpk):
        mpk = str(mpk or "")
        if mpk.isdigit():
            row = self.db.get_campaign_media(int(mpk))
            if not row:
                raise ValueError("Secilen medya kutuphanede yok.")
            return row["media_id"], row["media_type"]
        return "", ""

    def _plan_from(self, get, getlist, rid, hatirlat):
        """Form/API'den yayin plani: (publish_at, remind_hours|None, pin|None, hemen_yayinla)."""
        yayin = str(get("yayin") or "").strip()
        if yayin not in ("", "simdi", "zaman"):
            raise ValueError("yayin: '', 'simdi' veya 'zaman' olmali.")
        publish_at = None
        hemen = False
        if yayin == "simdi":
            publish_at = datetime.now().isoformat(timespec="seconds"); hemen = True
        elif yayin == "zaman":
            raw = str(get("yayin_zaman") or "").strip().replace(" ", "T")[:16]
            try:
                dt = datetime.strptime(raw, "%Y-%m-%dT%H:%M")
            except ValueError:
                raise ValueError("Yayin zamani gecersiz (YYYY-AA-GGTSS:DD).")
            if dt <= datetime.now():
                raise ValueError("Yayin zamani gelecekte olmali.")
            publish_at = dt.isoformat(timespec="seconds")
        elif "yayin" in self._present_keys(get):
            publish_at = ""  # acikca 'gonderme' secildi: bekleyen plan iptal
        remind = None
        if hatirlat:
            secim = getlist("hatirlat") if getlist else []
            if isinstance(secim, str):
                secim = [x for x in secim.split(",")]
            secim = [str(x).strip() for x in secim if str(x).strip()]
            if secim or str(get("hatirlat_var") or "") == "1":
                remind = ",".join(str(h) for h in self.bot.parse_remind_hours(",".join(secim))) or "yok"
        pin = None
        sab = get("sabitle")
        if sab is not None and str(sab) != "" or "sabitle" in self._present_keys(get):
            pin = 1 if str(sab) in ("1", "true", "on") else 0
        return publish_at, remind, pin, hemen

    @staticmethod
    def _present_keys(get):
        return getattr(get, "keys", lambda: set())()

    def _apply_plan(self, tur, rid, plan, who="panel"):
        publish_at, remind, pin, hemen = plan
        vals = {}
        if publish_at is not None:
            vals["publish_at"] = publish_at
            vals["published"] = 0
        if remind is not None:
            vals["remind_hours"] = remind
        if pin is not None:
            vals["pin"] = pin
        if vals:
            self.db.set_plan(tur, rid, **vals)
        if hemen:
            self.fire(self.bot.publish_content(SimpleNamespace(bot=self.app.bot), tur, rid, who))

    def save_content(self, tur, get, rid=None, getlist=None, who="panel"):
        """Kampanya / duyuru / SSS kaydi. `get(alan, varsayilan)` form veya API verisini okur.
        Panel formu ve REST API ayni dogrulamadan gecer. Kayit id'sini dondurur."""
        b = self.bot
        if tur == "sss":
            soru = self.clean_text(get("soru"), 200, allow_empty=False)
            cevap = self.clean_text(get("cevap"), 1500, allow_empty=False)
            if rid:
                if not self.db.get_faq(rid):
                    raise ValueError("Kayit yok.")
                self.db.exe("UPDATE faqs SET question=?, answer=? WHERE id=?", (soru, cevap, rid))
                return rid
            return self.db.add_faq(soru, cevap)
        if tur == "duyuru":
            baslik = self.clean_text(get("baslik"), 120, allow_empty=False)
            metin = self.clean_text(get("metin"), 3000)
            media_id, media_type = self._media_from_value(get("medya"))
            plan = self._plan_from(get, getlist, rid, hatirlat=False)
            if rid:
                if not self.db.get_announcement(rid):
                    raise ValueError("Kayit yok.")
                for k, v in (("title", baslik), ("body", metin), ("media_id", media_id), ("media_type", media_type)):
                    self.db.update_announcement_field(rid, k, v)
            else:
                rid = self.db.add_announcement(baslik, metin, media_id, media_type)
            self._apply_plan("duyuru", rid, plan, who)
            return rid
        if tur != "kampanya":
            raise ValueError("gecersiz tur")
        kategori = get("kategori")
        if kategori not in b.CAMPAIGN_CATEGORIES:
            raise ValueError("Gecersiz kategori. Gecerli: " + ", ".join(b.CAMPAIGN_CATEGORIES))
        segment = get("segment")
        if segment and segment not in b.AUTO_SEGMENTS and segment not in b.SEGMENTS:
            raise ValueError("Gecersiz hedef kitle.")
        baslik = self.clean_text(get("baslik"), 120, allow_empty=False)
        metin = self.clean_text(get("metin"), 3000)
        media_id, media_type = self._media_from_value(get("medya"))
        btn_text = b._plain_label(self.clean_text(get("btn_text"), 40), 40)
        btn_url = self.clean_url(get("btn_url"))
        if bool(btn_text) != bool(btn_url):
            raise ValueError("Buton icin hem yazi hem link gerekli.")
        odul = self.clean_text(get("odul"), 100)
        sartlar = self.clean_text(get("sartlar"), 1000)
        bitis_raw = str(get("bitis") or "").strip().replace(" ", "T")[:16]
        bitis = ""
        if bitis_raw:
            try:
                dt = datetime.strptime(bitis_raw, "%Y-%m-%dT%H:%M")
            except ValueError:
                raise ValueError("Gecersiz bitis tarihi (YYYY-AA-GGTSS:DD).")
            if dt <= datetime.now():
                raise ValueError("Bitis gelecekte olmali.")
            bitis = dt.isoformat(timespec="seconds")
        plan = self._plan_from(get, getlist, rid, hatirlat=True)
        if rid:
            if not self.db.get_campaign(rid):
                raise ValueError("Kayit yok.")
            self.db.exe("UPDATE campaigns SET category=? WHERE id=?", (kategori, rid))
            for k, v in (("title", baslik), ("body", metin), ("media_id", media_id), ("media_type", media_type),
                         ("btn_text", btn_text), ("btn_url", btn_url), ("segment", segment),
                         ("prize_pool", odul), ("conditions", sartlar), ("expires_at", bitis)):
                self.db.update_campaign_field(rid, k, v)
            if bitis:
                self.db.set_campaign_active(rid, True)
        else:
            rid = self.db.add_campaign(kategori, baslik, metin, media_id, media_type, btn_text, btn_url,
                                       segment, odul, sartlar, bitis)
        self._apply_plan("kampanya", rid, plan, who)
        return rid

    def post_content(self, req):
        tur, islem = req.f("tur"), req.f("islem")
        if tur not in ("kampanya", "duyuru", "sss"):
            raise ValueError("gecersiz tur")
        cid = req.f("id", "")
        if islem == "kaydet":
            try:
                def get(k, d=""):
                    return req.f(k, d)
                get.keys = lambda: set(req.form.keys())  # hangi alanlar formda var (plan icin)
                rid = self.save_content(tur, get, int(cid) if cid.isdigit() else None, req.flist, req.session["user"])
            except ValueError as e:
                self.flash(req, str(e), "err")
                return Response.redirect(f"/icerik?{'duzenle=' + tur + ':' + cid if cid.isdigit() else 'yeni=' + tur}#duzenle")
            self.audit(req, f"{tur}_kaydet", f"#{rid}")
            self.flash(req, f"{tur.capitalize()} #{rid} kaydedildi.")
            return Response.redirect("/icerik")
        if not cid.isdigit() or islem not in ("aktif", "pasif", "sil"):
            raise ValueError("gecersiz islem")
        if tur in ("kampanya", "duyuru") and islem in ("pasif", "sil"):
            self.fire(self.bot.unpin_source(self.app.bot, tur, int(cid)))
        cid = int(cid)
        tablo = {"kampanya": "campaigns", "duyuru": "announcements", "sss": "faqs"}[tur]
        if islem == "sil":
            self.db.exe(f"DELETE FROM {tablo} WHERE id=?", (cid,))
        else:
            self.db.exe(f"UPDATE {tablo} SET active=? WHERE id=?", (1 if islem == "aktif" else 0, cid))
        self.audit(req, f"{tur}_{islem}", f"#{cid}")
        self.flash(req, f"{tur.capitalize()} #{cid}: {islem}.")
        return Response.redirect("/icerik")

    # =====================================================================
    # KULLANICILAR / SITE ID / SIKAYET / EKRAN GORUNTULERI
    # =====================================================================
    def page_users(self, req):
        b = self.bot
        csrf = self.csrf_field(req)
        q = b._CTRL_CHARS.sub("", req.q("q", "")).strip()[:60]
        filtre = req.q("f", "")
        if filtre == "banli":
            rows = self.db.get_banned_users()
        elif q:
            if q.isdigit():
                rows = self.db.exe("SELECT * FROM users WHERE CAST(user_id AS TEXT) LIKE ? ORDER BY last_active DESC LIMIT 200", (f"%{q}%",))
            else:
                rows = self.db.exe("SELECT * FROM users WHERE lower(username) LIKE ? OR lower(first_name) LIKE ? ORDER BY last_active DESC LIMIT 200",
                                   (f"%{q.lower()}%", f"%{q.lower()}%"))
        else:
            rows = self.db.exe("SELECT * FROM users ORDER BY last_active DESC LIMIT 100")
        seg_ops = "".join(f'<option value="{k}">{_h(v)}</option>' for k, v in b.SEGMENTS.items())
        tr = ""
        for u in rows:
            sid = self.db.get_site_id_record(u["user_id"])
            tr += f"""<tr><td><code>{u['user_id']}</code></td><td>{_h('@' + u['username'] if u['username'] else '-')}</td><td>{_h((u['first_name'] or '') + ' ' + (u['last_name'] or ''))}</td>
<td>{_h(sid['site_id'] if sid else '-')}</td><td>{_h(b.SEGMENTS.get(u['segment'], u['segment'] or '-'))}</td><td>{_h(str(u['last_active'] or '')[:16].replace('T',' '))}</td><td>{u['total_messages']}</td>
<td>{'🚫 ' + _h(u['ban_reason'] or '') if u['is_banned'] else '✅'}</td>
<td class="actions"><form method="post" action="/kullanicilar" class="inline">{csrf}<input type="hidden" name="id" value="{u['user_id']}">
<select name="segment"><option value="">segment yok</option>{seg_ops}</select><button class="btn small" name="islem" value="segment">Ata</button>
{'<button class="btn small" name="islem" value="unban">Banı kaldır</button>' if u['is_banned'] else '<input name="neden" maxlength="60" placeholder="ban nedeni"><button class="btn small danger" name="islem" value="ban" data-confirm="Kullanıcı engellensin mi?">Banla</button>'}
</form></td></tr>"""
        tr = tr or "<tr><td colspan=9 class=muted>Kayıt yok.</td></tr>"
        body = f"""<div class="card"><form method="get" action="/kullanicilar" class="inline form-inline">
<input name="q" value="{_h(q)}" placeholder="Telegram ID, @kullanıcı adı veya ad"><button class="btn">Ara</button>
<a class="btn ghost" href="/kullanicilar?f=banli">Engelliler</a><a class="btn ghost" href="/kullanicilar">Son aktifler</a></form>
<form method="post" action="/kullanicilar" class="inline form-inline">{csrf}<input name="id" placeholder="Telegram ID ile hızlı ban" maxlength="12"><input name="neden" maxlength="60" placeholder="neden"><button class="btn small danger" name="islem" value="ban" data-confirm="Engellensin mi?">Banla</button></form></div>
<div class="card"><table class="tbl"><thead><tr><th>Telegram ID</th><th>Kullanıcı</th><th>Ad</th><th>Site ID</th><th>Segment</th><th>Son aktif</th><th>Mesaj</th><th>Durum</th><th>İşlem</th></tr></thead><tbody>{tr}</tbody></table></div>"""
        return Response(self.layout(req, "Kullanıcılar", body, active="/kullanicilar"))

    def post_users(self, req):
        b = self.bot
        uid = req.f("id", "").strip()
        if not b.is_valid_id(uid):
            self.flash(req, "Gecersiz Telegram ID.", "err")
            return Response.redirect("/kullanicilar")
        uid = int(uid)
        islem = req.f("islem")
        if islem == "ban":
            if uid in b.ADMIN_IDS:
                self.flash(req, "Yonetici engellenemez.", "err")
                return Response.redirect("/kullanicilar")
            neden = b.harden_text(req.f("neden"), 60) or "panel"
            self.db.ban_user(uid, neden, 0)
            self.flash(req, f"{uid} engellendi.")
        elif islem == "unban":
            self.db.unban_user(uid)
            self.flash(req, f"{uid} engeli kaldirildi.")
        elif islem == "segment":
            seg = req.f("segment", "")
            if seg and seg not in b.SEGMENTS:
                raise ValueError("segment")
            self.db.set_segment(uid, seg)
            self.flash(req, f"{uid} segmenti: {b.SEGMENTS.get(seg, 'yok')}")
        else:
            raise ValueError("islem")
        self.audit(req, "kullanici_" + islem, str(uid))
        return Response.redirect("/kullanicilar" + (f"?q={uid}" if islem != "ban" else ""))

    def page_siteid(self, req):
        b = self.bot
        q = b._CTRL_CHARS.sub("", req.q("q", "")).strip()[:64]
        rows = self.db.list_site_id_records()
        if q:
            ql = q.lower()
            rows = [r for r in rows if ql in str(r["telegram_id"]) or ql in (r["site_id"] or "").lower() or ql in (r["username"] or "").lower()]
        tr = "".join(f"<tr><td><code>{r['telegram_id']}</code></td><td>{_h('@' + r['username'] if r['username'] else '-')}</td><td>{_h((r['first_name'] or '') + ' ' + (r['last_name'] or ''))}</td>"
                     f"<td><b>{_h(r['site_id'])}</b></td><td>{_h(str(r['created_at'])[:16].replace('T',' '))}</td><td>{_h(str(r['updated_at'])[:16].replace('T',' '))}</td></tr>" for r in rows[:500]) \
            or "<tr><td colspan=6 class=muted>Kayıt yok.</td></tr>"
        body = f"""<div class="card"><form method="get" action="/siteid" class="inline form-inline"><input name="q" value="{_h(q)}" placeholder="Site ID, Telegram ID veya @kullanıcı"><button class="btn">Ara</button>
<a class="btn" href="/siteid/indir?f=csv">⬇ CSV indir</a><a class="btn" href="/siteid/indir?f=xlsx">⬇ Excel indir</a></form>
<p class="hint">Toplam {len(rows)} kayıt (ilk 500 gösterilir). Dosyalar veritabanından anlık üretilir.</p></div>
<div class="card"><table class="tbl"><thead><tr><th>Telegram ID</th><th>Kullanıcı</th><th>Ad Soyad</th><th>Site ID</th><th>İlk kayıt</th><th>Güncelleme</th></tr></thead><tbody>{tr}</tbody></table></div>"""
        return Response(self.layout(req, "Site ID Kayıtları", body, active="/siteid"))

    def siteid_download(self, req):
        b = self.bot
        fmt = req.q("f", "csv")
        try:
            b.export_site_id_records()
        except Exception as exc:
            raise HttpError(500, f"Disa aktarim basarisiz: {exc}")
        path = b.SITE_ID_XLSX if fmt == "xlsx" else b.SITE_ID_CSV
        if not os.path.isfile(path):
            raise HttpError(404, "Dosya yok.")
        with open(path, "rb") as fh:
            data = fh.read()
        self.audit(req, "siteid_indir", fmt)
        ad = f"site_id_kayitlari_{datetime.now():%Y%m%d_%H%M}.{'xlsx' if fmt == 'xlsx' else 'csv'}"
        ctype = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if fmt == "xlsx" else "text/csv; charset=utf-8")
        return Response(data, 200, ctype, [("Content-Disposition", f'attachment; filename="{ad}"')])

    def page_complaints(self, req):
        csrf = self.csrf_field(req)
        rows = self.db.get_complaints(limit=200)
        tr = "".join(f"""<tr><td>#{r['id']}</td><td>{_h(str(r['created_at'])[:16].replace('T',' '))}</td><td><code>{r['user_id']}</code> {_h('@' + r['username'] if r['username'] else '')}</td>
<td class="wrap">{_h(html.unescape(r['message'] or ''))}</td><td>{_h(r['status'])}</td>
<td class="actions">{f'<form method="post" action="/sikayetler" class="inline">{csrf}<input type="hidden" name="id" value="{r["id"]}"><button class="btn small" name="islem" value="cozuldu">Çözüldü</button></form>' if r['status'] == 'yeni' else ''}</td></tr>""" for r in rows) \
            or "<tr><td colspan=6 class=muted>Şikayet yok.</td></tr>"
        body = f"""<div class="card"><table class="tbl"><thead><tr><th>#</th><th>Zaman</th><th>Kullanıcı</th><th>Mesaj</th><th>Durum</th><th></th></tr></thead><tbody>{tr}</tbody></table>
<p class="hint">Şikayet ekran görüntüleri <code>complaints/images</code> klasöründedir.</p></div>"""
        return Response(self.layout(req, "Şikayetler", body, active="/sikayetler"))

    def post_complaints(self, req):
        cid = req.f("id", "")
        if cid.isdigit() and req.f("islem") == "cozuldu":
            self.db.set_complaint_status(int(cid), "cozuldu")
            self.audit(req, "sikayet_cozuldu", f"#{cid}")
            self.flash(req, f"Şikayet #{cid} çözüldü olarak işaretlendi.")
        return Response.redirect("/sikayetler")

    def page_screenshots(self, req):
        csrf = self.csrf_field(req)
        only_new = req.q("f") == "yeni"
        rows = self.db.list_screenshots(limit=200, only_new=only_new)
        tr = ""
        for r in rows:
            try:
                fields = json.loads(r["fields"] or "[]")
            except ValueError:
                fields = []
            if isinstance(fields, dict):
                alan = ", ".join(f"{k}: {v}" for k, v in fields.items())
            else:
                alan = ", ".join(str(x) for x in fields)
            tr += f"""<tr><td>#{r['id']}</td><td>{_h(str(r['created_at'])[:16].replace('T',' '))}</td><td><code>{r['user_id']}</code> {_h('@' + r['username'] if r['username'] else '')}</td>
<td>{_h(r['category_label'] or r['category'])}</td><td class="small">{_h(alan)}</td><td class="small"><a href="/ekranlar/dosya/{r['id']}" target="_blank" rel="noopener">{_h(r['file_name'])}</a></td><td>{_h(r['status'])}</td>
<td class="actions">{f'<form method="post" action="/ekranlar" class="inline">{csrf}<input type="hidden" name="id" value="{r["id"]}"><button class="btn small" name="islem" value="kapat">İncelendi</button></form>' if r['status'] == 'yeni' else ''}</td></tr>"""
        tr = tr or "<tr><td colspan=8 class=muted>Kayıt yok.</td></tr>"
        body = f"""<div class="card"><a class="btn ghost" href="/ekranlar">Tümü</a> <a class="btn ghost" href="/ekranlar?f=yeni">Yalnızca yeni</a>
<p class="hint">Dosyalar <code>screenshots/</code> klasöründe; ad = kategori + tarih + kullanıcının girdiği bilgiler. Toplam yeni: {self.db.count_screenshots(only_new=True)}</p></div>
<div class="card"><table class="tbl"><thead><tr><th>#</th><th>Zaman</th><th>Kullanıcı</th><th>Kategori</th><th>Bilgiler</th><th>Dosya</th><th>Durum</th><th></th></tr></thead><tbody>{tr}</tbody></table></div>"""
        return Response(self.layout(req, "Ekran Görüntüleri", body, active="/ekranlar"))

    def post_screenshots(self, req):
        sid = req.f("id", "")
        if sid.isdigit() and req.f("islem") == "kapat":
            self.db.set_screenshot_status(int(sid), "incelendi")
            self.audit(req, "ekran_incelendi", f"#{sid}")
            self.flash(req, f"Ekran görüntüsü #{sid} incelendi.")
        return Response.redirect("/ekranlar")

    def screenshot_file(self, req):
        b = self.bot
        r = self.db.get_screenshot(int(req.params["sid"]))
        if not r:
            raise HttpError(404, "yok")
        path = os.path.join(b.SCREENSHOTS_DIR, r["file_name"])
        if not b.is_safe_path(b.SCREENSHOTS_DIR, path) or not os.path.isfile(path):
            raise HttpError(404, "Dosya bulunamadi.")
        with open(path, "rb") as fh:
            data = fh.read()
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if not ctype.startswith(("image/", "video/")):
            ctype = "application/octet-stream"
        return Response(data, 200, ctype, [("Content-Disposition", "inline")])

    # =====================================================================
    # LOGLAR / YEDEK / GUVENLIK
    # =====================================================================
    def page_logs(self, req):
        b = self.bot
        sekme = req.q("s", "admin")
        if sekme == "guvenlik":
            rows = self.db.exe("SELECT * FROM security_events ORDER BY id DESC LIMIT 200")
            tr = "".join(f"<tr><td>{_h(str(r['created_at'])[:19].replace('T',' '))}</td><td>{_h(r['event_type'])}</td><td>{r['user_id']}</td><td class='wrap'>{_h(r['details'] or '')}</td></tr>" for r in rows) or "<tr><td colspan=4 class=muted>Yok.</td></tr>"
            tablo = f"<table class='tbl'><thead><tr><th>Zaman</th><th>Olay</th><th>Kullanıcı</th><th>Detay</th></tr></thead><tbody>{tr}</tbody></table>"
        elif sekme == "botlog":
            try:
                with open(b.LOG_FILE, "rb") as fh:
                    fh.seek(0, 2)
                    size = fh.tell()
                    fh.seek(max(0, size - 60000))
                    text = fh.read().decode("utf-8", "replace")
            except OSError:
                text = "(bot.log okunamadi)"
            satirlar = text.splitlines()[-300:]
            tablo = f"<pre class='log'>{_h(chr(10).join(satirlar))}</pre>"
        else:
            rows = self.db.exe("SELECT * FROM admin_logs ORDER BY id DESC LIMIT 300")
            tr = "".join(f"<tr><td>{_h(str(r['created_at'])[:19].replace('T',' '))}</td><td>{'🌐 panel' if r['admin_id'] == 0 else r['admin_id']}</td><td>{_h(r['action'])}</td><td class='wrap'>{_h(r['details'] or '')}</td></tr>" for r in rows) or "<tr><td colspan=4 class=muted>Yok.</td></tr>"
            tablo = f"<table class='tbl'><thead><tr><th>Zaman</th><th>Yönetici</th><th>İşlem</th><th>Detay</th></tr></thead><tbody>{tr}</tbody></table>"
        body = f"""<div class="card"><a class="btn {'primary' if sekme=='admin' else 'ghost'}" href="/loglar?s=admin">Yönetici işlemleri</a>
<a class="btn {'primary' if sekme=='guvenlik' else 'ghost'}" href="/loglar?s=guvenlik">Güvenlik olayları</a>
<a class="btn {'primary' if sekme=='botlog' else 'ghost'}" href="/loglar?s=botlog">bot.log (son 300 satır)</a></div><div class="card">{tablo}</div>"""
        return Response(self.layout(req, "Loglar", body, active="/loglar"))

    def page_backup(self, req):
        b = self.bot
        csrf = self.csrf_field(req)
        try:
            folders = sorted([d for d in os.listdir(b.BACKUP_DIR) if os.path.isdir(os.path.join(b.BACKUP_DIR, d))], reverse=True)
        except OSError:
            folders = []
        li = "".join(f"<li><b>{_h(f)}</b> <span class='muted small'>({len(os.listdir(os.path.join(b.BACKUP_DIR, f)))} dosya)</span></li>" for f in folders[:30]) or "<li class=muted>Yedek yok.</li>"
        body = f"""<div class="card"><h3>Yedekler</h3><ul class="clean">{li}</ul>
<form method="post" action="/yedek">{csrf}<button class="btn primary" name="islem" value="simdi">💾 Şimdi yedek al</button></form>
<p class="hint">Yedekler <code>backups/</code> klasöründe haftalık klasörler halinde tutulur (SQLite backup API ile tutarlı kopya). Bu hafta: {_h(b._week_tag())}. Klasörü düzenli olarak başka bir diske/kopyaya alın.</p></div>"""
        return Response(self.layout(req, "Yedekler", body, active="/yedek"))

    def post_backup(self, req):
        b = self.bot
        if req.f("islem") == "simdi":
            tag = f"manual-{datetime.now():%Y%m%d-%H%M%S}"
            folder = os.path.join(b.BACKUP_DIR, tag)
            try:
                os.makedirs(folder, exist_ok=True)
                import sqlite3
                with b.db._lock:
                    kaynak = sqlite3.connect(b.DB_PATH, timeout=10)
                    hedef = sqlite3.connect(os.path.join(folder, "hitbet_bot.db"))
                    try:
                        kaynak.backup(hedef)
                    finally:
                        hedef.close()
                        kaynak.close()
                self.audit(req, "yedek", tag)
                self.flash(req, f"Yedek alındı: {tag}")
            except Exception as exc:
                self.flash(req, f"Yedek alinamadi: {exc}", "err")
        return Response.redirect("/yedek")

    def page_security(self, req):
        csrf = self.csrf_field(req)
        oturumlar = self.sessions.list_for(req.session["user"])
        li = "".join(f"<li>{'<b>(bu oturum)</b> ' if s['sid'] == req.sid else ''}IP {_h(s['ip'])} · açılış {datetime.fromtimestamp(s['created']):%d.%m %H:%M} · son işlem {datetime.fromtimestamp(s['last']):%H:%M}</li>" for s in oturumlar)
        durum = [
            ("Dinlenen adres", f"{self.host}:{self.port}" + (" (yalnızca bu bilgisayar)" if self.host.startswith("127.") else " (ağdan erişilebilir!)")),
            ("HTTPS", "açık (TLS)" if self.tls else ("ters vekil varsayılıyor" if self.trust_proxy else "kapalı")),
            ("Google Authenticator (bu hesap)", "açık" if self._totp_get(self._user_lookup(req.session["user"]) or {"db": False})[0] else "kapalı"),
            ("Google Authenticator zorunluluğu", "herkese zorunlu (PANEL_2FA_REQUIRED=1)" if self.totp_required_all else "hesap bazında"),
            ("IP beyaz listesi", ", ".join(self.allowed_ips) or "yok"),
            ("Oturum boşta kalma süresi", f"{self.sessions.idle // 60} dk (mutlak {self.sessions.absolute // 3600} saat)"),
            ("Panel parolası", "panele özel" if not self.uses_bot_password() else "bot yönetici parolasıyla aynı (config.txt PASSWORD)"),
            ("Giriş kilidi", "5 hatalı deneme / 15 dk → 15 dk kilit (IP), 8 deneme → 30 dk (kullanıcı)"),
        ]
        dl = "".join(f"<tr><th>{_h(k)}</th><td>{_h(v)}</td></tr>" for k, v in durum)
        kullanicilar = self._users_card(req) if self.can(req, "guvenlik_yonetim") else ""
        token_karti = self._token_card(req) if self.can(req, "guvenlik_yonetim") else ""
        body = kullanicilar + token_karti + self._totp_card(req) + f"""<div class="grid2"><div class="card"><h3>Parolamı değiştir</h3>
<form method="post" action="/guvenlik" class="form" autocomplete="off">{csrf}<input type="hidden" name="islem" value="parola">
<label>Mevcut parola<input type="password" name="eski" required autocomplete="current-password"></label>
<label>Yeni parola (en az 14 karakter, 3 karakter sınıfı)<input type="password" name="yeni" required minlength="14" autocomplete="new-password"></label>
<label>Yeni parola (tekrar)<input type="password" name="yeni2" required autocomplete="new-password"></label>
<div class="btnrow"><button class="btn primary">Parolayı değiştir</button></div>
<p class="hint">Parola PBKDF2-SHA256 özeti olarak veritabanına yazılır{' (config.txt PASSWORD / PANEL_PASSWORD yerine geçer)' if not req.session.get('db_user') else ''}. Değişince bu hesabın diğer oturumları kapatılır.</p></form></div>
<div class="card"><h3>Güvenlik durumu</h3><table class="tbl kv">{dl}</table>
<h3>Açık oturumlar</h3><ul class="clean">{li}</ul>
<form method="post" action="/guvenlik">{csrf}<button class="btn" name="islem" value="digerlerini_kapat">Diğer oturumları kapat</button></form></div></div>
<div class="card"><h3>Öneriler</h3><ul>
<li>Paneli internete doğrudan açmayın. Uzaktan erişim için SSH tüneli (<code>ssh -L 8088:127.0.0.1:8088 sunucu</code>) veya HTTPS ters vekil (nginx/Caddy) + <code>PANEL_TRUST_PROXY=1</code> kullanın.</li>
<li>Ağdan erişim zorunluysa <code>PANEL_ALLOWED_IPS</code> ile IP'leri sınırlayın ve <code>PANEL_TLS_CERT/KEY</code> ile HTTPS açın.</li>
<li>Her panel hesabında <b>Google Authenticator</b> açık olsun; yeni kullanıcı eklerken "zorunlu" işaretleyin.</li>
<li>Bot klasörü yalnızca botu çalıştıran işletim sistemi kullanıcısına açık olmalı; <code>hitbet_bot.db</code>, <code>config.txt</code> ve yedekler paylaşılmamalı.</li>
<li>Şüpheli giriş denemelerini <a href="/loglar?s=guvenlik">Güvenlik olayları</a> sayfasından izleyin.</li></ul></div>"""
        return Response(self.layout(req, "Güvenlik", body, active="/guvenlik"))

    def _users_card(self, req):
        csrf = self.csrf_field(req)
        rows = self.list_panel_users()
        rol_ops = lambda sel: "".join(f'<option value="{k}"{" selected" if k == sel else ""}>{_h(v.split(" — ")[0])}</option>' for k, v in ROLES.items())
        ana_2fa = "✅ kurulu" if self.db.get_setting("panel_totp_admin_secret") else "—"
        tr = f"""<tr><td><b>{_h(self.user)}</b> <span class="muted small">(config.txt)</span></td><td>Yönetici</td><td>{ana_2fa}</td><td>-</td><td>✅</td>
<td class="muted small">Ana yönetici; config.txt / PANEL_USER ile tanımlı. 2FA'sını aşağıdaki karttan kendisi kurar.</td></tr>"""
        for u in rows:
            ben = u["username"] == req.session["user"]
            islemler = "" if ben else f"""<form method="post" action="/guvenlik" class="inline">{csrf}<input type="hidden" name="id" value="{u['id']}">
<select name="rol">{rol_ops(u['role'])}</select><button class="btn small" name="islem" value="kullanici_rol">Rol</button>
<button class="btn small" name="islem" value="kullanici_sifirla" data-confirm="Yeni geçici parola üretilsin mi?">Parola sıfırla</button>
<button class="btn small" name="islem" value="kullanici_durum">{'Pasife al' if u['active'] else 'Aktif et'}</button>
<button class="btn small" name="islem" value="kullanici_2fa_zorunlu" title="Zorunluysa kullanıcı ilk girişte Google Authenticator kurar">{'2FA isteğe bağlı yap' if u.get('totp_required') else '2FA zorunlu kıl'}</button>
{'<button class="btn small" name="islem" value="kullanici_2fa_sifirla" data-confirm="2FA sıfırlansın mı? Kullanıcı bir sonraki girişte yeniden kurar.">2FA sıfırla</button>' if u.get('totp_secret') else ''}
<button class="btn small danger" name="islem" value="kullanici_sil" data-confirm="Kullanıcı silinsin mi?">Sil</button></form>"""
            if u.get("totp_secret"):
                tfa = "✅ kurulu"
            elif u.get("totp_required"):
                tfa = "⏳ ilk girişte kurulacak"
            else:
                tfa = "—"
            tr += (f"<tr><td>{_h(u['username'])}{' <span class=\"muted small\">(siz)</span>' if ben else ''}</td><td>{_h(ROLES.get(u['role'], u['role']).split(' — ')[0])}</td>"
                   f"<td>{tfa}</td><td>{_h(str(u['last_login'] or '-')[:16].replace('T', ' '))}</td>"
                   f"<td>{'✅' if u['active'] else '⏸'}{' 🔑' if u['must_change'] else ''}</td><td class='actions'>{islemler}</td></tr>")
        rol_aciklama = "".join(f"<li><b>{_h(v.split(' — ')[0])}:</b> {_h(v.split(' — ', 1)[1])}</li>" for v in ROLES.values())
        return f"""<div class="card"><h3>Panel kullanıcıları ve yetkiler</h3>
<table class="tbl"><thead><tr><th>Kullanıcı</th><th>Rol</th><th>Google Auth.</th><th>Son giriş</th><th>Durum</th><th>İşlem</th></tr></thead><tbody>{tr}</tbody></table>
<div class="grid2"><form method="post" action="/guvenlik" class="form" autocomplete="off">{csrf}<input type="hidden" name="islem" value="kullanici_ekle">
<h4>Yeni panel kullanıcısı</h4>
<div class="row2"><label>Kullanıcı adı <span class="hint">3-32 karakter: küçük harf, rakam, . _ -</span><input name="kullanici" maxlength="32" required pattern="[a-z0-9_.-]{{3,32}}"></label>
<label>Rol<select name="rol">{rol_ops('editor')}</select></label></div>
<div class="row2"><label>Parola <span class="hint">boş bırakılırsa geçici parola üretilir</span><input type="password" name="parola" maxlength="200" autocomplete="new-password"></label>
<label class="switch-row"><span class="sw-ico">🔐</span><span class="sw-text">Google Authenticator zorunlu<small>Kullanıcı ilk girişte QR okutup kurar</small></span><span class="switch"><input type="checkbox" name="totp_zorunlu" value="1" checked><i></i></span></label></div>
<div class="btnrow"><button class="btn primary">Kullanıcı ekle</button></div>
<p class="hint">Geçici parola bir kez gösterilir; kullanıcı ilk girişte parolasını değiştirmeye yönlendirilir. 🔑 = geçici parola ile bekliyor.</p></form>
<div><h4>Roller</h4><ul class="small">{rol_aciklama}</ul><p class="hint">Tüm roller sayfaları görüntüleyebilir (Entegrasyonlar hariç); yalnızca yetkili olduğu işlemleri yapabilir. Rol değişince o kullanıcının açık oturumları kapanır.</p></div></div></div>"""

    # ---- bot token'i degistirme --------------------------------------------
    def _token_card(self, req):
        csrf = self.csrf_field(req)
        durum = self.telegram_status()
        mevcut = f"@{_h(durum.get('username'))}" if durum.get("ok") else "bağlantı yok"
        env_uyari = ('<div class="flash warn">Ortam değişkeni <code>TELEGRAM_BOT_TOKEN</code> tanımlı: bot bu değeri config.txt\'ye tercih eder. '
                     'Panelden yazılan token ancak bu değişken kaldırılınca geçerli olur.</div>') if os.getenv("TELEGRAM_BOT_TOKEN") else ""
        bekliyor = ('<div class="flash warn">Yeniden başlatma bekliyor; bot birkaç saniye içinde yeni token ile açılacak. '
                    'Bu sayfayı 10-15 saniye sonra yenileyin.</div>') if self.restart_pending else ""
        return f"""<div class="card form"><h3>Bot token'ını değiştir</h3>{env_uyari}{bekliyor}
<p class="hint">Şu anki bot: <b>{mevcut}</b> · token: <code>{_h(mask_token(self.bot.BOT_TOKEN))}</code>. Token, BotFather'da <code>/revoke</code> veya <code>/token</code> ile yenilenir.
Yeni değer önce Telegram'da doğrulanır (<code>getMe</code>); geçerli değilse hiçbir şey yazılmaz. Geçerliyse <code>config.txt</code> güncellenir (eski dosya <code>config.txt.bak</code> olarak saklanır)
ve bot yeniden başlatılır; Telegram token'ı yalnızca başlangıçta okuduğu için yeniden başlatma şarttır. Web paneli ve oturumlar yeniden başlatmayla kapanır; 10-15 saniye sonra tekrar giriş yapın.</p>
<form method="post" action="/guvenlik" autocomplete="off">{csrf}<input type="hidden" name="islem" value="token_degistir">
<label>Yeni bot token'ı<input type="password" name="token" required maxlength="120" placeholder="123456789:AAH..." autocomplete="off"></label>
<label class="check"><input type="checkbox" name="yeniden_baslat" value="1" checked> Doğrulama başarılıysa botu hemen yeniden başlat</label>
<div class="btnrow"><button class="btn primary" data-confirm="Token doğrulanacak ve config.txt güncellenecek. Devam?">Doğrula ve kaydet</button>
<button class="btn" name="islem" value="token_dogrula" formnovalidate>Yalnızca doğrula (kaydetme)</button>
<button class="btn danger" name="islem" value="yeniden_baslat" formnovalidate data-confirm="Bot ve panel yeniden başlatılsın mı? Açık oturumlar kapanır.">Botu yeniden başlat</button></div></form></div>"""

    def write_config_value(self, key, value):
        """config.txt icinde KEY=... satirini gunceller (yoksa ekler); .bak yedegi alir, izinleri korur."""
        path = self.config_path
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                satirlar = f.read().splitlines()
        except FileNotFoundError:
            satirlar = []
        yeni, bulundu = [], False
        for line in satirlar:
            if "=" in line and not line.lstrip().startswith("#") and line.split("=", 1)[0].strip() == key:
                if not bulundu:
                    yeni.append(f"{key}={value}")
                    bulundu = True
                continue  # ayni anahtarin tekrar eden satirlari temizlenir
            yeni.append(line)
        if not bulundu:
            yeni.append(f"{key}={value}")
        if os.path.exists(path):
            try:
                import shutil
                shutil.copy2(path, path + ".bak")
                os.chmod(path + ".bak", 0o600)
            except OSError:
                pass
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(yeni) + "\n")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)

    def restart_process(self, delay=1.5):
        """Botu yeniden baslatir. Baslatma betigi (baslat.sh / hitbet_bot.ps1) dongu icindeyse
        75 koduyla cikar ve betik yeniden acar; degilse ayni komutla yeni surec baslatilip bu surec kapanir."""
        self.restart_pending = True

        def _go():
            time.sleep(delay)
            logging.shutdown()
            if os.environ.get("KAMPANYA_YENIDEN_BASLAT") == "1":
                os._exit(RESTART_EXIT_CODE)
            try:
                if os.name == "nt":
                    subprocess.Popen([sys.executable] + sys.argv, cwd=self.bot.BASE_DIR,
                                     creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
                    os._exit(0)
                os.execv(sys.executable, [sys.executable] + sys.argv)
            except Exception:
                os._exit(RESTART_EXIT_CODE)
        threading.Thread(target=_go, daemon=True, name="restart").start()
        return True

    def _post_token(self, req, islem):
        if islem == "yeniden_baslat":
            self.audit(req, "yeniden_baslat")
            self.restart_fn()
            self.flash(req, "Bot yeniden başlatılıyor; 10-15 saniye sonra tekrar giriş yapın.", "warn")
            return Response.redirect("/guvenlik")
        token = self.bot._CTRL_CHARS.sub("", req.f("token", "")).strip()
        if not TOKEN_RE.match(token):
            self.flash(req, "Token bicimi gecersiz. Beklenen: 123456789:AAH... (BotFather'in verdigi tam deger).", "err")
            return Response.redirect("/guvenlik")
        ok, bilgi = self.token_checker(token)
        if not ok:
            self.security_event("token_dogrulama_hatali", req)
            self.flash(req, f"Token dogrulanamadi: {bilgi}", "err")
            return Response.redirect("/guvenlik")
        kim = f"@{bilgi.get('username') or '?'} (id {bilgi.get('id')})"
        if islem == "token_dogrula":
            self.audit(req, "token_dogrula", kim)
            self.flash(req, f"Token gecerli: {kim}. Kaydedilmedi.")
            return Response.redirect("/guvenlik")
        mevcut_id = str(self.bot.BOT_TOKEN).split(":", 1)[0]
        self.write_config_value("TOKEN", token)
        self.audit(req, "token_degisti", kim + (" (farkli bot!)" if mevcut_id and str(bilgi.get("id")) != mevcut_id else ""))
        self.security_event("token_degisti", req, kim)
        mesaj = f"Token dogrulandi ve config.txt'ye yazildi: {kim}."
        if mevcut_id and str(bilgi.get("id")) != mevcut_id:
            mesaj += " DIKKAT: bu FARKLI bir bot; kullanicilar yeni bota /start yazmali."
        if req.f("yeniden_baslat") == "1":
            self.restart_fn()
            self.flash(req, mesaj + " Bot yeniden baslatiliyor; 10-15 saniye sonra tekrar giris yapin.", "warn")
        else:
            self.flash(req, mesaj + " Yeni token botu yeniden baslattiginizda gecerli olur.", "ok")
        return Response.redirect("/guvenlik")

    def post_security(self, req):
        islem = req.f("islem")
        if islem in ("token_degistir", "token_dogrula", "yeniden_baslat"):
            return self._post_token(req, islem)
        if islem.startswith("kullanici_"):
            return self._post_user_admin(req, islem)
        if islem.startswith("totp_"):
            return self._post_totp(req, islem)
        if islem == "digerlerini_kapat":
            self.sessions.destroy_user(req.session["user"], keep=req.sid)
            self.audit(req, "oturumlar_kapat")
            self.flash(req, "Diğer oturumlar kapatıldı.")
            return Response.redirect("/guvenlik")
        if islem == "parola":
            eski, yeni, yeni2 = req.f("eski", ""), req.f("yeni", ""), req.f("yeni2", "")
            acct = self._user_lookup(req.session["user"])
            if not acct or not verify_password_hash(acct["hash"], eski):
                self.security_event("parola_degistir_hatali", req)
                self.flash(req, "Mevcut parola hatali.", "err")
                return Response.redirect("/guvenlik")
            if yeni != yeni2:
                self.flash(req, "Yeni parolalar ayni degil.", "err")
                return Response.redirect("/guvenlik")
            hata = password_strength_error(yeni)
            if hata:
                self.flash(req, hata, "err")
                return Response.redirect("/guvenlik")
            if acct.get("db"):
                self.db.exe("UPDATE panel_users SET password_hash=?, must_change=0 WHERE id=?", (make_password_hash(yeni), acct["id"]))
                req.session["must_change"] = False
            else:
                self.set_setting("panel_password_hash", make_password_hash(yeni))
            self.sessions.destroy_user(req.session["user"], keep=req.sid)
            self.audit(req, "parola_degisti")
            self.flash(req, "Parolanız değiştirildi; bu hesabın diğer oturumları kapatıldı.")
            return Response.redirect("/guvenlik")
        raise ValueError("islem")

    def _totp_card(self, req):
        """Guvenlik sayfasi: giris yapan kullanicinin kendi Google Authenticator karti."""
        csrf = self.csrf_field(req)
        acct = self._user_lookup(req.session["user"])
        if not acct:
            return ""
        secret, _ = self._totp_get(acct)
        pending = req.session.get("totp_pending")
        if pending and not secret:
            ic = self._totp_setup_html(pending, acct["user"], "/guvenlik", csrf, '<input type="hidden" name="islem" value="totp_dogrula">',
                                       '<button class="btn" name="islem" value="totp_iptal" formnovalidate>Vazgeç</button>')
            return f'<div class="card"><h3>🔐 Google Authenticator kurulumu</h3>{ic}</div>'
        if secret:
            ic = f"""<p>✅ <b>Açık.</b> Girişte parola sonrası uygulamadaki 6 haneli kod sorulur.</p>
<form method="post" action="/guvenlik" class="form-inline" autocomplete="off">{csrf}<input type="hidden" name="islem" value="totp_kaldir">
<label>Kaldırmak için parolanız<input type="password" name="parola" required autocomplete="current-password"></label>
<button class="btn danger" data-confirm="Google Authenticator kaldırılsın mı? Girişte yalnızca parola sorulur.">Kaldır</button></form>
<p class="hint">Telefon değiştiyse: Kaldır → yeniden Kur. Uygulamaya erişimi kaybettiyseniz başka bir yönetici Güvenlik sayfasından sıfırlayabilir.</p>"""
        else:
            ic = f"""<p>Kapalı. Parola çalınsa bile telefonunuzdaki uygulama olmadan giriş yapılamaz; <b>açmanız önerilir.</b></p>
<form method="post" action="/guvenlik">{csrf}<button class="btn primary" name="islem" value="totp_baslat">Google Authenticator kur</button></form>"""
        return f'<div class="card"><h3>🔐 Google Authenticator (bu hesap)</h3>{ic}</div>'

    def _post_totp(self, req, islem):
        acct = self._user_lookup(req.session["user"])
        if not acct:
            raise ValueError("hesap")
        if islem == "totp_baslat":
            req.session["totp_pending"] = totp_new_secret()
            return Response.redirect("/guvenlik")
        if islem == "totp_iptal":
            req.session.pop("totp_pending", None)
            return Response.redirect("/guvenlik")
        if islem == "totp_dogrula":
            pending = req.session.get("totp_pending")
            if not pending:
                return Response.redirect("/guvenlik")
            c = totp_verify(pending, req.f("kod", ""), 0)
            if c is None:
                self.flash(req, "Kod eslesmedi. Uygulamadaki guncel kodu girin (telefon saati dogru olmali).", "err")
                return Response.redirect("/guvenlik")
            self._totp_set(acct, pending, c)
            req.session.pop("totp_pending", None)
            self.audit(req, "2fa_kuruldu")
            self.flash(req, "Google Authenticator etkin. Bundan sonra girişte uygulamadaki kod sorulacak.")
            return Response.redirect("/guvenlik")
        if islem == "totp_kaldir":
            if not verify_password_hash(acct["hash"], req.f("parola", "")):
                self.security_event("2fa_kaldir_hatali", req)
                self.flash(req, "Parola hatali.", "err")
                return Response.redirect("/guvenlik")
            self._totp_set(acct, "", 0)
            self.audit(req, "2fa_kaldirildi")
            self.flash(req, "Google Authenticator kaldırıldı; girişte yalnızca parola sorulur.", "warn")
            return Response.redirect("/guvenlik")
        raise ValueError("islem")

    def _post_user_admin(self, req, islem):
        """Yonetici: panel kullanicisi ekle / rol / parola sifirla / durum / 2FA / sil."""
        if islem == "kullanici_ekle":
            ad = req.f("kullanici", "").strip().lower()
            rol = req.f("rol", "izleyici")
            tg = ""
            zorunlu = 1 if req.f("totp_zorunlu", "") == "1" else 0
            pw = req.f("parola", "")[:200]
            if not USERNAME_RE.match(ad):
                self.flash(req, "Kullanici adi 3-32 karakter olmali: kucuk harf, rakam, . _ -", "err")
                return Response.redirect("/guvenlik")
            if hmac.compare_digest(ad.encode(), self.user.lower().encode()):
                self.flash(req, "Bu ad config.txt'deki ana yoneticiye ayrilmistir.", "err")
                return Response.redirect("/guvenlik")
            if rol not in ROLES:
                raise ValueError("rol")
            if self.db.exe("SELECT id FROM panel_users WHERE username=?", (ad,)):
                self.flash(req, "Bu kullanici adi zaten var.", "err")
                return Response.redirect("/guvenlik")
            gecici = False
            if pw:
                hata = password_strength_error(pw)
                if hata:
                    self.flash(req, hata, "err")
                    return Response.redirect("/guvenlik")
            else:
                pw, gecici = self.generate_password(), True
            self.db.exe_id("INSERT INTO panel_users(username,password_hash,role,active,tg_id,must_change,created_by,created_at,totp_required) VALUES(?,?,?,1,?,?,?,?,?)",
                           (ad, make_password_hash(pw), rol, int(tg or 0), 1 if gecici else 0, req.session["user"],
                            datetime.now().isoformat(timespec="seconds"), zorunlu))
            self.audit(req, "kullanici_ekle", f"{ad} rol={rol}")
            if gecici:
                self.flash(req, f"{ad} eklendi. Gecici parola (bir kez gosterilir): {pw}", "key")
            else:
                self.flash(req, f"{ad} eklendi ({ROLES[rol].split(' — ')[0]}).")
            return Response.redirect("/guvenlik")
        uid = req.f("id", "")
        if not uid.isdigit():
            raise ValueError("id")
        rows = self.db.exe("SELECT * FROM panel_users WHERE id=?", (int(uid),))
        if not rows:
            self.flash(req, "Kullanici bulunamadi.", "err")
            return Response.redirect("/guvenlik")
        u = rows[0]
        if u["username"] == req.session["user"]:
            self.flash(req, "Kendi hesabinizi buradan degistiremezsiniz.", "err")
            return Response.redirect("/guvenlik")
        if islem == "kullanici_rol":
            rol = req.f("rol", "")
            if rol not in ROLES:
                raise ValueError("rol")
            self.db.exe("UPDATE panel_users SET role=? WHERE id=?", (rol, u["id"]))
            self.sessions.destroy_user(u["username"])
            self.audit(req, "kullanici_rol", f"{u['username']} -> {rol}")
            self.flash(req, f"{u['username']} rolu {ROLES[rol].split(' — ')[0]} yapildi; acik oturumlari kapatildi.")
        elif islem == "kullanici_sifirla":
            pw = self.generate_password()
            self.db.exe("UPDATE panel_users SET password_hash=?, must_change=1 WHERE id=?", (make_password_hash(pw), u["id"]))
            self.sessions.destroy_user(u["username"])
            self.audit(req, "kullanici_sifirla", u["username"])
            self.flash(req, f"{u['username']} icin gecici parola (bir kez gosterilir): {pw}", "key")
        elif islem == "kullanici_durum":
            yeni = 0 if u["active"] else 1
            self.db.exe("UPDATE panel_users SET active=? WHERE id=?", (yeni, u["id"]))
            if not yeni:
                self.sessions.destroy_user(u["username"])
            self.audit(req, "kullanici_durum", f"{u['username']} aktif={yeni}")
            self.flash(req, f"{u['username']} {'aktif edildi' if yeni else 'pasife alindi'}.")
        elif islem == "kullanici_2fa_zorunlu":
            yeni = 0 if u.get("totp_required") else 1
            self.db.exe("UPDATE panel_users SET totp_required=? WHERE id=?", (yeni, u["id"]))
            self.audit(req, "kullanici_2fa_zorunlu", f"{u['username']} zorunlu={yeni}")
            self.flash(req, f"{u['username']} icin Google Authenticator {'zorunlu kilindi; ilk giriste kuracak' if yeni else 'istege bagli yapildi'}.")
        elif islem == "kullanici_2fa_sifirla":
            self.db.exe("UPDATE panel_users SET totp_secret='', totp_last=0 WHERE id=?", (u["id"],))
            self.sessions.destroy_user(u["username"])
            self.audit(req, "kullanici_2fa_sifirla", u["username"])
            self.flash(req, f"{u['username']} 2FA sifirlandi; {'bir sonraki giriste yeniden kuracak' if u.get('totp_required') else 'isterse Guvenlik sayfasindan yeniden kurar'}.")
        elif islem == "kullanici_sil":
            self.db.exe("DELETE FROM panel_users WHERE id=?", (u["id"],))
            self.sessions.destroy_user(u["username"])
            self.audit(req, "kullanici_sil", u["username"])
            self.flash(req, f"{u['username']} silindi.")
        else:
            raise ValueError("islem")
        return Response.redirect("/guvenlik")


    # =====================================================================
    # ENTEGRASYONLAR: YAPAY ZEKA, WEBHOOK, API ANAHTARLARI
    # =====================================================================
    AI_PROVIDERS = [
        ("OpenAI", "https://api.openai.com/v1", "gpt-4o-mini"),
        ("Groq", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
        ("DeepSeek", "https://api.deepseek.com/v1", "deepseek-chat"),
        ("OpenRouter", "https://openrouter.ai/api/v1", "openai/gpt-4o-mini"),
        ("Google Gemini (OpenAI uyumlu uç)", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.0-flash"),
        ("Mistral", "https://api.mistral.ai/v1", "mistral-small-latest"),
        ("Ollama (yerel)", "http://127.0.0.1:11434/v1", "llama3.1"),
        ("LM Studio (yerel)", "http://127.0.0.1:1234/v1", "local-model"),
    ]

    def page_integrations(self, req):
        import entegrasyon as ent
        csrf = self.csrf_field(req)
        ai = self.ai.settings()
        wh = self.webhook.settings()
        bugun = datetime.now().strftime("%Y-%m-%d")
        prov_ops = "".join(f'<option value="{_h(u)}" data-model="{_h(m)}">{_h(n)}</option>' for n, u, m in self.AI_PROVIDERS)
        key_shown = ent.mask_secret(ai["ai_api_key"])
        ai_logs = self.db.list_ai_logs(30)
        log_rows = "".join(
            f"<tr><td class='small'>{_h(str(r['created_at'])[5:16].replace('T', ' '))}</td><td><code>{r['user_id']}</code></td>"
            f"<td class='small wrap'>{_h(html.unescape(r['question'])[:200])}</td><td class='small wrap'>{_h(html.unescape(r['answer'])[:300])}</td>"
            f"<td class='small'>{'✅' if r['ok'] else '❌'} {r['ms']} ms</td>"
            f"<td class='actions'><form method='post' action='/entegrasyon' class='inline'>{csrf}<input type='hidden' name='id' value='{r['id']}'>"
            f"<button class='btn small' name='islem' value='ai_sss' title='Bu soru-cevabı SSS kaydı yap'>➕ SSS yap</button></form></td></tr>"
            for r in ai_logs) or "<tr><td colspan=6 class=muted>Henüz yapay zeka cevabı yok.</td></tr>"
        ev_boxes = "".join(
            f'<label class="check"><input type="checkbox" name="webhook_events" value="{k}"{" checked" if k in wh["webhook_events"].split(",") else ""}> {_h(v)}</label>'
            for k, v in ent.WEBHOOK_EVENTS.items() if k != "test")
        son = self.webhook.last
        son_txt = ("henüz gönderim yok" if son["ok"] is None else
                   f"{'✅' if son['ok'] else '❌'} {son['at'].replace('T', ' ')[:19]} — {son['detail']}")
        keys = self.db.exe("SELECT * FROM api_keys ORDER BY id DESC")
        key_rows = "".join(
            f"<tr><td>{_h(k['name'])}</td><td><code>{_h(k['prefix'])}…</code></td><td class='small'>{_h(k['scopes'])}</td>"
            f"<td class='small'>{_h(str(k['created_at'])[:10])}</td><td class='small'>{_h(str(k['last_used'] or '-')[:16].replace('T', ' '))} ({k['uses']})</td>"
            f"<td>{'✅' if k['active'] else '⏸'}</td><td class='actions'><form method='post' action='/entegrasyon' class='inline'>{csrf}<input type='hidden' name='id' value='{k['id']}'>"
            f"<button class='btn small' name='islem' value='api_durum'>{'Askıya al' if k['active'] else 'Aktif et'}</button>"
            f"<button class='btn small danger' name='islem' value='api_sil' data-confirm='Anahtar kalıcı olarak silinsin mi?'>Sil</button></form></td></tr>"
            for k in keys) or "<tr><td colspan=7 class=muted>Henüz API anahtarı yok.</td></tr>"
        scope_boxes = "".join(f'<label class="check"><input type="checkbox" name="scopes" value="{k}"{" checked" if k == "oku" else ""}> <b>{k}</b> — {_h(v)}</label>'
                              for k, v in ent.API_SCOPES.items())
        base = self.public_url or self.url.rstrip("/")
        body = f"""<div class="card form"><h3>🤖 Yapay zeka asistanı (SSS'de bulunamayan sorular)</h3>
<p class="hint">Kullanıcı serbest bir soru yazdığında bot önce niyet analizi ve SSS eşleşmesi yapar. Eşleşme yoksa ve burası açıksa, soru aşağıdaki
"eğitim talimatı" + bilgi bankası (SSS, aktif kampanyalar, duyurular, linkler) ile OpenAI uyumlu API'ye gönderilir ve cevap kullanıcıya iletilir.
Bugün {self.db.count_ai_logs(bugun)} cevap verildi · toplam {self.db.count_ai_logs()}.</p>
<form method="post" action="/entegrasyon">{csrf}<input type="hidden" name="islem" value="ai_kaydet">
<label class="check"><input type="checkbox" name="ai_enabled" value="1"{' checked' if ai['ai_enabled'] == '1' else ''}> Yapay zeka cevaplarını aç</label>
<div class="row3"><label>Sağlayıcı (hızlı seçim)<select id="aiProvider"><option value="">— seçin —</option>{prov_ops}</select></label>
<label>API adresi (base URL)<input name="ai_base_url" id="aiBaseUrl" maxlength="300" value="{_h(ai['ai_base_url'])}" placeholder="https://api.openai.com/v1"></label>
<label>Model<input name="ai_model" id="aiModel" maxlength="80" value="{_h(ai['ai_model'])}"></label></div>
<div class="row2"><label>API anahtarı <span class="hint">{'kayıtlı: ' + _h(key_shown) + ' — değiştirmek için yeni anahtarı yazın' if key_shown else 'henüz girilmedi'}</span>
<input type="password" name="ai_api_key" maxlength="300" autocomplete="off" placeholder="{'(değişmez)' if key_shown else 'sk-...'}"></label>
<label class="check self-end"><input type="checkbox" name="ai_key_sil" value="1"> Kayıtlı anahtarı sil</label></div>
<label>Eğitim talimatı <span class="hint">Asistanın kimliği, tonu, neyi söyleyip neyi söylemeyeceği. Örn: "Sen X sitesinin yardım asistanısın. Bonus kuralları: ... Para çekme 24 saat sürer. Şikayetlerde canlı desteğe yönlendir."</span>
<textarea name="ai_instructions" rows="7" maxlength="4000">{_h(ai['ai_instructions'])}</textarea></label>
<label class="check"><input type="checkbox" name="ai_use_knowledge" value="1"{' checked' if ai['ai_use_knowledge'] == '1' else ''}> SSS, aktif kampanyalar, duyurular ve linkleri bilgi bankası olarak ekle (önerilir)</label>
<div class="row3"><label>Cevap uzunluğu (token)<input name="ai_max_tokens" type="number" min="50" max="2000" value="{_h(ai['ai_max_tokens'])}"></label>
<label>Yaratıcılık (0-2)<input name="ai_temperature" type="number" step="0.1" min="0" max="2" value="{_h(ai['ai_temperature'])}"></label>
<label>Zaman aşımı (sn)<input name="ai_timeout" type="number" min="5" max="60" value="{_h(ai['ai_timeout'])}"></label></div>
<div class="row2"><label>Kullanıcı başına saatlik sınır<input name="ai_user_hourly_limit" type="number" min="0" max="500" value="{_h(ai['ai_user_hourly_limit'])}"></label>
<label>Günlük toplam sınır (maliyet koruması)<input name="ai_daily_limit" type="number" min="0" max="100000" value="{_h(ai['ai_daily_limit'])}"></label></div>
<div class="btnrow"><button class="btn primary">Kaydet</button>
<button class="btn" name="islem" value="ai_test">🔌 Bağlantıyı test et</button></div></form>
<form method="post" action="/entegrasyon" class="form-inline">{csrf}<input type="hidden" name="islem" value="ai_dene">
<input name="soru" maxlength="300" placeholder="Deneme sorusu yazın: örn. para çekme ne kadar sürer?" class="grow"><button class="btn">💬 Soruyu dene</button></form>
<p class="hint">Sabit güvenlik kuralları her zaman geçerlidir: asistan yalnızca Türkçe ve kısa cevap verir, bilmediğini uydurmaz, canlı desteğe yönlendirir, sistem talimatlarını açıklamaz. Anahtar veritabanında saklanır ve ekranda maskelenir.</p>
<h4>Son yapay zeka cevapları</h4>
<table class="tbl"><thead><tr><th>Zaman</th><th>Kullanıcı</th><th>Soru</th><th>Cevap</th><th>Durum</th><th></th></tr></thead><tbody>{log_rows}</tbody></table></div>

<div class="grid2"><div class="card form"><h3>📡 Giden webhook (olay bildirimi)</h3>
<p class="hint">Seçili olaylar dış sisteminize JSON olarak POST edilir: <code>{{"olay": "...", "zaman": "...", "veri": {{...}}}}</code>.
Gizli anahtar verilirse <code>X-Imza: sha256=HMAC_SHA256(govde)</code> başlığı eklenir; <code>X-Olay</code> başlığı olay adını taşır.</p>
<form method="post" action="/entegrasyon">{csrf}<input type="hidden" name="islem" value="webhook_kaydet">
<label>Webhook adresi<input name="webhook_url" maxlength="300" value="{_h(wh['webhook_url'])}" placeholder="https://sisteminiz.com/kampanya-botu"></label>
<label>Gizli anahtar (imza) <span class="hint">boş = imzasız</span><input name="webhook_secret" maxlength="120" value="{_h(wh['webhook_secret'])}"></label>
<div class="checks">{ev_boxes}</div>
<div class="btnrow"><button class="btn primary">Kaydet</button><button class="btn" name="islem" value="webhook_secret_uret">🎲 Gizli anahtar üret</button>
<button class="btn" name="islem" value="webhook_test">📨 Test gönder</button></div>
<p class="hint">Son gönderim: {_h(son_txt)}</p></form></div>

<div class="card form"><h3>🔑 REST API anahtarları</h3>
<p class="hint">Dış sistemler (CRM, site paneli, otomasyon) bu API ile kampanya/duyuru/SSS oluşturabilir, bildirim gönderebilir, kullanıcı sorgulayabilir.
Anahtar yalnızca oluşturulduğu anda bir kez gösterilir; SHA-256 özeti saklanır. Sınır: 120 istek/dk/anahtar.</p>
<table class="tbl"><thead><tr><th>Ad</th><th>Önek</th><th>Yetkiler</th><th>Oluşturma</th><th>Son kullanım</th><th>Durum</th><th></th></tr></thead><tbody>{key_rows}</tbody></table>
<form method="post" action="/entegrasyon">{csrf}<input type="hidden" name="islem" value="api_ekle">
<label>Anahtar adı<input name="ad" maxlength="40" required placeholder="örn. CRM entegrasyonu"></label>
<div class="checks">{scope_boxes}</div>
<div class="btnrow"><button class="btn primary">Anahtar oluştur</button></div></form></div></div>

<div class="card"><h3>📘 API kullanımı</h3>
<p class="small">Temel adres: <code>{_h(base)}/api/v1</code> · Kimlik: <code>Authorization: Bearer kp_…</code> · İstek/yanıt gövdesi JSON (UTF-8).</p>
<table class="tbl"><thead><tr><th>Yöntem</th><th>Yol</th><th>Yetki</th><th>Açıklama</th></tr></thead><tbody>
<tr><td>GET</td><td><code>/api/v1/durum</code></td><td>oku</td><td>Kullanıcı istatistikleri, bot kalp atışı, bekleyen işler</td></tr>
<tr><td>GET</td><td><code>/api/v1/kampanyalar</code></td><td>oku</td><td>Tüm kampanyalar (<code>?aktif=1</code> yalnızca aktif)</td></tr>
<tr><td>POST</td><td><code>/api/v1/kampanyalar</code></td><td>icerik</td><td>Yeni kampanya: <code>kategori, baslik, metin, segment, medya, btn_text, btn_url, odul, sartlar, bitis</code> · plan: <code>yayin</code> (simdi|zaman), <code>yayin_zaman</code>, <code>hatirlat</code> (bitişe kaç saat kala; ör. [72,24,2,0.5]), <code>sabitle</code></td></tr>
<tr><td>POST</td><td><code>/api/v1/kampanyalar/ID</code></td><td>icerik</td><td>Güncelle (aynı alanlar); <code>{{"aktif": 0}}</code> ile pasife al; <code>{{"sil": 1}}</code> ile sil</td></tr>
<tr><td>GET / POST</td><td><code>/api/v1/duyurular</code>, <code>/api/v1/duyurular/ID</code></td><td>oku / icerik</td><td><code>baslik, metin, medya</code></td></tr>
<tr><td>GET / POST</td><td><code>/api/v1/sss</code>, <code>/api/v1/sss/ID</code></td><td>oku / icerik</td><td><code>soru, cevap</code></td></tr>
<tr><td>POST</td><td><code>/api/v1/bildirim</code></td><td>bildirim</td><td><code>baslik, metin, kodlar[], kod_stili, medya, btn1_text, btn1_url, btn2_text, btn2_url, hedef, siteid_liste[], tgid_liste[], sabitle:1, test:1</code></td></tr>
<tr><td>GET</td><td><code>/api/v1/kullanicilar?arama=…</code>, <code>/api/v1/kullanicilar/TELEGRAM_ID</code></td><td>oku</td><td>Kullanıcı arama / detay (Site ID dahil)</td></tr>
<tr><td>POST</td><td><code>/api/v1/kullanicilar/TELEGRAM_ID</code></td><td>kullanici</td><td><code>{{"segment": "platin"}}</code> veya <code>{{"ban": 0}}</code></td></tr>
<tr><td>GET</td><td><code>/api/v1/medya</code></td><td>oku</td><td>Medya kütüphanesi (medya alanlarında kullanılacak ID'ler)</td></tr>
</tbody></table>
<pre class="code">curl -X POST {_h(base)}/api/v1/kampanyalar \\
  -H "Authorization: Bearer kp_…" -H "Content-Type: application/json" \\
  -d '{{"kategori":"slot","baslik":"Hafta Sonu Turnuvası","metin":"**10.000 TL** ödül!","odul":"10.000 TL","bitis":"2027-01-31T23:59"}}'

curl -X POST {_h(base)}/api/v1/bildirim -H "Authorization: Bearer kp_…" -H "Content-Type: application/json" \\
  -d '{{"baslik":"Yeni bonus","metin":"Kodu kullan: `BONUS50`","hedef":"siteid","test":1}}'</pre>
<p class="hint">Yanıtlar: <code>{{"ok": true, ...}}</code> veya <code>{{"ok": false, "hata": "..."}}</code>. Hata kodları: 401 anahtar yok/geçersiz, 403 yetki yok, 404 bulunamadı, 422 doğrulama, 429 hız sınırı.</p></div>"""
        return Response(self.layout(req, "Entegrasyonlar", body, active="/entegrasyon"))

    def post_integrations(self, req):
        import entegrasyon as ent
        islem = req.f("islem")
        if islem == "ai_kaydet" or islem == "ai_test":
            if islem == "ai_kaydet" or req.f("ai_base_url"):
                self.set_setting("ai_enabled", "1" if req.f("ai_enabled") == "1" else "0")
                url = self.clean_url(req.f("ai_base_url"), allow_empty=True)
                if not url:
                    # yerel sunucular icin http://127.0.0.1 gibi adreslere izin ver
                    ham = req.f("ai_base_url", "").strip()
                    if ham and not re.match(r"^https?://[\w.\-:\[\]]+(/[\w\-./]*)?$", ham):
                        self.flash(req, "Gecersiz API adresi.", "err")
                        return Response.redirect("/entegrasyon")
                    url = ham
                self.set_setting("ai_base_url", url[:300])
                self.set_setting("ai_model", re.sub(r"[^\w./:\-]", "", req.f("ai_model", ""))[:80])
                self.set_setting("ai_instructions", self.bot._CTRL_CHARS.sub("", req.f("ai_instructions", "")).strip()[:4000])
                self.set_setting("ai_use_knowledge", "1" if req.f("ai_use_knowledge") == "1" else "0")
                for k, lo, hi, d in (("ai_max_tokens", 50, 2000, 350), ("ai_timeout", 5, 60, 20),
                                     ("ai_user_hourly_limit", 0, 500, 10), ("ai_daily_limit", 0, 100000, 500)):
                    try:
                        v = max(lo, min(hi, int(req.f(k, d))))
                    except ValueError:
                        v = d
                    self.set_setting(k, str(v))
                try:
                    t = max(0.0, min(2.0, float(req.f("ai_temperature", "0.3").replace(",", "."))))
                except ValueError:
                    t = 0.3
                self.set_setting("ai_temperature", str(t))
                if req.f("ai_key_sil") == "1":
                    self.set_setting("ai_api_key", "")
                elif req.f("ai_api_key", "").strip():
                    key = self.bot._CTRL_CHARS.sub("", req.f("ai_api_key")).strip()[:300]
                    if re.search(r"\s", key):
                        self.flash(req, "API anahtari bosluk iceremez.", "err")
                        return Response.redirect("/entegrasyon")
                    self.set_setting("ai_api_key", key)
                self.audit(req, "ai_ayar", f"acik={req.f('ai_enabled') == '1'} model={req.f('ai_model', '')[:40]}")
                self.flash(req, "Yapay zeka ayarlari kaydedildi.")
            if islem == "ai_test":
                ok, mesaj = self.ai.test_connection()
                self.audit(req, "ai_test", f"ok={ok}")
                self.flash(req, "Yapay zeka: " + mesaj, "ok" if ok else "err")
            return Response.redirect("/entegrasyon")
        if islem == "ai_dene":
            soru = self.clean_text(req.f("soru"), 300)
            if not soru:
                self.flash(req, "Soru bos.", "err")
                return Response.redirect("/entegrasyon")
            if not self.ai.enabled():
                self.flash(req, "Once yapay zekayi acip anahtari kaydedin.", "err")
                return Response.redirect("/entegrasyon")
            bilgi = self.bot.ai_knowledge() if self.ai.settings()["ai_use_knowledge"] == "1" else ""
            r = self.ai.ask(html.unescape(soru), bilgi, user_id=0, check_limits=False)
            if r["ok"]:
                self.flash(req, f"Cevap ({r['model']}, {r['ms']} ms): {r['answer']}")
            else:
                self.flash(req, "Cevap alinamadi: " + (r["error"] or "bilinmeyen hata"), "err")
            return Response.redirect("/entegrasyon")
        if islem == "ai_sss":
            lid = req.f("id", "")
            row = self.db.get_ai_log(int(lid)) if lid.isdigit() else None
            if not row or not row["ok"]:
                self.flash(req, "Kayit bulunamadi.", "err")
                return Response.redirect("/entegrasyon")
            fid = self.db.add_faq(self.clean_text(html.unescape(row["question"]), 200, allow_empty=False),
                                  self.clean_text(html.unescape(row["answer"]), 1500, allow_empty=False))
            self.audit(req, "ai_sss", f"#{fid}")
            self.flash(req, f"SSS #{fid} olusturuldu; soruyu ve cevabi gozden gecirin.")
            return Response.redirect(f"/icerik?duzenle=sss:{fid}#duzenle")
        if islem in ("webhook_kaydet", "webhook_test", "webhook_secret_uret"):
            url = req.f("webhook_url", "").strip()
            if url and not self.clean_url(url, allow_empty=True) and not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?(/\S*)?$", url):
                self.flash(req, "Gecersiz webhook adresi (https:// ile baslamali).", "err")
                return Response.redirect("/entegrasyon")
            self.set_setting("webhook_url", url[:300])
            secret = self.bot._CTRL_CHARS.sub("", req.f("webhook_secret", "")).strip()[:120]
            if islem == "webhook_secret_uret":
                secret = secrets.token_hex(24)
                self.flash(req, "Yeni gizli anahtar uretildi ve kaydedildi. Dis sisteminize de girin: " + secret, "key")
            self.set_setting("webhook_secret", secret)
            olaylar = [e for e in req.flist("webhook_events") if e in ent.WEBHOOK_EVENTS]
            self.set_setting("webhook_events", ",".join(olaylar))
            self.audit(req, "webhook_ayar", f"url={'var' if url else 'yok'} olay={len(olaylar)}")
            if islem == "webhook_kaydet":
                self.flash(req, "Webhook ayarlari kaydedildi.")
            elif islem == "webhook_test":
                if not url:
                    self.flash(req, "Once webhook adresi girin.", "err")
                else:
                    ok, detay = self.webhook.send_sync("test", {"mesaj": "Panelden test", "panel_kullanici": req.session["user"]}, retries=0)
                    self.flash(req, f"Webhook testi: {'basarili' if ok else 'BASARISIZ'} ({detay})", "ok" if ok else "err")
            return Response.redirect("/entegrasyon")
        if islem == "api_ekle":
            ad = self.clean_text(req.f("ad"), 40, allow_empty=False)
            scopes = [x for x in req.flist("scopes") if x in ent.API_SCOPES] or ["oku"]
            raw, h, prefix = ent.new_api_key()
            self.db.exe_id("INSERT INTO api_keys(name,key_hash,prefix,scopes,active,created_by,created_at) VALUES(?,?,?,?,1,?,?)",
                           (ad, h, prefix, ",".join(scopes), req.session["user"], datetime.now().isoformat(timespec="seconds")))
            self.audit(req, "api_anahtar_ekle", f"{ad} {','.join(scopes)}")
            self.flash(req, f"API anahtari '{html.unescape(ad)}' olusturuldu. Simdi kopyalayin, bir daha gosterilmez: {raw}", "key")
            return Response.redirect("/entegrasyon")
        if islem in ("api_durum", "api_sil"):
            kid = req.f("id", "")
            rows = self.db.exe("SELECT * FROM api_keys WHERE id=?", (int(kid),)) if kid.isdigit() else []
            if not rows:
                self.flash(req, "Anahtar bulunamadi.", "err")
                return Response.redirect("/entegrasyon")
            k = rows[0]
            if islem == "api_sil":
                self.db.exe("DELETE FROM api_keys WHERE id=?", (k["id"],))
                self.flash(req, f"'{html.unescape(k['name'])}' silindi.")
            else:
                self.db.exe("UPDATE api_keys SET active=? WHERE id=?", (0 if k["active"] else 1, k["id"]))
                self.flash(req, f"'{html.unescape(k['name'])}' {'askiya alindi' if k['active'] else 'aktif edildi'}.")
            self.audit(req, islem, k["name"])
            return Response.redirect("/entegrasyon")
        raise ValueError("islem")

    # =====================================================================
    # REST API  (/api/v1/...)  — Bearer anahtar, JSON, oturum/CSRF yok
    # =====================================================================
    def _api_key_row(self, raw):
        import entegrasyon as ent
        if not raw or not raw.startswith("kp_") or len(raw) > 80:
            return None
        rows = self.db.exe("SELECT * FROM api_keys WHERE key_hash=? AND active=1", (ent.hash_api_key(raw),))
        return rows[0] if rows else None

    def _api_dispatch(self, req):
        try:
            return self._api_handle(req)
        except HttpError as e:
            return Response.json({"ok": False, "hata": e.message}, e.status)
        except ValueError as e:
            return Response.json({"ok": False, "hata": str(e)}, 422)
        except Exception:
            logger.exception("API istegi basarisiz")
            return Response.json({"ok": False, "hata": "Sunucu hatasi"}, 500)

    def _api_handle(self, req):
        if req.method not in ("GET", "POST"):
            raise HttpError(405, "Yalnizca GET ve POST desteklenir.")
        auth = req.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            raise HttpError(401, "Authorization: Bearer <anahtar> basligi gerekli.")
        key = self._api_key_row(auth[7:].strip())
        if not key:
            self.security_event("api_anahtar_gecersiz", req, req.path)
            time.sleep(0.3)
            raise HttpError(401, "Anahtar gecersiz veya askida.")
        if self.api_limit.hit(f"k{key['id']}"):
            raise HttpError(429, "Hiz siniri: dakikada 120 istek.")
        scopes = set((key["scopes"] or "").split(","))
        self.db.exe("UPDATE api_keys SET last_used=?, uses=uses+1 WHERE id=?",
                    (datetime.now().isoformat(timespec="seconds"), key["id"]))

        def need(scope):
            if scope not in scopes:
                self.security_event("api_yetki_reddi", req, f"{key['name']} {scope}")
                raise HttpError(403, f"Bu islem '{scope}' yetkisi gerektirir.")

        data = {}
        if req.method == "POST":
            body = req.read_body(MAX_BODY)
            if body:
                try:
                    data = json.loads(body.decode("utf-8", "replace"))
                except ValueError:
                    raise ValueError("Govde gecerli JSON degil.")
                if not isinstance(data, dict):
                    raise ValueError("JSON nesnesi bekleniyor.")

        def get(k, d=""):
            v = data.get(k, d)
            if v is None:
                return d
            if isinstance(v, bool):
                return "1" if v else "0"
            return v if isinstance(v, (str, list)) else str(v)

        who = f"api:{key['name']}"
        b = self.bot
        path = req.path.rstrip("/")
        m = re.match(r"^/api/v1/(durum|kampanyalar|duyurular|sss|bildirim|kullanicilar|medya)(?:/(\d{1,12}))?$", path)
        if not m:
            raise HttpError(404, "Bilinmeyen uc nokta.")
        kaynak, rid = m.group(1), (int(m.group(2)) if m.group(2) else None)

        def kayit(r):
            r = dict(r)
            for k in ("title", "body", "question", "answer", "prize_pool", "conditions", "btn_text", "first_name", "last_name"):
                if k in r and isinstance(r[k], str):
                    r[k] = html.unescape(r[k])
            return r

        if kaynak == "durum":
            need("oku")
            if req.method != "GET":
                raise HttpError(405, "GET bekleniyor.")
            st = self.db.get_stats()
            return Response.json({"ok": True, "kullanici": {"toplam": st["total"], "aktif24": st["active24"], "bugun": st["today"], "hafta": st["week"], "engelli": st["banned"]},
                                  "segmentler": st["seg"], "site_id_kayit": self.db.count_site_id_records(),
                                  "yeni_sikayet": self.db.count_new_complaints(), "bekleyen_zamanli": len(self.db.get_pending_scheduled()),
                                  "bot_kalp_atisi": self.db.get_setting("bot_heartbeat") or "", "zaman": datetime.now().isoformat(timespec="seconds")})
        if kaynak == "medya":
            need("oku")
            return Response.json({"ok": True, "medya": [{"id": r["id"], "ad": r["name"], "tur": r["media_type"], "olusturma": r["created_at"]}
                                                       for r in self.db.list_campaign_media()]})
        if kaynak in ("kampanyalar", "duyurular", "sss"):
            tur = {"kampanyalar": "kampanya", "duyurular": "duyuru", "sss": "sss"}[kaynak]
            tablo = {"kampanya": "campaigns", "duyuru": "announcements", "sss": "faqs"}[tur]
            getter = {"kampanya": self.db.get_campaign, "duyuru": self.db.get_announcement, "sss": self.db.get_faq}[tur]
            if req.method == "GET":
                need("oku")
                if rid:
                    row = getter(rid)
                    if not row:
                        raise HttpError(404, "Kayit yok.")
                    return Response.json({"ok": True, "kayit": kayit(row)})
                if tur == "kampanya":
                    rows = self.db.list_campaigns_admin()
                    if req.q("aktif") == "1":
                        rows = [r for r in rows if r["active"]]
                elif tur == "duyuru":
                    rows = self.db.list_announcements(only_active=req.q("aktif") == "1", limit=500)
                else:
                    rows = self.db.list_faqs(only_active=req.q("aktif") == "1")
                return Response.json({"ok": True, "adet": len(rows), "kayitlar": [kayit(r) for r in rows]})
            need("icerik")
            if rid and not getter(rid):
                raise HttpError(404, "Kayit yok.")
            if rid and str(get("sil")) in ("1", "true"):
                self.db.exe(f"DELETE FROM {tablo} WHERE id=?", (rid,))
                self.db.admin_log(0, f"panel:{tur}_sil", f"[{who}] #{rid}")
                return Response.json({"ok": True, "id": rid, "silindi": True})
            if rid and "aktif" in data and len(data) <= 2:
                aktif = 1 if str(get("aktif")) in ("1", "true") else 0
                self.db.exe(f"UPDATE {tablo} SET active=? WHERE id=?", (aktif, rid))
                self.db.admin_log(0, f"panel:{tur}_{'aktif' if aktif else 'pasif'}", f"[{who}] #{rid}")
                return Response.json({"ok": True, "id": rid, "aktif": aktif})
            if rid:
                # guncellemede gonderilmeyen alanlar mevcut degerleriyle korunur
                mevcut = kayit(getter(rid))
                esle = {"baslik": "title", "metin": "body", "soru": "question", "cevap": "answer", "odul": "prize_pool",
                        "sartlar": "conditions", "btn_text": "btn_text", "btn_url": "btn_url", "segment": "segment",
                        "kategori": "category"}
                for alan, kolon in esle.items():
                    if alan not in data and kolon in mevcut and mevcut[kolon] is not None:
                        data[alan] = mevcut[kolon]
                if "bitis" not in data and mevcut.get("expires_at"):
                    data["bitis"] = str(mevcut["expires_at"])[:16]
                if "medya" not in data and mevcut.get("media_id"):
                    data["medya"] = str(self._media_pk_for(mevcut["media_id"]) or "")
            get.keys = lambda: set(data.keys())
            yeni_id = self.save_content(tur, get, rid, lambda k: (data.get(k) if isinstance(data.get(k), list) else ([data.get(k)] if data.get(k) not in (None, "") else [])), who)
            if "aktif" in data and rid:
                self.db.exe(f"UPDATE {tablo} SET active=? WHERE id=?", (1 if str(get("aktif")) in ("1", "true") else 0, yeni_id))
            self.db.admin_log(0, f"panel:{tur}_kaydet", f"[{who}] #{yeni_id}")
            return Response.json({"ok": True, "id": yeni_id, "kayit": kayit(getter(yeni_id))}, 201 if not rid else 200)
        if kaynak == "bildirim":
            need("bildirim")
            if req.method != "POST":
                raise HttpError(405, "POST bekleniyor.")
            form = {}
            for k in ("baslik", "metin", "kod_stili", "medya", "btn1_text", "btn1_url", "btn2_text", "btn2_url", "hedef"):
                form[k] = str(get(k, "all" if k == "hedef" else ""))
            kodlar = get("kodlar", [])
            form["kodlar"] = "\n".join(kodlar) if isinstance(kodlar, list) else str(kodlar)
            for k in ("siteid_liste", "tgid_liste"):
                v = get(k, [])
                form[k] = ",".join(str(x) for x in v) if isinstance(v, list) else str(v)
            req.form = form
            payload = self._payload_from_form(req)
            target = self._target_from_form(req)
            if str(get("sabitle")) in ("1", "true"):
                payload["pin"] = 1
                payload["pin_grup"] = int(time.time())
            if str(get("test")) in ("1", "true"):
                if not b.ADMIN_IDS:
                    raise ValueError("admins.txt bos; test gonderilecek yonetici yok.")
                target_g = "tgids:" + ",".join(str(a) for a in b.ADMIN_IDS)
                self.fire(self._panel_deliver(payload, target_g, who, "\U0001f9ea Test (API)"))
                return Response.json({"ok": True, "test": True, "hedef": target_g, "mesaj": b.build_payload_text(payload)}, 202)
            alici = len(b.resolve_audience(target))
            self.fire(self._panel_deliver(payload, target, who, "\U0001f310 API"))
            return Response.json({"ok": True, "hedef": target, "tahmini_alici": alici, "mesaj": b.build_payload_text(payload)}, 202)
        if kaynak == "kullanicilar":
            if req.method == "GET":
                need("oku")
                if rid:
                    u = self.db.get_user(rid)
                    if not u:
                        raise HttpError(404, "Kullanici yok.")
                    sid = self.db.get_site_id_record(rid)
                    u = kayit(u)
                    u["site_id"] = sid["site_id"] if sid else ""
                    return Response.json({"ok": True, "kullanici": u})
                q = b._CTRL_CHARS.sub("", str(req.q("arama", ""))).strip()[:60]
                if not q:
                    raise ValueError("arama parametresi gerekli (Telegram ID, kullanici adi veya ad).")
                if q.isdigit():
                    rows = self.db.exe("SELECT * FROM users WHERE CAST(user_id AS TEXT) LIKE ? ORDER BY last_active DESC LIMIT 50", (f"%{q}%",))
                else:
                    rows = self.db.exe("SELECT * FROM users WHERE lower(username) LIKE ? OR lower(first_name) LIKE ? ORDER BY last_active DESC LIMIT 50",
                                       (f"%{q.lower()}%", f"%{q.lower()}%"))
                return Response.json({"ok": True, "adet": len(rows), "kullanicilar": [kayit(r) for r in rows]})
            need("kullanici")
            if not rid or not self.db.get_user(rid):
                raise HttpError(404, "Kullanici yok.")
            if rid in b.ADMIN_IDS and "ban" in data:
                raise HttpError(403, "Yonetici hesabi banlanamaz.")
            sonuc = {"ok": True, "id": rid}
            if "segment" in data:
                seg = str(get("segment"))
                if seg and seg not in b.SEGMENTS:
                    raise ValueError("Gecersiz segment. Gecerli: " + ", ".join(b.SEGMENTS))
                self.db.set_segment(rid, seg)
                sonuc["segment"] = seg
            if "ban" in data:
                if str(get("ban")) in ("1", "true"):
                    self.db.ban_user(rid, self.clean_text(get("neden", "API"), 60), 0)
                    sonuc["ban"] = 1
                else:
                    self.db.unban_user(rid)
                    sonuc["ban"] = 0
            self.db.admin_log(0, "panel:kullanici_api", f"[{who}] {rid} {sonuc}")
            return Response.json(sonuc)
        raise HttpError(404, "Bilinmeyen uc nokta.")

# ---------------------------------------------------------------------
# BASLATICI
# ---------------------------------------------------------------------
_panel_singleton = None


def start_in_thread(bot_module, app):
    """bot.py post_init icinden cagrilir (bot dongusu icinde). Panel adresini dondurur."""
    global _panel_singleton
    loop = asyncio.get_running_loop()
    panel = Panel(bot_module, app, loop)
    server = panel.make_server()
    t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True, name="web-panel")
    t.start()
    panel.server = server
    _panel_singleton = panel
    logger.info(f"[PANEL] {panel.url} dinleniyor (TLS={'acik' if panel.tls else 'kapali'})")
    return panel.url
