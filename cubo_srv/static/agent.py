#!/usr/bin/env python3
"""Agente do cubo: liga o Claude Code e o Codex (GPT) deste computador ao seu cubo.

Não fica rodando: o Claude Code e o Codex chamam este arquivo a cada evento (ganchos).
Só usa a biblioteca padrão do Python.

  agent.py setup --server URL --token TOKEN --ai claude,codex
  agent.py hook claude|codex      (chamado pelos ganchos)
  agent.py statusline             (chamado pela statusline do Claude Code)
  agent.py uninstall
"""
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlparse

VERSION = "2.0.0"
DIR = Path.home() / ".ia-cube"
CFG_FILE = DIR / "agent.json"
SES_DIR = DIR / "s"
DOWN_FILE = DIR / "server_down"
AGENT = Path(__file__).resolve()
MARK = "/.ia-cube/agent.py"
CLAUDE_SETTINGS = Path.home() / ".claude" / "settings.json"
CODEX_HOME = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
CODEX_HOOKS = CODEX_HOME / "hooks.json"
REFRESH = 20        # reenvia o "o que está fazendo" no máximo a cada 20 s
LIMITS_EVERY = 600  # reenvia limites iguais a cada 10 min


# ---------------------------------------------------------------- arquivos
def rjson(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def wjson(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj), encoding="utf-8")
    os.replace(tmp, path)


def cfg():
    return rjson(CFG_FILE, {}) or {}


def safe(s):
    return "".join(c for c in str(s) if c.isalnum() or c in "-_")[:60] or "x"


# ---------------------------------------------------------------- servidor
def send(events, timeout=2.0):
    c = cfg()
    if not c.get("token") or not events:
        return False
    try:
        if DOWN_FILE.exists() and time.time() - DOWN_FILE.stat().st_mtime < 20:
            return False
        req = urllib.request.Request(
            c["server"] + "/api/ingest", data=json.dumps({"events": events}).encode(), method="POST",
            headers={"Authorization": "Bearer " + c["token"], "Content-Type": "application/json",
                     "User-Agent": "ia-cube/" + VERSION})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        try:
            DOWN_FILE.write_text("1")
        except Exception:
            pass
        return False


# ---------------------------------------------------------------- o que a IA está fazendo
def describe(tool, inp):
    inp = inp or {}
    try:
        if tool == "Bash":
            cmd = (inp.get("command") or "").strip().splitlines()
            return f"Bash · {cmd[0] if cmd else ''}"
        if tool in ("Edit", "Write", "Read", "MultiEdit", "NotebookEdit"):
            return f"{tool} · {os.path.basename(inp.get('file_path') or inp.get('notebook_path') or '')}"
        if tool in ("Grep", "Glob"):
            return f"{tool} · {inp.get('pattern', '')}"
        if tool == "WebFetch":
            return f"Web · {urlparse(inp.get('url', '')).netloc}"
        if tool == "WebSearch":
            return f"Busca · {inp.get('query', '')}"
        if tool in ("Task", "Agent"):
            return f"Agente · {inp.get('description', '')}"
        if tool == "apply_patch":
            for line in (inp.get("command") or inp.get("input") or "").splitlines():
                if line.startswith("*** ") and " File: " in line:
                    return f"Patch · {os.path.basename(line.split(' File: ', 1)[1].strip())}"
            return "Patch"
        if tool.startswith("mcp__"):
            p = tool.split("__")
            return f"{p[1]} · {p[-1]}" if len(p) >= 3 else tool
    except Exception:
        pass
    return tool


