#!/usr/bin/env python3
"""IA Cube, modo local: mostra os limites e o que o Claude Code e o Codex estão fazendo no cubo
(GeekMagic SmallTV Ultra com o firmware de fábrica). Tudo roda neste computador: sem conta, sem nuvem.

  python ia_cube.py install [--ip IP-DO-CUBO] [--ai claude,codex]
  python ia_cube.py status
  python ia_cube.py set rotate_seconds=15 screens=robo,sessoes,limites,relogio ...
  python ia_cube.py stop           (para o programa e o início automático)
  python ia_cube.py uninstall      (também remove os ganchos do Claude Code e do Codex)
  python ia_cube.py run            (usado pelo início automático; não precisa rodar à mão)
"""
import json
import os
import platform
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("IA_CUBE_HOME") or (Path.home() / ".ia-cube"))
HOME.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("LOCAL_DB", str(HOME / "local-db.json"))   # antes de importar cubo_srv
os.environ.setdefault("IA_CUBE_HOME", str(HOME))
sys.path.insert(0, str(HERE))

import agent as A  # noqa: E402  (agente: ganchos, ponte e busca do cubo)

PORT = int(os.environ.get("IA_CUBE_PORT") or 47800)
URL = f"http://127.0.0.1:{PORT}"
USER_FILE = HOME / "local-user.json"


def ensure_user():
    from cubo_srv import logic as L
    token = (A.rjson(USER_FILE, {}) or {}).get("token")
    user = L.user_by_token(token) if token else None
    if not user:
        name = os.environ.get("USERNAME") or os.environ.get("USER") or "você"
        user = L.new_user(name)
        A.wjson(USER_FILE, {"token": user["token"]})
    return user


