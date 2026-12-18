/*
  Cubo das IAs — firmware para o GeekMagic SmallTV Ultra (ESP8266 + ST7789 240x240)

  Ao ligar:
    - sem Wi-Fi: mostra um QR que abre o site (a pessoa ativa o cubo e vê o passo a passo)
      e cria a rede "Cubo-XXXX" com um portal para escolher o Wi-Fi;
    - com Wi-Fi e sem dono: mostra o QR de ativação;
    - com dono: baixa as telas do servidor (JPEG 240x240), guarda na memória e vai girando,
      desenhando a hora por cima. Pergunta ao servidor de tempos em tempos se algo mudou.

  Desligar e ligar 3 vezes seguidas (menos de 5 s entre elas) faz o cubo esquecer o Wi-Fi.
*/
#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClientSecureBearSSL.h>
#include <ESP8266httpUpdate.h>
#include <LittleFS.h>
#include <WiFiManager.h>
#include <TFT_eSPI.h>
#include <TJpg_Decoder.h>
#include <qrcode.h>
#include <time.h>
#include "fonts.h"

#define FW_VERSION "1.0.0"
#ifndef CUBO_URL
#define CUBO_URL ""          // endereço do seu site na Vercel (pode ser informado no portal)
#endif
#define PIN_BL 5             // luz de fundo, ativa em nível baixo
#define MAX_SCR 8

TFT_eSPI tft;
BearSSL::WiFiClientSecure tls;
BearSSL::Session tlsSession;
WiFiClient plain;

String devId, apName, serverUrl, devKey, devCode, uid;
long tzOffset = -10800;
int brightness = 70, pollSec = 8, rotSec = 12;

struct Scr { String n, h, clk; };
Scr scr[MAX_SCR];
int nScr = 0;
Scr pri;
bool hasPri = false;
bool claimed = false;
String shownN, shownH;
int rotIdx = 0;
unsigned long nextPoll = 0, nextRot = 0;
int lastMinute = -1, fails = 0;
String triedFw;
bool bootCleared = false;

const uint16_t C_BG = 0x18E5;       // (27,33,43)
const uint16_t C_TEXT = 0xEF7E;
const uint16_t C_DIM = 0x8CB4;
const uint16_t C_ACC = 0xF4C7;      // laranja
const uint16_t C_OK = 0x5EB1;

// ----------------------------------------------------------- arquivos de configuração
String readKV(const char* path, const String& key) {
  File f = LittleFS.open(path, "r");
  if (!f) return "";
  while (f.available()) {
    String line = f.readStringUntil('\n');
    line.trim();
    int eq = line.indexOf('=');
    if (eq > 0 && line.substring(0, eq) == key) { f.close(); return line.substring(eq + 1); }
  }
  f.close();
  return "";
}

void saveCfg() {
  File f = LittleFS.open("/cfg.txt", "w");
  f.printf("url=%s\nkey=%s\ncode=%s\n", serverUrl.c_str(), devKey.c_str(), devCode.c_str());
  f.close();
}

String randomStr(const char* alphabet, int len) {
  String s;
  int n = strlen(alphabet);
  for (int i = 0; i < len; i++) s += alphabet[ESP.random() % n];
  return s;
}

void loadCfg() {
  serverUrl = readKV("/cfg.txt", "url");
  devKey = readKV("/cfg.txt", "key");
  devCode = readKV("/cfg.txt", "code");
  if (serverUrl.isEmpty()) serverUrl = CUBO_URL;
  while (serverUrl.endsWith("/")) serverUrl.remove(serverUrl.length() - 1);
  if (devKey.length() < 32 || devCode.length() != 6) {
    devKey = randomStr("0123456789abcdef", 32);
    devCode = randomStr("ABCDEFGHJKMNPQRSTUVWXYZ23456789", 6);
    saveCfg();
  }
}

