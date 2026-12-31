#!/usr/bin/env python3
"""Připraví skeny ke čtení: přehled strany a překrývající se zvětšené výřezy.

  python priprav_sken.py skeny/ -o vyrezy
  python priprav_sken.py sken.jpg -o vyrezy --prehled
  python priprav_sken.py sken.jpg -o vyrezy --sloupce 2 --radky 5
  python priprav_sken.py sken.jpg -o vyrezy --vyrez 10,40,55,50 --vyrez 55,40,98,50
  python priprav_sken.py sken.jpg -o vyrezy --vyrez 10,40,55,50 --vyrez 55,40,98,50 --list
  python priprav_sken.py skeny/ -o vyrezy --zaznamy cteni/0012.json
  python priprav_sken.py sken.jpg -o vyrezy --pasy 3-29,36-47,52-74,82-92
  python priprav_sken.py skeny/ -o vyrezy --zaznamy cteni/0012.json --pasy 3-29,36-47,52-74,82-92
  python priprav_sken.py skeny/ -o vyrezy --zaznamy data.json --vzorek 20
  python priprav_sken.py skeny/ -o vyrezy --zaznamy data.json --nejiste --list
  python priprav_sken.py skeny/ -o vyrezy --zaznamy cteni/ --porovnej 0012-3,0044-1
  python priprav_sken.py --uklid vyrezy/ctenar_1

--zaznamy vyřízne každý záznam podle uložených souřadnic a nakreslí je do přehledu.
--list složí výřezy do společných listů, každý s popiskem; drobný výřez pak nezabere celý obrázek.
--pasy vezme ze strany jen tyto svislé pásy (procenta) a složí je v celku do listů. Na okraji je
  stupnice výšky v procentech, se --zaznamy místo ní čísla záznamů u jejich horní hrany.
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
LIST = (2000, 1790)  # větší list by se při čtení zmenšil
PRUH_VYSKA, PRUH_PLOCHA = 2560, 3_600_000  # totéž pro úzký a vysoký list
LIST_ZVETSENI = 0.9  # u skenu širokého 5000 px; stejně velké písmo jako výřez poloviny strany
LIST_DRUHE = 1.4      # druhé čtení větším písmem; pásy se zvětší nejvýš na šířku listu
LIST_SLOVA = 2.2      # jednotlivá slova; větší zvětšení už nic nového neukáže
MAX_PREHLED = 1000  # přehled u listů je jen na kontrolu, že nic nezůstalo mimo pásy
MAX_RAMECKY = 1400  # rámečky se nečtou, jen kontrolují
REZERVA = 0.01    # o kolik se pás sám rozšíří, aby linka ani číslice u ní nezůstala za okrajem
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


def strany(cesta, jen=None):
    """Vrací dvojice (název, obrázek). jen = čísla stránek PDF, ostatní se nevykreslí."""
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
            if jen and i not in jen:
                continue
            pix = strana.get_pixmap(dpi=300, alpha=False)
            yield (f"{cesta.stem}_s{i:03d}",
                   Image.frombytes("RGB", (pix.width, pix.height), pix.samples))


def potrebne_strany(soubor, podle, idcka):
    """Otevře jen skeny a stránky, na kterých některý z vybraných záznamů je."""
    pdf = soubor.suffix.lower() == ".pdf"
    cisla = sorted(s or 0 for (nazev, s), zaznamy in podle.items()
                   if nazev == soubor.name and (s is not None) == pdf
                   and any(i in idcka for i, _, _ in zaznamy))
    if cisla:
        for cislo, (nazev, obr) in zip(cisla, strany(soubor, cisla)):
            yield (soubor.name, cislo if pdf else None), nazev, obr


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


def na_list(obr, zakladni, sken, zvetseni, kontrast):
    """Výřez ve velikosti pro list."""
    if kontrast:
        obr = zvyrazni(obr).convert("RGB")
    pomer = min(zvetseni or zakladni * 5000 / max(sken.size), MAX_ZVETSENI,
                LIST[0] / obr.width, (LIST[1] - 26) / obr.height)
    return obr.resize([max(1, round(x * pomer)) for x in obr.size], Image.LANCZOS)


def vedle_sebe(kusy):
    vysledek = Image.new("RGB", (sum(k.width + 8 for k in kusy) - 8, kusy[0].height), "#d00000")
    x = 0
    for k in kusy:
        vysledek.paste(k, (x, 0))
        x += k.width + 8
    return vysledek


def uloz_list(plocha, slozka, popis):
    cislo = 1
    while (cil := slozka / f"list_{cislo:03d}.jpg").exists():
        cislo += 1
    plocha.save(cil, quality=KVALITA)
    print(f"  {cil}  {popis}")


def s_rezervou(pasy):
    """Každý pás rozšíří na obě strany, nejvýš do půlky mezery k sousednímu."""
    pasy = sorted(pasy)
    zleva = [0] + [(q + p) / 2 for (_, q), (p, _) in zip(pasy, pasy[1:])] + [1]
    return [(min(p, max(p - REZERVA, zleva[i])), max(q, min(q + REZERVA, zleva[i + 1])))
            for i, (p, q) in enumerate(pasy)]


def skupiny_pasu(pasy, obr, pomer):
    """Pásy vedle sebe, dokud se vejdou na list; levá a pravá strana snímku se nemíchají."""
    dvoustrana, skupiny, sirka = obr.width > 1.15 * obr.height, [], 0
    for p, q in sorted(pasy):
        w = (q - p) * obr.width * pomer
        if not skupiny or sirka + w > LIST[0] or (dvoustrana and p >= 0.47 > skupiny[-1][0][0]):
            skupiny.append([])
            sirka = 0
        skupiny[-1].append((p, q))
        sirka += w
    return skupiny


def pruhy(obr, zaznamy, slozka, a):
    """Vybrané sloupce strany vcelku, bez opakování. Na okraji čísla záznamů, nebo stupnice."""
    if a.kontrast:
        obr = zvyrazni(obr).convert("RGB")
    zaklad = a.zvetseni or LIST_ZVETSENI * 5000 / max(obr.size)
    nejvetsi = zaklad if zaznamy is None or a.zvetseni else LIST_DRUHE * 5000 / max(obr.size)
    pismo, okraj = ImageFont.load_default(size=24), OKRAJ / 100
    for skupina in skupiny_pasu(a.pasy, obr, zaklad):
        pomer = min(nejvetsi, LIST[0] / sum((q - p) * obr.width for p, q in skupina))
        sirka = sum((q - p) * obr.width for p, q in skupina) * pomer
        nejvic = min(PRUH_VYSKA, PRUH_PLOCHA / sirka) / (obr.height * pomer)  # díl výšky skenu
        if zaznamy is None:
            pocet = 1
            while useky(pocet)[0][1] > nejvic:
                pocet += 1
            dily = [(y0, y1, []) for y0, y1 in useky(pocet)]
        else:
            dily = []
            x0, x1 = skupina[0][0], skupina[-1][1]
            for y0, y1, id_ in sorted((v["y0"] / 100, v["y1"] / 100, i) for i, v, _ in zaznamy
                                      if v["x0"] / 100 < x1 and v["x1"] / 100 > x0):
                od, do = max(0, y0 - okraj), min(1, y1 + okraj)
                if dily and do - dily[-1][0] <= nejvic:
                    dily[-1] = (dily[-1][0], max(do, dily[-1][1]), dily[-1][2] + [(id_, y0)])
                else:
                    dily.append((od, do, [(id_, y0)]))
        for y0, y1, znacky in dily:
            kusy = [vyrez(obr, p, y0, q, y1) for p, q in skupina]
            obraz = vedle_sebe([k.resize((max(1, round(k.width * pomer)),
                                          max(1, round(k.height * pomer))), Image.LANCZOS)
                                for k in kusy])
            popis = f"záznamy {', '.join(i for i, _ in znacky)}" if znacky else (
                f"y {y0 * 100:.0f}–{y1 * 100:.0f} %, "
                f"pásy {', '.join(f'{p * 100:g}–{q * 100:g}' for p, q in skupina)}")
            znacky = znacky or [(str(n) if n % 5 == 0 else "", n / 100)
                                for n in range(math.ceil(y0 * 100), int(y1 * 100) + 1)]
            kraj = round(max(pismo.getlength(t) for t, _ in znacky)) + 26
            plocha = Image.new("RGB", (kraj + obraz.width, obraz.height), "white")
            plocha.paste(obraz, (kraj, 0))
            kresba = ImageDraw.Draw(plocha)
            for text, y in znacky:
                v = (y - y0) / (y1 - y0) * obraz.height
                kresba.line((kraj - (20 if text else 10), v, kraj, v), fill="#d00000", width=3)
                kresba.text((2, min(max(0, v - 14), obraz.height - 28)), text,
                            fill="#d00000", font=pismo)
            uloz_list(plocha, slozka, popis)


def slova_do_rad(kusy):
    """Slova seřadí tak, aby se vešla těsně vedle sebe: nejvyšší první, řadu doplní užší."""
    zbyva, poradi = sorted(kusy, key=lambda k: -k[1].height), []
    while zbyva:
        x = 0
        for kus in list(zbyva):
            if not x or x + kus[1].width <= LIST[0]:
                poradi.append(kus)
                zbyva.remove(kus)
                x += kus[1].width + 12
    return poradi


def uloz_listy(kusy, slozka):
    """Kusy (popisek, obrázek) klade zleva doprava a shora dolů; plný list uloží."""
    listy, x, y, radek = [[]], 0, 0, 0
    for popisek, obr in kusy:
        if x and x + obr.width > LIST[0]:
            x, y, radek = 0, y + radek, 0
        if y and y + obr.height + 26 > LIST[1]:
            listy.append([])
            x = y = radek = 0
        listy[-1].append((popisek, obr, x, y))
        x, radek = x + obr.width + 12, max(radek, obr.height + 26)
    pismo = ImageFont.load_default(size=20)
    for polozky in filter(None, listy):
        plocha = Image.new("RGB", (max(x + o.width for _, o, x, _ in polozky),
                                   max(y + o.height + 26 for _, o, _, y in polozky)), "white")
        kresba = ImageDraw.Draw(plocha)
        for popisek, obr, x, y in polozky:
            kresba.text((x + 2, y + 1), popisek, fill="#d00000", font=pismo)
            plocha.paste(obr, (x, y + 26))
        uloz_list(plocha, slozka, " | ".join(dict.fromkeys(p for p, *_ in polozky)))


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


def vyrizni_zaznamy(podle, skeny, slozka, a):
    kontrast, vzorek, nejiste, kusy = a.kontrast, a.vzorek, a.nejiste, []
    vse = sorted({i for seznam in podle.values() for i, _, z in seznam
                  if not nejiste or nejista_pole(z)}, key=prirozene)
    pas_vcelku = a.pasy and not (nejiste or vzorek)  # celé strany, ne vybrané záznamy
    if nejiste:
        print(f"Záznamů s otazníkem: {len(vse)}")
    vybrane = set(random.sample(vse, min(vzorek, len(vse))) if vzorek else vse)
    nalezeno, vypsane = set(), set()
    for soubor in skeny:
        for klic, nazev, obr in potrebne_strany(soubor, podle, vybrane):
            zaznamy = [x for x in podle[klic] if x[0] in vybrane]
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
                dily = [(x0 + p * (x1 - x0), x0 + q * (x1 - x0))
                        for p, q in useky(casti((x1 - x0) * obr.width))]
                if pas_vcelku:
                    continue
                if a.pasy:
                    dily = [(max(x0, p), min(x1, q)) for p, q in a.pasy if min(x1, q) > max(x0, p)]
                    if not dily:
                        print(f"  POZOR: záznam {id_} v žádném pásu neleží")
                        continue
                if a.pasy or a.list:
                    vyrezy = [vyrez(obr, p, y0, q, y1) for p, q in dily]
                    kusy += [(id_, na_list(v_, LIST_ZVETSENI, obr, a.zvetseni, kontrast))
                             for v_ in ([vedle_sebe(vyrezy)] if a.pasy else vyrezy)]
                    continue
                for c, (p, q) in enumerate(dily, 1):
                    dil = f"{poradi + 1}{'abcd'[c - 1]}{'_k' if kontrast else ''}"
                    cil = slozka / f"{nazev}_z{id_}_{dil}.jpg"
                    uloz(vyrez(obr, p, y0, q, y1), cil, kontrast)
                    print(f"  {cil}  záznam {id_}")
            if pas_vcelku:
                pruhy(obr, zaznamy, slozka, a)
            if not (vzorek or nejiste):
                cil = slozka / ("ramecky.jpg" if len(podle) == 1 else f"{nazev}_ramecky.jpg")
                nakresli(obr, zaznamy).save(cil, quality=KVALITA)
                print(f"  {cil}  přehled s výřezy")
    uloz_listy(kusy, slozka)
    chybi = [s for (s, _), x in podle.items() if {i for i, _, _ in x} & vybrane
             and s not in {n for n, _ in nalezeno}]
    if chybi:
        sys.exit("CHYBA: ve vstupu chybějí skeny: " + ", ".join(sorted(set(chybi))))


def porovnej(podle, skeny, slozka, idcka):
    """Vybrané záznamy z různých skenů pod sebou, každý s číslem."""
    pasy, sirka = {}, 1800
    for soubor in skeny:
        for klic, _, obr in potrebne_strany(soubor, podle, idcka):
            for id_, v, _ in podle[klic]:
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
    """Smaže výřezy ve složce i podsložkách, které založil tento skript, a prázdné složky."""
    vlastni = [z.parent for z in slozka.rglob(ZNACKA)]
    if not vlastni:
        sys.exit(f"CHYBA: {slozka} nezaložil tento skript, nic nemažu")
    smazano = [s for v in vlastni for s in v.glob("*.jpg") if s.is_file()]
    velikost = sum(s.stat().st_size for s in smazano)
    for s in smazano:
        s.unlink()
    for v in sorted(vlastni, key=lambda v: -len(v.parts)):
        if v != slozka and [x.name for x in v.iterdir()] == [ZNACKA]:
            (v / ZNACKA).unlink()
            v.rmdir()  # sama složka zůstane, přehled z ní pozná, že čtenář skončil
    print(f"Smazáno výřezů: {len(smazano)} ({velikost / 1e6:.0f} MB)")


def nakresli(obr, zaznamy):
    pomer = min(MAX_RAMECKY / max(obr.size), 3)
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
    p.add_argument("--list", action="store_true",
                   help="k --vyrez a --zaznamy: výřezy složit do společných listů")
    p.add_argument("--pasy", metavar="x0-x1,…",
                   help="jen tyto svislé pásy strany v procentech, složené vcelku do listů")
    p.add_argument("--zvetseni", type=float, help="k --list a --pasy: vlastní zvětšení, např. 3")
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
    if a.list and not (a.zaznamy or oblasti):
        sys.exit("CHYBA: --list patří k --vyrez nebo --zaznamy")
    if a.zvetseni is not None and not (0 < a.zvetseni and (a.list or a.pasy)):
        sys.exit("CHYBA: --zvetseni je kladné číslo k --list nebo --pasy")
    if a.pasy:
        try:
            a.pasy = [tuple(float(x) / 100 for x in pas.split("-")) for pas in a.pasy.split(",")]
            if not all(0 <= x < y <= 1 for x, y in a.pasy):
                raise ValueError
            a.pasy = s_rezervou(a.pasy)
        except ValueError:
            sys.exit("CHYBA: --pasy čeká rozsahy v procentech, např. 15-29,37-47")
    a.vystup.mkdir(parents=True, exist_ok=True)
    if not any(a.vystup.iterdir()):  # jen vlastní prázdnou složku, nikdy složku skenů
        (a.vystup / ZNACKA).touch()
    if a.porovnej:
        porovnej(nacti_zaznamy(a.zaznamy), soubory(a.vstup), a.vystup,
                 [i.strip() for i in a.porovnej.split(",")])
        return
    if a.zaznamy:
        podle, skeny = nacti_zaznamy(a.zaznamy), soubory(a.vstup)
        if a.nejiste and not any(Path(v).is_dir() for v in a.vstup):  # jen vyjmenované skeny
            nazvy = {s.name for s in skeny}
            podle = {k: z for k, z in podle.items() if k[0] in nazvy}
        vyrizni_zaznamy(podle, skeny, a.vystup, a)
        return
    kratce = (a.prehled or a.pasy) and len(soubory(a.vstup)) == 1  # předvídatelný název
    pripona = "_k.jpg" if a.kontrast else ".jpg"  # nepřepíše výřez bez zvýraznění
    for soubor in soubory(a.vstup):
        for nazev, obr in strany(soubor):
            s, v = obr.size
            print(f"{nazev} ({s}×{v} px)")
            if a.pasy:
                pruhy(obr, None, a.vystup, a)
            if a.list:
                uloz_listy(slova_do_rad(
                    [(text, na_list(vyrez(obr, *oblast), LIST_SLOVA, obr, a.zvetseni, a.kontrast))
                     for text, oblast in oblasti]), a.vystup)
                continue
            for text, oblast in oblasti:
                cil = a.vystup / f"{nazev}_vyrez_{text.replace(',', '-')}{pripona}"
                uloz(vyrez(obr, *oblast), cil, a.kontrast)
                print(f"  {cil}")
            if oblasti:
                continue
            cil = a.vystup / ("prehled.jpg" if kratce else f"{nazev}_prehled{pripona}")
            if a.pasy:
                obr.thumbnail((MAX_PREHLED, MAX_PREHLED))
                obr.save(cil, quality=KVALITA)
            else:
                uloz(obr, cil, a.kontrast, 3)
            print(f"  {cil}  celá strana")
            if a.prehled or a.pasy:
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
