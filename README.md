# Cubo das IAs

Um cubinho de mesa (GeekMagic SmallTV Ultra, do AliExpress) que mostra os limites do **Claude** e do **GPT**,
as sessões abertas e avisa quando uma IA precisa de você.

Ao ligar, o cubo mostra um **QR code**. A pessoa escaneia e cai no seu site (na Vercel), onde:

1. ativa o cubo com o nome dela;
2. coloca o cubo no Wi‑Fi (a página mostra o nome exato da rede do cubo e o passo a passo);
3. marca se usa Claude, GPT ou os dois e segue os passos de cada um (instalar, entrar na conta,
   colar **um** comando que liga o computador ao cubo);
4. escolhe quais telas ficam girando, o tema, a cor do robô e o brilho.

```
 Claude Code / Codex ──ganchos──► agent.py (no PC) ──HTTPS──► Vercel (FastAPI + Upstash Redis)
                                                                   │ desenha as telas (JPEG 240x240)
                                cubo (firmware próprio) ◄──HTTPS───┘ consulta o que mudou e baixa só isso
```

Nada fica rodando no computador: o Claude Code e o Codex chamam o `agent.py` a cada evento.
O cubo fala direto com a Vercel, então ele e o computador não precisam estar na mesma rede.

---

## 1. Subir o site na Vercel

1. Coloque esta pasta num repositório do GitHub e importe em **vercel.com → Add New → Project**.
   A Vercel reconhece o FastAPI sozinha (`app.py` na raiz).
2. No projeto, abra **Storage → Upstash (Redis) → Create** e conecte ao projeto.
   Isso cria as variáveis `KV_REST_API_URL` e `KV_REST_API_TOKEN`.
3. Em **Settings → Environment Variables**, adicione:
   - `ADMIN_PASSWORD`: sua senha do `/admin`;
   - `PUBLIC_URL` (opcional): o endereço final, por exemplo `https://cubo.seudominio.com`.
4. Faça o deploy de novo e abra `https://SEU-SITE/admin` para testar a senha.

Sem as variáveis do Redis, o site roda com um banco em memória. Isso serve só para testar localmente:
`LOCAL_DB=local.json ADMIN_PASSWORD=x uvicorn app:app --reload`.

## 2. Gravar o firmware em cada cubo (uma vez, antes de presentear)

O cubo vem com o firmware de fábrica, que mostra a tela "Manual… Connect to this WIFI: Smart weather clock".
A troca é feita pelo Wi‑Fi, sem abrir o cubo, em dois pulos. O firmware de fábrica do Ultra só aceita
arquivos pequenos, por isso primeiro entra um instalador.

Arquivos prontos em `firmware/dist/` (confira o MD5 em `md5.txt`):

| arquivo | o que é |
|---|---|
| `cubo-instalador.bin` | instalador pequeno (passa pelo atualizador de fábrica) |
| `cubo-ultra.bin` | o firmware do cubo |

Para cada cubo:

1. **Ligue o cubo e conecte-o ao seu Wi‑Fi pelo firmware de fábrica.** Entre na rede
   *Smart weather clock*, configure o Wi‑Fi e veja o IP que aparece na tela.
2. **Abra `http://IP-DO-CUBO/update`** no computador. Em *Firmware*, envie `cubo-instalador.bin`.
   Não desligue da tomada.
3. **O cubo mostra "Instalador do Cubo".** Entre na rede `Cubo-Instalador`, abra
   `http://192.168.4.1/update` e envie `cubo-ultra.bin`.
4. **O cubo reinicia em "Modo preparação".** Entre na rede `Cubo-XXXX` que aparece na tela e abra
   `192.168.4.1`. Toque em **Configuração**, cole o endereço do seu site (ex.: `https://cubo.vercel.app`),
   salve e toque em **Sair**.
5. **Pronto: o cubo mostra o QR "Vamos começar".** É assim que o colega vai recebê-lo.

Para pular o passo 4, compile já com o seu endereço: `cd firmware && ./build.sh https://cubo.vercel.app`.
O script precisa do `arduino-cli` com o pacote `esp8266` 3.1.2 e das bibliotecas TFT_eSPI, TJpg_Decoder,
WiFiManager (tzapu) e QRCode (ricmoo).

Depois disso, o cubo se atualiza sozinho. Para lançar uma versão nova:

