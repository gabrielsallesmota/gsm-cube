"""Cubo das IAs — servidor (Vercel / FastAPI).

Rotas principais:
  /c/{id}?k=codigo   o QR que aparece no cubo ao ligar: ativa o cubo para a pessoa
  /painel            painel: Wi-Fi, IAs (Claude/GPT), telas, aparência
  /api/d/*           o cubo consulta o que mostrar
  /api/ingest        o computador da pessoa manda o que as IAs estão fazendo
  /admin             quem presenteou: lista de cubos e pessoas
"""
import hashlib
import os
import secrets
import time

from fastapi import FastAPI, Form, Request
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse, PlainTextResponse,
                               RedirectResponse, Response)

from cubo_srv import logic as L
from cubo_srv import render as R
from cubo_srv.pages import page
from cubo_srv.store import store

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")
HERE = os.path.dirname(os.path.abspath(__file__))
COOKIE, ADMIN_COOKIE = "cubo", "cubo_admin"

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def host(request: Request):
    if PUBLIC_URL:
        return PUBLIC_URL
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{proto}://{request.headers.get('host') or request.url.netloc}"


def me(request):
    return L.user_by_token(request.cookies.get(COOKIE))


def login(user, to="/painel"):
    r = RedirectResponse(to, status_code=303)
    r.set_cookie(COOKIE, user["token"], max_age=3 * 365 * 86400, httponly=True, samesite="lax",
                 secure=not os.environ.get("LOCAL_DB"))
    return r


def jpeg(data):
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


# ======================================================== entrada pelo QR
@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return RedirectResponse("/painel") if me(request) else page("home.html")


@app.post("/entrar")
def entrar(did: str = Form(""), pin: str = Form("")):
    did = did.strip().upper()
    d = L.get_dev(did)
    u = L.get_user(d.get("uid")) if d else None
    if u and secrets.compare_digest(u["pin"], pin.strip()):
        return login(u)
    return page("home.html", error=True)


@app.get("/c/{did}", response_class=HTMLResponse)
def cube_qr(did: str, request: Request, k: str = ""):
    did = did.upper()
    d = L.get_dev(did)
    u = me(request)
    if d and d.get("uid"):
        if u and u["uid"] == d["uid"]:
            return RedirectResponse("/painel")
        return page("pin.html", did=did, error=False)
    if not k or (d and d.get("code") and d["code"] != k):
        return page("msg.html", title="QR inválido", text="Escaneie o QR code que aparece na tela do cubo.")
    return page("claim.html", did=did, code=k, me=u)


@app.post("/c/{did}/ativar")
def cube_claim(did: str, request: Request, code: str = Form(""), name: str = Form("")):
    did = did.upper()
    u = me(request) or L.new_user(name.strip())
    if not L.claim_device(did, code, u):
        return page("msg.html", title="Não deu para ativar", text="Este cubo já tem dono ou o QR mudou. "
                                                                   "Escaneie de novo o QR da tela do cubo.")
    return login(u, "/painel?novo=1")


@app.post("/c/{did}/pin")
def cube_pin(did: str, pin: str = Form("")):
    d = L.get_dev(did.upper())
    u = L.get_user(d.get("uid")) if d else None
    if u and secrets.compare_digest(u["pin"], pin.strip()):
        return login(u)
    return page("pin.html", did=did.upper(), error=True)


@app.get("/sair")
def sair():
    r = RedirectResponse("/", status_code=303)
    r.delete_cookie(COOKIE)
    return r


# ======================================================== painel
@app.get("/painel", response_class=HTMLResponse)
def painel(request: Request, novo: int = 0, salvo: str = ""):
    u = me(request)
    if not u:
        return RedirectResponse("/")
    b = host(request)
    st = L.settings(u)
    devs = [d for d in (L.get_dev(x) for x in u["devices"]) if d]
    status = panel_status(u)
    return page("painel.html", u=u, st=st, devs=devs, base=b, novo=novo, salvo=salvo, s=status,
                themes=list(R.THEMES), mascots=list(R.MASCOTS), ais=L.AIS, screens=L.SCREEN_CHOICES,
                cmd_unix=f"curl -fsSL {b}/i/{u['token']} | sh", cmd_win=f"irm {b}/w/{u['token']} | iex",
                now=time.time())