def next_state(prev, d):
    """Mesmas regras para Claude Code e Codex. Devolve o novo estado da sessão."""
    ev = d.get("hook_event_name", "")
    tool = d.get("tool_name") or ""
    s = dict(prev)
    st = s.get("status")

    def set_(status, detail=None, reason=None, tool_=None):
        if s.get("status") != status:
            s["since"] = time.time()
        s["status"] = status
        if detail is not None:
            s["detail"] = detail[:80]
        if reason is not None:
            s["reason"] = reason
        if tool_ is not None:
            s["tool"] = tool_

    if ev == "SessionStart":
        set_("idle", "pronta")
    elif ev == "UserPromptSubmit":
        set_("running", "pensando…")
    elif ev == "PreToolUse":
        if tool == "AskUserQuestion":
            set_("needs", describe(tool, d.get("tool_input")), "question", tool)
        else:
            set_("running", describe(tool, d.get("tool_input")), tool_=tool)
    elif ev == "PostToolUse":
        set_("running")
    elif ev == "PermissionRequest":
        set_("needs", describe(tool, d.get("tool_input")), "permission", tool)
    elif ev == "Notification":
        nt = d.get("notification_type") or ""
        if nt == "permission_prompt":
            set_("needs", reason="permission")
        elif nt in ("elicitation_dialog", "agent_needs_input", "elicitation_url_dialog"):
            set_("needs", reason="question")
        elif nt == "idle_prompt" and st not in ("needs", "done"):
            set_("idle", "aguardando você")
    elif ev == "Stop":
        set_("done", "terminou")
    elif ev == "SessionEnd":
        s["end"] = True
    return s


def read_stdin():
    raw = sys.stdin.read()
    try:
        return raw, (json.loads(raw) if raw.strip() else {})
    except Exception:
        return raw, {}


def codex_limits(transcript):
    """Lê os percentuais de 5h e semana do arquivo de sessão do Codex (evento token_count)."""
    files = []
    if transcript and os.path.exists(transcript):
        files.append(Path(transcript))
    root = CODEX_HOME / "sessions"
    if not files and root.exists():
        files = sorted(root.glob("*/*/*/rollout-*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:3]
    for f in files:
        try:
            with open(f, "rb") as fh:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 300_000))
                lines = fh.read().decode("utf-8", "ignore").splitlines()
            mtime = f.stat().st_mtime
        except OSError:
            continue
        for line in reversed(lines):
            if '"rate_limits"' not in line:
                continue
            try:
                ev = json.loads(line)
            except Exception:
                continue
            rl = (ev.get("payload") or {}).get("rate_limits") or ev.get("rate_limits")
            if not isinstance(rl, dict):
                continue
            out = {}
            for key in ("primary", "secondary"):
                w = rl.get(key)
                if not isinstance(w, dict) or w.get("used_percent") is None:
                    continue
                reset = w.get("resets_at")
                if reset is None and w.get("resets_in_seconds") is not None:
                    reset = mtime + float(w["resets_in_seconds"])
                mins = w.get("window_minutes") or (300 if key == "primary" else 10080)
                out["five" if mins <= 600 else "week"] = {"pct": float(w["used_percent"]), "resets_at": reset}
            if out:
                return out
    return None


def limits_event(src, lim):
    """Só reenvia limites se mudaram (arredondado) ou a cada 10 min."""
    if not lim:
        return None
    path = DIR / f"lim_{src}.json"
    last = rjson(path, {}) or {}
    key = {k: round((lim.get(k) or {}).get("pct") or -1) for k in ("five", "week")}
    if last.get("key") == key and time.time() - last.get("at", 0) < LIMITS_EVERY:
        return None
    wjson(path, {"key": key, "at": time.time()})
    return {"kind": "limits", "source": src, "five": lim.get("five"), "week": lim.get("week")}


def cmd_hook(src):
    _, d = read_stdin()
    if not cfg().get("token"):
        return
    sid = d.get("session_id") or "x"
    path = SES_DIR / f"{src}_{safe(sid)}.json"
    prev = rjson(path, {}) or {}
    s = next_state(prev, d)
    now = time.time()
    events = []
    changed = s.get("status") != prev.get("sent_status") or s.get("reason") != prev.get("sent_reason")
    fresh = s.get("detail") != prev.get("sent_detail") and now - prev.get("sent_at", 0) >= REFRESH
    first = d.get("hook_event_name") == "SessionStart"
    if s.get("end"):
        events.append({"kind": "session", "source": src, "sid": sid, "end": True})
    elif changed or fresh or first:
        events.append({"kind": "session", "source": src, "sid": sid,
                       "name": os.path.basename((d.get("cwd") or "").rstrip("/\\")) or "sessão",
                       **{k: s.get(k) for k in ("status", "detail", "reason", "tool", "since")}})
    if src == "codex" and d.get("hook_event_name") in ("Stop", "UserPromptSubmit", "SessionStart"):
        ev = limits_event("codex", codex_limits(d.get("transcript_path")))
        if ev:
            events.append(ev)
    if events and send(events):
        s.update(sent_status=s.get("status"), sent_reason=s.get("reason"), sent_detail=s.get("detail"),
                 sent_at=now)
    if s.get("end"):
        path.unlink(missing_ok=True)
    else:
        wjson(path, s)


