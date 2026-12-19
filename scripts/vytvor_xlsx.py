#!/usr/bin/env python3
r"""Sestaví index matriky (xlsx) z přepisu ve formátu JSONL.

  python vytvor_xlsx.py prepis --typ narozeni --priprav-prevody prevody.csv
  python vytvor_xlsx.py prepis --typ narozeni --prevody prevody.csv -o krty.xlsx
  python vytvor_xlsx.py prepis/0005.jsonl --typ narozeni --prevody prevody.csv \
      -o krty.xlsx --pripojit
  python vytvor_xlsx.py prepis --typ umrti --kontrola
  python vytvor_xlsx.py --typ umrti --sablona assets/sablona_umrti.xlsx

Vstupem jsou soubory .jsonl nebo složky s nimi. Vyžaduje openpyxl.
"""
import argparse
import csv
import json
import re
import shutil
import sys
import unicodedata
import zipfile
from copy import copy
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter, range_boundaries

SLOUPCE = {
    "narozeni": [
        "id", "snímek", "folio", "rok", "jméno dítěte", "příjmení (orig)",
        "příjmení (moderně)", "jméno otce", "jméno matky", "obec",
        "číslo domu", "poznámka",
    ],
    "snatky": [
        "id", "snímek", "folio", "rok",
        "příjmení (orig) (ž)", "příjmení (moderně) (ž)", "jméno (ž)",
        "otec (ž)", "stav (ž)", "obec (ž)", "číslo domu (ž)",
        "příjmení (orig) (n)", "příjmení (moderně) (n)", "jméno (n)",
        "rodič (n)", "stav (n)", "rodné příjmení (orig) (n)",
        "rodné příjmení (moderně) (n)", "bývalý manžel (n)", "obec (n)",
        "číslo domu (n)", "obec", "číslo domu", "poznámka",
    ],
    "umrti": [
        "id", "snímek", "folio", "rok", "jméno", "příjmení (orig)",
        "příjmení (moderně)", "rodič/partner", "R", "M", "D", "H",
        "věk total", "obec", "číslo domu", "místo pohřbení", "poznámka",
    ],
}
LISTY = {"narozeni": "Narození", "snatky": "Sňatky", "umrti": "Úmrtí"}

# Sloupce s křestním jménem a očekávané pohlaví (None = může být obojí).
KRESTNI = {
    "narozeni": {"jméno dítěte": None, "jméno otce": "m", "jméno matky": "ž"},
    "snatky": {"jméno (ž)": "m", "otec (ž)": "m", "jméno (n)": "ž",
               "rodič (n)": None, "bývalý manžel (n)": "m"},
    "umrti": {"jméno": None, "rodič/partner": None},
}
CISELNE = {"snímek", "folio", "rok", "R", "M", "D", "H",
           "číslo domu", "číslo domu (ž)", "číslo domu (n)"}
AUTOMATICKE = {"id", "věk total"}
STAVY = {"stav (ž)": "vdovec", "stav (n)": "vdova"}
VYCHOZI = "_výchozí"
MAX_RADEK = 1048576
RADKU_SABLONY = 1000  # kolik řádků šablony úmrtí má předvyplněný vzorec věku

TABULKA_JMEN = Path(__file__).resolve().parent.parent / "references" / "krestni-jmena.csv"


def konec(zprava):
    sys.exit(f"CHYBA: {zprava}")


def klic(text):
    """Tvar pro porovnávání: bez diakritiky, velikosti písmen a teček."""
    rozlozeny = unicodedata.normalize("NFKD", text.casefold())
    bez = "".join(z for z in rozlozeny if not unicodedata.combining(z))
    return bez.strip(" .:,")


def prirozene(cesta):
    return [int(c) if c.isdigit() else c.casefold()
            for c in re.split(r"(\d+)", str(cesta))]


