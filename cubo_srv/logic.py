"""Regras: contas, cubos, sessões das IAs, limites, telas e o 'manifesto' que o cubo consulta."""
import base64
import hashlib
import json
import os
import secrets
import time

from . import render as R
from .store import jget, jload, jset, store

DEFAULT_TZ = int(os.environ.get("DEFAULT_TZ_OFFSET", str(-3 * 3600)))
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
AIS = {"claude": "Claude", "codex": "GPT"}
SCREEN_CHOICES = {  # telas que a pessoa pode escolher, na ordem padrão
    "robo": "Robô + limites",
    "sessoes": "Sessões abertas",
    "limites": "Limites grandes (uma por IA)",
    "relogio": "Relógio",
}
DEFAULT_SETTINGS = {
    "label": "cubo", "theme": "grafite", "mascot": "branco", "color_five": "", "color_week": "",
    "ais": ["claude", "codex"], "screens": ["robo", "sessoes", "limites", "relogio"],
    "alert": True, "done": True, "rotate_seconds": 15, "brightness": 70, "show_cost": True,
    "done_flash_seconds": 45, "tz": DEFAULT_TZ,
}
STALE = 20 * 60          # rodando/precisa sem notícia há 20 min -> ociosa
HIDE = 6 * 3600          # some da lista depois de 6 h parada
FORGET = 3 * 86400       # apaga depois de 3 dias
FW_DIR = os.path.join(os.path.dirname(__file__), "fw")


def h(s):
    return hashlib.sha256(s.encode()).hexdigest()


def now():
    return time.time()


# ======================================================== contas
def new_user(name):
    uid = secrets.token_hex(5)
    token = secrets.token_urlsafe(24)
    u = {"uid": uid, "name": name[:40] or "Sem nome", "token": token, "pin": f"{secrets.randbelow(10**6):06d}",
         "created": now(), "settings": dict(DEFAULT_SETTINGS), "devices": []}
    jset(f"u:{uid}", u)
    store().set(f"tok:{token}", uid)
    store().sadd("users", uid)
    return u


def get_user(uid):
    return jget(f"u:{uid}") if uid else None


def save_user(u):
    jset(f"u:{u['uid']}", u)
    bump(u["uid"])


def user_by_token(token):
    uid = store().get(f"tok:{token}") if token else None
    return get_user(uid) if uid else None


def settings(u):
    st = dict(DEFAULT_SETTINGS)
    st.update((u or {}).get("settings") or {})
    return st


def bump(uid):
    store().incr(f"ver:{uid}")


# ======================================================== cubos
def get_dev(did):
    return jget(f"dev:{did}") if did else None


def save_dev(d):
    jset(f"dev:{d['id']}", d)


def register_device(did, key, code, model, fw):
    """Chamado pelo cubo ao entrar na internet. Devolve 'ok' ou 'taken'."""
    d = get_dev(did)
    kh = h(key)
    if d and d.get("kh") and d["kh"] != kh and d.get("uid") and not d.get("release"):
        return "taken"
    if d and d.get("uid") and not d.get("kh") and d.get("code") != code:
        d = None  # alguém "reservou" o ID com outro código: ignora a reserva
    if not d or (d.get("kh") and d["kh"] != kh):
        d = {"id": did, "created": now(), "uid": None}
        store().sadd("devs", did)
    d.update(kh=kh, code=code, model=model, fw=fw, seen=now(), release=False)
    save_dev(d)
    if d.get("uid"):
        bump(d["uid"])
    return "ok"


def claim_device(did, code, user):
    d = get_dev(did) or {"id": did, "created": now(), "uid": None, "code": code, "kh": None}
    if d.get("code") and d["code"] != code:
        return False
    if d.get("uid") and d["uid"] != user["uid"]:
        return False
    d["uid"] = user["uid"]
    d["claimed"] = now()
    save_dev(d)
    store().sadd("devs", did)
    if did not in user["devices"]:
        user["devices"].append(did)
        save_user(user)
    return True


def auth_device(did, key, extra_keys=()):
    vals = store().mget(f"dev:{did}", *extra_keys)
    d = jload(vals[0])
    if not d or not d.get("kh") or d["kh"] != h(key or ""):
        return None, vals[1:]
    return d, vals[1:]