def cmd_statusline():
    raw, d = read_stdin()
    c = cfg()
    rl = d.get("rate_limits") or {}

    def win(k):
        w = rl.get(k) or {}
        return {"pct": w["used_percentage"], "resets_at": w.get("resets_at")} if w.get("used_percentage") is not None else None

    five, week = win("five_hour"), win("seven_day")
    if c.get("token"):
        events = []
        ev = limits_event("claude", {"five": five, "week": week} if (five or week) else None)
        if ev:
            events.append(ev)
        cost = (d.get("cost") or {}).get("total_cost_usd")
        if isinstance(cost, (int, float)):
            day = time.strftime("%Y-%m-%d")
            book = rjson(DIR / "cost.json", {}) or {}
            if book.get("day") != day:
                book = {"day": day, "last": book.get("last", {}), "total": 0.0, "sent": 0}
            sid = d.get("session_id") or "x"
            prev = book["last"].get(sid, 0)
            book["total"] = round(book["total"] + (cost - prev if cost >= prev else cost), 4)
            book["last"][sid] = cost
            book["last"] = dict(list(book["last"].items())[-50:])
            if abs(book["total"] - book.get("sent_total", -1)) >= 0.5 or time.time() - book.get("sent", 0) > 900:
                events.append({"kind": "cost", "agent": c.get("agent_id"), "date": day, "value": book["total"]})
                book["sent"], book["sent_total"] = time.time(), book["total"]
            wjson(DIR / "cost.json", book)
        send(events, timeout=1.5)
    out = None
    if c.get("statusline_chain"):
        try:
            out = subprocess.run(c["statusline_chain"], shell=True, input=raw, capture_output=True, text=True,
                                 timeout=5).stdout.rstrip("\n")
        except Exception:
            out = None
    if not out:
        parts = [(d.get("model") or {}).get("display_name", "")]
        if five:
            parts.append(f"5h {five['pct']:.0f}%")
        if week:
            parts.append(f"7d {week['pct']:.0f}%")
        out = " · ".join(p for p in parts if p)
    print(out)


# ---------------------------------------------------------------- instalação
def hook_cmd(arg):
    return f'"{Path(sys.executable).as_posix()}" "{AGENT.as_posix()}" {arg}'


def backup(p):
    if p.exists():
        shutil.copy2(p, p.with_name(f"{p.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}"))


def strip_ours(hooks):
    for ev in list(hooks):
        hooks[ev] = [e for e in hooks[ev] if MARK not in json.dumps(e)]
        if not hooks[ev]:
            del hooks[ev]


def patch_claude(c, on=True):
    s = {}
    if CLAUDE_SETTINGS.exists():
        s = rjson(CLAUDE_SETTINGS)
        if s is None:
            print("! ~/.claude/settings.json está com erro (JSON inválido). Corrija e rode de novo.")
            return False
        backup(CLAUDE_SETTINGS)
    hooks = s.get("hooks", {})
    strip_ours(hooks)
    sl = s.get("statusLine") or {}
    ours = MARK in json.dumps(sl)
    if on:
        for ev in ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PermissionRequest",
                   "Notification", "Stop", "SessionEnd"]:
            e = {"hooks": [{"type": "command", "command": hook_cmd("hook claude"), "timeout": 5}]}
            if ev in ("PreToolUse", "PostToolUse", "PermissionRequest", "Notification"):
                e = {"matcher": "*", **e}
            hooks.setdefault(ev, []).append(e)
        if sl.get("command") and not ours:
            c["statusline_chain"] = sl["command"]
        s["statusLine"] = {"type": "command", "command": hook_cmd("statusline"), "refreshInterval": 60}
    elif ours:
        if c.get("statusline_chain"):
            s["statusLine"] = {"type": "command", "command": c["statusline_chain"]}
        else:
            s.pop("statusLine", None)
    if hooks:
        s["hooks"] = hooks
    else:
        s.pop("hooks", None)
    CLAUDE_SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    CLAUDE_SETTINGS.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
    return True