def nacti_jmena(cesta):
    """Vrátí {klíč varianty: (normalizované jméno, pohlaví)}."""
    mapa = {}
    with open(cesta, encoding="utf-8-sig", newline="") as f:
        for radek in csv.DictReader(f, delimiter=";"):
            jmeno, pohlavi = radek["jméno"].strip(), radek["pohlaví"].strip()
            varianty = (radek["varianty"] or "").split(",")
            for varianta in [jmeno, *varianty]:
                k = klic(varianta)
                if not k:
                    continue
                if k in mapa and mapa[k][0] != jmeno:
                    konec(f"tabulka jmen: „{varianta.strip()}“ je u jména "
                          f"{mapa[k][0]} i {jmeno}")
                mapa[k] = (jmeno, pohlavi)
    return mapa


def vstupni_soubory(cesty):
    soubory = []
    for text in cesty:
        cesta = Path(text)
        if cesta.is_dir():
            soubory += sorted(cesta.glob("*.jsonl"), key=prirozene)
        elif cesta.is_file():
            soubory.append(cesta)
        else:
            konec(f"vstup neexistuje: {cesta}")
    if not soubory:
        konec("ve vstupu není žádný soubor .jsonl")
    return soubory


def nacti_zaznamy(soubory, typ):
    povolene = set(SLOUPCE[typ]) - AUTOMATICKE
    zaznamy, chyby = [], []
    for soubor in soubory:
        vychozi = {}
        radky = soubor.read_text(encoding="utf-8-sig").splitlines()
        for cislo, radek in enumerate(radky, 1):
            if not radek.strip():
                continue
            misto = f"{soubor.name}:{cislo}"
            try:
                data = json.loads(radek)
            except json.JSONDecodeError as e:
                chyby.append(f"{misto}: neplatný JSON ({e})")
                continue
            if not isinstance(data, dict):
                chyby.append(f"{misto}: řádek není objekt")
                continue
            je_vychozi = VYCHOZI in data
            if je_vychozi and (len(data) > 1 or not isinstance(data[VYCHOZI], dict)):
                chyby.append(f"{misto}: {VYCHOZI} musí být na řádku samo a obsahovat objekt")
                continue
            hodnoty = data[VYCHOZI] if je_vychozi else data
            nezname = [k for k in hodnoty if k not in povolene]
            if nezname:
                chyby.append(f"{misto}: nepovolený sloupec: {', '.join(nezname)}")
                continue
            if je_vychozi:
                vychozi = {**vychozi, **hodnoty}
                continue
            vysledek = {}
            for k, v in {**vychozi, **hodnoty}.items():
                v = v.strip() if isinstance(v, str) else v
                if v is None or v == "":
                    continue
                if isinstance(v, (dict, list, bool)):
                    chyby.append(f"{misto}: {k}: hodnota musí být text nebo číslo")
                    continue
                if k in CISELNE and isinstance(v, str) and re.fullmatch(r"0|[1-9]\d*", v):
                    v = int(v)
                vysledek[k] = v
            zaznamy.append((misto, vysledek))
    if chyby:
        konec("přepis nelze načíst:\n  " + "\n  ".join(chyby))
    if not zaznamy:
        konec("přepis neobsahuje žádný záznam")
    return zaznamy


PREVODY = ["druh", "zápis", "orig", "moderně", "výskyt"]


def zapsane_podoby(zaznamy, typ):
    """Vrátí {(druh, zápis): [místa]}; koncový otazník k podobě nepatří."""
    podoby = defaultdict(list)
    for misto, z in zaznamy:
        for sloupec, hodnota in z.items():
            text = str(hodnota).rstrip("? ")
            if not text:
                continue
            if sloupec in KRESTNI[typ]:
                for slovo in text.split():
                    podoby["jméno", slovo].append(misto)
            elif "(orig)" in sloupec and sloupec.replace("(orig)", "(moderně)") not in z:
                podoby["příjmení", text].append(misto)
            elif sloupec.startswith("obec"):
                podoby["obec", text].append(misto)
    return podoby