def fw_latest(model="ultra"):
    try:
        ver = open(os.path.join(FW_DIR, "VERSION")).read().strip()
        return ver if os.path.exists(os.path.join(FW_DIR, f"{model}.bin")) else None
    except OSError:
        return None


# ======================================================== dados das IAs (vindos do agente no PC)
def ingest(user, events):
    uid = user["uid"]
    st = user.get("settings") or {}
    for e in events[:20]:
        kind = e.get("kind")
        src = e.get("source") if e.get("source") in AIS else "claude"
        if kind == "session":
            key = f"{src}:{str(e.get('sid') or 'x')[:60]}"
            if e.get("end"):
                store().hdel(f"ses:{uid}", key)
                continue
            rec = {k: e.get(k) for k in ("name", "status", "detail", "reason", "tool", "since")}
            rec.update(source=src, at=now())
            rec["name"] = str(rec.get("name") or "sessão")[:40]
            # privacidade: guarda só o tipo da ação ("Bash"), mesmo que um agente antigo mande "Bash · comando"
            rec["detail"] = str(rec.get("detail") or "").split(" · ")[0][:30]
            store().hset(f"ses:{uid}", key, json.dumps(rec, ensure_ascii=False))
        elif kind == "limits":
            rec = {"five": e.get("five"), "week": e.get("week"), "at": now()}
            store().hset(f"lim:{uid}", src, json.dumps(rec))
        elif kind == "cost":
            store().hset(f"cost:{uid}", f"{str(e.get('agent'))[:16]}:{e.get('date')}", float(e.get("value") or 0))
        elif kind == "hello":
            info = {k: e.get(k) for k in ("hostname", "os", "ver", "ais")}
            info["seen"] = now()
            store().hset(f"ag:{uid}", str(e.get("agent"))[:16], json.dumps(info))
            if isinstance(e.get("tz"), int) and e["tz"] != st.get("tz"):
                user.setdefault("settings", {})["tz"] = e["tz"]
                jset(f"u:{uid}", user)
    bump(uid)


# ======================================================== modelo -> telas
def local_day(ts, tz):
    return time.strftime("%Y-%m-%d", time.gmtime(ts + tz))


def build_model(user, host=""):
    uid = user["uid"]
    st = settings(user)
    t = now()
    tz = int(st.get("tz", DEFAULT_TZ))
    exp = [t + 3600]
    enabled = [a for a in st["ais"] if a in AIS] or list(AIS)

    ais = []
    for src, raw in store().hgetall(f"lim:{uid}").items():
        rec = jload(raw, {})
        if src not in enabled:
            continue
        for k in ("five", "week"):
            w = rec.get(k)
            if isinstance(w, dict) and w.get("resets_at"):
                if t > w["resets_at"]:
                    rec[k] = {"pct": 0.0, "resets_at": None}
                else:
                    exp.append(w["resets_at"])
        if rec.get("five") or rec.get("week"):
            ais.append({"key": src, "name": AIS[src], "five": rec.get("five"), "week": rec.get("week")})
    ais.sort(key=lambda a: enabled.index(a["key"]))

    sessions = []
    for key, raw in store().hgetall(f"ses:{uid}").items():
        s = jload(raw, {})
        at = s.get("at", 0)
        if t - at > FORGET:
            store().hdel(f"ses:{uid}", key)
            continue
        if s.get("source") not in enabled or t - at > HIDE:
            continue
        exp.append(at + HIDE)
        vs = s.get("status", "idle")
        if vs in ("running", "needs"):
            if t - at > STALE:
                vs = "idle"
            else:
                exp.append(at + STALE)
        if vs == "done":
            end = (s.get("since") or at) + st["done_flash_seconds"]
            if t > end:
                vs = "idle"
            else:
                exp.append(end)
        s["vs"] = vs
        s["view"] = {
            "idle": "ociosa", "done": "terminou",
            "needs": R.REASONS.get(s.get("reason"), "esperando você") + (f" · {s['tool']}" if s.get("tool") else ""),
        }.get(vs, s.get("detail") or "rodando")
        sessions.append(s)
    order = {"needs": 0, "running": 1, "done": 2, "idle": 3}
    sessions.sort(key=lambda s: (order.get(s["vs"], 9), -s.get("at", 0)))

    day = local_day(t, tz)
    cost = sum(float(v) for k, v in store().hgetall(f"cost:{uid}").items() if k.endswith(day))
    midnight = t - ((t + tz) % 86400) + 86400
    exp.append(midnight)

    sts = {s["vs"] for s in sessions}
    mood = ("alert" if "needs" in sts else "working" if "running" in sts
            else "happy" if "done" in sts else "normal" if sessions else "sleep")
    recent = any(t - s.get("at", 0) < 900 for s in sessions)
    if recent:
        exp.append(max(s.get("at", 0) for s in sessions) + 900)
    return {"now": t, "tz": tz, "ais": ais, "sessions": sessions, "today_cost": cost, "day": day,
            "show_cost": st["show_cost"], "label": st["label"], "mood": mood, "enabled": enabled,
            "user_name": user.get("name"), "host": host, "exp": min(exp), "recent": recent}