1. Mude `FW_VERSION` em `firmware/cubo/cubo.ino`.
2. Compile com `./build.sh`.
3. Copie `dist/cubo-ultra.bin` para `cubo_srv/fw/ultra.bin` e a versão para `cubo_srv/fw/VERSION`.
4. Faça o deploy.

**Teste o seu primeiro.** Escaneie, ative, coloque no Wi‑Fi e veja as telas. Depois, no `/admin`, use
**Preparar para presente**: o cubo perde o dono e o Wi‑Fi e volta para a tela do QR.

## 3. O que o colega faz

Tudo está no painel, com abas para Mac, Windows e Linux:

- **Wi‑Fi do cubo:**
  1. Entra na rede `Cubo-XXXX` pelo celular.
  2. Na página que abre, toca em **Configurar WiFi** e escolhe a rede dele (2,4 GHz).
  3. O passo fica verde sozinho no painel.
- **Claude:**
  1. Instala o Claude Code e entra na conta. Os limites só aparecem em Pro ou Max.
  2. Cola o comando do cubo.
  3. Abre uma sessão nova.
- **GPT:**
  1. Instala o Codex e entra com a conta do ChatGPT.
  2. Cola o comando do cubo.
  3. No Codex, digita `/hooks` e aprova os ganchos do cubo.
- **Telas:** robô + limites, sessões, limites grandes (um por IA) e relógio. Também pode ligar ou
  desligar os avisos "Precisa de você" e "Tudo pronto".
- **Aparência:** tema, cor do robô, nome no topo, cores das barras, brilho e mostrar ou esconder o gasto.

Para abrir o painel no computador, ele entra no site e usa o **código do cubo + PIN** que aparecem no painel.

Se mudar de casa ou de rede, ele pode:

- usar **Trocar Wi‑Fi** no painel; ou
- **desligar e ligar o cubo 3 vezes seguidas**, com menos de 5 s entre elas.

## Custos (planos grátis)

O projeto foi feito para caber nos planos grátis com alguns cubos:

| | limite grátis por mês |
|---|---|
| Vercel Hobby (uso pessoal) | 1 milhão de requisições e 4 h de CPU |
| Upstash Redis | 500 mil comandos |

Como o projeto economiza:

- **Cubo:** pergunta "mudou algo?" a cada 6 s com IA trabalhando, 45 s parado e 3 min de madrugada.
  Cada pergunta usa 1 comando no Redis.
- **Telas:** só são desenhadas de novo quando os dados mudam. O relógio é desenhado pelo próprio cubo.
- **Computador:** manda eventos no máximo a cada 20 s por sessão e limites só quando mudam.

Com muitos cubos ou uso pesado, o Upstash pode passar do grátis. O pago custa US$ 0,20 por 100 mil comandos.

## Privacidade

Do computador saem só:

- o nome da pasta do projeto;
- a ferramenta usada e um resumo curto (ex.: `Bash · npm test`);
- os percentuais de limite;
- o custo estimado do dia.

Prompts, código e respostas não saem do computador.

## Riscos e limites

- O firmware foi compilado e o fluxo foi testado com um **cubo simulado**, não num aparelho real.
  Grave primeiro num cubo seu.
- Se a gravação for interrompida (falta de energia no meio), pode ser preciso regravar pelos fios
  internos (serial).
- Feito para o **SmallTV Ultra/SmallTV (ESP8266)**, cubo sem botão de toque. O **SmallTV Pro**
  (ESP32, com botão de toque em cima) precisa de outro build.
- O GPT entra pelo **Codex**: o uso no app ou no site do ChatGPT não aparece.

## Arquivos

| caminho | o que tem |
|---|---|
| `app.py` | rotas do site, da API do cubo e do agente |
| `cubo_srv/logic.py` | contas, cubos, sessões, limites e o "manifesto" que o cubo lê |
| `cubo_srv/render.py` | desenho das telas e temas |
| `cubo_srv/pages.py` | páginas (ativação, painel, admin) e instaladores |
| `cubo_srv/static/agent.py` | agente do computador (só biblioteca padrão do Python) |
| `cubo_srv/fw/` | firmware servido para atualização automática |
| `firmware/cubo/` | firmware do cubo (Arduino) |
| `firmware/loader/` | instalador |
| `firmware/tools/make_fonts.py` | gera as fontes do cubo a partir da DejaVu |
