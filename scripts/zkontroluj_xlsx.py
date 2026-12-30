#!/usr/bin/env python3
"""Zkontroluje, zda hotový xlsx splňuje strukturu indexu matriky. Nic nemění.

  python zkontroluj_xlsx.py krty.xlsx

CHYBA = porušená struktura, K OVĚŘENÍ = podezřelý obsah, o kterém rozhoduje sken.
Návratový kód: 0 bez chyb, 1 s chybami.
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

sys.dont_write_bytecode = True  # nenechávat __pycache__ ve složce skillu
from matrika import (CISELNE, LISTY, SLOUPCE, VEK_DILY, Jmena, automaticke, utf8,
                     zkontroluj_radky)
from vytvor_xlsx import chybejici_sloupce, rozsahy_pravidla, sloupce_listu, urci_typ


def zkontroluj_list(ws, typ, jmena):
    sloupce, chyby = sloupce_listu(ws, typ)
    if chyby:
        return 0, 0, chyby + ["obsah se kvůli hlavičce nekontroloval"], []

    overit, zaznamy, rucne_barvene = [], [], []
    chybi = chybejici_sloupce(sloupce, typ, SLOUPCE[typ])
    if chybi:
        overit.append("starší index bez sloupců " + ", ".join(chybi)
                      + "; doplní je vytvor_xlsx.py --pripojit")
    pravidlo = rozsahy_pravidla(ws)
    nepokryte = []
    ids = []
    auto = automaticke(sloupce)
    datove = [s for s in sloupce if s not in auto]
    prazdne, posledni = [], 1
    for r in range(2, ws.max_row + 1):
        bunky = dict(zip(sloupce, ws[r]))
        # Řádek jen s id nebo předvyplněným vzorcem není záznam.
        if all(bunky[s].value in (None, "") for s in datove):
            prazdne.append(r)
            continue
        posledni = r
        z = {}
        for s in sloupce:
            bunka = bunky[s]
            v, adresa = bunka.value, bunka.coordinate
            if bunka.fill.fill_type and s != "id":
                rucne_barvene.append(adresa)
            if not any(c1 <= bunka.column <= c2 and r1 <= r <= r2
                       for c1, r1, c2, r2 in pravidlo):
                nepokryte.append(adresa)
            if v in (None, "") or s in auto:
                continue
            if isinstance(v, str):
                if v.startswith("=") and bunka.data_type == "f":
                    chyby.append(f"{adresa}: {s} obsahuje vzorec")
                    continue
                if v != v.strip():
                    chyby.append(f"{adresa}: {s} má mezeru na začátku nebo na konci")
                if v.startswith("#") and bunka.data_type == "e":
                    chyby.append(f"{adresa}: {s} obsahuje chybovou hodnotu {v}")
                if s in CISELNE and re.fullmatch(r"\s*\d+\s*", v):
                    chyby.append(f"{adresa}: {s} = {v}: číslo uložené jako text")
                v = v.strip()
            elif isinstance(v, bool) or not isinstance(v, (int, float)):
                chyby.append(f"{adresa}: {s} = {v}: má být text nebo číslo "
                             "(nepřevedl to Excel na datum?)")
                continue
            elif s not in CISELNE:
                overit.append(f"{adresa}: {s} = {v}: číslo v textovém sloupci")
            z[s] = int(v) if isinstance(v, float) and v.is_integer() else v
        ids.append((r, bunky["id"].value))
        if "věk total" in auto:
            chyby += chyby_veku(bunky, r)
        zaznamy.append((f"ř. {r}", z))

    dira = [r for r in prazdne if r < posledni]
    if dira:
        chyby.append("prázdné řádky mezi záznamy: " + ", ".join(map(str, dira[:10])))
    chyby += chyby_id(ids)
    if not pravidlo:
        chyby.append("chybí podmíněné formátování pro „?“")
    elif nepokryte:
        chyby.append(f"pravidlo pro „?“ nepokrývá {len(nepokryte)} buněk, "
                     f"např. {', '.join(nepokryte[:5])}")
    if rucne_barvene:
        overit.append(f"ručně podbarvené buňky ({len(rucne_barvene)}): "
                      f"{', '.join(rucne_barvene[:5])}; červená má být jen z pravidla")

    nejiste = sum("?" in str(v) for _, z in zaznamy for v in z.values())
    obsah, prevody, nezname = zkontroluj_radky(zaznamy, typ, jmena)
    obsah += [f"křestní jméno mimo tabulku: {s} ({', '.join(m[:5])})" for s, m in nezname.items()]
    overit += [f"křestní jméno není normalizované: {p} ({n}×)" for p, n in prevody.items()]
    return len(zaznamy), nejiste, chyby, overit + obsah


def chyby_veku(bunky, r):
    veky = [bunky[s] for s in VEK_DILY]
    celkem = bunky["věk total"]
    vyplneno = any(b.value not in (None, "") for b in veky)
    if celkem.value in (None, ""):
        return [f"{celkem.coordinate}: chybí vzorec věk total"] if vyplneno else []
    if celkem.data_type != "f":
        return [f"{celkem.coordinate}: věk total je pevná hodnota místo vzorce"]
    odkazy = set(re.findall(r"\$?([A-Z]{1,3})\$?(\d+)", str(celkem.value)))
    ocekavane = {(get_column_letter(b.column), str(r)) for b in veky}
    if odkazy != ocekavane:
        return [f"{celkem.coordinate}: vzorec věk total neodkazuje na R, M, D, H svého řádku"]
    return []


def chyby_id(ids):
    chyby = []
    spatne = [r for r, i in ids if not isinstance(i, int) or isinstance(i, bool)]
    if spatne:
        chyby.append("id chybí nebo není celé číslo na řádcích: "
                     + ", ".join(map(str, spatne[:10])))
    platna = [i for r, i in ids if r not in spatne]
    opakovana = [i for i, n in Counter(platna).items() if n > 1]
    if opakovana:
        chyby.append("opakovaná id: " + ", ".join(map(str, opakovana[:10])))
    elif not spatne and platna != list(range(1, len(platna) + 1)):
        chyby.append("id netvoří souvislou řadu 1, 2, 3… v pořadí řádků")
    return chyby


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("soubor", nargs="+", type=Path)
    a = p.parse_args()
    jmena = Jmena()

    celkem_chyb = 0
    for soubor in a.soubor:
        if not soubor.is_file():
            sys.exit(f"CHYBA: soubor neexistuje: {soubor}")
        wb = load_workbook(soubor)
        rozpoznano = 0
        for ws in wb.worksheets:
            typ = urci_typ(ws, [b.value for b in ws[1]])
            if not typ:
                print(f"{soubor.name} / {ws.title}: není index matriky, přeskočeno")
                continue
            rozpoznano += 1
            pocet, nejiste, chyby, overit = zkontroluj_list(ws, typ, jmena)
            if ws.title != LISTY[typ]:
                overit.insert(0, f"list se jmenuje jinak než {LISTY[typ]}")
            stav = "struktura v pořádku" if not chyby else f"chyb: {len(chyby)}"
            print(f"{soubor.name} / {ws.title} ({typ}): {stav}, "
                  f"záznamů: {pocet}, nejistých buněk: {nejiste}")
            for text in chyby:
                print(f"  CHYBA: {text}")
            for text in overit:
                print(f"  K OVĚŘENÍ: {text}")
            celkem_chyb += len(chyby)
        if not rozpoznano:
            print(f"CHYBA: {soubor.name} neobsahuje žádný list indexu matriky")
            celkem_chyb += 1
    sys.exit(1 if celkem_chyb else 0)


if __name__ == "__main__":
    main()