def _cost_key(m):
    """O gasto do dia só entra na tela do robô quando não há limites (contas sem plano com limite 5h/semana)."""
    return None if m["ais"] or not m.get("show_cost") else round(m["today_cost"], 2)


def screen_specs(user, m):
    """Lista (nome, função, dados que mudam a tela) das telas em rodízio + a tela prioritária."""
    st = settings(user)
    look = {k: st.get(k) for k in ("theme", "mascot", "color_five", "color_week", "label", "show_cost")}
    look.update(tz=m["tz"], v=R.RENDER_VERSION, en=m["enabled"])
    ses_key = [(s["name"], s["vs"], s["view"], int(s.get("since") or 0), s.get("source")) for s in m["sessions"][:3]]
    counts = [s["vs"] for s in m["sessions"]]
    specs = []
    has_data = bool(m["ais"] or m["sessions"])
    for name in st["screens"]:
        if name == "robo" and has_data:
            specs.append(("robo", lambda: R.screen_robo(m), [m["ais"], m["mood"], _cost_key(m)]))
        elif name == "sessoes" and m["sessions"]:
            specs.append(("sessoes", lambda: R.screen_sessoes(m), [ses_key, counts, m["ais"]]))
        elif name == "limites":
            for ai in m["ais"]:
                specs.append((f"limites_{ai['key']}", (lambda a=ai: R.screen_limites(m, a)), [ai]))
        elif name == "relogio":
            specs.append(("relogio", lambda: R.screen_relogio(m), [m["day"], m["ais"], m["mood"]]))
    if not has_data:
        specs.insert(0, ("boasvindas", lambda: R.screen_boasvindas(m), [m["user_name"], m["host"]]))
    if not specs:
        specs.append(("robo", lambda: R.screen_robo(m), [m["ais"], m["mood"]]))

    pri = None
    needs = [s for s in m["sessions"] if s["vs"] == "needs"]
    done = [s for s in m["sessions"] if s["vs"] == "done"]
    running = any(s["vs"] == "running" for s in m["sessions"])
    if needs and st["alert"]:
        s = min(needs, key=lambda x: x.get("since") or 0)
        pri = ("alerta", lambda: R.screen_alerta(m, s), [s.get("name"), s.get("reason"), s.get("detail"),
                                                           s.get("since"), counts, s.get("source")])
    elif done and not running and st["done"]:
        s = max(done, key=lambda x: x.get("since") or 0)
        pri = ("pronto", lambda: R.screen_pronto(m, s), [m["ais"], s.get("name"), s.get("since"),
                                                           round(m["today_cost"], 2)])

    def finish(spec):
        name, fn, data = spec
        digest = hashlib.sha1(json.dumps([name, look, data], sort_keys=True, default=str).encode()).hexdigest()[:12]
        return {"n": name, "h": digest, "fn": fn}

    return [finish(s) for s in specs], (finish(pri) if pri else None)


def render_spec(user, spec):
    st = settings(user)
    img, clk = R.render(spec["fn"], st, int(st.get("tz", DEFAULT_TZ)))
    return img, clk


