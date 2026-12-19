# Guia para integrações (ex.: Oktopus)

Este arquivo é o ponto de partida para quem (pessoa ou Claude Code) for ligar
uma fonte de dados nova ao cubo. O escopo é livre: leia o código, proponha um
desenho e implemente.

## Como o projeto funciona

```
fonte de dados ──POST /api/ingest──> server.py (127.0.0.1:47800)
                                         │ guarda em ~/.ia-cube/local-db.json
cubo (GeekMagic, firmware de fábrica) <──┘
   ▲  /photo/upload (JPG)                agent.py (bridge) puxa
   └───────────── LAN ───────────────── GET /api/bridge/screens
```

- `cubo_srv/render.py` desenha cada tela como imagem 240x240 (Pillow).
- `cubo_srv/logic.py` decide quais telas existem, a ordem, prioridade e hash
  (só reenvia ao cubo o que mudou). `bridge_screens()` monta a lista.
- `server.py` expõe `/api/ingest`, `/api/settings` e `/api/bridge/screens`
  (Bearer token em `~/.ia-cube/local-user.json`).
- `agent.py` roda o bridge: acha o cubo na LAN, envia as imagens, controla o
  tema Photo e o intervalo.
- Configuração: `python ia_cube.py set screens=oktopus` (lista de telas).

## Como adicionar uma fonte nova

1. Criar uma função `screen_<nome>` em `render.py` seguindo o padrão das
   existentes (recebe dados, devolve imagem).
2. Registrá-la em `logic.py` na lista de telas e permitir o nome em
   `SETTING_RULES` (`server.py`).
3. Alimentar os dados: um processo/módulo que consulta a fonte e chama
   `POST /api/ingest`, ou uma consulta direta dentro de `logic.py`.
4. Testar com `python ia_cube.py status` e olhando o cubo.

## Regras

- Credenciais e URLs internas ficam em variáveis de ambiente, nunca no
  repositório.
- Não quebre as telas e os hooks de Claude/Codex que já existem.
- No Mac de trabalho, instale sem ganchos de IA se o cubo for só da fonte
  nova: `python3 ia_cube.py install --ip <IP> --ai nenhum` (confira com
  `status`).
- Cada cubo precisa estar na mesma rede do computador que o controla.