def nacti_prevody(cesta):
    """Vrátí {(druh, zápis): (orig, moderně)}, i s dosud nevyplněnými řádky."""
    prevody = {}
    with open(cesta, encoding="utf-8-sig", newline="") as f:
        ctecka = csv.DictReader(f, delimiter=";")
        if not set(PREVODY[:4]) <= set(ctecka.fieldnames or []):
            konec(f"{cesta}: čekají se sloupce {';'.join(PREVODY)}")
        for r in ctecka:
            k = ((r["druh"] or "").strip(), (r["zápis"] or "").strip())
            hodnota = ((r["orig"] or "").strip(), (r["moderně"] or "").strip())
            if prevody.get(k, hodnota) != hodnota:
                konec(f"{cesta}: „{k[1]}“ ({k[0]}) je tam dvakrát a různě")
            prevody[k] = hodnota
    return prevody


def podoby_z_indexu(cesta, typ, jmeno_listu):
    """Převody, které plynou z rozdělaného indexu: jednoznačná příjmení a obce."""
    ws = najdi_list(load_workbook(cesta, data_only=True), typ, jmeno_listu)
    if ws is None:
        return {}
    sloupce, znama = SLOUPCE[typ], defaultdict(set)
    for radek in ws.iter_rows(min_row=2, max_col=len(sloupce), values_only=True):
        z = {s: str(h) for s, h in zip(sloupce, radek) if h not in (None, "")}
        for s, h in z.items():
            mod = z.get(s.replace("(orig)", "(moderně)"), "?")
            if "(orig)" in s and "?" not in h + mod:
                znama["příjmení", h].add((h, mod))
            elif s.startswith("obec") and "?" not in h:
                znama["obec", h].add(("", h))
    return {k: h.pop() for k, h in znama.items() if len(h) == 1}


