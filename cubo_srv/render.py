"""Desenha as telas 240x240 do cubo (Pillow).

O relógio NÃO é desenhado aqui: cada tela devolve onde o cubo deve desenhar a hora por cima.
Assim a imagem só muda quando os dados mudam (e não a cada minuto), o que economiza
processamento na Vercel e gravações na memória do cubo.

Horários são absolutos ("reseta 13:20", "desde 14:02") pelo mesmo motivo.
"""
import io
import math
import os
import threading
import time

from PIL import Image, ImageDraw, ImageFont

W = H = 240
S = 2  # supersampling
FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")
RENDER_VERSION = "3"

BASE = {
    "bg": (27, 33, 43), "panel": (38, 46, 59), "panel2": (54, 65, 83),
    "text": (236, 240, 245), "dim": (140, 150, 166), "track": (60, 70, 86),
    "five": (226, 146, 214), "week": (243, 118, 132), "ok": (88, 214, 141),
    "warn": (246, 200, 72), "blue": (104, 178, 245), "red": (255, 92, 92),
    "head": (236, 239, 244), "visor": (32, 44, 68), "eye": (112, 196, 255),
    "claude": (240, 136, 92), "codex": (84, 204, 172),
}
THEMES = {
    "grafite": {},
    "meia-noite": {"bg": (10, 14, 30), "panel": (22, 28, 52), "panel2": (34, 44, 78),
                   "track": (44, 52, 84), "dim": (130, 140, 178)},
    "laranja": {"bg": (32, 25, 20), "panel": (52, 40, 31), "panel2": (74, 56, 42), "track": (78, 62, 50),
                "dim": (176, 150, 130), "five": (255, 156, 64), "week": (255, 104, 92), "blue": (255, 190, 120)},
    "terminal": {"bg": (6, 10, 8), "panel": (14, 26, 19), "panel2": (22, 42, 31), "track": (30, 52, 39),
                 "text": (196, 255, 206), "dim": (96, 160, 116), "five": (120, 255, 160), "week": (255, 204, 96),
                 "eye": (120, 255, 160), "visor": (8, 20, 12)},
    "claro": {"bg": (243, 244, 247), "panel": (226, 229, 236), "panel2": (210, 215, 226),
              "track": (205, 210, 221), "text": (26, 30, 38), "dim": (98, 106, 122), "head": (48, 54, 68),
              "visor": (20, 26, 38), "warn": (212, 150, 0), "ok": (30, 160, 90)},
}
MASCOTS = {"branco": None, "laranja": (255, 150, 60), "rosa": (236, 150, 210), "verde": (110, 220, 150),
           "azul": (110, 180, 255), "amarelo": (250, 205, 70)}
STATUS_COL = {"running": "ok", "needs": "warn", "done": "blue", "idle": "dim"}
WEEKDAYS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
WEEKDAYS_LONG = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
AI_SHORT = {"claude": "Claude", "codex": "GPT"}
REASONS = {"permission": "Pediu permissão", "question": "Tem uma pergunta"}

COL = dict(BASE)
TZ = [0]
LOCK = threading.Lock()
_fonts = {}


def font(size, bold=False):
    key = (size, bold)
    if key not in _fonts:
        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        _fonts[key] = ImageFont.truetype(os.path.join(FONT_DIR, name), size * S)
    return _fonts[key]


def lt(ts):
    return time.gmtime(ts + TZ[0])


def hm(ts):
    return time.strftime("%H:%M", lt(ts))


def hex_rgb(h):
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return None


def rgb_hex(c):
    return "%02X%02X%02X" % tuple(c)


def apply_theme(st):
    COL.clear()
    COL.update(BASE)
    COL.update(THEMES.get(st.get("theme"), {}))
    for key, field in (("five", "color_five"), ("week", "color_week")):
        rgb = hex_rgb(st.get(field) or "")
        if rgb:
            COL[key] = rgb
    head = MASCOTS.get(st.get("mascot"))
    if head:
        COL["head"] = head


