#!/usr/bin/env python3
"""Hledá v celé knize: podobná příjmení, podezřelá čtení, zdvojené zápisy. Nic nemění.

  python hledej.py data.json Nowak Nowack
  python hledej.py cteni --podezrele
  python hledej.py data.json --zdvojene
  python hledej.py slovnik.json Oskolio Fegetin

Vstupem je hlavní JSON, složka čtení (pak se porovnávají doslovné zápisy), nebo slovník:
v něm najde podobná místa a příjmení, nic jiného z něj neukáže.
"""
import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True  # nenechávat __pycache__ ve složce skillu
from matrika import (datum_zaznamu, hruby_klic, klic, konec, lisi_se_pismenem, nacti_json,
                     osoby_cesty, prirozene, soubory_json, utf8, vypis)

SLOVNIK = "matrika-slovnik/1"
VZACNE, CASTE = 2, 5  # kolikrát je příjmení v knize


def nacti_zaznamy(cesta):
    """Záznamy z hlavního JSON, nebo ze složky čtení s id „0012-3“."""
    zaznamy = []
    for soubor in soubory_json([cesta]):
        data, chyba = nacti_json(soubor)
        if chyba or not isinstance(data, dict) or "zaznamy" not in data:
            konec(f"{soubor}: {chyba or 'není to čtení ani hlavní JSON'}")
        cteni = data.get("format") == "matrika-cteni/1"
        for z in data["zaznamy"]:
            zaznamy.append({**z, "id": f"{soubor.stem}-{z['id']}"} if cteni else z)
    return zaznamy


def text(o, pole):
    """Dnešní podoba; ve čtení doslovný zápis, u nepřevedených hodnot orig."""
    v = o.get(pole)
    return ((v.get("norm") or v.get("orig")) if isinstance(v, dict) else v) or ""


def vyskyty(zaznamy):
    """{příjmení: [výskyt]}; doplněná příjmení (orig null) se nepočítají."""
    podle = defaultdict(list)
    for z in zaznamy:
        obec = text(z, "obec")
        for cesta, popis, o, _ in osoby_cesty(z):
            for pole in ("prijmeni", "rodne_prijmeni"):
                v = o.get(pole)
                if v and not (isinstance(v, dict) and v["orig"] is None):
                    podle[text(o, pole).rstrip("?")].append({
                        "id": z["id"], "pole": f"{cesta}.{pole}", "popis": popis,
                        "zapis": v["orig"] if isinstance(v, dict) else v,
                        "jmeno": text(o, "jmeno"), "obec": text(o, "obec") or obec})
    podle.pop("", None)
    return podle


def podezrela_prijmeni(zaznamy, ruzne=()):
    """Vzácné příjmení se od častého liší písmenem a sedí k němu obec nebo křestní jméno.

    Nejčastější druh sebejisté chyby. ruzne = dvojice „A / B“, o kterých je rozhodnuto.
    """
    podle = {p: v for p, v in vyskyty(zaznamy).items() if "?" not in p}
    caste = [p for p, v in podle.items() if len(v) >= CASTE]
    nalezy = []
    for a, vzacne in podle.items():
        if len(vzacne) > VZACNE or len(a) < 4:
            continue
        for b in caste:
            if abs(len(a) - len(b)) > 1 or " / ".join(sorted((a, b))) in ruzne:
                continue
            prvni = klic(a)[1:] == klic(b)[1:]  # D/V, H/K, S/L se pletou nejvíc
            if not (prvni or lisi_se_pismenem(a, b)):
                continue
            obce = {v["obec"] for v in podle[b]} - {""}
            jmena = {v["jmeno"] for v in podle[b]} - {"", "?"}
            for v in vzacne:
                if "?" in v["zapis"]:
                    continue  # o tomhle už se ví
                shoda = [s for s, x in ((f"obec {v['obec']}", v["obec"] in obce),
                                        (f"i tam {v['jmeno']}", v["jmeno"] in jmena)) if x]
                if shoda:
                    vaha = 2 * len(shoda) + 2 * prvni + min(len(podle[b]), 30) / 10
                    nalezy.append((vaha, v, a, b, len(podle[b]), shoda))
    nejlepsi = {}
    for n in sorted(nalezy, key=lambda n: -n[0]):
        nejlepsi.setdefault((n[1]["id"], n[1]["pole"]), n)
    return [f"{v['id']} {v['pole']}: {v['zapis']}, nemá být {b} ({kolik}×)? {', '.join(shoda)}"
            for _, v, a, b, kolik, shoda in nejlepsi.values()]