def priprav_prevody(zaznamy, typ, jmena, cesta, z_indexu):
    """Vypíše zapsané podoby k převodu. Co už je v souboru vyplněné, zachová."""
    prevody = nacti_prevody(cesta) if cesta.exists() else {}
    podoby = zapsane_podoby(zaznamy, typ)
    for (druh, zapis_), _ in podoby.items():
        if any(prevody.get((druh, zapis_), ())):
            continue
        znamy = jmena.get(klic(zapis_)) if druh == "jméno" else None
        prevody[druh, zapis_] = (("", znamy[0]) if znamy
                                 else z_indexu.get((druh, zapis_), ("", "")))
    poradi = ["jméno", "příjmení", "obec"]
    radky = sorted(prevody.items(), key=lambda p: (
        poradi.index(p[0][0]) if p[0][0] in poradi else 9, klic(p[0][1]), p[0][1]))
    with open(cesta, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(PREVODY)
        for k, hodnota in radky:
            mista = podoby.get(k, [])
            vyskyt = f"{len(mista)}× ({', '.join(mista[:3])})" if mista else ""
            w.writerow([*k, *hodnota, vyskyt])
    return len(radky), [k for k, (_, mod) in radky if not mod]


def pouzij_prevody(zaznamy, typ, prevody):
    """Nahradí zapsané podoby převedenými. Nejistota čtení se převodem neztratí."""
    chybi = [f"{z} ({d})" for d, z in zapsane_podoby(zaznamy, typ)
             if not prevody.get((d, z), ("", ""))[1]]
    if chybi:
        konec(f"v tabulce převodů není vyplněno {len(chybi)} podob: "
              + ", ".join(chybi[:20]) + "; doplň je (nové přidá --priprav-prevody)")

    def preved(druh, text, ktery=1):
        jadro = text.rstrip("? ")
        if not jadro:
            return text
        slova = jadro.split() if druh == "jméno" else [jadro]
        novy = " ".join(prevody[druh, w][ktery] or w for w in slova).rstrip("? ")
        return novy + ("?" if "?" in text and (ktery or text.endswith("?")) else "")

    for _, z in zaznamy:
        for sloupec in list(z):
            text = str(z[sloupec])
            if sloupec in KRESTNI[typ]:
                z[sloupec] = preved("jméno", text)
            elif sloupec.startswith("obec"):
                z[sloupec] = preved("obec", text)
            elif "(orig)" in sloupec:
                moderni = sloupec.replace("(orig)", "(moderně)")
                if moderni not in z:
                    z[moderni] = preved("příjmení", text)
                    z[sloupec] = preved("příjmení", text, 0)


def normalizuj_jmeno(text, jmena):
    """Převede známé varianty; vrátí (text, neznámá slova, pohlaví prvního jména)."""
    jadro = text.rstrip("? ")
    pripona = "?" if text.endswith("?") else ""
    if not jadro or "?" in jadro:
        return text, [], None
    slova, nezname, pohlavi = [], [], None
    # Nejisté čtení může být jen zlomek („R?“), proto se nehlásí jako nové jméno.
    for i, slovo in enumerate(jadro.split()):
        nalez = jmena.get(klic(slovo))
        if nalez:
            slova.append(nalez[0])
            pohlavi = nalez[1] if i == 0 else pohlavi
        else:
            slova.append(slovo)
            if not pripona:
                nezname.append(slovo)
    return " ".join(slova) + pripona, nezname, pohlavi


def zkontroluj(zaznamy, typ, jmena):
    """Normalizuje křestní jména na místě a vrátí seznam upozornění."""
    upozorneni = []
    prevody, nezname = Counter(), defaultdict(list)
    moderni = defaultdict(lambda: defaultdict(list))
    predchozi_rok = None
    for misto, z in zaznamy:
        for sloupec, ocekavane in KRESTNI[typ].items():
            if sloupec not in z:
                continue
            puvodni = str(z[sloupec])
            novy, neznama, pohlavi = normalizuj_jmeno(puvodni, jmena)
            if novy != puvodni:
                prevody[f"{puvodni} → {novy}"] += 1
                z[sloupec] = novy
            for slovo in neznama:
                nezname[slovo].append(misto)
            if ocekavane and pohlavi and pohlavi != ocekavane:
                upozorneni.append(f"{misto}: {sloupec} = {novy}: nesedí pohlaví")

        for sloupec, hodnota in z.items():
            text = str(hodnota)
            if "příjmení" in sloupec and re.search(r"(ov[aá]|ow[aá])\??$", text):
                upozorneni.append(f"{misto}: {sloupec} = {text}: vypadá přechýleně")
            if "(orig)" in sloupec:
                protejsek = sloupec.replace("(orig)", "(moderně)")
                if protejsek not in z:
                    upozorneni.append(f"{misto}: chybí {protejsek} k „{text}“")
                elif "?" not in text and "?" not in str(z[protejsek]):
                    moderni[text][str(z[protejsek])].append(misto)
            if "(moderně)" in sloupec and sloupec.replace("(moderně)", "(orig)") not in z:
                upozorneni.append(f"{misto}: {sloupec} je vyplněno, ale (orig) chybí")
            if sloupec in STAVY and text.rstrip("?") not in ("", STAVY[sloupec]):
                upozorneni.append(f"{misto}: {sloupec} = {text}: čeká se jen „{STAVY[sloupec]}“")
            if sloupec in CISELNE and isinstance(hodnota, str) and not re.search(r"\d|\?", text):
                upozorneni.append(f"{misto}: {sloupec} = {text}: není číslo")

        rok = z.get("rok")
        if rok is None:
            upozorneni.append(f"{misto}: chybí rok")
        elif isinstance(rok, int):
            if not 1500 <= rok <= 1960:
                upozorneni.append(f"{misto}: podezřelý rok {rok}")
            elif predchozi_rok and rok < predchozi_rok:
                upozorneni.append(f"{misto}: rok {rok} následuje po {predchozi_rok}")
            predchozi_rok = rok
        if typ == "umrti":
            for sloupec, strop in (("R", 110), ("M", 24), ("D", 99), ("H", 48)):
                v = z.get(sloupec)
                if isinstance(v, (int, float)) and not 0 <= v <= strop:
                    upozorneni.append(f"{misto}: podezřelý věk {sloupec} = {v}")
                elif isinstance(v, str) and not re.fullmatch(r"\d*\?*\d*\?*", v):
                    upozorneni.append(f"{misto}: věk {sloupec} = {v}: čeká se jen číslo")

    for orig, varianty in moderni.items():
        if len(varianty) > 1:
            popis = "; ".join(f"{m} ({', '.join(mista)})" for m, mista in varianty.items())
            upozorneni.append(f"příjmení „{orig}“ má více moderních podob: {popis}")
    for slovo, mista in nezname.items():
        upozorneni.append(f"křestní jméno mimo tabulku: {slovo} ({', '.join(mista[:5])})")
    return upozorneni, prevody


def vzorec_veku(radek, sloupce):
    """Věk v letech. Otazník u čísla se ignoruje („6?“ = 6), samotný dá „?“."""
    bunky = {s: f"{get_column_letter(sloupce.index(s) + 1)}{radek}" for s in "RMDH"}

    def cislo(s):
        return f'IF({bunky[s]}="",0,VALUE(SUBSTITUTE({bunky[s]},"?","")))'

    return (f'=IF(COUNTA({bunky["R"]}:{bunky["H"]})=0,"",IFERROR(ROUND('
            f'{cislo("R")}+{cislo("M")}/12+{cislo("D")}/365.25+{cislo("H")}/8766,4),"?"))')


def vloz_vzorec(ws, radek, sloupce):
    bunka = ws.cell(radek, sloupce.index("věk total") + 1, vzorec_veku(radek, sloupce))
    bunka.number_format = "0.00"


def sirka(sloupec):
    if sloupec == "poznámka":
        return 45
    if sloupec in ("R", "M", "D", "H", "id"):
        return 6
    if sloupec in CISELNE or sloupec in STAVY or sloupec == "věk total":
        return 10
    return 18


def novy_list(wb, typ):
    ws = wb.create_sheet(LISTY[typ])
    sloupce = SLOUPCE[typ]
    for i, nazev in enumerate(sloupce, 1):
        bunka = ws.cell(1, i, nazev)
        bunka.font = Font(bold=True)
        bunka.fill = PatternFill("solid", fgColor="D9E1F2")
        bunka.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[get_column_letter(i)].width = sirka(nazev)
    ws.freeze_panes = "B2"
    pridej_pravidlo(ws, sloupce)
    return ws


def pridej_pravidlo(ws, sloupce):
    # FIND, ne SEARCH: ve funkci SEARCH je otazník zástupný znak a obarvil by vše.
    # Rozsah až do konce listu, aby pravidlo platilo i pro ručně přidané řádky.
    ws.conditional_formatting.add(
        f"A2:{get_column_letter(len(sloupce))}{MAX_RADEK}",
        FormulaRule(formula=['ISNUMBER(FIND("?",A2))'],
                    fill=PatternFill("solid", bgColor="FF7C80")))


def hlavicka_listu(ws):
    hlavicka = [b.value for b in ws[1]]
    while hlavicka and hlavicka[-1] is None:
        hlavicka.pop()
    return hlavicka


def urci_typ(ws, hlavicka):
    """Podle názvu listu, jinak podle největší shody hlavičky (aspoň polovina)."""
    for typ, nazev in LISTY.items():
        if ws.title == nazev:
            return typ
    shoda = {t: len(set(s) & set(hlavicka)) / len(s) for t, s in SLOUPCE.items()}
    typ = max(shoda, key=shoda.get)
    return typ if shoda[typ] >= 0.5 else None


def chyby_hlavicky(hlavicka, sloupce):
    chyby = []
    chybi = [s for s in sloupce if s not in hlavicka]
    navic = [str(h) for h in hlavicka if h not in sloupce]
    dvakrat = [str(h) for h, n in Counter(hlavicka).items() if n > 1]
    if chybi:
        chyby.append("chybí sloupce: " + ", ".join(chybi))
    if navic:
        chyby.append("sloupce navíc: " + ", ".join(navic))
    if dvakrat:
        chyby.append("opakované sloupce: " + ", ".join(dvakrat))
    if not chyby and hlavicka != sloupce:
        chyby.append("sloupce jsou v jiném pořadí, než mají být")
    return chyby


def rozsahy_pravidla(ws):
    """Oblasti podmíněného formátu, který hledá otazník."""
    rozsahy = []
    for oblast in ws.conditional_formatting:
        for pravidlo in oblast.rules:
            zapis = " ".join(pravidlo.formula or []) + (pravidlo.text or "")
            if pravidlo.type in ("expression", "containsText") and "?" in zapis:
                rozsahy += [o.bounds for o in oblast.sqref.ranges]
    return rozsahy


def najdi_list(wb, typ, jmeno):
    """List k připojení. Ručně vedený index se může jmenovat jakkoli, rozhoduje hlavička."""
    if jmeno:
        if jmeno not in wb.sheetnames:
            konec(f"list „{jmeno}“ v souboru není; jsou tam: {', '.join(wb.sheetnames)}")
        ws = wb[jmeno]
    else:
        typy = {w.title: urci_typ(w, hlavicka_listu(w)) for w in wb.worksheets}
        vhodne = [n for n, t in typy.items() if t == typ]
        if len(vhodne) > 1:
            konec(f"listů typu {typ} je víc ({', '.join(vhodne)}); vyber jeden přes --list")
        if not vhodne:
            if any(typy.values()):
                return None  # sešit s indexem jiného typu, založí se nový list
            konec(f"v souboru není list se sloupci typu {typ} v prvním řádku; "
                  "nic nebylo zapsáno")
        ws = wb[vhodne[0]]
    chyby = chyby_hlavicky(hlavicka_listu(ws), SLOUPCE[typ])
    if chyby:
        konec(f"list {ws.title}: {'; '.join(chyby)}; nic nebylo zapsáno")
    return ws


def porovnej_s_indexem(ws, sloupce, posledni, zaznamy):
    """Upozorní, kde se nové záznamy rozcházejí s tím, jak je index veden dosud."""
    stare = [dict(zip(sloupce, (b.value for b in ws[r]))) for r in range(2, posledni + 1)]
    upozorneni = []
    for orig in (s for s in sloupce if "(orig)" in s):
        mod = orig.replace("(orig)", "(moderně)")
        znama = defaultdict(set)
        for z in stare:
            if z[orig] and z[mod] and "?" not in f"{z[orig]}{z[mod]}":
                znama[str(z[orig])].add(str(z[mod]))
        for misto, z in zaznamy:
            o, n = str(z.get(orig, "")), str(z.get(mod, ""))
            if n and "?" not in o + n and o in znama and n not in znama[o]:
                upozorneni.append(f"{misto}: {o} → {n}, ale dosud v indexu "
                                  f"{o} → {', '.join(sorted(znama[o]))}")
    for sloupec, popis in (("obec", "obec, která v indexu dosud není"),
                           ("snímek", "snímek, který už v indexu je")):
        dosud = {str(z[sloupec]) for z in stare if z[sloupec] not in (None, "")}
        nove = {str(z[sloupec]) for _, z in zaznamy if z.get(sloupec) not in (None, "")}
        nalez = nove & dosud if sloupec == "snímek" else (nove - dosud if dosud else set())
        if nalez:
            upozorneni.append(f"{popis}: {', '.join(sorted(nalez))}")
    return upozorneni


def rozsir_tabulku(ws, novy_posledni, sloupce):
    """Roztáhne excelovou tabulku, nebo filtr listu; obojí naráz Excel neotevře."""
    for t in ws.tables.values():
        c1, r1, c2, r2 = range_boundaries(t.ref)
        if r1 == 1:
            t.ref = f"{get_column_letter(c1)}1:{get_column_letter(c2)}{max(r2, novy_posledni)}"
            if t.autoFilter:
                t.autoFilter.ref = t.ref
            return
    ws.auto_filter.ref = f"A1:{get_column_letter(len(sloupce))}{novy_posledni}"


def posledni_radek(ws, sloupce):
    """Poslední řádek se záznamem; řádky jen s id či vzorcem věku (šablona) nepočítá."""
    datove = [i for i, s in enumerate(sloupce, 1) if s not in AUTOMATICKE]
    for r in range(ws.max_row, 1, -1):
        if any(ws.cell(r, i).value not in (None, "") for i in datove):
            return r
    return 1


def vytvor_sablonu(typ, vystup):
    wb = Workbook()
    wb.remove(wb.active)
    ws = novy_list(wb, typ)
    sloupce = SLOUPCE[typ]
    if "věk total" in sloupce:
        for r in range(2, RADKU_SABLONY + 2):
            vloz_vzorec(ws, r, sloupce)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(sloupce))}1"
    vystup.parent.mkdir(parents=True, exist_ok=True)
    wb.save(vystup)


