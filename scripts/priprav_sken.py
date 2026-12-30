#!/usr/bin/env python3
"""Připraví skeny ke čtení: přehled strany a překrývající se zvětšené výřezy.

  python priprav_sken.py skeny/ -o vyrezy
  python priprav_sken.py sken.jpg -o vyrezy --prehled
  python priprav_sken.py sken.jpg -o vyrezy --sloupce 2 --radky 5
  python priprav_sken.py sken.jpg -o vyrezy --vyrez 10,40,55,50 --vyrez 55,40,98,50
  python priprav_sken.py skeny/ -o vyrezy --zaznamy cteni/0012.json
  python priprav_sken.py skeny/ -o vyrezy --zaznamy data.json --vzorek 20
  python priprav_sken.py skeny/ -o vyrezy --zaznamy data.json --nejiste
  python priprav_sken.py skeny/ -o vyrezy --zaznamy cteni/ --porovnej 0012-3,0044-1
  python priprav_sken.py --uklid vyrezy/ctenar_1

--zaznamy vyřízne každý záznam podle uložených souřadnic a nakreslí je do přehledu.
--porovnej dá vybrané záznamy pod sebe do jednoho obrázku.
--uklid smaže výřezy, které skript v té složce vyrobil; skenů ani jiných souborů se nedotkne.

Vstupem jsou obrázky, PDF nebo složky. Vyžaduje Pillow, pro PDF i PyMuPDF.
"""
import argparse
import json
import math
import random
import re
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

OBRAZKY = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp", ".jp2"}
MAX_HRANA = 2000   # delší strana výstupu v px; větší obraz by se stejně zmenšil
MAX_ZVETSENI = 16  # malé skeny je potřeba zvětšit víc, strop jinak drží MAX_HRANA
OKRAJ = 1.0       # o kolik % přesahuje výřez záznamu uložené souřadnice
KVALITA = 80
ZNACKA = ".vyrezy"  # složka výřezů založená tímto skriptem, smí se uklidit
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


def uloz(obr, cesta, kontrast=False, nejvic=MAX_ZVETSENI):
    if kontrast:
        obr = zvyrazni(obr)
    pomer = MAX_HRANA / max(obr.size)
    pomer = min(pomer, nejvic)
    if pomer != 1:
        obr = obr.resize([max(1, round(x * pomer)) for x in obr.size], Image.LANCZOS)
    obr.save(cesta, quality=KVALITA)


def useky(pocet):
    """Rozdělí 0–1 na překrývající se úseky."""
    delka = 1 / (pocet - (pocet - 1) * PREKRYV)
    return [(i * delka * (1 - PREKRYV), min(1, i * delka * (1 - PREKRYV) + delka))
            for i in range(pocet)]


def vyrez(obr, x0, y0, x1, y1):
    s, v = obr.size
    return obr.crop((int(x0 * s), int(y0 * v), math.ceil(x1 * s), math.ceil(y1 * v)))


def casti(sirka, nejvic=4):
    """Kolik kusů vedle sebe, aby se písmo nezmenšovalo; malý sken aspoň na dva."""
    return min(nejvic, max(2, math.ceil(sirka / 1400)))