def panel_status(u):
    uid = u["uid"]
    t = time.time()
    devs = [d for d in (L.get_dev(x) for x in u["devices"]) if d]
    online = any(t - (d.get("seen") or 0) < 300 for d in devs)
    seen = {}
    for key, raw in store().hgetall(f"ses:{uid}").items():
        src = key.split(":", 1)[0]
        at = (L.jload(raw, {}) or {}).get("at", 0)
        seen[src] = max(seen.get(src, 0), at)
    for src, raw in store().hgetall(f"lim:{uid}").items():
        seen[src] = max(seen.get(src, 0), (L.jload(raw, {}) or {}).get("at", 0))
    agents = [dict(L.jload(v, {}), id=k) for k, v in store().hgetall(f"ag:{uid}").items()]
    return {"online": online, "wifi": any(d.get("kh") for d in devs), "seen": seen, "agents": agents,
            "installed": {a: any((ag.get("ais") or {}).get(a) for ag in agents) for a in L.AIS}}


@app.get("/painel/status.json")
def painel_status(request: Request):
    u = me(request)
    if not u:
        return JSONResponse({}, status_code=401)
    s = panel_status(u)
    t = time.time()
    return {"online": s["online"], "seen": {k: int(t - v) for k, v in s["seen"].items()},
            "installed": s["installed"]}


@app.post("/painel/ias")
async def painel_ias(request: Request):
    u = me(request)
    if not u:
        return RedirectResponse("/", status_code=303)
    f = await request.form()
    u["settings"] = dict(L.settings(u), ais=[a for a in L.AIS if f.get(f"ai_{a}") == "on"] or ["claude"])
    L.save_user(u)
    return RedirectResponse("/painel?salvo=ias#ias", status_code=303)


@app.post("/painel/telas")
async def painel_telas(request: Request):
    u = me(request)
    if not u:
        return RedirectResponse("/", status_code=303)
    f = await request.form()
    st = L.settings(u)
    st["screens"] = [s for s in L.SCREEN_CHOICES if f.get(f"sc_{s}") == "on"] or ["robo"]
    st["alert"] = f.get("alert") == "on"
    st["done"] = f.get("done") == "on"
    st["rotate_seconds"] = max(5, min(120, int(f.get("rotate_seconds") or 15)))
    u["settings"] = st
    L.save_user(u)
    return RedirectResponse("/painel?salvo=telas#telas", status_code=303)


@app.post("/painel/visual")
async def painel_visual(request: Request):
    u = me(request)
    if not u:
        return RedirectResponse("/", status_code=303)
    f = await request.form()
    st = L.settings(u)
    st["label"] = (f.get("label") or "").strip()[:14] or "cubo"
    st["theme"] = f.get("theme") if f.get("theme") in R.THEMES else "grafite"
    st["mascot"] = f.get("mascot") if f.get("mascot") in R.MASCOTS else "branco"
    custom = f.get("custom_colors") == "on"
    st["color_five"] = f.get("color_five", "") if custom else ""
    st["color_week"] = f.get("color_week", "") if custom else ""
    st["brightness"] = max(5, min(100, int(f.get("brightness") or 70)))
    st["show_cost"] = f.get("show_cost") == "on"
    u["settings"] = st
    L.save_user(u)
    return RedirectResponse("/painel?salvo=visual#visual", status_code=303)


@app.post("/painel/cubo/{did}")
async def painel_cubo(did: str, request: Request):
    u = me(request)
    if not u or did not in u["devices"]:
        return RedirectResponse("/", status_code=303)
    f = await request.form()
    d = L.get_dev(did)
    if d and f.get("action") == "wifi":
        d["cmd"] = "wifi"
        L.save_dev(d)
    return RedirectResponse("/painel?salvo=cubo#cubo", status_code=303)