def zapis(zaznamy, typ, vystup, pripojit, jmeno_listu=None):
    sloupce = SLOUPCE[typ]
    upozorneni = []
    existuje = vystup.exists()
    ws = None
    if existuje:
        if vystup.suffix.lower() != ".xlsx":
            konec(f"{vystup.name}: připojovat jde jen k .xlsx; ulož soubor v tomto formátu")
        wb = load_workbook(vystup)
        ws = najdi_list(wb, typ, jmeno_listu)
        with zipfile.ZipFile(vystup) as z:
            if any(n.startswith("xl/charts/") for n in z.namelist()):
                upozorneni.append("soubor obsahuje grafy, ty se při zápisu ztratí; jsou v záloze")
    else:
        wb = Workbook()
        wb.remove(wb.active)
    if ws is None:
        ws = novy_list(wb, typ)
    if any(t.totalsRowCount for t in ws.tables.values()):
        konec(f"tabulka na listu {ws.title} má řádek souhrnů; vypni ho v Excelu "
              "a spusť připojení znovu")
    if not rozsahy_pravidla(ws):
        pridej_pravidlo(ws, sloupce)
        upozorneni.append(f"list {ws.title}: doplněno chybějící červené pravidlo pro „?“")

    posledni = posledni_radek(ws, sloupce)
    datove = [(i, s) for i, s in enumerate(sloupce, 1) if s not in AUTOMATICKE]
    stavajici = Counter(
        tuple(str(ws.cell(r, i).value or "") for i, _ in datove)
        for r in range(2, posledni + 1))
    shodne = [misto for misto, z in zaznamy
              if stavajici[tuple(str(z.get(s) or "") for _, s in datove)]]
    if pripojit and len(shodne) == len(zaznamy):
        konec("všechny připojované záznamy už v souboru jsou; nic nebylo zapsáno")
    if shodne:
        upozorneni.append("stejný záznam už v souboru je: " + ", ".join(shodne[:10]))
    upozorneni += porovnej_s_indexem(ws, sloupce, posledni, zaznamy)

    cisla = [ws.cell(r, 1).value for r in range(2, posledni + 1)]
    # Ručně dopsané řádky nemusejí mít id, proto se bere i počet řádků.
    dalsi_id = max([c for c in cisla if isinstance(c, int)] + [posledni - 1]) + 1
    for posun, (_, z) in enumerate(zaznamy):
        r = posledni + 1 + posun
        ws.cell(r, 1, dalsi_id + posun)
        for i, sloupec in datove:
            if sloupec in z:
                bunka = ws.cell(r, i, z[sloupec])
                if isinstance(z[sloupec], str):
                    bunka.data_type = "s"  # text začínající „=“ není vzorec
        if "věk total" in sloupce:
            vloz_vzorec(ws, r, sloupce)
        if posledni > 1:  # vzhled podle posledního řádku, ale bez ručního podbarvení
            for i in range(1, len(sloupce) + 1):
                vzor, bunka = ws.cell(posledni, i), ws.cell(r, i)
                bunka.font, bunka.border = copy(vzor.font), copy(vzor.border)
                bunka.alignment = copy(vzor.alignment)
                if sloupce[i - 1] != "věk total":
                    bunka.number_format = vzor.number_format
    rozsir_tabulku(ws, posledni + len(zaznamy), sloupce)
    vystup.parent.mkdir(parents=True, exist_ok=True)
    if existuje:
        shutil.copy2(vystup, vystup.with_name(f"{vystup.stem}_zaloha.xlsx"))
    try:
        wb.save(vystup)
    except PermissionError:
        konec(f"do {vystup} nelze zapisovat; nejspíš je otevřený v Excelu, zavři ho")
    return posledni - 1, upozorneni


