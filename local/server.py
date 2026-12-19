"""Servidor local mínimo (só biblioteca padrão).

Escuta apenas em 127.0.0.1: recebe os eventos dos ganchos do Claude Code/Codex e entrega as telas
desenhadas para a ponte que as envia ao cubo. Todas as rotas exigem o token pessoal (Bearer).
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from cubo_srv import logic as L
from cubo_srv import render as R

HOST = "127.0.0.1"
LOCK = threading.Lock()  # o armazenamento local é simples: uma operação por vez

SETTING_RULES = {
    "label": lambda v: str(v).strip()[:14] or "cubo",
    "theme": lambda v: v if v in R.THEMES else None,
    "mascot": lambda v: v if v in R.MASCOTS else None,
    "rotate_seconds": lambda v: max(5, min(120, int(v))),
    "brightness": lambda v: max(5, min(100, int(v))),
    "done_flash_seconds": lambda v: max(5, min(300, int(v))),
    "show_cost": lambda v: bool(v),
    "alert": lambda v: bool(v),
    "done": lambda v: bool(v),
    "screens": lambda v: [s for s in v if s in L.SCREEN_CHOICES] or None,
    "ais": lambda v: [a for a in v if a in L.AIS] or None,
    "color_five": lambda v: v if v == "" or (isinstance(v, str) and len(v) == 7 and v[0] == "#") else None,
    "color_week": lambda v: v if v == "" or (isinstance(v, str) and len(v) == 7 and v[0] == "#") else None,
}


def apply_settings(user, changes):
    """Valida e grava ajustes. Devolve (ajustes_atuais, erros)."""
    st = L.settings(user)
    errors = {}
    for k, v in (changes or {}).items():
        rule = SETTING_RULES.get(k)
        if not rule:
            errors[k] = "ajuste desconhecido"
            continue
        try:
            val = rule(v)
        except (TypeError, ValueError):
            val = None
        if val is None:
            errors[k] = "valor inválido"
        else:
            st[k] = val
    user["settings"] = st
    L.save_user(user)
    return st, errors


def make_server(port):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, *args):
            pass

        def _send(self, code, obj):
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _user(self):
            auth = self.headers.get("Authorization", "")
            return L.user_by_token(auth[7:] if auth.lower().startswith("bearer ") else None)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/health":
                return self._send(200, {"ok": True})
            with LOCK:
                user = self._user()
                if not user:
                    return self._send(401, {"error": "token"})
                if url.path == "/api/bridge/screens":
                    have = set(filter(None, (parse_qs(url.query).get("have") or [""])[0].split(",")))
                    return self._send(200, L.bridge_screens(user, "", have))
                if url.path == "/api/settings":
                    return self._send(200, L.settings(user))
            self._send(404, {"error": "não existe"})

        def do_POST(self):
            url = urlparse(self.path)
            try:
                size = min(int(self.headers.get("Content-Length") or 0), 1_000_000)
                body = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                return self._send(400, {"error": "json"})
            with LOCK:
                user = self._user()
                if not user:
                    return self._send(401, {"error": "token"})
                if url.path == "/api/ingest":
                    events = body.get("events") if isinstance(body, dict) else None
                    L.ingest(user, events if isinstance(events, list) else [body])
                    return self._send(200, {"ok": True})
                if url.path == "/api/settings" and isinstance(body, dict):
                    st, errors = apply_settings(user, body)
                    return self._send(200 if not errors else 400, {"settings": st, "errors": errors})
            self._send(404, {"error": "não existe"})

    return ThreadingHTTPServer((HOST, port), Handler)
