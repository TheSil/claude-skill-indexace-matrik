#!/usr/bin/env python3
r"""Vytvoří z hlavního JSON knihy tabulku xlsx, nebo ji připojí k rozdělanému indexu.

  python vytvor_xlsx.py data.json -o krty.xlsx
  python vytvor_xlsx.py data.json --review review.json -o krty.xlsx --prepsat
  python vytvor_xlsx.py nove.json -o index.xlsx --pripojit
  python vytvor_xlsx.py --sablona assets/sablona_umrti.xlsx --typ umrti

Tabulka je odvozený výstup: opravuje se čtení nebo převody, ne xlsx. Vyžaduje openpyxl.
"""
import argparse
import re
import shutil
import sys
import zipfile
from collections import Counter, defaultdict
from copy import copy
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter, range_boundaries
from openpyxl.worksheet.table import TableColumn

sys.dont_write_bytecode = True  # nenechávat __pycache__ ve složce skillu
from matrika import (CISELNE, LISTY, MAX_OSOB, OSOBY, SLOUCENE, SLOUPCE, SPOLECNE, STAVY,
                     VEK_DILY, ZAKLAD, ZRUSENE, automaticke, konec, nacti_json, over_format,
                     pouzij_review, radky_podle_typu, sloupce as sloupce_typu, utf8, vypis)

MAX_RADEK = 1048576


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
    if sloupec == "poznámka" or sloupec in OSOBY:
        return 45
    if sloupec in (*VEK_DILY, "id"):
        return 6
    if sloupec in ("datum", "záznam"):
        return 12
    if sloupec in CISELNE or sloupec in STAVY:
        return 10
    return 18


def novy_list(wb, typ, sloupce):
    ws = wb.create_sheet(LISTY[typ])
    for i, nazev in enumerate(sloupce, 1):
        bunka = ws.cell(1, i, nazev)
        bunka.font = Font(bold=True)
        bunka.fill = PatternFill("solid", fgColor="D9E1F2")
        bunka.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[get_column_letter(i)].width = sirka(nazev)
    ws.freeze_panes = "B2"
    pridej_pravidlo(ws, 1, len(sloupce))
    return ws


def pridej_pravidlo(ws, od, do):
    # FIND, ne SEARCH: ve funkci SEARCH je otazník zástupný znak a obarvil by vše.
    # Rozsah až do konce listu, aby pravidlo platilo i pro ručně přidané řádky.
    ws.conditional_formatting.add(
        f"{get_column_letter(od)}2:{get_column_letter(do)}{MAX_RADEK}",
        FormulaRule(formula=[f'ISNUMBER(FIND("?",{get_column_letter(od)}2))'],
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


def znamy_sloupec(typ, nazev):
    """Sloupec, který do tohoto typu patří, i ze staršího indexu (kmotři v jedné buňce)."""
    osoba = re.fullmatch(r"(\w+) \d+ (jméno|příjmení|povolání)", str(nazev))
    return (nazev in SLOUPCE[typ] or nazev == SLOUCENE.get(typ) or nazev in ZRUSENE.get(typ, ())
            or bool(osoba) and osoba[1] == SPOLECNE.get(typ, ("",))[0])


def chyby_hlavicky(hlavicka, typ):
    chyby = []
    chybi = [s for s in ZAKLAD[typ] if s not in hlavicka]
    navic = [str(h) for h in hlavicka if not znamy_sloupec(typ, h)]
    dvakrat = [str(h) for h, n in Counter(hlavicka).items() if n > 1]
    if chybi:
        chyby.append("chybí sloupce: " + ", ".join(chybi))
    if navic:
        chyby.append("sloupce navíc: " + ", ".join(navic))
    if dvakrat:
        chyby.append("opakované sloupce: " + ", ".join(dvakrat))
    if not chyby and hlavicka[0] != "id":
        chyby.append("první sloupec má být id")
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


def sloupce_listu(ws, typ):
    """Vrátí (sloupce listu, chyby). Na pořadí nezáleží, starší index jich smí mít méně."""
    hlavicka = hlavicka_listu(ws)
    chyby = chyby_hlavicky(hlavicka, typ)
    return (SLOUPCE[typ] if chyby else hlavicka), chyby


def chybejici_sloupce(dosud, typ, plne):
    """Co do listu doplnit. Kde jsou kmotři v jedné buňce, zůstanou tak."""
    sloucene = SLOUCENE.get(typ) in dosud
    return [s for s in plne if s not in dosud
            and not (sloucene and re.fullmatch(r"\w+ \d+ (jméno|příjmení|povolání)", s))]


def dopln_sloupce(ws, typ, posledni, plne):
    """Přidá do rozdělaného indexu chybějící sloupce na konec; vrátí jejich názvy."""
    hlavicka = sloupce_listu(ws, typ)[0]
    nove, dosud = chybejici_sloupce(hlavicka, typ, plne), len(hlavicka)
    if not nove:
        return []
    for sloupec in ws.iter_cols(min_col=dosud + 1, max_col=dosud + len(nove)):
        obsazene = [b.coordinate for b in sloupec if b.value not in (None, "")]
        if obsazene:
            konec(f"list {ws.title}: vpravo od tabulky je něco zapsané ({obsazene[0]}) "
                  "a překáží novým sloupcům; přesuň to jinam. Nic nebylo zapsáno")
    for i, nazev in enumerate(nove, dosud + 1):
        for r in range(1, posledni + 1):  # vzhled převzít z posledního dosavadního sloupce
            vzor, bunka = ws.cell(r, dosud), ws.cell(r, i)
            bunka.font, bunka.border = copy(vzor.font), copy(vzor.border)
            bunka.alignment = copy(vzor.alignment)
            if r == 1:
                bunka.fill = copy(vzor.fill)
        ws.cell(1, i, nazev)
        ws.column_dimensions[get_column_letter(i)].width = sirka(nazev)
    for t in ws.tables.values():
        c1, r1, c2, r2 = range_boundaries(t.ref)
        if r1 == 1 and c2 == dosud:
            t.ref = f"{get_column_letter(c1)}1:{get_column_letter(dosud + len(nove))}{r2}"
            cislo = max(s.id for s in t.tableColumns)
            for nazev in nove:
                cislo += 1
                t.tableColumns.append(TableColumn(id=cislo, name=nazev))
    return nove


def dopln_pravidlo(ws, sloupce, posledni):
    """Zajistí červené pravidlo ve všech sloupcích až po nové řádky; vrátí, zda chybělo."""
    pokryte = {c for c1, r1, c2, r2 in rozsahy_pravidla(ws) if r1 <= 2 and r2 >= posledni
               for c in range(c1, c2 + 1)}
    chybi = [c for c in range(1, len(sloupce) + 1) if c not in pokryte]
    for c in chybi:
        if c - 1 not in chybi:
            konec_useku = c
            while konec_useku + 1 in chybi:
                konec_useku += 1
            pridej_pravidlo(ws, c, konec_useku)
    return bool(chybi)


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
    chyby = sloupce_listu(ws, typ)[1]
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
    """Poslední řádek se záznamem; řádky jen s id či vzorcem věku nepočítá."""
    datove = [i for i, s in enumerate(sloupce, 1) if s not in automaticke(sloupce)]
    for r in range(ws.max_row, 1, -1):
        if any(ws.cell(r, i).value not in (None, "") for i in datove):
            return r
    return 1


def vytvor_sablonu(typ, vystup):
    wb = Workbook()
    wb.remove(wb.active)
    sloupce = SLOUPCE[typ]
    ws = novy_list(wb, typ, sloupce)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(sloupce))}1"
    vystup.parent.mkdir(parents=True, exist_ok=True)
    wb.save(vystup)


