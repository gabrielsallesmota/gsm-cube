#!/bin/sh
# Compila o firmware do cubo e o instalador para o GeekMagic SmallTV Ultra.
#   ./build.sh https://seu-cubo.vercel.app
# Precisa do arduino-cli com o pacote esp8266 3.1.2 e as bibliotecas:
#   TFT_eSPI, TJpg_Decoder, WiFiManager (tzapu), QRCode (ricmoo)
set -e
URL="${1:-}"
CLI="${ARDUINO_CLI:-arduino-cli}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/dist"
mkdir -p "$OUT"
FQBN="esp8266:esp8266:generic:eesz=4M1M,xtal=160,ip=lm2f,baud=115200"
TFT="-DUSER_SETUP_LOADED=1 -DST7789_DRIVER=1 -DTFT_WIDTH=240 -DTFT_HEIGHT=240 -DTFT_MOSI=13 -DTFT_SCLK=14 -DTFT_CS=15 -DTFT_DC=0 -DTFT_RST=2 -DTFT_SPI_MODE=SPI_MODE3 -DTFT_RGB_ORDER=1 -DSPI_FREQUENCY=40000000 -DLOAD_GLCD=1 -DLOAD_FONT2=1 -DLOAD_FONT4=1 -DSMOOTH_FONT=1"
FLAGS="$TFT -DLANG_PT_BR=1"
[ -n "$URL" ] && FLAGS="$FLAGS -DCUBO_URL=\"$URL\""

$CLI compile --fqbn "$FQBN" --build-property "compiler.cpp.extra_flags=$FLAGS" \
  --output-dir "$HERE/build/cubo" "$HERE/cubo"
cp "$HERE/build/cubo/cubo.ino.bin" "$OUT/cubo-ultra.bin"

$CLI compile --fqbn "$FQBN" --build-property "compiler.cpp.extra_flags=$TFT" \
  --output-dir "$HERE/build/loader" "$HERE/loader"
cp "$HERE/build/loader/loader.ino.bin" "$OUT/cubo-instalador.bin"
ls -l "$OUT"
