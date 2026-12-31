#!/usr/bin/env python3
"""Opraví jedno pole ve čtení, zapíše to do opravy.csv a čtení znovu zkontroluje.

  python oprav.py cteni 0012-3 "kmotri[2].prijmeni" Nowak --duvod "třetí výřez, V jako ve Václav"
  python oprav.py cteni 0012-3 otec.prijmeni "Nowak?" --jina Nowok --duvod "o i a možné"
  python oprav.py cteni 0012-3 otec.povolani --smaz --duvod "patří svědkovi"

Číslo v závorce je id osoby. Bez otazníku v nové hodnotě zmizí i jiná možná čtení toho pole.
"""
import argparse
import csv
import datetime
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # nenechávat __pycache__ ve složce skillu
from matrika import konec, nacti_json, nastav_pole, pole_podle_cesty, utf8, zkontroluj_cteni

LOG = ["záznam", "pole", "bylo", "je", "důvod", "kdy"]


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cteni", type=Path, help="složka čtení")
    p.add_argument("zaznam", help="id záznamu, např. 0012-3")
    p.add_argument("pole", help="cesta k poli")
    p.add_argument("hodnota", nargs="?")
    p.add_argument("--jina", action="append", default=[], help="jiné možné čtení; lze opakovat")
    p.add_argument("--smaz", action="store_true", help="pole odstranit")
    p.add_argument("--duvod", required=True)
    a = p.parse_args()

    if (a.hodnota is None) != a.smaz:
        konec("zadej novou hodnotu, nebo --smaz")
    sken, _, cislo = a.zaznam.rpartition("-")
    soubor = a.cteni / f"{sken}.json"
    data, chyba = nacti_json(soubor)
    if chyba:
        konec(f"{soubor}: {chyba}")
    z = next((x for x in data["zaznamy"] if str(x["id"]) == cislo), None)
    if z is None:
        konec(f"{soubor}: záznam {cislo} tam není")
    puvodni_chyby = set(zkontroluj_cteni(json.loads(json.dumps(data)))[0])
    bylo = pole_podle_cesty(z, a.pole)
    if isinstance(bylo, (dict, list)) and not a.smaz:
        konec(f"{a.pole} není jednoduchá hodnota, upřesni pole")
    if bylo is None and a.smaz:
        konec(f"{a.pole} v záznamu není")
    if a.smaz and a.pole.endswith("]"):
        konec("celou osobu smaž přímo v souboru čtení")
    jina = [j for j in z.pop("jina_cteni", []) if j["pole"] != a.pole]
    jina += [{"pole": a.pole, "cteni": j} for j in a.jina]
    if jina:
        z["jina_cteni"] = jina

    # jestli je pole text, číslo, nebo ano/ne, rozhoduje formát, ne dosavadní hodnota
    moznosti = [a.hodnota]
    if a.hodnota in ("true", "false"):
        moznosti = [a.hodnota == "true"]
    elif re.fullmatch(r"\d+(\.\d+)?", a.hodnota or ""):
        moznosti.append(float(a.hodnota) if "." in a.hodnota else int(a.hodnota))
    for nova in moznosti:
        nastav_pole(z, a.pole, nova)
        chyby = [c for c in zkontroluj_cteni(json.loads(json.dumps(data)))[0]
                 if c not in puvodni_chyby]
        if not chyby:
            break
    if chyby:
        konec("oprava by porušila formát, nic se nezapsalo:\n  " + "\n  ".join(chyby))
    soubor.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8", newline="\n")
    log = a.cteni.resolve().parent / "opravy.csv"
    novy = not log.exists()
    with open(log, "a", encoding="utf-8-sig" if novy else "utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        if novy:
            w.writerow(LOG)
        w.writerow([a.zaznam, a.pole, bylo, nova, a.duvod,
                    datetime.datetime.now().isoformat(" ", "minutes")])
    print(f"{a.zaznam} {a.pole}: {bylo} → {'smazáno' if a.smaz else nova}")


if __name__ == "__main__":
    main()