def api(path, body=None, token=None, timeout=5):
    token = token or A.cfg().get("token")
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode() if body is not None else None,
                                 method="POST" if body is not None else "GET",
                                 headers={"Authorization": "Bearer " + str(token), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def alive():
    try:
        with urllib.request.urlopen(URL + "/health", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


# ---------------------------------------------------------------- run
def cmd_run():
    import server
    user = ensure_user()
    c = A.cfg()
    c.update(server=URL, token=user["token"])
    A.wjson(A.CFG_FILE, c)
    try:
        httpd = server.make_server(PORT)
    except OSError:
        print("Já está rodando.")
        return 0
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    A.blog(f"programa local iniciado (porta {PORT})")
    while not A.cfg().get("cube_ip"):             # ainda não achou o cubo: procura de tempos em tempos
        ip = A.find_cube()
        if ip:
            c = A.cfg()
            c["cube_ip"] = ip
            A.wjson(A.CFG_FILE, c)
            A.blog(f"cubo encontrado em {ip}")
        else:
            time.sleep(30)
    return A.cmd_bridge() or 0


# ---------------------------------------------------------------- install / stop / uninstall
def cmd_install(ip, ais):
    user = ensure_user()
    c = A.cfg()
    c.update(server=URL, token=user["token"], ais=ais)
    c.setdefault("agent_id", uuid.uuid4().hex[:12])
    c["hostname"] = platform.node().split(".")[0] or "computador"
    if ip:
        c["cube_ip"] = ip
    else:
        print("Procurando o cubo na sua rede…")
        found = A.find_cube()
        if found:
            c["cube_ip"] = found
            print(f"✓ Cubo encontrado em {found}")
        else:
            print("! Não achei o cubo agora. Confira se ele está ligado e no mesmo Wi-Fi deste computador.\n"
                  "  O programa continua procurando em segundo plano (ou rode de novo com --ip IP-DA-TELA-DO-CUBO).")
    A.wjson(A.CFG_FILE, c)
    A.autostart(True)                             # sobe o programa agora e a cada início do computador
    for _ in range(40):
        if alive():
            break
        time.sleep(0.5)
    else:
        print("! O programa local não respondeu. Veja o log em " + str(A.BRIDGE_LOG))
        return 1
    code = A.cmd_setup(URL, user["token"], ais)   # liga os ganchos do Claude Code e do Codex
    print(f"\nPronto. Log: {A.BRIDGE_LOG}\nAjustes (tempo de cada tela, telas, brilho): python ia_cube.py set --help")
    return code


def cmd_stop():
    A.autostart(False)
    if platform.system() == "Windows":
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*ia_cube.py*run*' } | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"], capture_output=True)
    else:
        subprocess.run(["pkill", "-f", "ia_cube.py run"], capture_output=True)
    print("Programa local parado e início automático removido.")


def cmd_uninstall():
    cmd_stop()
    c = A.cfg()
    A.patch_claude(c, on=False)
    if A.CODEX_HOOKS.exists():
        A.patch_codex(on=False)
    print("Ganchos do Claude Code e do Codex removidos. Os arquivos em " + str(HOME) + " podem ser apagados.")


# ---------------------------------------------------------------- status / set
def cmd_status():
    c = A.cfg()
    print("Programa local:", "rodando" if alive() else "PARADO (rode: python ia_cube.py install)")
    ip = c.get("cube_ip")
    if ip:
        try:
            with urllib.request.urlopen(f"http://{ip}/version", timeout=3) as r:
                print(f"Cubo: {ip} ({r.read(40).decode('utf-8', 'ignore').strip()})")
        except Exception:
            print(f"Cubo: {ip} (não responde agora)")
    else:
        print("Cubo: ainda não encontrado")
    if alive():
        st = api("/api/settings")
        print("Ajustes:", ", ".join(f"{k}={v}" for k, v in st.items() if k in (
            "rotate_seconds", "screens", "brightness", "show_cost", "alert", "done", "label")))
    if A.BRIDGE_LOG.exists():
        print("\nÚltimas linhas do log:")
        for line in A.BRIDGE_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-5:]:
            print("  " + line)


def parse_value(raw):
    low = raw.lower()
    if low in ("true", "on", "sim"):
        return True
    if low in ("false", "off", "nao", "não"):
        return False
    if raw.lstrip("-").isdigit():
        return int(raw)
    return raw.split(",") if "," in raw else raw


def cmd_set(pairs):
    if not pairs or pairs[0] in ("-h", "--help"):
        print("Uso: python ia_cube.py set chave=valor [chave=valor ...]\n"
              "  rotate_seconds=15      tempo de cada tela (5 a 120)\n"
              "  screens=robo,sessoes,limites,relogio   telas em rodízio\n"
              "  brightness=70          brilho (5 a 100)\n"
              "  show_cost=false        mostrar o gasto em dólar (só para quem usa API)\n"
              "  alert=true / done=true tela de alerta e de 'tudo pronto'\n"
              "  label=cubo, theme=…, mascot=…, done_flash_seconds=45, ais=claude,codex")
        return 0
    changes = {}
    for p in pairs:
        if "=" not in p:
            print(f"! Use chave=valor (recebi: {p})")
            return 1
        k, v = p.split("=", 1)
        v = parse_value(v)
        if k in ("screens", "ais") and not isinstance(v, list):
            v = [v]
        changes[k] = v
    if not alive():
        print("! O programa local não está rodando. Rode: python ia_cube.py install")
        return 1
    try:
        res = api("/api/settings", changes)
    except urllib.error.HTTPError as e:
        res = json.loads(e.read().decode("utf-8", "ignore") or "{}")
    for k, msg in (res.get("errors") or {}).items():
        print(f"! {k}: {msg}")
    ok = {k: v for k, v in (res.get("settings") or {}).items() if k in changes and k not in (res.get("errors") or {})}
    if ok:
        print("Salvo:", ", ".join(f"{k}={v}" for k, v in ok.items()))
    return 1 if res.get("errors") else 0


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else ""
    opts = dict(zip(args[1::2], args[2::2]))
    if cmd == "run":
        sys.exit(cmd_run())
    if cmd == "install":
        ais = [a for a in (opts.get("--ai") or "claude,codex").split(",") if a in ("claude", "codex")]
        sys.exit(cmd_install(opts.get("--ip", ""), ais or ["claude"]))
    if cmd == "status":
        cmd_status()
    elif cmd == "set":
        sys.exit(cmd_set(args[1:]))
    elif cmd == "stop":
        cmd_stop()
    elif cmd == "uninstall":
        cmd_uninstall()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
