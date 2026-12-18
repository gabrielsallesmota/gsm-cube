#!/usr/bin/env python3
"""Gera fontes suavizadas (formato .vlw do TFT_eSPI) a partir da DejaVu Sans, como arrays em PROGMEM.

  python3 make_fonts.py   ->   ../cubo/fonts.h
"""
import os
import struct

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "..", "cubo_srv", "fonts")
TEXT = "".join(chr(c) for c in range(32, 127)) + "ÀÁÂÃÇÉÊÍÓÔÕÚàáâãçéêíóôõúü·…–✓"
DIGITS = " 0123456789:"

SPECS = [  # nome, arquivo, tamanho, caracteres
    ("FontB13", "DejaVuSans-Bold.ttf", 13, TEXT),
    ("FontR15", "DejaVuSans.ttf", 15, TEXT),
    ("FontB20", "DejaVuSans-Bold.ttf", 20, TEXT),
    ("FontB56", "DejaVuSans-Bold.ttf", 56, DIGITS),
]


def vlw(path, size, chars):
    f = ImageFont.truetype(path, size)
    ascent, descent = f.getmetrics()
    glyphs, bitmaps = [], []
    for ch in sorted(set(chars), key=ord):
        adv = round(f.getlength(ch))
        x0, y0, x1, y1 = f.getbbox(ch, anchor="ls")
        w, h = max(0, x1 - x0), max(0, y1 - y0)
        if ch == " " or w == 0 or h == 0:
            glyphs.append((ord(ch), 0, 0, adv, 0, 0))
            bitmaps.append(b"")
            continue
        im = Image.new("L", (w, h), 0)
        ImageDraw.Draw(im).text((-x0, -y0), ch, font=f, fill=255, anchor="ls")
        glyphs.append((ord(ch), h, w, adv, -y0, x0))
        bitmaps.append(im.tobytes())
    out = struct.pack(">6i", len(glyphs), 11, size, 0, ascent, descent)
    for g in glyphs:
        out += struct.pack(">7i", *g, 0)
    return out + b"".join(bitmaps)


def main():
    lines = ["// Gerado por tools/make_fonts.py a partir da DejaVu Sans (licença livre, ver cubo_srv/fonts).",
             "#pragma once", "#include <pgmspace.h>", ""]
    for name, file, size, chars in SPECS:
        data = vlw(os.path.join(FONTS, file), size, chars)
        lines.append(f"const uint8_t {name}[] PROGMEM = {{  // {len(data)} bytes")
        for i in range(0, len(data), 24):
            lines.append("  " + ",".join(str(b) for b in data[i:i + 24]) + ",")
        lines.append("};\n")
        print(name, len(data), "bytes")
    open(os.path.join(HERE, "..", "cubo", "fonts.h"), "w").write("\n".join(lines))


if __name__ == "__main__":
    main()