# ======================================================== manifesto do cubo
def clock_str(clk):
    if not clk:
        return "-"
    return f"{int(clk['x'])}:{int(clk['y'])}:{clk['size']}:{clk['fg']}:{clk['bg']}:{clk['align']}"


def build_manifest(user, ver, host):
    m = build_model(user, host)
    specs, pri = screen_specs(user, m)
    st = settings(user)
    items = []
    for sp in ([pri] if pri else []) + specs:
        # o relógio depende só do tema; calcula desenhando (barato) para saber posição/cores
        key = f"clk:{sp['n']}:{st.get('theme')}:{st.get('mascot')}:{len(m['ais'])}"
        clk = _clock_cache.get(key)
        if clk is None:
            _, clk = render_spec(user, sp)
            _clock_cache[key] = clk
        items.append((sp, clk))
    active = any(s["vs"] in ("running", "needs") for s in m["sessions"]) or pri is not None
    hour = time.gmtime(m["now"] + m["tz"]).tm_hour
    poll = 6 if active else 15 if m["recent"] else (180 if hour < 7 else 45)
    man = {
        "ver": ver, "exp": m["exp"], "tz": m["tz"], "bri": int(st["brightness"]), "poll": poll,
        "rot": int(st["rotate_seconds"]),
        "pri": [items[0][0]["n"], items[0][0]["h"], clock_str(items[0][1])] if pri else None,
        "s": [[sp["n"], sp["h"], clock_str(clk)] for sp, clk in (items[1:] if pri else items)],
    }
    jset(f"man:{user['uid']}", man, ex=7 * 86400)
    return man


_clock_cache = {}


def device_manifest(dev, host, pre=None):
    """Resposta em linhas 'chave=valor' (fácil de ler no ESP8266). pre = (ver, man) já lidos."""
    unclaimed = ["st=u", f"url={host}/c/{dev['id']}?k={dev.get('code', '')}", "poll=8"]
    if not dev.get("uid"):
        return unclaimed
    uid = dev["uid"]
    if pre is None:
        pre = store().mget(f"ver:{uid}", f"man:{uid}")
    ver, man = str(pre[0] or "0"), jload(pre[1])
    if not man or str(man.get("ver")) != ver or now() > man.get("exp", 0):
        user = get_user(uid)
        if not user:
            return unclaimed
        man = build_manifest(user, ver, host)
    lines = ["st=c", f"uid={uid}", f"tz={man['tz']}", f"bri={man['bri']}", f"poll={man['poll']}",
             f"rot={man['rot']}"]
    if man.get("pri"):
        lines.append("pri=" + "|".join(man["pri"]))
    lines += ["s=" + "|".join(s) for s in man["s"]]
    return lines


def screen_jpeg(dev, name, want_hash, host):
    uid = dev["uid"]
    cached = store().get(f"jpg:{uid}:{want_hash}") if want_hash else None
    if cached:
        return base64.b64decode(cached), want_hash
    user = get_user(uid)
    m = build_model(user, host)
    specs, pri = screen_specs(user, m)
    for sp in ([pri] if pri else []) + specs:
        if sp["n"] == name:
            img, _ = render_spec(user, sp)
            data = R.to_jpeg(img)
            store().set(f"jpg:{uid}:{sp['h']}", base64.b64encode(data).decode(), ex=2 * 86400)
            return data, sp["h"]
    return None, None


def touch_device(dev, rssi=None, fw=None):
    """Atualiza 'visto por último' no máximo a cada 2 min (economiza comandos no Redis)."""
    changed = False
    if now() - dev.get("seen", 0) > 120:
        dev["seen"] = now()
        changed = True
    if fw and fw != dev.get("fw"):
        dev["fw"] = fw
        changed = True
    if rssi and changed:
        dev["rssi"] = rssi
    cmd = dev.pop("cmd", None)
    if cmd:
        changed = True
    if changed:
        save_dev(dev)
    return cmd


# ======================================================== painel
def preview_jpeg(user, name, host, with_clock=True):
    m = build_model(user, host)
    specs, pri = screen_specs(user, m)
    pick = None
    for sp in ([pri] if pri else []) + specs:
        if name in ("atual", sp["n"]):
            pick = sp
            break
    if not pick:
        return None
    st = settings(user)
    img, clk = render_spec(user, pick)
    if with_clock:
        with R.LOCK:
            R.TZ[0] = int(st.get("tz", DEFAULT_TZ))
            img = R.draw_clock_preview(img, clk, m["now"])
    return R.to_jpeg(img, 60000)