@app.get("/painel/tela/{name}.jpg")
def painel_tela(name: str, request: Request):
    u = me(request)
    if not u:
        return Response(status_code=401)
    data = L.preview_jpeg(u, name, host(request))
    return jpeg(data) if data else Response(status_code=404)


@app.get("/painel/demo/{name}.jpg")
def painel_demo(name: str, request: Request):
    u = me(request)
    st = L.settings(u) if u else dict(L.DEFAULT_SETTINGS)
    data = L.demo_jpeg(name, st)
    if not data:
        return Response(status_code=404)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=60"})


# ======================================================== instalação no computador
@app.get("/i/{token}", response_class=PlainTextResponse)
def install_sh(token: str, request: Request):
    u = L.user_by_token(token)
    if not u:
        return PlainTextResponse("echo 'Link inválido'; exit 1\n", status_code=404)
    return PlainTextResponse(page("install.sh", raw=True, base=host(request), token=token,
                                  ais=",".join(L.settings(u)["ais"])))


@app.get("/w/{token}", response_class=PlainTextResponse)
def install_ps1(token: str, request: Request):
    u = L.user_by_token(token)
    if not u:
        return PlainTextResponse("Write-Host 'Link inválido'\n", status_code=404)
    return PlainTextResponse(page("install.ps1", raw=True, base=host(request), token=token,
                                  ais=",".join(L.settings(u)["ais"])))


@app.get("/agent.py", response_class=PlainTextResponse)
def agent_py():
    return PlainTextResponse(open(os.path.join(HERE, "cubo_srv", "static", "agent.py"), encoding="utf-8").read())


@app.post("/api/ingest")
async def api_ingest(request: Request):
    auth = request.headers.get("authorization", "")
    u = L.user_by_token(auth[7:] if auth.lower().startswith("bearer ") else None)
    if not u:
        return JSONResponse({"error": "token"}, status_code=401)
    body = await request.json()
    events = body.get("events") if isinstance(body, dict) else None
    L.ingest(u, events if isinstance(events, list) else [body])
    return {"ok": True}


@app.get("/api/bridge/screens")
def api_bridge_screens(request: Request, have: str = ""):
    """Ponte: o computador busca as telas e envia ao cubo de fábrica pelo Wi-Fi local."""
    auth = request.headers.get("authorization", "")
    u = L.user_by_token(auth[7:] if auth.lower().startswith("bearer ") else None)
    if not u:
        return JSONResponse({"error": "token"}, status_code=401)
    return JSONResponse(L.bridge_screens(u, host(request), set(filter(None, have.split(",")))),
                        headers={"Cache-Control": "no-store"})


# ======================================================== API do cubo
def parse_lines(text):
    out = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


@app.post("/api/d/register", response_class=PlainTextResponse)
async def api_register(request: Request):
    f = parse_lines((await request.body()).decode("utf-8", "ignore"))
    did, key, code = f.get("id", "").upper()[:12], f.get("key", ""), f.get("code", "").upper()[:8]
    if not did or len(key) < 16 or not code:
        return PlainTextResponse("err=bad\n", status_code=400)
    res = L.register_device(did, key, code, f.get("model", "ultra")[:10], f.get("fw", "")[:12])
    return PlainTextResponse(f"r={res}\n", status_code=200 if res == "ok" else 409)


@app.get("/api/d/m", response_class=PlainTextResponse)
def api_manifest(request: Request):
    did = request.headers.get("x-id", "").upper()
    hint = request.headers.get("x-uid", "")
    extra = (f"ver:{hint}", f"man:{hint}") if hint else ()
    d, pre = L.auth_device(did, request.headers.get("x-key"), extra)
    if not d:
        return PlainTextResponse("st=r\n", status_code=404)  # cubo precisa se registrar de novo
    fw = request.headers.get("x-fw")
    cmd = L.touch_device(d, request.headers.get("x-rssi"), fw)
    lines = L.device_manifest(d, host(request), tuple(pre) if hint and hint == d.get("uid") else None)
    latest = L.fw_latest(d.get("model") or "ultra")
    if latest and fw and latest != fw:
        lines.append(f"fw={latest}")
    if cmd:
        lines.append(f"cmd={cmd}")
    lines.append("end=1")
    return PlainTextResponse("\n".join(lines) + "\n")


