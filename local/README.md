# IA Cube — modo local

Mostra no cubo de mesa (**GeekMagic SmallTV Ultra**, com o firmware de fábrica) os **limites de 5 h e da
semana** do Claude Code e do Codex (GPT) e o que cada sessão está fazendo. Tudo roda **neste computador**:
sem conta, sem nuvem, sem servidor para pagar. Nada sai da sua rede.

> Projeto independente, sem relação com a Anthropic nem com a OpenAI. "Claude" e "GPT" são marcas dos
> respectivos donos.

## Como funciona

```
Claude Code / Codex ──ganchos──► programa local (127.0.0.1) ──Wi-Fi da sua casa──► cubo
                                  desenha as telas 240x240        (tema "Photo" do firmware de fábrica)
```

O firmware de fábrica do cubo já sabe mostrar imagens enviadas pelo Wi-Fi. O programa desenha as telas
(robô, sessões, limites, relógio, alertas) e as envia sozinho. **Não é preciso gravar nada no cubo.**

## Instalar

Precisa de Python 3.9+ e do cubo ligado no mesmo Wi-Fi 2,4 GHz deste computador.

```
pip install -r requirements.txt
python ia_cube.py install
```

O comando procura o cubo na rede, liga os ganchos do Claude Code e do Codex (é feito um backup do
`~/.claude/settings.json`) e passa a iniciar com o computador. Se não achar o cubo:
`python ia_cube.py install --ip IP-QUE-APARECE-NA-TELA-DO-CUBO`.

Deixe a pasta onde está: os ganchos apontam para ela. No Codex, abra e digite `/hooks` para aprovar.

### Colocar o cubo no Wi-Fi (primeira vez)

1. Ligue o cubo. Ele cria a rede **Smart weather clock**.
2. No celular (sem dados móveis), entre nessa rede e abra `http://192.168.4.1`.
3. Escolha o seu Wi-Fi de 2,4 GHz, digite a senha e salve. O cubo reinicia e mostra o IP na tela.

## Uso

```
python ia_cube.py status                       # programa, cubo e últimas linhas do log
python ia_cube.py set rotate_seconds=15        # tempo de cada tela (5 a 120 s)
python ia_cube.py set screens=robo,sessoes,limites,relogio
python ia_cube.py set brightness=70 alert=true done=true
python ia_cube.py stop                         # para tudo
python ia_cube.py uninstall                    # também remove os ganchos
```

Telas: `robo` (robô + limites), `sessoes`, `limites` (uma por IA) e `relogio`. Quando uma IA pede
permissão, aparece a tela de alerta; quando termina, a de "tudo pronto".

## Limites do Claude

O Claude Code só informa os percentuais de 5 h e da semana a **assinantes Pro/Max/Ultra** e **depois da
primeira resposta da sessão**. Na prática, alguns ambientes (como a extensão do VS Code) não os entregam;
no terminal (`claude`) funcionam. Sem esses dados, a tela de limites mostra `--` e as telas de limites
grandes não aparecem. O gasto em dólar fica desligado (`show_cost=false`), pois só faz sentido com chave de API.

## Privacidade

Do Claude Code/Codex saem para o programa local apenas: o nome da pasta do projeto, o **tipo** da ação
(`Bash`, `Edit`…, nunca o comando nem o arquivo), o status da sessão e os percentuais de limite. Prompts,
código e respostas não são lidos. O programa escuta só em `127.0.0.1` e exige um token pessoal.

## Arquivos

| arquivo | função |
|---|---|
| `ia_cube.py` | comandos: install, status, set, stop, uninstall, run |
| `agent.py` | ganchos do Claude/Codex, busca do cubo e ponte que envia as imagens |
| `server.py` | servidor local mínimo (só biblioteca padrão), apenas em 127.0.0.1 |
| `cubo_srv/` | regras, estado das sessões e desenho das telas (Pillow) |

Dados e log ficam em `~/.ia-cube/` (`bridge.log`).

## Outros cubos / telas

O programa expõe as telas por HTTP local (`GET /api/bridge/screens`, com `Authorization: Bearer <token>`,
token em `~/.ia-cube/local-user.json`). Quem quiser usar outra tela (ESP32, Raspberry…) só precisa buscar
essas imagens 240x240 e mostrá-las.

## Licença

A definir pelo autor antes da publicação. A fonte DejaVu em `cubo_srv/fonts` tem licença própria
(`LICENSE-DejaVu.txt`).