# ---------- formatação ----------
def fmt_pct(p):
    return "--" if p is None else f"{round(p)}%"


def fmt_reset(ts, now):
    if not ts:
        return ""
    t = lt(ts)
    return hm(ts) if ts - now < 20 * 3600 else f"{WEEKDAYS[t.tm_wday]} {hm(ts)}"


def lim_color(pct, base):
    return "red" if pct is not None and pct >= 90 and base == "five" else base


def clock(x, y, size, fg="dim", bg="bg", align="c"):
    """Onde o cubo desenha a hora: tamanho 13 (pequeno) ou 56 (grande)."""
    return {"x": x, "y": y, "size": size, "fg": rgb_hex(COL[fg]), "bg": rgb_hex(COL[bg]), "align": align}


# ---------- canvas ----------
class Canvas:
    def __init__(self):
        self.im = Image.new("RGB", (W * S, H * S), COL["bg"])
        self.d = ImageDraw.Draw(self.im)

    def c(self, name):
        return COL.get(name, name) if isinstance(name, str) else name

    def rect(self, x0, y0, x1, y1, fill, r=0, outline=None, width=1):
        self.d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=r * S,
                                 fill=self.c(fill) if fill else None,
                                 outline=self.c(outline) if outline else None, width=int(width * S))

    def circle(self, cx, cy, r, fill):
        self.d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=self.c(fill))

    def line(self, pts, fill, width=1):
        self.d.line([(x * S, y * S) for x, y in pts], fill=self.c(fill), width=max(1, int(width * S)),
                    joint="curve")

    def tw(self, txt, size, bold=False):
        return self.d.textlength(txt, font=font(size, bold)) / S

    def fit(self, txt, size, bold, maxw):
        if maxw is None or self.tw(txt, size, bold) <= maxw:
            return txt
        while txt and self.tw(txt + "…", size, bold) > maxw:
            txt = txt[:-1]
        return txt.rstrip() + "…"

    def text(self, x, y, txt, size, color="text", bold=False, anchor="la", maxw=None):
        txt = self.fit(str(txt), size, bold, maxw)
        self.d.text((x * S, y * S), txt, font=font(size, bold), fill=self.c(color), anchor=anchor)

    def arc(self, cx, cy, r, width, pct, color, start=135, sweep=270):
        box = [(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S]
        self.d.arc(box, start, start + sweep, fill=COL["track"], width=int(width * S))
        if pct:
            end = start + sweep * max(0.0, min(1.0, pct / 100))
            self.d.arc(box, start, end, fill=self.c(color), width=int(width * S))
            for a in (start, end):
                rad = math.radians(a)
                rr = r - width / 2
                self.circle(cx + rr * math.cos(rad), cy + rr * math.sin(rad), width / 2, color)

    def bar(self, x, y, w, h, pct, color):
        self.rect(x, y, x + w, y + h, "track", r=h / 2)
        if pct:
            fw = max(h, w * max(0.0, min(1.0, pct / 100)))
            self.rect(x, y, x + fw, y + h, color, r=h / 2)

    def diamond(self, cx, cy, r, color):
        self.d.polygon([(cx * S, (cy - r) * S), ((cx + r) * S, cy * S),
                        (cx * S, (cy + r) * S), ((cx - r) * S, cy * S)], fill=self.c(color))

    def check(self, x, y, s, color):
        self.line([(x, y + s * .55), (x + s * .38, y + s * .9), (x + s, y + s * .1)], color, width=s * .2)

    def done(self):
        return self.im.resize((W, H), Image.LANCZOS)


# ---------- mascote ----------
def robot(c, cx, cy, size, mood="normal"):
    w, h = size, size * 0.74
    x0, y0 = cx - w / 2, cy - h / 2
    accent = "warn" if mood == "alert" else "week"
    c.line([(cx, y0), (cx, y0 - size * .2)], "head", width=size * .045)
    c.circle(cx, y0 - size * .22, size * .07, accent)
    for sx in (-1, 1):
        ex = cx + sx * (w / 2 + size * .04)
        c.rect(ex - size * .05, cy - h * .18, ex + size * .05, cy + h * .18, "blue", r=size * .03)
    c.rect(x0, y0, x0 + w, y0 + h, "head", r=h * .32)
    vx, vy = w * .12, h * .17
    c.rect(x0 + vx, y0 + vy, x0 + w - vx, y0 + h - vy, "visor", r=h * .22)
    ex, ey = w * .19, cy - h * .02
    ew, eh = size * .085, size * .13
    for sx in (-1, 1):
        x = cx + sx * ex
        if mood == "happy":
            c.d.arc([(x - ew) * S, (ey - eh * .6) * S, (x + ew) * S, (ey + eh * .9) * S],
                    200, 340, fill=COL["eye"], width=int(size * .05 * S))
        elif mood == "sleep":
            c.line([(x - ew, ey + eh * .2), (x + ew, ey + eh * .2)], "eye", width=size * .045)
        elif mood == "alert":
            c.circle(x, ey, ew * 1.25, "eye")
            c.circle(x, ey, ew * .5, "visor")
        else:
            dx = ew * .45 if mood == "working" else 0
            c.rect(x - ew / 1.4 + dx, ey - eh / 2, x + ew / 1.4 + dx, ey + eh / 2, "eye", r=ew * .6)
    if mood in ("normal", "happy", "working"):
        c.d.arc([(cx - size * .07) * S, (ey + eh * .25) * S, (cx + size * .07) * S, (ey + eh * .95) * S],
                20, 160, fill=COL["eye"], width=int(size * .03 * S))
    c.line([(cx - w * .7, y0 + h + size * .16), (cx + w * .7, y0 + h + size * .16)], "track", width=1.5)
    if mood == "alert":
        c.text(x0 + w + size * .14, y0 - size * .12, "!", int(size * .32), "warn", bold=True)
    if mood == "sleep":
        c.text(x0 + w + size * .05, y0 - size * .1, "z", int(size * .22), "dim", bold=True)


def robot_mini(c, cx, cy):
    c.line([(cx, cy - 7), (cx, cy - 11)], "head", 1.5)
    c.circle(cx, cy - 12, 2, "week")
    c.rect(cx - 9, cy - 7, cx + 9, cy + 7, "head", r=4)
    c.rect(cx - 6, cy - 4, cx + 6, cy + 4, "visor", r=2)
    c.circle(cx - 3, cy, 1.5, "eye")
    c.circle(cx + 3, cy, 1.5, "eye")


def ai_tag(c, x, y, key, size=10, anchor="l"):
    txt = AI_SHORT.get(key, key)
    w = c.tw(txt, size, True) + 8
    x0 = x - w if anchor == "r" else x
    c.rect(x0, y, x0 + w, y + size + 6, key, r=(size + 6) / 2)
    c.text(x0 + w / 2, y + (size + 6) / 2, txt, size, "bg", bold=True, anchor="mm")
    return w


def ai_panel(c, y, ai, now):
    c.rect(6, y, 234, y + 62, "panel", r=8)
    c.text(14, y + 5, ai["name"], 15, ai["key"], bold=True)
    five, week = ai.get("five") or {}, ai.get("week") or {}
    if five.get("resets_at"):
        c.text(226, y + 8, f"5h reseta {fmt_reset(five['resets_at'], now)}", 11, "dim", anchor="ra")
    for i, (lab, w, base) in enumerate((("5h", five, "five"), ("7d", week, "week"))):
        yy = y + 29 + i * 17
        c.text(14, yy - 2, lab, 12, "dim")
        c.bar(38, yy + 3, 140, 6, w.get("pct"), lim_color(w.get("pct"), base))
        c.text(226, yy - 3, fmt_pct(w.get("pct")), 14, "text", bold=True, anchor="ra")


# ---------- telas ----------
def screen_robo(m):
    c = Canvas()
    now = m["now"]
    ais = m.get("ais") or []
    if len(ais) >= 2:
        robot(c, 120, 60, 52, m.get("mood", "normal"))
        ai_panel(c, 104, ais[0], now)
        ai_panel(c, 172, ais[1], now)
        return c.done(), clock(120, 4, 13)
    robot(c, 120, 84, 78, m.get("mood", "normal"))
    if not ais and m.get("show_cost"):
        # sem dados de limite (ex.: conta paga por uso): mostra o gasto do dia no lugar dos "--"
        c.text(120, 160, "gasto hoje", 14, "dim", anchor="mm")
        c.text(120, 198, f"US$ {m.get('today_cost', 0):.2f}", 34, "text", bold=True, anchor="mm", maxw=220)
        return c.done(), clock(120, 4, 13)
    ai = ais[0] if ais else {}
    five, week = ai.get("five"), ai.get("week")
    if ai:
        c.text(120, 132, ai["name"], 12, ai["key"], bold=True, anchor="mm")
    for cx, lim, base, lab in ((66, five, "five", "5h"), (174, week, "week", "7d")):
        pct = lim and lim.get("pct")
        c.arc(cx, 178, 40, 9, pct, lim_color(pct, base))
        c.text(cx, 172, fmt_pct(pct), 21, "text", bold=True, anchor="mm")
        c.text(cx, 192, lab, 12, "dim", anchor="mm")
        if lim and lim.get("resets_at"):
            c.text(cx, 229, fmt_reset(lim["resets_at"], now), 12, "dim", anchor="mm")
    return c.done(), clock(120, 4, 13)


def screen_sessoes(m):
    c = Canvas()
    robot_mini(c, 16, 16)
    c.text(30, 7, m.get("label") or "cubo", 17, "text", bold=True, maxw=140)
    ais = m.get("ais") or []
    for i, ai in enumerate(ais[:2]):
        x = 10 + i * 116
        f5 = ai.get("five") or {}
        name = AI_SHORT.get(ai["key"], ai["name"])
        c.text(x, 31, name, 12, ai["key"], bold=True)
        bx = x + c.tw(name, 12, True) + 5
        c.text(x + 110, 32, fmt_pct(f5.get("pct")), 12, "text", bold=True, anchor="ra")
        c.bar(bx, 38, max(10, x + 106 - c.tw("100%", 12, True) - bx), 5, f5.get("pct"),
              lim_color(f5.get("pct"), "five"))
    y = 54
    for s in m["sessions"][:3]:
        col = STATUS_COL.get(s["vs"], "dim")
        c.rect(6, y, 234, y + 48, "panel", r=6)
        c.rect(6, y, 9, y + 48, col, r=1)
        c.diamond(19, y + 13, 4, col)
        since = hm(s.get("since", m["now"]))
        c.text(228, y + 7, since, 12, "dim", anchor="ra")
        tag_x = 222 - c.tw(since, 12)
        tw = ai_tag(c, tag_x, y + 6, s.get("source", "claude"), 9, anchor="r") if len(m["enabled"]) > 1 else 0
        c.text(28, y + 5, s["name"], 15, "text", bold=True, maxw=tag_x - tw - 34)
        c.text(18, y + 27, s.get("view", ""), 12, "dim", maxw=206)
        y += 53
    if not m["sessions"]:
        c.text(120, 120, "nenhuma sessão ativa", 14, "dim", anchor="mm")
    running = sum(1 for s in m["sessions"] if s["vs"] == "running")
    if running:
        c.diamond(14, 226, 4, "ok")
        c.text(24, 218, f"{running} RODANDO", 13, "ok", bold=True)
    elif m["sessions"]:
        c.text(10, 218, f"{len(m['sessions'])} ociosa(s)", 13, "dim", bold=True)
    return c.done(), clock(232, 7, 13, align="r")


def screen_limites(m, ai):
    c = Canvas()
    now = m["now"]
    five, week = ai.get("five") or {}, ai.get("week") or {}
    c.text(12, 9, "LIMITES", 14, "dim", bold=True)
    c.text(12 + c.tw("LIMITES ", 14, True), 9, AI_SHORT.get(ai["key"], ai["name"]).upper(), 14, ai["key"],
           bold=True)
    pct = five.get("pct")
    c.arc(120, 112, 70, 14, pct, lim_color(pct, "five"))
    c.text(120, 97, fmt_pct(pct), 40, "text", bold=True, anchor="mm")
    c.text(120, 128, "Sessão 5h", 14, "dim", anchor="mm")
    if five.get("resets_at"):
        c.text(120, 147, f"reseta {fmt_reset(five['resets_at'], now)}", 14, "dim", anchor="mm")
    c.text(12, 194, "Semana", 14, "text", bold=True)
    right = fmt_pct(week.get("pct"))
    if week.get("resets_at"):
        right += f" · {fmt_reset(week['resets_at'], now)}"
    c.text(228, 195, right, 13, "dim", anchor="ra")
    c.bar(12, 216, 216, 8, week.get("pct"), "week")
    return c.done(), clock(228, 9, 13, align="r")


def screen_relogio(m):
    c = Canvas()
    t = lt(m["now"])
    c.text(120, 34, f"{WEEKDAYS_LONG[t.tm_wday]}, {t.tm_mday} de {MONTHS[t.tm_mon - 1]}", 16, "dim", anchor="mm")
    ais = m.get("ais") or []
    y = 150
    for ai in ais[:2]:
        f5, w7 = ai.get("five") or {}, ai.get("week") or {}
        c.text(20, y, AI_SHORT.get(ai["key"], ai["name"]), 13, ai["key"], bold=True)
        c.bar(86, y + 6, 80, 6, f5.get("pct"), lim_color(f5.get("pct"), "five"))
        c.text(220, y, f"{fmt_pct(f5.get('pct'))} · {fmt_pct(w7.get('pct'))}", 12, "text", anchor="ra")
        y += 26
    if not ais:
        robot(c, 120, 182, 50, m.get("mood", "normal"))
    return c.done(), clock(120, 62, 56, fg="text", align="c")


def screen_alerta(m, s):
    c = Canvas()
    c.rect(2, 2, 238, 238, None, r=10, outline="warn", width=3)
    c.diamond(18, 20, 5, "warn")
    c.text(29, 12, "PRECISA DE VOCÊ", 15, "warn", bold=True)
    size = 28
    while size > 18 and c.tw(s["name"], size, True) > 212:
        size -= 1
    c.text(14, 40 + (28 - size) / 2, s["name"], size, "text", bold=True, maxw=212)
    c.text(14, 84, REASONS.get(s.get("reason"), "Esperando você"), 16, "text")
    if len(m["enabled"]) > 1:
        ai_tag(c, 228, 85, s.get("source", "claude"), 11, anchor="r")
    chip = s.get("detail") or s.get("tool") or ""
    if chip:
        c.rect(12, 112, 228, 144, "panel2", r=6)
        c.text(22, 119, chip, 16, "text", bold=True, maxw=196)
    c.text(14, 160, f"esperando desde {hm(s.get('since', m['now']))}", 15, "dim")
    others = [x for x in m["sessions"] if x is not s]
    parts = []
    nneed = sum(1 for x in others if x["vs"] == "needs")
    nrun = sum(1 for x in others if x["vs"] == "running")
    nidle = sum(1 for x in others if x["vs"] in ("idle", "done"))
    if nneed:
        parts.append(f"+{nneed} precisa(m)")
    if nrun:
        parts.append(f"+{nrun} rodando")
    if nidle:
        parts.append(f"ociosas: {nidle}")
    c.text(14, 212, " · ".join(parts), 13, "dim", maxw=212)
    return c.done(), None


def screen_pronto(m, s):
    c = Canvas()
    now = m["now"]
    c.check(12, 10, 14, "ok")
    c.text(32, 9, "TUDO PRONTO", 16, "ok", bold=True)
    ais = m.get("ais") or []
    if len(ais) >= 2:
        ai_panel(c, 36, ais[0], now)
        ai_panel(c, 104, ais[1], now)
    else:
        ai = ais[0] if ais else {}
        five, week = ai.get("five") or {}, ai.get("week") or {}
        c.text(12, 42, "Sessão 5h", 15, "text")
        c.text(228, 34, fmt_pct(five.get("pct")), 30, "text", bold=True, anchor="ra")
        c.bar(12, 72, 216, 8, five.get("pct"), lim_color(five.get("pct"), "five"))
        if five.get("resets_at"):
            c.text(12, 86, f"reseta {fmt_reset(five['resets_at'], now)}", 12, "dim")
        c.text(12, 114, "Semana", 15, "text")
        c.text(228, 108, fmt_pct(week.get("pct")), 24, "text", bold=True, anchor="ra")
        c.bar(12, 138, 216, 8, week.get("pct"), "week")
        if week.get("resets_at"):
            c.text(12, 152, f"reseta {fmt_reset(week['resets_at'], now)}", 12, "dim")
    c.line([(12, 176), (228, 176)], "track", 1)
    if s:
        c.text(12, 186, s["name"], 14, "text", bold=True, maxw=216)
    tail = f"terminou {hm(s.get('since', now))}" if s else ""
    if m.get("today_cost") and m.get("show_cost", True):
        tail += f" · hoje ${m['today_cost']:.2f}"
    c.text(12, 208, tail.strip(" ·"), 13, "dim", maxw=216)
    return c.done(), clock(228, 11, 13, align="r")


def screen_boasvindas(m):
    c = Canvas()
    robot(c, 120, 78, 74, "happy")
    c.text(120, 140, f"Oi, {m.get('user_name') or 'você'}!", 22, "text", bold=True, anchor="mm", maxw=220)
    c.text(120, 172, "Agora conecte suas IAs", 15, "dim", anchor="mm")
    c.text(120, 194, "pelo painel no celular", 15, "dim", anchor="mm")
    c.text(120, 222, m.get("host", ""), 12, "dim", anchor="mm", maxw=220)
    return c.done(), clock(120, 4, 13)


def screen_demo_identify(text):
    c = Canvas()
    c.rect(2, 2, 238, 238, None, r=10, outline="warn", width=4)
    robot(c, 120, 82, 78, "happy")
    c.text(120, 160, "OLÁ!", 30, "warn", bold=True, anchor="mm")
    c.text(120, 196, text, 15, "text", anchor="mm", maxw=220)
    return c.done(), None


# ---------- saída ----------
def to_jpeg(img, max_bytes=14000):
    """JPEG pequeno para caber na memória do cubo: baixa a qualidade se precisar."""
    for q in (88, 80, 72, 64, 56):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q, optimize=True)
        if buf.tell() <= max_bytes:
            break
    return buf.getvalue()


def draw_clock_preview(img, spec, now):
    """Para o painel: desenha a hora como o cubo faria."""
    if not spec:
        return img
    img = img.copy()
    d = ImageDraw.Draw(img)
    size = spec["size"]
    f = ImageFont.truetype(os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf"), size)
    anchor = {"l": "la", "c": "ma", "r": "ra"}[spec["align"]]
    d.text((spec["x"], spec["y"]), hm(now), font=f, fill=hex_rgb(spec["fg"]), anchor=anchor)
    return img


def render(fn, settings, tz, *args):
    with LOCK:
        apply_theme(settings)
        TZ[0] = tz
        return fn(*args)