def main():
    for proud in (sys.stdout, sys.stderr):
        proud.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("vstup", nargs="*", help="soubory .jsonl nebo složky")
    p.add_argument("--typ", required=True, choices=SLOUPCE)
    p.add_argument("-o", "--vystup", type=Path, help="výsledný soubor .xlsx")
    p.add_argument("--pripojit", action="store_true",
                   help="přidat do existujícího souboru")
    p.add_argument("--list", help="list, ke kterému připojit (jinak se pozná podle hlavičky)")
    p.add_argument("--prepsat", action="store_true",
                   help="nahradit existující soubor (smaže ruční úpravy i ostatní listy)")
    p.add_argument("--priprav-prevody", type=Path, metavar="CSV",
                   help="jen vypsat zapsané podoby jmen, příjmení a obcí k převodu")
    p.add_argument("--prevody", type=Path, metavar="CSV", help="použít vyplněné převody")
    p.add_argument("--kontrola", action="store_true", help="jen zkontrolovat, nezapisovat")
    p.add_argument("--sablona", type=Path, help="jen vytvořit prázdnou šablonu")
    p.add_argument("--jmena", type=Path, default=TABULKA_JMEN,
                   help="jiná tabulka křestních jmen (csv)")
    a = p.parse_args()

    if a.sablona:
        if a.sablona.exists() and not a.prepsat:
            konec(f"{a.sablona} už existuje; použij --prepsat")
        vytvor_sablonu(a.typ, a.sablona)
        print(f"Zapsáno: {a.sablona}")
        return
    if not a.vstup:
        konec("chybí vstup")
    if not a.kontrola and not a.vystup and not a.priprav_prevody:
        konec("chybí -o VYSTUP.xlsx (nebo použij --kontrola)")
    if a.pripojit and a.prepsat:
        konec("--pripojit a --prepsat nelze kombinovat")
    zaznamy = nacti_zaznamy(vstupni_soubory(a.vstup), a.typ)
    jmena = nacti_jmena(a.jmena)
    if a.priprav_prevody:
        z_indexu = (podoby_z_indexu(a.vystup, a.typ, a.list)
                    if a.vystup and a.vystup.exists() else {})
        celkem, prazdne = priprav_prevody(zaznamy, a.typ, jmena, a.priprav_prevody, z_indexu)
        print(f"Zapsáno: {a.priprav_prevody} (podob: {celkem}, k doplnění: {len(prazdne)})")
        for druh, text in prazdne:
            print(f"  {druh}: {text}")
        return
    if a.prevody:
        pouzij_prevody(zaznamy, a.typ, nacti_prevody(a.prevody))
    upozorneni, prevody = zkontroluj(zaznamy, a.typ, jmena)

    drive = 0
    if not a.kontrola:
        if a.vystup.exists() and a.prepsat:
            a.vystup.unlink()
        elif a.vystup.exists() and not a.pripojit:
            konec(f"{a.vystup} už existuje; použij --pripojit, nebo --prepsat")
        drive, dalsi = zapis(zaznamy, a.typ, a.vystup, a.pripojit, a.list)
        upozorneni += dalsi

    nejiste = sum("?" in str(v) for _, z in zaznamy for v in z.values())
    print(f"Záznamů: {len(zaznamy)}, nejistých buněk: {nejiste}")
    for soubor, pocet in Counter(m.rsplit(":", 1)[0] for m, _ in zaznamy).items():
        print(f"  {soubor}: {pocet}")
    if prevody:
        print("Převedená křestní jména:")
        for popis, pocet in prevody.most_common():
            print(f"  {popis} ({pocet}×)")
    if upozorneni:
        print(f"K ověření ({len(upozorneni)}):")
        for text in upozorneni:
            print(f"  - {text}")
    if not a.kontrola:
        print(f"Zapsáno: {a.vystup}" + (f" (připojeno k {drive} záznamům)" if drive else ""))


if __name__ == "__main__":
    main()
