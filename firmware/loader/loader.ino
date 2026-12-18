/*
  Instalador do Cubo (SmallTV Ultra). Pequeno o bastante para passar pela página de atualização
  do firmware de fábrica. Depois de gravado, cria a rede "Cubo-Instalador"; entre nela e envie
  o cubo-ultra.bin em http://192.168.4.1/update.
*/
#include <ESP8266WiFi.h>
#include <ESP8266WebServer.h>
#include <ESP8266HTTPUpdateServer.h>
#include <TFT_eSPI.h>

TFT_eSPI tft;
ESP8266WebServer server(80);
ESP8266HTTPUpdateServer updater;

void setup() {
  pinMode(5, OUTPUT);
  digitalWrite(5, LOW);  // luz de fundo ligada (ativa em nível baixo)
  tft.init();
  tft.fillScreen(TFT_BLACK);
  tft.setTextColor(TFT_ORANGE, TFT_BLACK);
  tft.setTextDatum(TC_DATUM);
  tft.drawString("Instalador do Cubo", 120, 30, 4);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.drawString("1. Entre na rede Wi-Fi", 120, 90, 2);
  tft.setTextColor(TFT_GREEN, TFT_BLACK);
  tft.drawString("Cubo-Instalador", 120, 110, 4);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.drawString("2. Abra no navegador", 120, 150, 2);
  tft.setTextColor(TFT_GREEN, TFT_BLACK);
  tft.drawString("192.168.4.1/update", 120, 170, 4);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.drawString("3. Envie o cubo-ultra.bin", 120, 210, 2);
  WiFi.mode(WIFI_AP);
  WiFi.softAP("Cubo-Instalador");
  updater.setup(&server, "/update");
  server.on("/", []() { server.sendHeader("Location", "/update"); server.send(302); });
  server.begin();
}

void loop() { server.handleClient(); }
