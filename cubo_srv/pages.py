"""Páginas (Jinja2) e scripts de instalação."""
import time

from fastapi.responses import HTMLResponse
from jinja2 import DictLoader, Environment, select_autoescape

T = {}

T["base.html"] = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{% block title %}Cubo das IAs{% endblock %}</title>
<style>
:root{--bg:#14171d;--card:#1d222b;--line:#2c333f;--text:#eef1f5;--dim:#98a1b0;--acc:#f39a3d;--ok:#58d68d;--warn:#f6c848;--claude:#f0885c;--codex:#54ccac}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:720px;margin:0 auto;padding:18px 14px 80px}h1{font-size:26px;margin:6px 0}h2{font-size:20px;margin:0 0 10px}h3{font-size:17px;margin:0 0 6px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px;margin:14px 0}
.dim{color:var(--dim)}.small{font-size:14px}a{color:var(--acc)}
input[type=text],input[type=password],input:not([type]),select{width:100%;padding:12px;border-radius:10px;border:1px solid var(--line);background:#11141a;color:var(--text);font-size:16px}
button,.btn{display:inline-block;background:var(--acc);color:#1a1206;border:0;border-radius:10px;padding:12px 18px;font-weight:700;font-size:16px;cursor:pointer;text-decoration:none}
.btn2{background:#2c333f;color:var(--text)}label{display:block;margin:12px 0 6px;font-weight:600}
code,pre{font-family:ui-monospace,Menlo,Consolas,monospace}code{background:#0d1014;padding:1px 6px;border-radius:6px}
pre{background:#0d1014;border:1px solid var(--line);border-radius:10px;padding:12px;white-space:pre-wrap;word-break:break-all;margin:8px 0;font-size:14px}
.step{display:flex;gap:12px;margin:16px 0}.num{flex:none;width:28px;height:28px;border-radius:50%;background:#2c333f;color:var(--text);font-weight:800;display:flex;align-items:center;justify-content:center;font-size:14px}
.step.ok .num{background:var(--ok);color:#06210f}.step .body{min-width:0;flex:1}
.tabs{margin:8px 0 0}.tabs button{background:#2c333f;color:var(--text);padding:6px 12px;font-size:14px;margin:0 6px 6px 0}.tabs button.on{background:var(--acc);color:#1a1206}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.pill{font-size:13px;padding:2px 9px;border-radius:99px;background:#2c333f;white-space:nowrap}
.okc{color:var(--ok)}.warnc{color:var(--warn)}.frame{background:#e88a2e;padding:14px;border-radius:20px;display:inline-block;box-shadow:0 10px 30px #0007}
.frame img{display:block;width:240px;height:240px;border-radius:4px}.center{text-align:center}
.chk label{display:flex;gap:8px;align-items:center;font-weight:400;margin:6px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.tile{border:2px solid var(--line);border-radius:12px;padding:8px;cursor:pointer;display:block;margin:0}
.tile img{width:100%;aspect-ratio:1;border-radius:6px;display:block;background:#000}.tile input{margin-right:6px}
.tile:has(input:checked){border-color:var(--acc)}.tile span{font-size:14px;font-weight:600}
.ai{border-left:4px solid var(--line);padding-left:14px}.ai.claude{border-color:var(--claude)}.ai.codex{border-color:var(--codex)}
.saved{background:#163a24;color:#bff5d3;border-radius:10px;padding:8px 12px;font-size:14px;margin:8px 0}
nav.toc{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 0}nav.toc a{font-size:14px;background:#2c333f;color:var(--text);padding:4px 10px;border-radius:99px;text-decoration:none}
</style></head><body><main>{% block body %}{% endblock %}</main></body></html>"""

T["home.html"] = """{% extends "base.html" %}{% block body %}
<h1>Cubo das IAs</h1>
<p class="dim">Para começar, escaneie o QR code que aparece na tela do cubo quando ele é ligado.</p>
<div class="card"><h2>Já ativei meu cubo</h2>
<p class="small dim">Para abrir o painel no computador, use o código do cubo e o PIN que aparecem no seu painel.</p>
<form method="post" action="/entrar"><label>Código do cubo</label><input name="did" placeholder="ex.: C1A2B3C" autocapitalize="characters">
<label>PIN</label><input name="pin" inputmode="numeric" maxlength="6" placeholder="000000">
{% if error %}<p class="warnc">Código ou PIN incorreto.</p>{% endif %}<p><button>Entrar</button></p></form></div>
{% endblock %}"""

T["msg.html"] = """{% extends "base.html" %}{% block body %}<h1>{{ title }}</h1><p class="dim">{{ text }}</p>
<p><a href="/">Voltar</a></p>{% endblock %}"""

T["claim.html"] = """{% extends "base.html" %}{% block body %}
<h1>Oi! Este cubo é seu 🎁</h1>
<p class="dim">Ele vai ficar na sua mesa mostrando quanto você já usou dos limites do Claude e do GPT,
quais sessões estão rodando, e vai avisar quando uma delas precisar de você.</p>
<div class="card"><form method="post" action="/c/{{ did }}/ativar"><input type="hidden" name="code" value="{{ code }}">
{% if me %}<p>Você já tem um painel, <b>{{ me.name }}</b>. Este cubo vai mostrar as mesmas informações.</p>
{% else %}<label>Como você quer ser chamado?</label><input name="name" required maxlength="40" placeholder="Seu nome">{% endif %}
<p><button>Ativar meu cubo</button></p></form>
<p class="small dim">Depois disso você conecta o cubo ao Wi‑Fi e escolhe suas IAs. Leva uns 5 minutos.</p></div>{% endblock %}"""

T["pin.html"] = """{% extends "base.html" %}{% block body %}
<h1>Este cubo já foi ativado</h1>
<p class="dim">Se ele é seu, digite o PIN que aparece no seu painel.</p>
<div class="card"><form method="post" action="/c/{{ did }}/pin"><label>PIN</label>
<input name="pin" inputmode="numeric" maxlength="6" placeholder="000000" autofocus>
{% if error %}<p class="warnc">PIN incorreto.</p>{% endif %}<p><button>Entrar</button></p></form></div>{% endblock %}"""

# ------------------------------------------------------------------ painel
T["os_tabs"] = """<div class="tabs" data-group="{{ g }}">{% for k, n in [('mac','Mac'),('win','Windows'),('linux','Linux')] %}<button type="button" data-os="{{ k }}">{{ n }}</button>{% endfor %}</div>"""

T["cmd"] = """<pre id="{{ id }}">{{ text }}</pre><button class="btn2" type="button" onclick="cp('{{ id }}',this)">Copiar</button>"""

T["painel.html"] = """{% extends "base.html" %}{% block body %}
{% macro tabs(g) %}<div class="tabs">{% for k, n in [('mac','Mac'),('win','Windows'),('linux','Linux')] %}<button type="button" data-os="{{ k }}" onclick="setOS('{{ k }}')">{{ n }}</button>{% endfor %}</div>{% endmacro %}
{% macro cmd(id, text) %}<pre id="{{ id }}">{{ text }}</pre><button class="btn2" type="button" onclick="cp('{{ id }}',this)">Copiar</button>{% endmacro %}
{% macro per_os(id, mac, win, linux) %}
<div data-show="mac">{{ cmd(id ~ 'm', mac) }}</div><div data-show="win">{{ cmd(id ~ 'w', win) }}</div><div data-show="linux">{{ cmd(id ~ 'l', linux) }}</div>{% endmacro %}

<div class="row" style="justify-content:space-between"><h1>Olá, {{ u.name }}</h1><a class="small dim" href="/sair">sair</a></div>
<nav class="toc"><a href="#passos">Primeiros passos</a><a href="#ias">IAs</a><a href="#telas">Telas</a><a href="#visual">Aparência</a><a href="#cubo">Cubo</a></nav>
{% if novo %}<div class="saved">Cubo ativado! Siga os passos abaixo.</div>{% endif %}
{% if salvo %}<div class="saved">Salvo. O cubo atualiza em alguns segundos.</div>{% endif %}

<div class="center" style="margin:20px 0 6px"><div class="frame"><img id="pv" src="/painel/tela/atual.jpg" alt="Tela do cubo"></div>
<p class="small dim">Prévia ao vivo · <span id="online" class="{{ 'okc' if s.online else 'warnc' }}">{{ 'cubo online' if s.online else 'cubo ainda não conectou' }}</span></p></div>

{% if not devs %}<div class="card" id="passos"><h2>Primeiros passos</h2>
<div class="step"><div class="num">1</div><div class="body"><b>Coloque o cubo no seu Wi‑Fi</b>
<div class="small dim">Ligue o cubo na tomada. No celular, desligue os dados móveis e entre na rede <b style="color:var(--text)">Smart weather clock</b> (nos ajustes de Wi‑Fi; se avisar “sem internet”, mantenha conectado). Abra <code>192.168.4.1</code> no navegador (se não abrir, use uma aba anônima), escolha o seu Wi‑Fi de <b>2,4 GHz</b>, digite a senha e salve. O cubo reinicia e mostra um número na tela: o Wi‑Fi está certo.</div></div></div>
<div class="step"><div class="num">2</div><div class="body"><b>Conecte suas IAs</b>
<div class="small dim">Siga os passos em <a href="#ias">Suas IAs</a> (o comando é colado no computador).</div></div></div>
<div class="step"><div class="num">3</div><div class="body"><b>Ligue o cubo ao computador</b>
<div class="small dim">Neste computador, ligado no mesmo Wi‑Fi do cubo, rode:
<div data-show="mac"><pre>python3 ~/.ia-cube/agent.py bridge-setup</pre></div>
<div data-show="win"><pre>python $HOME\\.ia-cube\\agent.py bridge-setup</pre></div>
<div data-show="linux"><pre>python3 ~/.ia-cube/agent.py bridge-setup</pre></div>
Ele procura o cubo sozinho. Em alguns segundos o cubo passa a mostrar as telas. Ele atualiza enquanto o computador estiver ligado nessa rede.</div></div></div>
</div>{% else %}<div class="card" id="passos"><h2>Primeiros passos</h2>
<div class="step ok"><div class="num">✓</div><div class="body"><b>Cubo ativado</b></div></div>
<div class="step {{ 'ok' if s.online }}" id="st-wifi"><div class="num">{{ '✓' if s.online else '2' }}</div><div class="body"><b>Coloque o cubo no Wi‑Fi</b>
<div class="small dim">{% set ap = 'Cubo-' ~ (devs[0].id[-4:] if devs else '') %}Deixe esta página aberta e, no celular:
<ol style="margin:6px 0;padding-left:20px"><li>Abra os ajustes de Wi‑Fi e entre na rede <b style="color:var(--text)">{{ ap }}</b> (o nome também aparece na tela do cubo).</li>
<li>Uma página do cubo abre sozinha. Se não abrir, acesse <code>192.168.4.1</code> no navegador.</li>
<li>Toque em <b>Configurar Wi‑Fi</b>, escolha a rede da sua casa ou do trabalho e digite a senha.</li>
<li>O cubo reinicia. Volte para o Wi‑Fi normal do celular e para esta página: este passo fica verde sozinho.</li></ol>
Use uma rede de 2,4 GHz (a maioria dos roteadores tem). Redes com página de login, como a de visitantes de empresas, não funcionam.</div></div></div>
<div class="step {{ 'ok' if s.seen }}" id="st-ias"><div class="num">{{ '✓' if s.seen else '3' }}</div><div class="body"><b>Conecte suas IAs</b>
<div class="small dim">Escolha se usa Claude, GPT ou os dois e siga os passos em <a href="#ias">Suas IAs</a>.</div></div></div>
<div class="step"><div class="num">4</div><div class="body"><b>Escolha as telas e o visual</b><div class="small dim">Em <a href="#telas">Telas</a> e <a href="#visual">Aparência</a>.</div></div></div>
</div>{% endif %}

<div class="card" id="ias"><h2>Suas IAs</h2>
<form method="post" action="/painel/ias"><div class="chk">
<label><input type="checkbox" name="ai_claude" {{ 'checked' if 'claude' in st.ais }}> <b style="color:var(--claude)">Claude</b> &nbsp;<span class="dim small">pelo Claude Code</span></label>
<label><input type="checkbox" name="ai_codex" {{ 'checked' if 'codex' in st.ais }}> <b style="color:var(--codex)">GPT</b> &nbsp;<span class="dim small">pelo Codex, com a conta do ChatGPT</span></label></div>
<button class="btn2">Salvar escolha</button></form>
<p class="small dim">Os limites de 5 horas e da semana vêm das ferramentas de terminal das duas empresas. O uso no app ou no site do ChatGPT não aparece.</p>
{{ tabs('os') }}

{% if 'claude' in st.ais %}<div class="ai claude" style="margin-top:14px"><h3 style="color:var(--claude)">Claude</h3>
<span class="pill" id="seen-claude">{% if s.seen.claude %}<span class="okc">● recebendo dados</span>{% else %}aguardando dados{% endif %}</span>
<div class="step"><div class="num">1</div><div class="body"><b>Instale o Claude Code</b> <span class="small dim">(pule se já tiver)</span>
{{ per_os('cc1', 'curl -fsSL https://claude.ai/install.sh | bash', 'irm https://claude.ai/install.ps1 | iex', 'curl -fsSL https://claude.ai/install.sh | bash') }}
<div class="small dim" data-show="win">Cole no <b>PowerShell</b>.</div></div></div>
<div class="step"><div class="num">2</div><div class="body"><b>Entre na sua conta</b><div class="small dim">Rode <code>claude</code> e siga o login. Os limites só aparecem em assinaturas Pro ou Max.</div></div></div>
<div class="step"><div class="num">3</div><div class="body"><b>Conecte ao cubo</b> <span class="small dim">(um comando só serve para Claude e GPT)</span>
{{ per_os('cc3', cmd_unix, cmd_win, cmd_unix) }}</div></div>
<div class="step"><div class="num">4</div><div class="body"><b>Teste</b><div class="small dim">Abra uma sessão nova do Claude Code e mande qualquer mensagem. A etiqueta acima fica verde.</div></div></div>
</div>{% endif %}

{% if 'codex' in st.ais %}<div class="ai codex" style="margin-top:14px"><h3 style="color:var(--codex)">GPT (Codex)</h3>
<span class="pill" id="seen-codex">{% if s.seen.codex %}<span class="okc">● recebendo dados</span>{% else %}aguardando dados{% endif %}</span>
<div class="step"><div class="num">1</div><div class="body"><b>Instale o Codex</b> <span class="small dim">(pule se já tiver)</span>
{{ per_os('cx1', 'curl -fsSL https://chatgpt.com/codex/install.sh | sh', 'powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"', 'curl -fsSL https://chatgpt.com/codex/install.sh | sh') }}
<div class="small dim">Também dá com <code>npm i -g @openai/codex</code>.</div></div></div>
<div class="step"><div class="num">2</div><div class="body"><b>Entre com a conta do ChatGPT</b><div class="small dim">Rode <code>codex</code> e escolha <b>Sign in with ChatGPT</b>.</div></div></div>
<div class="step"><div class="num">3</div><div class="body"><b>Conecte ao cubo</b> <span class="small dim">(o mesmo comando do Claude; rodar uma vez basta)</span>
{{ per_os('cx3', cmd_unix, cmd_win, cmd_unix) }}</div></div>
<div class="step"><div class="num">4</div><div class="body"><b>Aprove os ganchos</b><div class="small dim">Abra o Codex e digite <code>/hooks</code>. Aprove os ganchos do cubo: o Codex não roda ganchos novos sem essa aprovação.</div></div></div>
<div class="step"><div class="num">5</div><div class="body"><b>Teste</b><div class="small dim">Mande uma mensagem no Codex. A etiqueta acima fica verde.</div></div></div>
</div>{% endif %}
<p class="small dim">O comando do passo “Conecte ao cubo” tem sua chave pessoal: não compartilhe. No Windows ele instala o Python se faltar.
Se instalar outra IA depois, rode o comando de novo.</p>
</div>

<div class="card" id="telas"><h2>Telas</h2>
<form method="post" action="/painel/telas">
<p class="small dim">Marque as telas que ficam girando no cubo:</p>
<div class="grid">{% for key, label in screens.items() %}<label class="tile"><img loading="lazy" src="/painel/demo/{{ key }}.jpg" alt="">
<input type="checkbox" name="sc_{{ key }}" {{ 'checked' if key in st.screens }}><span>{{ label }}</span></label>{% endfor %}</div>
<p class="small dim" style="margin-top:16px">E estas aparecem por cima quando acontecem:</p>
<div class="grid"><label class="tile"><img loading="lazy" src="/painel/demo/alerta.jpg" alt=""><input type="checkbox" name="alert" {{ 'checked' if st.alert }}><span>Precisa de você</span></label>
<label class="tile"><img loading="lazy" src="/painel/demo/pronto.jpg" alt=""><input type="checkbox" name="done" {{ 'checked' if st.done }}><span>Tudo pronto</span></label></div>
<label>Tempo de cada tela: <span id="rv">{{ st.rotate_seconds }}</span>s</label>
<input type="range" name="rotate_seconds" min="5" max="120" value="{{ st.rotate_seconds }}" oninput="rv.textContent=this.value" style="width:100%">
<p><button>Salvar telas</button></p></form></div>

<div class="card" id="visual"><h2>Aparência</h2>
<form method="post" action="/painel/visual">
<label>Nome no topo da tela de sessões</label><input name="label" maxlength="14" value="{{ st.label }}">
<label>Tema</label><select name="theme">{% for t in themes %}<option {{ 'selected' if st.theme==t }}>{{ t }}</option>{% endfor %}</select>
<label>Cor do robô</label><select name="mascot">{% for t in mascots %}<option {{ 'selected' if st.mascot==t }}>{{ t }}</option>{% endfor %}</select>
<div class="chk"><label><input type="checkbox" name="custom_colors" {{ 'checked' if st.color_five or st.color_week }}> Escolher minhas cores para as barras</label></div>
<div class="row"><span>5h <input type="color" name="color_five" value="{{ st.color_five or '#e292d6' }}"></span>
<span>Semana <input type="color" name="color_week" value="{{ st.color_week or '#f37684' }}"></span></div>
<label>Brilho: <span id="bv">{{ st.brightness }}</span>%</label>
<input type="range" name="brightness" min="5" max="100" value="{{ st.brightness }}" oninput="bv.textContent=this.value" style="width:100%">
<div class="chk"><label><input type="checkbox" name="show_cost" {{ 'checked' if st.show_cost }}> Mostrar gasto estimado do dia em dólar (só faz sentido para quem usa chave de API)</label></div>
<p><button>Salvar aparência</button></p></form></div>

<div class="card" id="cubo"><h2>Seu cubo</h2>
{% for d in devs %}{% set on = now - (d.seen or 0) < 300 %}
<div style="margin:8px 0"><div class="row"><b>{{ d.id }}</b><span class="pill {{ 'okc' if on else 'dim' }}">{{ 'online' if on else ('nunca conectou' if not d.seen else 'visto há ' ~ ago(now - d.seen)) }}</span>
{% if d.fw %}<span class="pill">firmware {{ d.fw }}</span>{% endif %}</div>
<form method="post" action="/painel/cubo/{{ d.id }}" onsubmit="return confirm('O cubo vai esquecer o Wi-Fi e mostrar de novo a rede Cubo-… para configurar. Continuar?')" style="margin-top:8px">
<button class="btn2" name="action" value="wifi">Trocar Wi‑Fi</button></form></div>{% endfor %}
<p class="small dim">Sem acesso ao painel? Desligue e ligue o cubo da tomada 3 vezes seguidas (com menos de 5 segundos entre elas): ele esquece o Wi‑Fi.</p>
<h3 style="margin-top:16px">Entrar pelo computador</h3>
<p class="small">Abra <b>{{ base }}</b> e use o código <b>{{ devs[0].id if devs else '' }}</b> com o PIN <b>{{ u.pin }}</b>.</p></div>

<script>
function cp(id,b){navigator.clipboard.writeText(document.getElementById(id).textContent).then(()=>{b.textContent='Copiado!';setTimeout(()=>b.textContent='Copiar',1500)})}
function setOS(os){document.querySelectorAll('[data-show]').forEach(e=>e.style.display=e.dataset.show==os?'':'none');
document.querySelectorAll('[data-os]').forEach(b=>b.className=b.dataset.os==os?'on':'');try{localStorage.os=os}catch(e){}}
let os='mac';try{os=localStorage.os||(/Win/.test(navigator.userAgent)?'win':/Linux/.test(navigator.userAgent)&&!/Android/.test(navigator.userAgent)?'linux':'mac')}catch(e){}
setOS(os);
setInterval(()=>{pv.src='/painel/tela/atual.jpg?t='+Date.now()},5000);
setInterval(async()=>{try{const r=await fetch('/painel/status.json');if(!r.ok)return;const s=await r.json();
online.textContent=s.online?'cubo online':'cubo ainda não conectou';online.className=s.online?'okc':'warnc';
if(s.online){const w=document.getElementById('st-wifi');w.classList.add('ok');w.querySelector('.num').textContent='✓'}
for(const k of ['claude','codex']){const e=document.getElementById('seen-'+k);if(e&&s.seen[k]!==undefined)e.innerHTML='<span class="okc">● recebendo dados</span>'}}catch(e){}},6000);
</script>{% endblock %}"""

T["admin_login.html"] = """{% extends "base.html" %}{% block body %}<h1>Admin</h1><div class="card">
<form method="post" action="/admin/login"><label>Senha</label><input type="password" name="password"><p><button>Entrar</button></p></form></div>{% endblock %}"""

T["admin.html"] = """{% extends "base.html" %}{% block body %}<h1>Admin</h1>
<p class="small dim">Firmware publicado: {{ fw or 'nenhum' }}</p>
<div class="card"><h2>Cubos</h2>{% for d in devs %}{% set on = now - (d.seen or 0) < 300 %}
<div style="margin:10px 0;border-bottom:1px solid var(--line);padding-bottom:10px"><div class="row"><b>{{ d.id }}</b>
<span class="pill {{ 'okc' if on else 'dim' }}">{{ 'online' if on else ('nunca conectou' if not d.seen else 'visto há ' ~ ago(now - d.seen)) }}</span>
<span class="small">{{ users[d.uid].name if d.uid and users.get(d.uid) else '— sem dono' }}</span>{% if d.fw %}<span class="pill">fw {{ d.fw }}</span>{% endif %}</div>
<form method="post" action="/admin/cubo/{{ d.id }}" class="row" style="margin-top:6px">
<button name="action" value="presente" onclick="return confirm('Desvincular o dono e apagar o Wi-Fi? O cubo volta à tela inicial com o QR, pronto para presentear.')">Preparar para presente</button>
<button class="btn2" name="action" value="wifi">Trocar Wi‑Fi</button>
<button class="btn2" name="action" value="liberar" onclick="return confirm('Desvincular o dono? O cubo volta a mostrar o QR de ativação.')">Liberar (desvincular)</button></form></div>
{% else %}<p class="dim">Nenhum cubo ainda. Grave o firmware e ligue um cubo.</p>{% endfor %}</div>
<div class="card"><h2>Pessoas</h2>{% for uid, u in users.items() if u %}<div class="small" style="margin:6px 0"><b>{{ u.name }}</b> · cubos: {{ u.devices|join(', ') or '—' }}<br>
<span class="dim">link de acesso:</span> <input readonly value="{{ base }}/p/{{ u.token }}" onclick="this.select()" style="width:100%"></div>{% endfor %}
<form method="post" action="/admin/pessoa" class="row" style="margin-top:10px"><input name="name" placeholder="Nome de quem vai ganhar o cubo" required>
<button>Criar pessoa (cubo de fábrica)</button></form>
<p class="small dim">Mande o link de acesso para a pessoa: ele abre o painel dela, onde estão os comandos para ligar o Claude/GPT e o cubo.</p></div>
{% endblock %}"""

T["install.sh"] = """#!/bin/sh
# Conecta o Claude Code e/ou o Codex deste computador ao seu cubo (Mac/Linux)
set -e
SERVER="{{ base }}"
TOKEN="{{ token }}"
DIR="$HOME/.ia-cube"
echo "→ Conectando este computador ao seu cubo"
if ! python3 -c "import sys" >/dev/null 2>&1; then
  echo "Python 3 não encontrado."
  if [ "$(uname)" = "Darwin" ]; then
    echo "Rode:  xcode-select --install   e depois cole o comando do cubo de novo."
  else
    echo "Instale com o gerenciador de pacotes (ex.: sudo apt install python3) e rode de novo."
  fi
  exit 1
fi
mkdir -p "$DIR"
curl -fsSL "$SERVER/agent.py" -o "$DIR/agent.py"
python3 "$DIR/agent.py" setup --server "$SERVER" --token "$TOKEN" --ai "{{ ais }}"
"""

T["install.ps1"] = """# Conecta o Claude Code e/ou o Codex deste computador ao seu cubo (Windows)
$ErrorActionPreference = 'Stop'
$Server = '{{ base }}'
$Token = '{{ token }}'
$Dir = Join-Path $env:USERPROFILE '.ia-cube'
Write-Host '-> Conectando este computador ao seu cubo'
function Test-Py($exe, $pre) {
  try {
    $out = & $exe @pre -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $out) { return ($out | Select-Object -Last 1).Trim() }
  } catch {}
  return $null
}
$py = Test-Py 'py' @('-3')
if (-not $py) { $py = Test-Py 'python' @() }
if (-not $py) {
  Write-Host '-> Python nao encontrado. Instalando com o winget...'
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
  $cand = Join-Path $env:LOCALAPPDATA 'Programs\\Python\\Python312\\python.exe'
  if (Test-Path $cand) { $py = $cand } else { throw 'Nao consegui instalar o Python. Instale em python.org e cole o comando de novo.' }
}
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
Invoke-WebRequest -UseBasicParsing "$Server/agent.py" -OutFile (Join-Path $Dir 'agent.py')
& $py (Join-Path $Dir 'agent.py') setup --server $Server --token $Token --ai '{{ ais }}'
"""


def ago(sec):
    sec = int(sec)
    if sec < 60:
        return "agora"
    if sec < 3600:
        return f"{sec // 60} min"
    if sec < 86400:
        return f"{sec // 3600} h"
    return f"{sec // 86400} d"


env = Environment(loader=DictLoader(T), autoescape=select_autoescape(["html"]))
env.globals["ago"] = ago


def page(name, raw=False, status=200, **ctx):
    out = env.get_template(name).render(**ctx)
    return out if raw else HTMLResponse(out, status_code=status)
