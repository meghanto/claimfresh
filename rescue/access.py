"""Access controls for optional hosted ClaimFresh deployments."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

COOKIE = "claimfresh_session"
SESSION_SECONDS = 12 * 60 * 60
PUBLIC_ASSET_PREFIXES = ("/design/",)


def _loopback(host):
    return host in ("127.0.0.1", "::1", "localhost")


def validate_deployment(host, settings):
    settings.check()
    if not _loopback(host):
        if not settings.ready:
            raise ValueError("A non-loopback ClaimFresh server requires complete CF_AUTH_* settings")
        parsed = urlsplit(settings.public_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("A non-loopback ClaimFresh server requires an HTTPS CF_PUBLIC_URL")


def _reply(handler, status, body, headers=()):
    handler.send_response(status)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    for key, value in headers:
        handler.send_header(key, value)
    handler.end_headers()
    handler.wfile.write(body.encode())


def _login_page(failed=False):
    message = "<p role=\"alert\">Sign-in failed.</p>" if failed else ""
    return ("<!doctype html><title>ClaimFresh staff sign-in</title>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            "<style>body{background:#f5f5ee;color:#163d34;font:16px system-ui;margin:0;padding:8vh 5vw}"
            "main{margin:auto;max-width:21rem;background:white;border:1px solid #cbd6d2;padding:2rem;border-radius:12px}"
            "h1{margin:0}input,button{display:block;font:inherit;padding:.7rem;width:100%;box-sizing:border-box;"
            "border:1px solid #8ca69d;border-radius:6px;margin:.4rem 0 1rem}button{background:#165545;color:white;"
            "cursor:pointer}p[role=alert]{color:#943a20}</style>"
            "<main><h1>ClaimFresh</h1><p>Staff sign-in</p>" + message +
            "<form method=\"post\" action=\"/login\"><label>User <input name=\"username\" autocomplete=\"username\"></label>"
            "<label>Password <input type=\"password\" name=\"password\" autocomplete=\"current-password\"></label>"
            "<button>Sign in</button></form></main>")


def _redirect(handler, location, headers=()):
    handler.send_response(303)
    handler.send_header("Location", location)
    handler.send_header("Cache-Control", "no-store")
    for key, value in headers:
        handler.send_header(key, value)
    handler.end_headers()


def _form(handler):
    from urllib.parse import parse_qs
    length = int(handler.headers.get("Content-Length") or 0)
    if not 0 < length <= 4000:
        return {}
    raw = handler.rfile.read(length).decode("utf-8", "replace")
    return {key: value[0] for key, value in parse_qs(raw, keep_blank_values=True).items()}


def gate(handler, settings=None):
    """Return True when a hosted request has been fully handled."""
    settings = Settings.from_env() if settings is None else settings
    settings.check()
    path = urlsplit(handler.path).path
    method = handler.command
    if not settings.enabled:
        handler.csrf = ""
        return False
    secure = urlsplit(settings.public_url).scheme == "https"
    if path == "/login":
        if method == "GET":
            _reply(handler, 200, _login_page())
            return True
        if method == "POST":
            values = _form(handler)
            result = login(settings, values.get("username", ""), values.get("password", ""))
            if not result:
                _reply(handler, 401, _login_page(True))
            else:
                session, _csrf = result
                _redirect(handler, "/", (("Set-Cookie", cookie_header(session, secure=secure)),))
            return True
        _reply(handler, 405, "Method not allowed")
        return True
    if path == "/logout":
        session = verify(settings, cookie_value(handler.headers.get("Cookie")))
        if method != "POST" or not csrf_ok(session, handler.headers.get("X-ClaimFresh-CSRF", "")):
            handler.send({"error": "Sign in and retry logout."}, 403)
        else:
            _redirect(handler, "/login", (("Set-Cookie", expired_cookie(secure=secure)),))
        return True
    if path == "/partner" or path.startswith("/api/offer/") or path.startswith(PUBLIC_ASSET_PREFIXES):
        handler.csrf = ""
        return False
    session = verify(settings, cookie_value(handler.headers.get("Cookie")))
    if not session:
        if method == "GET" and not path.startswith("/api/"):
            _redirect(handler, "/login")
        else:
            handler.send({"error": "Sign in required."}, 401)
        return True
    handler.csrf = session["csrf"]
    if method not in ("GET", "HEAD", "OPTIONS") and not csrf_ok(session, handler.headers.get("X-ClaimFresh-CSRF", "")):
        handler.send({"error": "Refresh the page and retry."}, 403)
        return True
    return False


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


@dataclass(frozen=True)
class Settings:
    user: str
    password: str
    secret: str
    public_url: str

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls(env.get("CF_AUTH_USER", ""), env.get("CF_AUTH_PASSWORD", ""),
                   env.get("CF_AUTH_SECRET", ""), env.get("CF_PUBLIC_URL", ""))

    @property
    def enabled(self):
        return bool(self.user or self.password or self.secret)

    @property
    def ready(self):
        return bool(self.user and self.password and len(self.secret) >= 32)

    def check(self):
        if self.enabled and not self.ready:
            raise ValueError("Hosted access needs CF_AUTH_USER, CF_AUTH_PASSWORD and a CF_AUTH_SECRET of at least 32 characters")


def issue(settings: Settings, now=None) -> tuple[str, str]:
    settings.check()
    if not settings.ready:
        raise ValueError("Hosted access is not configured")
    now = int(time.time() if now is None else now)
    payload = {"exp": now + SESSION_SECONDS, "nonce": _b64(secrets.token_bytes(18)),
               "csrf": _b64(secrets.token_bytes(24))}
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    signature = _b64(hmac.new(settings.secret.encode(), body.encode(), hashlib.sha256).digest())
    return body + "." + signature, payload["csrf"]


def verify(settings: Settings, cookie_value: str, now=None):
    """Return a session dictionary, or None for absent, expired or forged input."""
    if not settings.ready or not isinstance(cookie_value, str):
        return None
    try:
        body, signature = cookie_value.split(".", 1)
        expected = _b64(hmac.new(settings.secret.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return None
        payload = json.loads(_unb64(body))
        if not isinstance(payload, dict) or int(payload["exp"]) <= int(time.time() if now is None else now):
            return None
        if not isinstance(payload.get("csrf"), str) or not isinstance(payload.get("nonce"), str):
            return None
        return payload
    except (ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def cookie_value(header: str | None, name=COOKIE) -> str:
    for bit in (header or "").split(";"):
        key, sep, value = bit.strip().partition("=")
        if sep and key == name:
            return value
    return ""


def cookie_header(value: str, *, secure: bool) -> str:
    flags = f"{COOKIE}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_SECONDS}"
    return flags + ("; Secure" if secure else "")


def expired_cookie(*, secure: bool) -> str:
    flags = f"{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
    return flags + ("; Secure" if secure else "")


def login(settings: Settings, username: str, password: str, now=None):
    settings.check()
    if not settings.ready:
        return None
    if not (hmac.compare_digest(str(username).encode(), settings.user.encode()) and
            hmac.compare_digest(str(password).encode(), settings.password.encode())):
        return None
    return issue(settings, now)


def csrf_ok(session, supplied) -> bool:
    return bool(session and isinstance(supplied, str) and
                hmac.compare_digest(session.get("csrf", ""), supplied))


def public_partner_url(settings: Settings, request_base: str, token: str) -> str:
    """Build a public partner link without putting staff credentials in it."""
    base = settings.public_url.strip() or request_base.rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("CF_PUBLIC_URL must be an absolute http(s) URL without credentials")
    return base.rstrip("/") + "/partner?t=" + quote(token, safe="")