@app.get("/api/d/s")
def api_screen(request: Request, n: str = "", h: str = ""):
    d, _ = L.auth_device(request.headers.get("x-id", "").upper(), request.headers.get("x-key"))
    if not d or not d.get("uid"):
        return Response(status_code=404)
    data, real = L.screen_jpeg(d, n, h, host(request))
    if not data:
        return Response(status_code=404)
    return Response(data, media_type="image/jpeg", headers={"X-H": real, "Cache-Control": "no-store"})


@app.get("/fw/{model}.bin")
def firmware(model: str):
    path = os.path.join(HERE, "cubo_srv", "fw", f"{model}.bin")
    if model not in ("ultra",) or not os.path.exists(path):
        return Response(status_code=404)
    return FileResponse(path, media_type="application/octet-stream")


# ======================================================== admin (quem presenteou)
def is_admin(request):
    return bool(ADMIN_PASSWORD) and secrets.compare_digest(
        request.cookies.get(ADMIN_COOKIE, ""), hashlib.sha256(ADMIN_PASSWORD.encode()).hexdigest())


@app.get("/admin", response_class=HTMLResponse)
def admin(request: Request):
    if not ADMIN_PASSWORD:
        return page("msg.html", title="Admin desligado", text="Defina ADMIN_PASSWORD nas variáveis da Vercel.")
    if not is_admin(request):
        return page("admin_login.html")
    devs = sorted((d for d in (L.get_dev(x) for x in store().smembers("devs")) if d),
                  key=lambda d: d.get("created", 0))
    users = {uid: L.get_user(uid) for uid in store().smembers("users")}
    return page("admin.html", devs=devs, users=users, now=time.time(), fw=L.fw_latest(), base=host(request))


@app.post("/admin/pessoa")
async def admin_pessoa(request: Request):
    if not is_admin(request):
        return RedirectResponse("/admin", status_code=303)
    f = await request.form()
    L.new_user(str(f.get("name") or "").strip())
    return RedirectResponse("/admin", status_code=303)


@app.get("/p/{token}")
def person_link(token: str):
    """Link de acesso entregue pela pessoa que presenteou: abre o painel já logado."""
    u = L.user_by_token(token)
    if not u:
        return page("msg.html", title="Link inválido", text="Peça um novo link a quem te presenteou.")
    return login(u, "/painel?novo=1")


@app.post("/admin/login")
def admin_login(password: str = Form("")):
    r = RedirectResponse("/admin", status_code=303)
    if ADMIN_PASSWORD and secrets.compare_digest(password, ADMIN_PASSWORD):
        r.set_cookie(ADMIN_COOKIE, hashlib.sha256(ADMIN_PASSWORD.encode()).hexdigest(), httponly=True,
                     samesite="lax", max_age=30 * 86400)
    return r


@app.post("/admin/cubo/{did}")
async def admin_cubo(did: str, request: Request):
    if not is_admin(request):
        return RedirectResponse("/admin", status_code=303)
    f = await request.form()
    d = L.get_dev(did)
    if d:
        if f.get("action") in ("liberar", "presente"):
            u = L.get_user(d.get("uid"))
            if u and did in u["devices"]:
                u["devices"].remove(did)
                L.save_user(u)
            d.update(uid=None, release=True)
            if f.get("action") == "presente":
                d["cmd"] = "wifi"  # o cubo esquece o Wi-Fi e volta à tela inicial com o QR
        elif f.get("action") == "wifi":
            d["cmd"] = "wifi"
        L.save_dev(d)
    return RedirectResponse("/admin", status_code=303)
