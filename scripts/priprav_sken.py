#!/usr/bin/env python3
"""Připraví skeny ke čtení: přehled strany a překrývající se zvětšené výřezy.

  python priprav_sken.py skeny/ -o vyrezy
  python priprav_sken.py sken.jpg -o vyrezy --sloupce 2 --radky 5
  python priprav_sken.py sken.jpg -o vyrezy --vyrez 10,40,55,50 --kontrast

Vstupem jsou obrázky, PDF nebo složky. Vyžaduje Pillow, pro PDF i PyMuPDF.
"""
import argparse
import math
import re
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

OBRAZKY = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp", ".jp2"}
MAX_HRANA = 2000   # delší strana výstupu v px; větší obraz by se stejně zmenšil
MAX_ZVETSENI = 10  # malé skeny je potřeba zvětšit víc, strop jinak drží MAX_HRANA
PREKRYV = 0.12     # aby řádek na hraně výřezu byl vždy někde celý

Image.MAX_IMAGE_PIXELS = None


def prirozene(cesta):
    return [int(c) if c.isdigit() else c.casefold()
            for c in re.split(r"(\d+)", str(cesta))]


def soubory(cesty):
    vysledek = []
    for text in cesty:
        cesta = Path(text)
        if cesta.is_dir():
            vysledek += sorted((c for c in cesta.iterdir()
                                if c.suffix.lower() in OBRAZKY | {".pdf"}), key=prirozene)
        elif cesta.is_file():
            vysledek.append(cesta)
        else:
            sys.exit(f"CHYBA: vstup neexistuje: {cesta}")
    if not vysledek:
        sys.exit("CHYBA: žádný obrázek ani PDF")
    return vysledek


def strany(cesta):
    """Vrací dvojice (název, obrázek)."""
    if cesta.suffix.lower() != ".pdf":
        with Image.open(cesta) as obr:
            yield cesta.stem, ImageOps.exif_transpose(obr).convert("RGB")
        return
    try:
        import fitz
    except ImportError:
        sys.exit("CHYBA: pro PDF je potřeba PyMuPDF (pip install pymupdf)")
    with fitz.open(cesta) as pdf:
        for i, strana in enumerate(pdf, 1):
            pix = strana.get_pixmap(dpi=300, alpha=False)
            yield (f"{cesta.stem}_s{i:03d}",
                   Image.frombytes("RGB", (pix.width, pix.height), pix.samples))


def zvyrazni(obr):
    """Šedá s odečteným pozadím: potlačí zažloutlý papír, stíny a skvrny."""
    seda = ImageOps.grayscale(obr)
    pozadi = seda.filter(ImageFilter.GaussianBlur(max(10, min(seda.size) / 25)))
    return ImageOps.autocontrast(ImageChops.subtract(seda, pozadi, offset=215),
                                 cutoff=(0.5, 2))


def uloz(obr, cesta, kontrast=False, zvetsit=True):
    if kontrast:
        obr = zvyrazni(obr)
    pomer = MAX_HRANA / max(obr.size)
    pomer = min(pomer, MAX_ZVETSENI if zvetsit else 1)
    if pomer != 1:
        obr = obr.resize([max(1, round(x * pomer)) for x in obr.size], Image.LANCZOS)
    obr.save(cesta, quality=92)


def useky(pocet):
    """Rozdělí 0–1 na překrývající se úseky."""
    delka = 1 / (pocet - (pocet - 1) * PREKRYV)
    return [(i * delka * (1 - PREKRYV), min(1, i * delka * (1 - PREKRYV) + delka))
            for i in range(pocet)]


def vyrez(obr, x0, y0, x1, y1):
    s, v = obr.size
    return obr.crop((int(x0 * s), int(y0 * v), math.ceil(x1 * s), math.ceil(y1 * v)))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("vstup", nargs="+")
    p.add_argument("-o", "--vystup", type=Path, required=True, help="složka pro výřezy")
    p.add_argument("--sloupce", type=int, help="výřezů vedle sebe (jinak automaticky)")
    p.add_argument("--radky", type=int, help="výřezů pod sebou (jinak automaticky)")
    p.add_argument("--vyrez", help="jediný výřez x0,y0,x1,y1 v procentech strany")
    p.add_argument("--kontrast", action="store_true", help="stupně šedi a zvýrazněný inkoust")
    a = p.parse_args()

    oblast = None
    if a.vyrez:
        try:
            oblast = [float(x) / 100 for x in a.vyrez.split(",")]
            x0, y0, x1, y1 = oblast
        except ValueError:
            sys.exit("CHYBA: --vyrez čeká čtyři čísla x0,y0,x1,y1")
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            sys.exit("CHYBA: --vyrez musí být v rozsahu 0–100 a x0<x1, y0<y1")
    if any(n is not None and n < 1 for n in (a.sloupce, a.radky)):
        sys.exit("CHYBA: --sloupce a --radky musí být aspoň 1")

    a.vystup.mkdir(parents=True, exist_ok=True)
    for soubor in soubory(a.vstup):
        for nazev, obr in strany(soubor):
            s, v = obr.size
            print(f"{nazev} ({s}×{v} px)")
            if oblast:
                cil = a.vystup / f"{nazev}_vyrez_{a.vyrez.replace(',', '-')}.jpg"
                uloz(vyrez(obr, *oblast), cil, a.kontrast)
                print(f"  {cil}")
                continue
            cil = a.vystup / f"{nazev}_prehled.jpg"
            uloz(obr, cil, a.kontrast, zvetsit=False)
            print(f"  {cil}  celá strana")
            # Snímek na šířku je skoro vždy dvoustrana. Výřezy jsou širší než vyšší,
            # aby v nich záznam zůstal celý na řádku.
            sloupcu = a.sloupce or (2 if s > 1.15 * v else 1)
            radku = a.radky or max(1, math.ceil(v / (s / sloupcu) / 0.6))
            for r, (y0, y1) in enumerate(useky(radku), 1):
                for c, (x0, x1) in enumerate(useky(sloupcu), 1):
                    cil = a.vystup / f"{nazev}_r{r}_s{c}.jpg"
                    uloz(vyrez(obr, x0, y0, x1, y1), cil, a.kontrast)
                    print(f"  {cil}  x {x0:.0%}–{x1:.0%}, y {y0:.0%}–{y1:.0%}")


if __name__ == "__main__":
    main()