// Desligar/ligar 3x rápido = esquecer Wi-Fi
bool checkTripleBoot() {
  int n = readKV("/boot.txt", "n").toInt() + 1;
  File f = LittleFS.open("/boot.txt", "w");
  f.printf("n=%d\n", n >= 3 ? 0 : n);
  f.close();
  return n >= 3;
}

// ----------------------------------------------------------- tela
void backlight(int pct) {
  pct = constrain(pct, 0, 100);
  analogWrite(PIN_BL, 255 - pct * 255 / 100);
}

uint16_t hex565(const String& h) {
  long v = strtol(h.c_str(), nullptr, 16);
  return tft.color565((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF);
}

void textC(const char* s, int y, const uint8_t* font, uint16_t fg) {
  tft.loadFont(font);
  tft.setTextDatum(TC_DATUM);
  tft.setTextColor(fg, C_BG, true);
  tft.drawString(s, 120, y);
  tft.unloadFont();
}

void drawQR(const String& text, int top) {
  static const int caps[] = {0, 17, 32, 53, 78, 106, 134, 154, 192, 230, 271};
  int ver = 3;
  while (ver < 10 && caps[ver] < (int)text.length()) ver++;
  QRCode qr;
  uint8_t buf[qrcode_getBufferSize(10)];
  qrcode_initText(&qr, buf, ver, ECC_LOW, text.c_str());
  int scale = max(2, 140 / qr.size);
  int side = qr.size * scale, pad = scale * 2;
  int x0 = 120 - side / 2;
  tft.fillRoundRect(x0 - pad, top - pad, side + 2 * pad, side + 2 * pad, 6, TFT_WHITE);
  for (int y = 0; y < qr.size; y++)
    for (int x = 0; x < qr.size; x++)
      if (qrcode_getModule(&qr, x, y)) tft.fillRect(x0 + x * scale, top + y * scale, scale, scale, TFT_BLACK);
}

String qrUrl() { return serverUrl + "/c/" + devId + "?k=" + devCode; }

void screenQR(const char* title, const char* line1, const char* line2) {
  tft.fillScreen(C_BG);
  textC(title, 8, FontB20, C_TEXT);
  drawQR(qrUrl(), 42);
  textC(line1, 196, FontR15, C_TEXT);
  textC(line2, 218, FontR15, C_DIM);
  shownN = "";
}

void screenMsg(const char* title, const char* l1, const char* l2 = "", const char* l3 = "") {
  tft.fillScreen(C_BG);
  tft.fillCircle(120, 62, 26, C_ACC);
  tft.fillRoundRect(104, 52, 32, 20, 6, C_BG);
  tft.fillCircle(113, 62, 3, C_ACC);
  tft.fillCircle(127, 62, 3, C_ACC);
  textC(title, 104, FontB20, C_TEXT);
  textC(l1, 140, FontR15, C_DIM);
  textC(l2, 162, FontR15, C_DIM);
  textC(l3, 184, FontR15, C_DIM);
  shownN = "";
}

bool tftOut(int16_t x, int16_t y, uint16_t w, uint16_t h, uint16_t* bmp) {
  if (y >= tft.height()) return false;
  tft.pushImage(x, y, w, h, bmp);
  return true;
}

// x:y:tamanho:corTexto:corFundo:alinhamento
void drawClock(const String& spec) {
  if (spec.isEmpty() || spec == "-") return;
  time_t now = time(nullptr);
  if (now < 1700000000) return;  // relógio ainda não sincronizou
  now += tzOffset;
  struct tm t;
  gmtime_r(&now, &t);
  char buf[6];
  snprintf(buf, sizeof(buf), "%02d:%02d", t.tm_hour, t.tm_min);
  int p[3]; String parts[6]; int k = 0, from = 0;
  for (int i = 0; i <= (int)spec.length() && k < 6; i++)
    if (i == (int)spec.length() || spec[i] == ':') { parts[k++] = spec.substring(from, i); from = i + 1; }
  if (k < 6) return;
  p[0] = parts[0].toInt(); p[1] = parts[1].toInt(); p[2] = parts[2].toInt();
  uint16_t fg = hex565(parts[3]), bg = hex565(parts[4]);
  tft.loadFont(p[2] >= 40 ? FontB56 : FontB13);
  int w = tft.textWidth("88:88") + 4, hgt = tft.fontHeight();
  char al = parts[5].length() ? parts[5][0] : 'c';
  int bx = al == 'r' ? p[0] - w : al == 'l' ? p[0] : p[0] - w / 2;
  tft.fillRect(bx, p[1], w, hgt, bg);
  tft.setTextDatum(al == 'r' ? TR_DATUM : al == 'l' ? TL_DATUM : TC_DATUM);
  tft.setTextColor(fg, bg, true);
  tft.drawString(buf, p[0], p[1]);
  tft.unloadFont();
  lastMinute = t.tm_min;
}

String scrPath(const String& n) { return "/s_" + n + ".jpg"; }

bool showScreen(const Scr& s) {
  String path = scrPath(s.n);
  if (readKV("/idx.txt", s.n) != s.h || !LittleFS.exists(path)) return false;
  TJpgDec.drawFsJpg(0, 0, path.c_str(), LittleFS);
  shownN = s.n;
  shownH = s.h;
  drawClock(s.clk);
  return true;
}

// ----------------------------------------------------------- servidor
WiFiClient& client() { return serverUrl.startsWith("https") ? (WiFiClient&)tls : plain; }

void addHeaders(HTTPClient& http) {
  http.addHeader("X-Id", devId);
  http.addHeader("X-Key", devKey);
  http.addHeader("X-Fw", FW_VERSION);
  http.addHeader("X-Uid", uid);
  http.addHeader("X-Rssi", String(WiFi.RSSI()));
}

int doRegister() {
  HTTPClient http;
  http.begin(client(), serverUrl + "/api/d/register");
  http.setTimeout(15000);
  String body = "id=" + devId + "\nkey=" + devKey + "\ncode=" + devCode + "\nmodel=ultra\nfw=" FW_VERSION "\n";
  int code = http.POST(body);
  http.end();
  return code;
}

bool download(const Scr& s) {
  HTTPClient http;
  http.begin(client(), serverUrl + "/api/d/s?n=" + s.n + "&h=" + s.h);
  http.setTimeout(15000);
  addHeaders(http);
  const char* keep[] = {"X-H"};
  http.collectHeaders(keep, 1);
  int code = http.GET();
  if (code != 200) { http.end(); return false; }
  File f = LittleFS.open("/tmp.jpg", "w");
  int n = http.writeToStream(&f);
  f.close();
  String real = http.header("X-H");
  http.end();
  if (n <= 0) return false;
  LittleFS.remove(scrPath(s.n));
  LittleFS.rename("/tmp.jpg", scrPath(s.n));
  // atualiza o índice nome=hash
  String idx, line;
  File in = LittleFS.open("/idx.txt", "r");
  while (in && in.available()) {
    line = in.readStringUntil('\n');
    if (!line.startsWith(s.n + "=") && line.length() > 2) idx += line + "\n";
  }
  if (in) in.close();
  idx += s.n + "=" + (real.length() ? real : s.h) + "\n";
  File out = LittleFS.open("/idx.txt", "w");
  out.print(idx);
  out.close();
  return true;
}

void applyCommand(const String& cmd) {
  if (cmd == "wifi") {
    screenMsg("Esquecendo o Wi-Fi", "O cubo vai reiniciar e", "mostrar a rede " , apName.c_str());
    delay(1500);
    WiFiManager wm;
    wm.resetSettings();
    ESP.restart();
  } else if (cmd == "reboot") {
    ESP.restart();
  }
}

void updateFirmware(const String& ver) {
  if (triedFw == ver) return;
  triedFw = ver;
  screenMsg("Atualizando o cubo", "versão nova encontrada", "não desligue da tomada");
  ESPhttpUpdate.rebootOnUpdate(true);
  ESPhttpUpdate.update(client(), serverUrl + "/fw/ultra.bin", FW_VERSION);
  shownN = "";  // se falhou, volta a desenhar as telas
}

void poll() {
  HTTPClient http;
  http.begin(client(), serverUrl + "/api/d/m");
  http.setTimeout(12000);
  addHeaders(http);
  int code = http.GET();
  if (code == 404) { http.end(); doRegister(); nextPoll = millis() + 3000; return; }
  if (code != 200) {
    http.end();
    if (++fails >= 4) screenMsg("Sem conexão", "não consegui falar com o servidor", "tentando de novo...");
    nextPoll = millis() + 15000;
    return;
  }
  String body = http.getString();
  http.end();
  if (fails >= 4) shownN = "";
  fails = 0;

  Scr news[MAX_SCR]; int nn = 0;
  Scr np; bool npri = false;
  String st, cmd, fw;
  int from = 0;
  while (from < (int)body.length()) {
    int end = body.indexOf('\n', from);
    if (end < 0) end = body.length();
    String line = body.substring(from, end);
    from = end + 1;
    int eq = line.indexOf('=');
    if (eq <= 0) continue;
    String k = line.substring(0, eq), v = line.substring(eq + 1);
    if (k == "st") st = v;
    else if (k == "uid") uid = v;
    else if (k == "tz") tzOffset = v.toInt();
    else if (k == "bri") { int b = v.toInt(); if (b != brightness) { brightness = b; backlight(b); } }
    else if (k == "poll") pollSec = constrain(v.toInt(), 3, 600);
    else if (k == "rot") rotSec = constrain(v.toInt(), 3, 600);
    else if (k == "cmd") cmd = v;
    else if (k == "fw") fw = v;
    else if (k == "s" || k == "pri") {
      int a = v.indexOf('|'), b = v.indexOf('|', a + 1);
      if (a < 0 || b < 0) continue;
      Scr s{v.substring(0, a), v.substring(a + 1, b), v.substring(b + 1)};
      if (k == "pri") { np = s; npri = true; }
      else if (nn < MAX_SCR) news[nn++] = s;
    }
  }
  nextPoll = millis() + pollSec * 1000UL;
  if (cmd.length()) applyCommand(cmd);

  if (st == "u") {
    if (claimed || shownN != "#qr") {
      claimed = false;
      screenQR("Ative seu cubo", "Escaneie com o celular", "para começar");
      shownN = "#qr";
    }
    return;
  }
  claimed = true;
  if (fw.length()) updateFirmware(fw);

  // baixa o que mudou (primeiro a tela prioritária)
  if (npri && readKV("/idx.txt", np.n) != np.h) download(np);
  for (int i = 0; i < nn; i++)
    if (readKV("/idx.txt", news[i].n) != news[i].h) download(news[i]);
  for (int i = 0; i < nn; i++) scr[i] = news[i];
  nScr = nn;
  pri = np;
  hasPri = npri;
}

// ----------------------------------------------------------- setup / loop
void setup() {
  Serial.begin(115200);
  pinMode(PIN_BL, OUTPUT);
  backlight(0);
  tft.init();
  tft.setRotation(0);
  tft.fillScreen(C_BG);
  TJpgDec.setJpgScale(1);
  TJpgDec.setSwapBytes(true);
  TJpgDec.setCallback(tftOut);
  backlight(brightness);

  if (!LittleFS.begin()) { LittleFS.format(); LittleFS.begin(); }
  char id[8];
  snprintf(id, sizeof(id), "C%06X", ESP.getChipId() & 0xFFFFFF);
  devId = id;
  apName = "Cubo-" + devId.substring(devId.length() - 4);
  loadCfg();
  tls.setInsecure();
  tls.setSession(&tlsSession);

  WiFiManager wm;
  if (checkTripleBoot()) {
    screenMsg("Wi-Fi apagado", "vamos configurar de novo");
    wm.resetSettings();
    delay(1200);
  }
  wm.setTitle("Cubo das IAs");
  wm.setDarkMode(true);
  std::vector<const char*> menu = {"wifi", "exit"};
  wm.setConfigPortalTimeout(600);
  wm.setConnectTimeout(25);

  WiFiManagerParameter pUrl("url", "Endereço do site do cubo (ex.: https://cubo.vercel.app)",
                            serverUrl.c_str(), 120);
  bool prep = serverUrl.isEmpty();
  if (prep) {
    // Modo preparação (feito uma vez por quem grava o firmware): informa o endereço do site
    menu = {"wifi", "param", "exit"};
    wm.addParameter(&pUrl);
    wm.setBreakAfterConfig(true);
    screenMsg("Modo preparação", ("Entre na rede " + apName).c_str(), "abra 192.168.4.1 e informe",
              "o endereço do site do cubo");
  }
  wm.setMenu(menu);
  wm.setAPCallback([](WiFiManager*) {
    if (serverUrl.isEmpty()) return;
    screenQR("Vamos começar", "Escaneie com o celular", ("Wi-Fi do cubo: " + apName).c_str());
  });
  if (!prep) screenMsg("Conectando...", "procurando o Wi-Fi");

  bool ok = prep ? wm.startConfigPortal(apName.c_str()) : wm.autoConnect(apName.c_str());
  if (prep) {
    serverUrl = String(pUrl.getValue());
    serverUrl.trim();
    while (serverUrl.endsWith("/")) serverUrl.remove(serverUrl.length() - 1);
    saveCfg();
    ESP.restart();
  }
  if (!ok) ESP.restart();  // ninguém configurou em 10 min: reinicia e tenta o Wi-Fi salvo de novo

  screenMsg("Conectado!", WiFi.SSID().c_str(), "falando com o servidor...");
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  for (int i = 0; i < 5; i++) {
    int code = doRegister();
    if (code == 200) break;
    if (code == 409) {
      screenMsg("Cubo com outro dono", "peça para liberar este cubo", "no painel admin", devId.c_str());
      delay(60000);
      ESP.restart();
    }
    delay(3000);
  }
  nextPoll = 0;
}

void loop() {
  unsigned long now = millis();
  if (!bootCleared && now > 8000) {  // passou dos 8 s: zera o contador de "liga/desliga 3x"
    File f = LittleFS.open("/boot.txt", "w");
    f.print("n=0\n");
    f.close();
    bootCleared = true;
  }
  if (WiFi.status() == WL_CONNECTED && (long)(now - nextPoll) >= 0) poll();
  if (!claimed || fails >= 4) { delay(50); return; }

  const Scr* want = nullptr;
  if (hasPri) {
    want = &pri;
  } else if (nScr > 0) {
    if ((long)(now - nextRot) >= 0 || shownN.isEmpty() || shownN == "#qr") {
      rotIdx = (shownN.isEmpty() || shownN == "#qr") ? 0 : (rotIdx + 1) % nScr;
      nextRot = now + rotSec * 1000UL;
      shownN = "";
    }
    want = &scr[min(rotIdx, nScr - 1)];
  }
  static unsigned long lastTry = 0;
  if (want && (want->n != shownN || want->h != shownH)) {
    if (now - lastTry > 1000) {
      lastTry = now;
      if (!showScreen(*want) && !hasPri) nextRot = now;  // ainda não baixou: pula
    }
  } else if (want) {
    time_t t = time(nullptr) + tzOffset;
    struct tm tmv;
    gmtime_r(&t, &tmv);
    if (tmv.tm_min != lastMinute) drawClock(want->clk);
  }
  delay(50);
}