def nacti_zaznamy(cesta):
    """Vrátí {(soubor skenu, stránka PDF): [záznamy]} z hlavního JSON, čtení i složky čtení."""
    if cesta.is_dir():  # id jako v hlavním JSON: 0012-3
        podle = {}
        for soubor in sorted(cesta.glob("*.json")):
            for klic, zaznamy in nacti_zaznamy(soubor).items():
                podle.setdefault(klic, []).extend(
                    (f"{soubor.stem}-{i}", v, z) for i, v, z in zaznamy)
        return podle
    try:
        data = json.loads(cesta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        sys.exit(f"CHYBA: {cesta}: nelze načíst ({e})")
    skeny = {s["id"]: s for s in data["skeny"]} if "skeny" in data else {None: data["sken"]}
    podle = {}
    for z in data["zaznamy"]:
        s = skeny[z.get("sken")]
        for v in z["vyrez"]:
            klic = (v.get("sken", s["soubor"]), None if "sken" in v else s.get("stranka_pdf"))
            podle.setdefault(klic, []).append((str(z["id"]), v, z))
    return podle


def popis_zaznamu(z):
    """Všechny hodnoty záznamu na řádek, k porovnání s obrazem."""
    def hodnoty(cesta, v):
        if isinstance(v, dict):
            if set(v) == {"orig", "norm"}:
                yield f"{cesta}: {v['orig']} → {v['norm']}"
            else:
                for k, x in v.items():
                    if k != "id":
                        yield from hodnoty(f"{cesta}.{k}" if cesta else k, x)
        elif isinstance(v, list):
            for i, x in enumerate(v, 1):
                yield from hodnoty(f"{cesta}[{x.get('id', i) if isinstance(x, dict) else i}]", x)
        else:
            yield f"{cesta}: {v}"
    return " | ".join(hodnoty("", {k: v for k, v in z.items()
                                   if k not in ("vyrez", "sken", "poradi", "strana", "typ")}))


def nejista_pole(z):
    """Pole s otazníkem; jina_cteni a poznámky k nim jen patří."""
    popis = popis_zaznamu({k: v for k, v in z.items() if k not in ("jina_cteni", "poznamky")})
    return [cast for cast in popis.split(" | ") if "?" in cast]


def vyrizni_zaznamy(podle, skeny, slozka, kontrast, vzorek, nejiste):
    vse = sorted({i for seznam in podle.values() for i, _, z in seznam
                  if not nejiste or nejista_pole(z)}, key=prirozene)
    if nejiste:
        print(f"Záznamů s otazníkem: {len(vse)}")
    vybrane = set(random.sample(vse, min(vzorek, len(vse))) if vzorek else vse)
    nalezeno, vypsane = set(), set()
    for soubor in skeny:
        strana_pdf = 0
        for nazev, obr in strany(soubor):
            strana_pdf += 1
            klic = (soubor.name, strana_pdf if soubor.suffix.lower() == ".pdf" else None)
            zaznamy = [x for x in podle.get(klic, []) if x[0] in vybrane]
            if not zaznamy:
                continue
            nalezeno.add(klic)
            print(f"{nazev} ({obr.width}×{obr.height} px)")
            for poradi, (id_, v, z) in enumerate(zaznamy):
                x0, x1 = max(0, v["x0"] - OKRAJ) / 100, min(100, v["x1"] + OKRAJ) / 100
                y0, y1 = max(0, v["y0"] - OKRAJ) / 100, min(100, v["y1"] + OKRAJ) / 100
                if vzorek and id_ not in vypsane:
                    print(f"  VZOREK {id_}: {popis_zaznamu(z)}")
                if nejiste and id_ not in vypsane:
                    print(f"  NEJISTÉ {id_}: {' | '.join(nejista_pole(z))}")
                    for j in z.get("jina_cteni", []):
                        print(f"    možné i: {j['pole']} = {j['cteni']}")
                vypsane.add(id_)
                for c, (a, b) in enumerate(useky(casti((x1 - x0) * obr.width)), 1):
                    dil = f"{poradi + 1}{'abcd'[c - 1]}{'_k' if kontrast else ''}"
                    cil = slozka / f"{nazev}_z{id_}_{dil}.jpg"
                    uloz(vyrez(obr, x0 + a * (x1 - x0), y0, x0 + b * (x1 - x0), y1), cil, kontrast)
                    print(f"  {cil}  záznam {id_}")
            if not (vzorek or nejiste):
                cil = slozka / f"{nazev}_ramecky.jpg"
                nakresli(obr, zaznamy).save(cil, quality=KVALITA)
                print(f"  {cil}  přehled s výřezy")
    chybi = [s for (s, _), x in podle.items() if {i for i, _, _ in x} & vybrane
             and s not in {n for n, _ in nalezeno}]
    if chybi:
        sys.exit("CHYBA: ve vstupu chybějí skeny: " + ", ".join(sorted(set(chybi))))


def porovnej(podle, skeny, slozka, idcka):
    """Vybrané záznamy z různých skenů pod sebou, každý s číslem."""
    pasy, sirka = {}, 1800
    for soubor in skeny:
        potreba = {k for k in podle if k[0] == soubor.name
                   and any(i in idcka for i, _, _ in podle[k])}
        if not potreba:
            continue
        for strana_pdf, (_, obr) in enumerate(strany(soubor), 1):
            klic = (soubor.name, strana_pdf if soubor.suffix.lower() == ".pdf" else None)
            for id_, v, _ in podle.get(klic, []):
                if id_ in idcka:
                    kus = vyrez(obr, max(0, v["x0"] - OKRAJ) / 100, max(0, v["y0"] - OKRAJ) / 100,
                                min(100, v["x1"] + OKRAJ) / 100, min(100, v["y1"] + OKRAJ) / 100)
                    pasy.setdefault(id_, []).append(
                        kus.resize((sirka, round(kus.height * sirka / kus.width)), Image.LANCZOS))
    chybi = [i for i in idcka if i not in pasy]
    if chybi:
        sys.exit("CHYBA: záznam nebo jeho sken tu není: " + ", ".join(chybi))
    vyska = sum(p.height + 40 for i in idcka for p in pasy[i])
    list_ = Image.new("RGB", (sirka, vyska), "white")
    kresba, pismo, y = ImageDraw.Draw(list_), ImageFont.load_default(size=28), 0
    for i in idcka:
        for pas in pasy[i]:
            kresba.text((10, y + 3), i, fill="#d00000", font=pismo)
            list_.paste(pas, (0, y + 40))
            y += pas.height + 40
    cil = slozka / f"porovnani_{'_'.join(idcka[:4])}.jpg"
    if list_.height > 3000:
        print("POZOR: obrázek je vysoký, písmo se zmenší; porovnávej méně záznamů najednou")
    list_.save(cil, quality=KVALITA)
    print(f"  {cil}")


def uklid(slozka):
    if not (slozka / ZNACKA).is_file():
        sys.exit(f"CHYBA: {slozka} nezaložil tento skript, nic nemažu")
    smazano = [s for s in slozka.glob("*.jpg") if s.is_file()]
    velikost = sum(s.stat().st_size for s in smazano)
    for s in smazano:
        s.unlink()
    print(f"Smazáno výřezů: {len(smazano)} ({velikost / 1e6:.0f} MB)")


def nakresli(obr, zaznamy):
    pomer = min(MAX_HRANA / max(obr.size), 3)
    obr = obr.resize([round(x * pomer) for x in obr.size], Image.LANCZOS)
    kresba, pismo = ImageDraw.Draw(obr), ImageFont.load_default(size=max(obr.size) // 50)
    for i, (id_, v, _) in enumerate(zaznamy):
        barva = ("#d00000", "#0050d0")[i % 2]
        x0, x1 = (v[k] / 100 * obr.width for k in ("x0", "x1"))
        y0, y1 = (v[k] / 100 * obr.height for k in ("y0", "y1"))
        kresba.rectangle((x0, y0, x1, y1), outline=barva, width=3)
        kresba.text((x0 + 6, y0 + 4), id_, fill=barva, font=pismo)
    return obr


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("vstup", nargs="*")
    p.add_argument("-o", "--vystup", type=Path, help="složka pro výřezy")
    p.add_argument("--prehled", action="store_true", help="jen celá strana, bez výřezů")
    p.add_argument("--sloupce", type=int, help="výřezů vedle sebe (jinak automaticky)")
    p.add_argument("--radky", type=int, help="výřezů pod sebou (jinak automaticky)")
    p.add_argument("--vyrez", action="append", metavar="x0,y0,x1,y1",
                   help="výřez v procentech skenu; lze zadat vícekrát")
    p.add_argument("--zaznamy", type=Path, metavar="JSON",
                   help="vyříznout záznamy podle souřadnic ze čtení nebo hlavního JSON")
    p.add_argument("--vzorek", type=int, default=0, metavar="N",
                   help="k --zaznamy: jen N náhodných záznamů i s přepisem")
    p.add_argument("--nejiste", action="store_true",
                   help="k --zaznamy: jen záznamy s otazníkem a výpis nejistých polí")
    p.add_argument("--porovnej", metavar="ID,ID…",
                   help="k --zaznamy: tyto záznamy pod sebou v jednom obrázku")
    p.add_argument("--uklid", type=Path, metavar="SLOŽKA", help="smazat vyrobené výřezy")
    p.add_argument("--kontrast", action="store_true", help="stupně šedi a zvýrazněný inkoust")
    a = p.parse_args()

    if a.uklid:
        uklid(a.uklid)
        return
    if not a.vstup or not a.vystup:
        p.error("chybí sken nebo -o SLOŽKA")
    oblasti = []
    for text in a.vyrez or []:
        try:
            x0, y0, x1, y1 = oblast = [float(x) / 100 for x in text.split(",")]
        except ValueError:
            sys.exit("CHYBA: --vyrez čeká čtyři čísla x0,y0,x1,y1")
        oblasti.append((text, oblast))
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            sys.exit("CHYBA: --vyrez musí být v rozsahu 0–100 a x0<x1, y0<y1")
    if any(n is not None and n < 1 for n in (a.sloupce, a.radky)):
        sys.exit("CHYBA: --sloupce a --radky musí být aspoň 1")

    if (a.vzorek or a.nejiste or a.porovnej) and not a.zaznamy:
        sys.exit("CHYBA: --vzorek, --nejiste a --porovnej patří k --zaznamy")
    a.vystup.mkdir(parents=True, exist_ok=True)
    if not any(a.vystup.iterdir()):  # jen vlastní prázdnou složku, nikdy složku skenů
        (a.vystup / ZNACKA).touch()
    if a.porovnej:
        porovnej(nacti_zaznamy(a.zaznamy), soubory(a.vstup), a.vystup,
                 [i.strip() for i in a.porovnej.split(",")])
        return
    if a.zaznamy:
        vyrizni_zaznamy(nacti_zaznamy(a.zaznamy), soubory(a.vstup), a.vystup, a.kontrast, a.vzorek,
                        a.nejiste)
        return
    pripona = "_k.jpg" if a.kontrast else ".jpg"  # nepřepíše výřez bez zvýraznění
    for soubor in soubory(a.vstup):
        for nazev, obr in strany(soubor):
            s, v = obr.size
            print(f"{nazev} ({s}×{v} px)")
            for text, oblast in oblasti:
                cil = a.vystup / f"{nazev}_vyrez_{text.replace(',', '-')}{pripona}"
                uloz(vyrez(obr, *oblast), cil, a.kontrast)
                print(f"  {cil}")
            if oblasti:
                continue
            cil = a.vystup / f"{nazev}_prehled{pripona}"
            uloz(obr, cil, a.kontrast, 3)
            print(f"  {cil}  celá strana")
            if a.prehled:
                continue
            # Snímek na šířku je skoro vždy dvoustrana. Výřezy jsou širší než vyšší,
            # aby v nich záznam zůstal celý na řádku.
            sloupcu = a.sloupce or (2 if s > 1.15 * v or s < 1500 else 1)
            radku = a.radky or max(1, math.ceil(v / (s / sloupcu) / 0.6))
            for r, (y0, y1) in enumerate(useky(radku), 1):
                for c, (x0, x1) in enumerate(useky(sloupcu), 1):
                    cil = a.vystup / f"{nazev}_r{r}_s{c}{pripona}"
                    uloz(vyrez(obr, x0, y0, x1, y1), cil, a.kontrast)
                    print(f"  {cil}  x {x0:.0%}–{x1:.0%}, y {y0:.0%}–{y1:.0%}")


if __name__ == "__main__":
    main()