def patch_codex(on=True):
    s = {}
    if CODEX_HOOKS.exists():
        s = rjson(CODEX_HOOKS)
        if s is None:
            print("! ~/.codex/hooks.json está com erro (JSON inválido). Pulei o Codex.")
            return False
        backup(CODEX_HOOKS)
    hooks = s.get("hooks", {})
    strip_ours(hooks)
    if on:
        for ev in ["SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PostToolUse",
                   "PermissionRequest", "Stop"]:
            hooks.setdefault(ev, []).append(
                {"hooks": [{"type": "command", "command": hook_cmd("hook codex"), "timeout": 5}]})
    if hooks:
        s["hooks"] = hooks
    else:
        s.pop("hooks", None)
    if not s and not CODEX_HOOKS.exists():
        return True
    CODEX_HOOKS.parent.mkdir(parents=True, exist_ok=True)
    CODEX_HOOKS.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
    return True


def cmd_setup(server, token, ais):
    c = cfg()
    c.update(server=server.rstrip("/"), token=token, ais=ais)
    c.setdefault("agent_id", uuid.uuid4().hex[:12])
    c["hostname"] = platform.node().split(".")[0] or "computador"
    wjson(CFG_FILE, c)
    DOWN_FILE.unlink(missing_ok=True)
    done = {}
    if "claude" in ais:
        done["claude"] = patch_claude(c)
        if done["claude"]:
            print("✓ Claude Code ligado ao cubo")
            if not shutil.which("claude"):
                print("  (o Claude Code ainda não está instalado aqui: instale pelo passo 1 do painel)")
    else:
        patch_claude(c, on=False)
    if "codex" in ais:
        done["codex"] = patch_codex()
        if done["codex"]:
            print("✓ Codex (GPT) ligado ao cubo")
            print("  Importante: abra o Codex, digite /hooks e aprove os ganchos do cubo.")
            if not shutil.which("codex"):
                print("  (o Codex ainda não está instalado aqui: instale pelo passo 1 do painel)")
    else:
        patch_codex(on=False)
    wjson(CFG_FILE, c)
    ok = send([{"kind": "hello", "agent": c["agent_id"], "hostname": c["hostname"], "os": platform.system(),
                "ver": VERSION, "tz": time.localtime().tm_gmtoff, "ais": done}], timeout=8)
    if not ok:
        print("! Não consegui falar com o servidor. Confira a internet e cole o comando de novo.")
        return 1
    print("\nPronto! Abra uma sessão nova e mande uma mensagem: o cubo atualiza em alguns segundos.")
    return 0


def cmd_uninstall():
    c = cfg()
    patch_claude(c, on=False)
    if CODEX_HOOKS.exists():
        patch_codex(on=False)
    print("Cubo desligado deste computador. A pasta ~/.ia-cube pode ser apagada.")


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    args = sys.argv[1:]
    cmd = args[0] if args else ""
    if cmd == "hook":
        try:
            cmd_hook(args[1] if len(args) > 1 and args[1] in ("claude", "codex") else "claude")
        except Exception:
            pass
    elif cmd == "statusline":
        try:
            cmd_statusline()
        except Exception:
            print("")
    elif cmd == "setup":
        o = dict(zip(args[1::2], args[2::2]))
        ais = [a for a in (o.get("--ai") or "claude,codex").split(",") if a in ("claude", "codex")]
        sys.exit(cmd_setup(o["--server"], o["--token"], ais or ["claude"]))
    elif cmd == "uninstall":
        cmd_uninstall()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
