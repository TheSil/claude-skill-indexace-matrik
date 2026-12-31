#!/usr/bin/env python3
"""Ověří JSON skillu podle pole „format“: čtení, hlavní data, review i slovník. Nic nemění.

  python zkontroluj_json.py cteni/0012.json
  python zkontroluj_json.py cteni --skeny skeny/
  python zkontroluj_json.py slovnik.json review.json data.json

CHYBA = musí se opravit, K OVĚŘENÍ = podívej se znovu do skenu. Návratový kód 1 při chybě.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # nenechávat __pycache__ ve složce skillu
from matrika import (FORMATY, nacti_json, nejista_pole, over_format, soubory_json, utf8,
                     zkontroluj_cteni, zkontroluj_slovnik)


def chyba_rozmeru(data, slozka):
    """Procenta výřezů dávají smysl jen vůči správnému skenu."""
    from PIL import Image, ImageOps
    sken = data["sken"]
    cesta = slozka / sken["soubor"]
    if not cesta.is_file():
        return [f"sken {sken['soubor']} ve složce {slozka} není"]
    if cesta.suffix.lower() == ".pdf":
        return []
    with Image.open(cesta) as obr:
        rozmer = ImageOps.exif_transpose(obr).size
    if rozmer != (sken["sirka"], sken["vyska"]):
        return [f"sken má {rozmer[0]}×{rozmer[1]} px, zapsáno {sken['sirka']}×{sken['vyska']}"]
    return []


OKOLI = 10  # písaři i z tolika skenů před úsekem a za ním; ruka se mění pozvolna


def vypis_pro_ctenare(data, skeny):
    """Jedna položka na řádek, bez podob, míst a osob: ty by čtení ovlivnily."""
    cisla = [int(c) for c in re.findall(r"\d+", skeny)]
    for pole in "pravidla", "pisari", "zkratky", "poznamky":
        polozky = data.get(pole) or []
        if pole == "pisari" and cisla:
            vse = len(polozky)
            polozky = [x for x in polozky
                       if any(int(x.get("od") or 0) - OKOLI <= c
                              <= int(x.get("do") or 10**6) + OKOLI for c in cisla)]
            pole += f" (z okolí tvých skenů, {len(polozky)} z {vse})"
        print(f"{pole}:")
        for x in polozky:
            print(" ", json.dumps(x, ensure_ascii=False))


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("vstup", nargs="+", help="soubory .json nebo složky")
    p.add_argument("--skeny", type=Path, help="složka se skeny; ověří u čtení i rozměry")
    p.add_argument("--pro-ctenare", nargs="?", const="", metavar="SKENY",
                   help="ze slovníku vypsat jen to, co smí čtenář vidět před čtením; "
                        "se skeny (0012,0013) jen písaře z jejich okolí")
    a = p.parse_args()
    if a.pro_ctenare is not None:
        for soubor in soubory_json(a.vstup):
            vypis_pro_ctenare(nacti_json(soubor)[0] or {}, a.pro_ctenare)
        return
    chybne = 0
    for soubor in soubory_json(a.vstup):
        data, chyba = nacti_json(soubor)
        format_ = data.get("format") if isinstance(data, dict) else None
        overit = []
        if chyba:
            chyby = [chyba]
        elif format_ == "matrika-cteni/1":
            chyby, overit = zkontroluj_cteni(data)
        elif format_ == "matrika-slovnik/1":
            chyby = zkontroluj_slovnik(data)
        elif format_ in FORMATY:
            chyby = over_format(data, format_)
        else:
            chyby = ["neznámý format; čeká se " + ", ".join(FORMATY)]
        if a.skeny and not chyby and format_ == "matrika-cteni/1":
            chyby += chyba_rozmeru(data, a.skeny)
        popis = f"v pořádku ({format_})"
        if not chyby and "zaznamy" in data:
            nejista = sum(len(nejista_pole(z)) for z in data["zaznamy"])
            popis += f", záznamů: {len(data['zaznamy'])}, nejistých polí: {nejista}"
        print(f"{soubor.name}: " + (f"chyb: {len(chyby)}" if chyby else popis))
        for text in chyby:
            print(f"  CHYBA: {text}")
        for text in overit:
            print(f"  K OVĚŘENÍ: {text}")
        chybne += bool(chyby)
    sys.exit(1 if chybne else 0)


if __name__ == "__main__":
    main()