def zdvojene_zaznamy(zaznamy):
    """Stejný typ, datum a hlavní osoba na dvou místech knihy; škrtnuté už vyřešené vynechá."""
    podle = defaultdict(list)
    for z in zaznamy:
        datum = datum_zaznamu(z) or "?"
        hlavni = [z[r] for r in ("dite", "otec", "zenich", "nevesta", "zemrely") if r in z]
        kdo = tuple(hruby_klic(text(o, p)) for o in hlavni for p in ("jmeno", "prijmeni"))
        if "?" not in datum and "?" not in "".join(kdo) and sum(map(bool, kdo)) > 1:
            podle[z["typ"], datum, kdo].append(z)
    return [", ".join(z["id"] for z in stejne) + f": {stejne[0]['typ']} {datum}, {' '.join(kdo)}"
            for (_, datum, kdo), stejne in podle.items()
            if len(stejne) > 1 and not any("stav_zapisu" in z or "vicercata" in z for z in stejne)]


def podobna(zaznamy, hledane):
    """Příjmení, která mohou být totéž, s obcemi a křestními jmény."""
    podle = vyskyty(zaznamy)
    for jmeno in hledane:
        h = hruby_klic(jmeno)
        bez_prvniho = klic(jmeno)[1:]
        shody = [(p, v) for p, v in podle.items()
                 if any(hruby_klic(x) == h or lisi_se_pismenem(x, jmeno)
                        or klic(x)[1:] == bez_prvniho
                        for x in {p, *(w["zapis"] for w in v)})]
        print(f"{jmeno}: podobných příjmení {len(shody)}")
        for p, v in sorted(shody, key=lambda x: -len(x[1])):
            def vycet(pole, nejvic):
                return ", ".join(f"{t} {n}×" for t, n in
                                 Counter(w[pole] for w in v if w[pole]).most_common(nejvic))
            idcka = sorted({w["id"] for w in v}, key=prirozene)
            print(f"  {p} {len(v)}× | zápisy: {vycet('zapis', 6)} | obce: {vycet('obec', 4)} | "
                  f"jména: {vycet('jmeno', 5)} | {', '.join(idcka[:6])}{' …' if idcka[6:] else ''}")


def ve_slovniku(data, hledane):
    """Podobná místa a zápisy příjmení ze slovníku."""
    for slovo in hledane:
        def sedi(x):
            return hruby_klic(x) == hruby_klic(slovo) or lisi_se_pismenem(x, slovo)
        mista = [f"{m['nazev']} ({m.get('vztah', 'vztah neuveden')})" for m in data.get("mista", [])
                 if any(map(sedi, [m["nazev"], *m.get("zapisy", [])]))]
        mista += [f"{p['zapis']} → {p['norm']}" for p in data.get("podoby", [])
                  if p["druh"] == "obec" and sedi(p["zapis"]) and not mista]
        prijmeni = [f"{p['zapis']} → {p['norm']}" for p in data.get("podoby", [])
                    if p["druh"] == "prijmeni" and sedi(p["zapis"])]
        print(f"{slovo}: místa: {', '.join(mista) or 'nic'} | "
              f"příjmení: {', '.join(prijmeni[:8]) or 'nic'}")


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("vstup", type=Path, help="data.json, složka čtení, nebo slovnik.json")
    p.add_argument("prijmeni", nargs="*", help="příjmení, ke kterým hledat podobná")
    p.add_argument("--podezrele", action="store_true", help="možná přehlédnutá písmena")
    p.add_argument("--zdvojene", action="store_true", help="stejný zápis na dvou místech")
    a = p.parse_args()
    if not (a.prijmeni or a.podezrele or a.zdvojene):
        konec("zadej příjmení, --podezrele, nebo --zdvojene")
    if a.vstup.is_file() and (data := nacti_json(a.vstup)[0] or {}).get("format") == SLOVNIK:
        ve_slovniku(data, a.prijmeni)
        return
    zaznamy = nacti_zaznamy(a.vstup)
    podobna(zaznamy, a.prijmeni)
    if a.podezrele:
        vypis("Porovnej s obrazem", podezrela_prijmeni(zaznamy) or ["nic"])
    if a.zdvojene:
        vypis("Možná zdvojené zápisy", zdvojene_zaznamy(zaznamy) or ["nic"])


if __name__ == "__main__":
    main()