def bridge_screens(user, host, have=()):
    """Telas atuais para o modo 'ponte' (cubo de fábrica + upload de fotos pelo Wi-Fi).
    Devolve a tela prioritária (se houver) e as do rodízio. Só manda a imagem das que mudaram (have)."""
    m = build_model(user, host)
    specs, pri = screen_specs(user, m)
    st = settings(user)
    out = []
    tz = int(st.get("tz", DEFAULT_TZ))
    for sp in ([pri] if pri else []) + specs:
        # no cubo de fábrica ninguém desenha a hora por cima: na tela do relógio ela vai dentro da imagem
        # (o hash muda a cada minuto, então a imagem é reenviada a cada minuto)
        h = sp["h"] + (f"{int((m['now'] + tz) // 60) % 1440:04d}" if sp["n"] == "relogio" else "")
        item = {"n": sp["n"], "h": h, "pri": bool(pri and sp is pri), "img": None}
        if h not in have:
            img, clk = render_spec(user, sp)
            if sp["n"] == "relogio":
                with R.LOCK:
                    R.TZ[0] = tz
                    img = R.draw_clock_preview(img, clk, m["now"])
            item["img"] = base64.b64encode(R.to_jpeg(img, 40000)).decode()
        out.append(item)
    active = any(s["vs"] in ("running", "needs") for s in m["sessions"]) or pri is not None
    poll = 10 if active else 20 if m["recent"] else 60
    # acorda exatamente quando algo vai mudar sozinho (fim do "tudo pronto", sessão que fica ociosa, virada do dia…)
    poll = max(2, min(poll, int(m["exp"] - m["now"]) + 1))
    return {"screens": out, "rot": int(st["rotate_seconds"]), "poll": poll}


def demo_model(enabled):
    t = now()
    ais = [{"key": "claude", "name": "Claude", "five": {"pct": 31, "resets_at": t + 6400},
            "week": {"pct": 64, "resets_at": t + 3 * 86400}},
           {"key": "codex", "name": "GPT", "five": {"pct": 12, "resets_at": t + 9000},
            "week": {"pct": 40, "resets_at": t + 4 * 86400}}]
    ais = [a for a in ais if a["key"] in enabled] or ais[:1]
    ses = [{"name": "app-financeiro", "source": ais[0]["key"], "vs": "running", "view": "Edit · Header.tsx",
            "since": t - 700, "reason": None, "detail": "Edit · Header.tsx"},
           {"name": "api-pedidos", "source": ais[-1]["key"], "vs": "needs", "view": "Pediu permissão · Bash",
            "since": t - 50, "reason": "permission", "detail": "Bash · docker compose up", "tool": "Bash"},
           {"name": "site-novo", "source": ais[0]["key"], "vs": "idle", "view": "ociosa", "since": t - 3000}]
    return {"now": t, "tz": DEFAULT_TZ, "ais": ais, "sessions": ses, "today_cost": 12.4, "day": "",
            "show_cost": True, "label": "cubo", "mood": "working", "enabled": [a["key"] for a in ais],
            "user_name": "Ana", "host": "", "recent": True}


def demo_jpeg(name, st):
    m = demo_model(st.get("ais") or list(AIS))
    m["label"] = st.get("label") or "cubo"
    fns = {"robo": lambda: R.screen_robo(m), "sessoes": lambda: R.screen_sessoes(m),
           "limites": lambda: R.screen_limites(m, m["ais"][0]), "relogio": lambda: R.screen_relogio(m),
           "alerta": lambda: R.screen_alerta(m, m["sessions"][1]),
           "pronto": lambda: R.screen_pronto(m, dict(m["sessions"][0], since=m["now"] - 20))}
    if name not in fns:
        return None
    img, clk = R.render(fns[name], st, DEFAULT_TZ)
    with R.LOCK:
        R.TZ[0] = DEFAULT_TZ
        img = R.draw_clock_preview(img, clk, m["now"])
    return R.to_jpeg(img, 60000)