def zapis(zaznamy, typ, vystup, pripojit, jmeno_listu=None, zaloha=True):
    osob = max((i for _, z in zaznamy for i in range(1, MAX_OSOB + 1) if typ in SPOLECNE
                and any(s.startswith(f"{SPOLECNE[typ][0]} {i} ") for s in z)), default=0)
    plne = sloupce_typu(typ, osob)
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
        ws = novy_list(wb, typ, plne)
    if any(t.totalsRowCount for t in ws.tables.values()):
        konec(f"tabulka na listu {ws.title} má řádek souhrnů; vypni ho v Excelu "
              "a spusť připojení znovu")
    posledni = posledni_radek(ws, sloupce_listu(ws, typ)[0])
    nove_sloupce = dopln_sloupce(ws, typ, posledni, plne)
    sloupce = sloupce_listu(ws, typ)[0]
    if nove_sloupce:
        upozorneni.append(f"list {ws.title}: do staršího indexu doplněny sloupce "
                          + ", ".join(nove_sloupce))
    if dopln_pravidlo(ws, sloupce, posledni + len(zaznamy)) and not nove_sloupce:
        upozorneni.append(f"list {ws.title}: doplněno chybějící červené pravidlo pro „?“")

    auto = automaticke(sloupce)
    datove = [(i, s) for i, s in enumerate(sloupce, 1) if s not in auto]
    # Později přidané sloupce jsou ve starších řádcích prázdné a poznámky se píšou různě.
    porovnavane = [(i, s) for i, s in datove if s in ZAKLAD[typ] and s != "poznámka"]
    stavajici = Counter(
        tuple(str(ws.cell(r, i).value or "") for i, _ in porovnavane)
        for r in range(2, posledni + 1))
    shodne = [misto for misto, z in zaznamy
              if stavajici[tuple(str(z.get(s) or "") for _, s in porovnavane)]]
    if pripojit and len(shodne) == len(zaznamy):
        return None, [f"list {ws.title}: všechny připojované záznamy už v něm jsou, "
                      "zůstal beze změny"]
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
        if "věk total" in auto:
            vloz_vzorec(ws, r, sloupce)
        if posledni > 1:  # vzhled podle posledního řádku, ale bez ručního podbarvení
            for i in range(1, len(sloupce) + 1):
                vzor, bunka = ws.cell(posledni, i), ws.cell(r, i)
                bunka.font, bunka.border = copy(vzor.font), copy(vzor.border)
                bunka.alignment = copy(vzor.alignment)
                if sloupce[i - 1] not in auto:
                    bunka.number_format = vzor.number_format
    rozsir_tabulku(ws, posledni + len(zaznamy), sloupce)
    vystup.parent.mkdir(parents=True, exist_ok=True)
    if existuje and zaloha:
        shutil.copy2(vystup, vystup.with_name(f"{vystup.stem}_zaloha.xlsx"))
    try:
        wb.save(vystup)
    except PermissionError:
        konec(f"do {vystup} nelze zapisovat; nejspíš je otevřený v Excelu, zavři ho")
    return posledni - 1, upozorneni


def podoby_z_indexu(cesta):
    """Převody, které plynou z rozdělaného indexu: jednoznačná příjmení a obce."""
    znama = defaultdict(set)
    for ws in load_workbook(cesta, data_only=True).worksheets:
        typ = urci_typ(ws, hlavicka_listu(ws))
        if not typ or sloupce_listu(ws, typ)[1]:
            continue
        sloupce = sloupce_listu(ws, typ)[0]
        for radek in ws.iter_rows(min_row=2, max_col=len(sloupce), values_only=True):
            z = {s: str(h) for s, h in zip(sloupce, radek) if h not in (None, "")}
            for s, h in z.items():
                mod = z.get(s.replace("(orig)", "(moderně)"), "?")
                if "(orig)" in s and "?" not in h + mod:
                    znama["příjmení", h].add((h, mod))
                elif s.startswith("obec") and "?" not in h:
                    znama["obec", h].add(("", h))
    return {k: h.pop() for k, h in znama.items() if len(h) == 1}


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("data", nargs="?", type=Path, help="hlavní JSON knihy")
    p.add_argument("-o", "--vystup", type=Path, help="výsledný soubor .xlsx")
    p.add_argument("--review", type=Path, help="promítnout opravy z kontroly (review.json)")
    p.add_argument("--pripojit", action="store_true", help="přidat do existujícího souboru")
    p.add_argument("--list", help="list, ke kterému připojit (jinak se pozná podle hlavičky)")
    p.add_argument("--prepsat", action="store_true",
                   help="nahradit existující soubor (smaže ruční úpravy i ostatní listy)")
    p.add_argument("--sablona", type=Path, help="jen vytvořit prázdnou šablonu; potřebuje --typ")
    p.add_argument("--typ", choices=SLOUPCE)
    a = p.parse_args()

    if a.sablona:
        if not a.typ:
            konec("k --sablona chybí --typ")
        if a.sablona.exists() and not a.prepsat:
            konec(f"{a.sablona} už existuje; použij --prepsat")
        vytvor_sablonu(a.typ, a.sablona)
        print(f"Zapsáno: {a.sablona}")
        return
    if not (a.data and a.vystup):
        konec("chybí data.json nebo -o VYSTUP.xlsx")
    if a.pripojit and a.prepsat:
        konec("--pripojit a --prepsat nelze kombinovat")
    data, chyba = nacti_json(a.data)
    chyby = [chyba] if chyba else over_format(data, "matrika-data/1")
    if chyby:
        konec(f"{a.data}: " + "\n  ".join(chyby[:20]))
    upozorneni = []
    if a.review:
        review, chyba = nacti_json(a.review)
        if chyba:
            konec(f"{a.review}: {chyba}")
        data, upozorneni, stavy = pouzij_review(data, review)
        print("Review: " + (", ".join(f"{s} {n}" for s, n in stavy.items()) or "nic platného"))
    listy = radky_podle_typu(data)
    if not listy:
        print("Žádný záznam, xlsx se nezměnil.")
        return
    if a.list and len(listy) > 1:
        konec("--list jde použít jen pro data jednoho typu")
    existoval = a.vystup.exists()
    if existoval and not (a.pripojit or a.prepsat):
        konec(f"{a.vystup} už existuje; použij --pripojit, nebo --prepsat")
    if existoval and a.prepsat:
        shutil.copy2(a.vystup, a.vystup.with_name(f"{a.vystup.stem}_zaloha.xlsx"))
        a.vystup.unlink()
        existoval = False
    zapsano = False
    for typ, zaznamy in listy.items():
        drive, dalsi = zapis(zaznamy, typ, a.vystup, existoval, a.list, existoval and not zapsano)
        upozorneni += dalsi
        if drive is None:
            continue
        zapsano = True
        nejiste = sum("?" in str(v) for _, z in zaznamy for s, v in z.items()
                      if s not in VEK_DILY)
        print(f"{LISTY[typ]}: záznamů {len(zaznamy)}, nejistých buněk {nejiste}"
              + (f", připojeno k {drive}" if drive else ""))
    vypis("K ověření", upozorneni)
    print(f"Zapsáno: {a.vystup}" if zapsano else "Nic nebylo zapsáno.")


if __name__ == "__main__":
    main()
