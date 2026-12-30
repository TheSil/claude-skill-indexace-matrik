#!/usr/bin/env python3
"""Složí čtení do hlavního JSON knihy (matrika-data/1). Spouští koordinátor.

  python sestav_json.py cteni --slovnik slovnik.json --priprav-prevody prevody.csv
  python sestav_json.py cteni --slovnik slovnik.json --prevody prevody.csv \\
      --kniha kniha.json -o data.json --uloz-slovnik

Nepotřebuje žádnou knihovnu (jen --index vyžaduje openpyxl).
"""
import argparse
import copy
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True  # nenechávat __pycache__ ve složce skillu
from matrika import (DRUH_POLE, POSTAVENI, Jmena, cti_csv, dopln_odvozene, hruby_klic, klic,
                     konec, nacti_json, nacti_povolani, nejista_pole, osoby, over_format,
                     pole_podle_cesty, prirozene, radky_podle_typu, soubory_json, utf8, vypis,
                     zkontroluj_cteni, zkontroluj_radky, zkontroluj_sled, zkontroluj_slovnik,
                     zkontroluj_vicercata)
from hledej import podezrela_prijmeni, zdvojene_zaznamy
from navrhy import nacti_kmeny, navrh_muzskeho, navrh_povolani, navrh_prijmeni

PREVODY = ["druh", "zápis", "orig", "moderně", "výskyt", "návrh"]
NAVRH = "návrh"  # značka u podob, které odhadl skript a nikdo je ještě neviděl
DRUHY = ["jméno", "příjmení", "povolání", "obec"]
KLIC_DRUHU = {"jmeno": "jméno", "prijmeni": "příjmení", "povolani": "povolání", "obec": "obec"}
DVOJICE, RUZNA = "dvojice", "různá"  # podobná jména, která se neslučují
VYNECHAT, NEZNAME = "-", "?"         # povolání: nezapisuje se / nerozumíme mu


def nacti_cteni(soubory):
    vysledek, chyby, idcka = [], [], Counter(s.stem for s in soubory)
    for soubor in soubory:
        data, chyba = nacti_json(soubor)
        nalez = [chyba] if chyba else zkontroluj_cteni(data)[0]
        chyby += [f"{soubor.name}: {t}" for t in nalez]
        vysledek.append((soubor.stem, data))
    chyby += [f"soubor {s} je ve vstupu dvakrát" for s, n in idcka.items() if n > 1]
    if chyby:
        konec("čtení nejsou v pořádku, vrať je čtenáři:\n  " + "\n  ".join(chyby))
    return vysledek


def texty(z):
    """Vydá (držitel, pole, druh, pohlaví) pro všechny převáděné texty záznamu."""
    if "obec" in z:
        yield z, "obec", DRUH_POLE["obec"], None
    for _, o, pohlavi in osoby(z):
        for pole, druh in DRUH_POLE.items():
            if pole in o:
                yield o, pole, druh, pohlavi


def casti(druh, text):
    jadro = text.rstrip("? ")
    return (jadro.split() if druh == "jméno" else [jadro]) if jadro else []


def zapsane_podoby(cteni):
    """Vrátí {(druh, zápis): [záznamy]}; koncový otazník k podobě nepatří."""
    podoby = defaultdict(list)
    for sken, data in cteni:
        for z in data["zaznamy"]:
            for o, pole, druh, _ in texty(z):
                for cast in casti(druh, o[pole]):
                    podoby[druh, cast].append(f"{sken}-{z['id']}")
    return podoby


def pohlavi_prijmeni(cteni):
    """Vrátí ({příjmení: kolikrát u muže}, {příjmení: kolikrát u ženy}) podle zápisu."""
    pocty = {"m": Counter(), "ž": Counter()}
    for _, data in cteni:
        for z in data["zaznamy"]:
            for o, pole, druh, pohlavi in texty(z):
                if druh == "příjmení" and pohlavi:
                    pocty[pohlavi][o[pole].rstrip("? ")] += 1
    return pocty["m"], pocty["ž"]


def nacti_prevody(cesta):
    """Vrátí {(druh, zápis): (orig, moderně)}, i s dosud nevyplněnými řádky."""
    prevody = {}
    for r in cti_csv(cesta):
        if not set(PREVODY[:4]) <= set(r):
            konec(f"{cesta}: čekají se sloupce {';'.join(PREVODY)}")
        k = ((r["druh"] or "").strip(), (r["zápis"] or "").strip())
        hodnota = ((r["orig"] or "").strip(), (r["moderně"] or "").strip())
        if prevody.get(k, hodnota) != hodnota:
            konec(f"{cesta}: „{k[1]}“ ({k[0]}) je tam dvakrát a různě")
        prevody[k] = hodnota
    return prevody


def neovereno(cesta):
    """Podoby, u kterých v převodech zůstala značka „návrh“."""
    return {((r["druh"] or "").strip(), (r["zápis"] or "").strip())
            for r in cti_csv(cesta) if (r.get(NAVRH) or "").strip()}


def priprav_prevody(cteni, podoby, cesta, z_indexu):
    """Vypíše zapsané podoby k převodu. Co už je v souboru vyplněné, zachová."""
    prevody = nacti_prevody(cesta) if cesta.exists() else {}
    navrhy = neovereno(cesta) if cesta.exists() else set()
    jmena, povolani, kmeny = Jmena(), nacti_povolani(), nacti_kmeny()
    muzi, zeny = pohlavi_prijmeni(cteni)
    k_navrhu = []
    for druh, zapis in podoby:
        if any(prevody.get((druh, zapis), ())):
            continue
        hodnota = z_indexu.get((druh, zapis), ("", ""))
        if hodnota[1]:
            pass  # rozdělaný index a slovník farnosti mají přednost před obecnou tabulkou
        elif druh == "jméno" and jmena.get(zapis):
            hodnota = ("", jmena.get(zapis)[0])
        elif druh == "povolání" and klic(zapis) in povolani:
            hodnota = ("", povolani[klic(zapis)])
        elif druh in ("povolání", "příjmení") and "?" not in zapis:
            k_navrhu.append((druh, zapis))
        prevody[druh, zapis] = hodnota
    for druh, zapis in k_navrhu:
        if druh == "povolání":
            hodnota = ("", navrh_povolani(zapis, kmeny))
        else:
            muz = navrh_muzskeho(zapis, muzi, zeny[zapis] > muzi[zapis])
            znamy = prevody.get((druh, muz), ("", ""))  # už rozhodnutý mužský tvar
            hodnota = (znamy[0] or muz, znamy[1] or navrh_prijmeni(muz)) if muz else (
                "", navrh_prijmeni(zapis))
        if hodnota[1]:
            prevody[druh, zapis] = hodnota
            navrhy.add((druh, zapis))
    # podle dnešní podoby, aby varianty jednoho jména stály pod sebou
    radky = sorted(prevody.items(), key=lambda p: (
        DRUHY.index(p[0][0]) if p[0][0] in DRUHY else 9, klic(p[1][1] or p[0][1]), klic(p[0][1]),
        p[0][1]))
    with open(cesta, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(PREVODY)
        for k, hodnota in radky:
            mista = list(dict.fromkeys(podoby.get(k, [])))
            vyskyt = f"{len(podoby[k])}× ({', '.join(mista[:3])})" if mista else ""
            w.writerow([*k, *hodnota, vyskyt, NAVRH if k in navrhy else ""])
    podobne = defaultdict(set)
    for (d, z), (_, m) in {**z_indexu, **prevody}.items():
        if m:
            podobne[d, hruby_klic(z)].add(f"{z} → {m}")
    prazdne = []
    for k, (_, mod) in radky:
        if not mod:
            shody = sorted(podobne[k[0], hruby_klic(k[1])])
            prazdne.append(f"{k[0]}: {k[1]}"
                           + (f" – podobné: {', '.join(shody[:4])}" if shody else ""))
    print(f"Zapsáno: {cesta} (podob: {len(radky)}, z toho návrhů k ověření: {len(navrhy)})")
    vypis("K doplnění", prazdne)


# --- slovník farnosti -------------------------------------------------------

def nacti_slovnik(cesta):
    data, chyba = nacti_json(cesta)
    chyby = [chyba] if chyba else zkontroluj_slovnik(data)
    if chyby:
        konec(f"{cesta}: " + "\n  ".join(chyby))
    return data


def prevody_slovniku(slovnik):
    prevody = {(KLIC_DRUHU[p["druh"]], p["zapis"]): (p.get("orig", ""), p["norm"])
               for p in slovnik["podoby"]}
    ruzne = {(DVOJICE, " / ".join(sorted((p["a"], p["b"])))): ("", RUZNA)
             for p in slovnik["ruzne"]}
    return prevody, ruzne


def prirad_osoby(data, slovnik, doslovne):
    """Totožnost osob z dokladů ve slovníku; záznamy se neslučují, jen dostanou id osoby."""
    zaznamy, upozorneni = {z["id"]: z for z in data["zaznamy"]}, []
    for osoba in slovnik["osoby"]:
        cele = f"{osoba['jmeno']} {osoba['prijmeni']}"
        for d in osoba["doklady"]:
            if d["kniha"] != data["kniha"]["id"]:
                continue
            o = pole_podle_cesty(zaznamy.get(d["zaznam"]), d["pole"])
            if not isinstance(o, dict):
                upozorneni.append(f"osoba {osoba['id']} ({cele}): doklad {d['zaznam']} "
                                  f"{d['pole']} v knize není")
                continue
            o["osoba_id"] = osoba["id"]
            if "nejiste" in d:
                o["osoba_nejista"] = True
            prijmeni = {(o.get(p) or {}).get("norm") for p in ("prijmeni", "rodne_prijmeni")}
            znama = {osoba["prijmeni"], osoba.get("rodne_prijmeni")}
            jmeno = (o.get("jmeno") or {}).get("norm") or "?"
            jine = "?" not in jmeno and jmeno != osoba["jmeno"]
            if jine or not any(p is None or "?" in p for p in prijmeni) and not prijmeni & znama:
                upozorneni.append(f"osoba {osoba['id']} ({cele}): v dokladu {d['zaznam']} "
                                  f"{d['pole']} je jiné jméno; ověř totožnost")
            zapis = pole_podle_cesty(doslovne[d["zaznam"]], d["pole"]) or {}
            zapis = {p: zapis[p] for p in ("jmeno", "prijmeni") if p in zapis}
            if zapis and zapis not in osoba.setdefault("zapisy", []):
                osoba["zapisy"].append(zapis)
    return upozorneni


def dopln_slovnik(slovnik, prevody, podoby, jmena):
    """Přidá jisté převody této knihy; vrátí (počet nových, rozpory)."""
    druhy = {v: k for k, v in KLIC_DRUHU.items()}
    znama, ruzne = prevody_slovniku(slovnik)
    nove, rozpory = 0, []
    for (druh, zapis), (orig, mod) in prevody.items():
        if druh == DVOJICE and mod == RUZNA and (druh, zapis) not in ruzne:
            a, b = zapis.split(" / ", 1)
            je_obec = any(d == "obec" and m in (a, b) for (d, _), (_, m) in prevody.items())
            slovnik["ruzne"].append({"druh": "obec" if je_obec else "prijmeni", "a": a, "b": b})
            nove += 1
        if (druh, zapis) not in podoby or "?" in zapis + orig + mod or druh not in druhy:
            continue
        orig = "" if orig == zapis else orig
        if (druh, zapis) in znama:
            if znama[druh, zapis] != (orig, mod):
                rozpory.append(f"{druh} {zapis} → {mod}, ale ve slovníku → "
                               f"{znama[druh, zapis][1]}; rozhodni a jedno oprav")
        elif druh != "jméno" or (jmena.get(zapis) or ("",))[0] != mod:  # obecná jména netřeba
            slovnik["podoby"].append({"druh": druhy[druh], "zapis": zapis,
                                      **({"orig": orig} if orig else {}), "norm": mod})
            nove += 1
    poradi = list(KLIC_DRUHU)
    for misto in slovnik["mista"]:
        zapisy = {p["zapis"] for p in slovnik["podoby"]
                  if p["druh"] == "obec" and p["norm"] == misto["nazev"]} - {misto["nazev"]}
        if zapisy:
            misto["zapisy"] = sorted(zapisy | set(misto.get("zapisy", [])))
    slovnik["podoby"].sort(key=lambda p: (poradi.index(p["druh"]), klic(p["norm"]), p["zapis"]))
    return nove, rozpory


def poznamky_mimo(data, slovnik):
    povolene = slovnik["poznamky"]
    mimo = defaultdict(list)
    for z in data["zaznamy"]:
        for text in z.get("poznamky", []):
            if not any(text == p or p.endswith("…") and text.startswith(p[:-1]) for p in povolene):
                mimo[text].append(z["id"])
    return [f"poznámka mimo slovník: {t} ({', '.join(m[:5])})" for t, m in mimo.items()]


def mista_mimo(data, slovnik):
    znama, mimo = {m["nazev"] for m in slovnik["mista"]}, Counter()
    for z in data["zaznamy"]:
        for o, pole, druh, _ in texty(z):
            if druh == "obec" and o[pole]["norm"] and "?" not in o[pole]["norm"]:
                mimo[o[pole]["norm"]] += o[pole]["norm"] not in znama
    mimo = [f"{m} ({n}×)" for m, n in mimo.most_common() if n]
    return ["místa mimo slovník, ověř a doplň do mista: " + ", ".join(mimo)] if mimo else []


def preved(druh, text, prevody, ktery=1):
    jadro = casti(druh, text)
    if not jadro:
        return "?"
    novy = " ".join(prevody[druh, w][ktery] or w for w in jadro)
    nejisty = novy.endswith("?") or ("?" in text if ktery else text.endswith("?"))
    return novy.rstrip("? ") + ("?" if nejisty else "")


def preved_zaznam(z, prevody):
    for o, pole, druh, _ in list(texty(z)):
        text = o[pole]
        if druh == "jméno":
            o[pole] = {"orig": text, "norm": preved(druh, text, prevody)}
            continue
        cil = prevody[druh, text.rstrip("? ")][1] if text.rstrip("? ") else "?"
        if druh == "povolání" and cil == VYNECHAT:
            del o[pole]
        elif druh == "povolání" and POSTAVENI in cil:  # „kovář; postavení: domkář“
            hodnota = o.pop(pole)
            for kus in preved(druh, text, prevody).split(";"):
                postaveni = kus.strip().startswith(f"{POSTAVENI}:")
                kus = kus.split(":", 1)[-1].strip()
                kus += "?" * (text.endswith("?") and not kus.endswith("?"))
                if kus:
                    o["postaveni" if postaveni else pole] = {"orig": hodnota, "norm": kus}
        elif druh == "povolání" and cil == NEZNAME and text.rstrip("? "):
            o[pole] = {"orig": text, "norm": None}
        else:
            o[pole] = {"orig": preved(druh, text, prevody, 0),
                       "norm": preved(druh, text, prevody)}


def sestav(cteni, kniha, prevody):
    skeny, zaznamy, prirazeno = [], [], set()
    oddily = kniha.pop("doplnit_obec", None) or []
    for i, oddil in enumerate(oddily):
        if not {"od", "do", "obec"} <= set(oddil):
            konec("kniha.json: doplnit_obec čeká položky {od, do, obec}")
    for sken, data in cteni:
        skeny.append({"id": sken, **data["sken"], "strany": data["strany"],
                      **({"duvod": data["duvod"]} if "duvod" in data else {})})
        for poradi, z in enumerate(data["zaznamy"], 1):
            cislo = z.pop("id")
            preved_zaznam(z, prevody)
            for role in [r for r, h in z.items() if h in ({}, []) and r != "dite"]:
                del z[role]
            if "obec" not in z:
                for i, oddil in enumerate(oddily):
                    if prirozene(oddil["od"]) <= prirozene(sken) <= prirozene(oddil["do"]):
                        z["obec"] = {"orig": None, "norm": oddil["obec"]}
                        prirazeno.add(i)
            z = {"id": f"{sken}-{cislo}", "sken": sken, "typ": z.pop("typ"), "poradi": poradi, **z}
            if "sourozenci" in z.get("vicercata", {}):
                z["vicercata"]["sourozenci"] = [s if "-" in s else f"{sken}-{s}"
                                                for s in z["vicercata"]["sourozenci"]]
            dopln_odvozene(z)
            zaznamy.append(z)
    nepouzite = [f"kniha.json: doplnit_obec {oddily[i]['od']}–{oddily[i]['do']} nic nedoplnilo"
                 for i in range(len(oddily)) if i not in prirazeno]
    kniha = {k: v for k, v in kniha.items() if v is not None}
    return {"format": "matrika-data/1", "kniha": kniha, "skeny": skeny,
            "zaznamy": zaznamy}, nepouzite


# --- kontrola celé knihy ----------------------------------------------------

def zkontroluj_skeny(skeny):
    upozorneni, kde = [], defaultdict(list)
    for s in skeny:
        if s.get("snimek") is not None:
            kde[s["snimek"]].append(s)
    for snimek, stejne in sorted(kde.items()):
        folia = [tuple(x.get("folio") for x in s["strany"]) for s in stejne]
        if len(set(folia)) < len(folia):
            upozorneni.append(f"snímek {snimek} je tu vícekrát: "
                              + ", ".join(s["id"] for s in stejne))
    cisla = sorted(kde)
    mezery = [str(a + 1) if b - a == 2 else f"{a + 1}–{b - 1}"
              for a, b in zip(cisla, cisla[1:]) if b - a > 1]
    if mezery:
        upozorneni.append("v řadě chybějí snímky: " + ", ".join(mezery))
    return upozorneni


def nerozhodnute_dvojice(data, prevody, z_indexu):
    """Podobná, ale různě převedená příjmení a obce, o kterých se ještě nerozhodlo."""
    nove = {"příjmení": Counter(), "obec": Counter()}
    for z in data["zaznamy"]:
        for o, pole, druh, _ in texty(z):
            if druh in nove and o[pole]["norm"]:
                nove[druh][o[pole]["norm"]] += 1
    upozorneni = []
    for druh, pocty in nove.items():
        dosud = {mod for (d, _), (_, mod) in z_indexu.items() if d == druh}
        skupiny = defaultdict(set)
        for p in {*pocty, *dosud}:
            if "?" not in p:
                skupiny[hruby_klic(p)].add(p)
        for a in sorted(p for p in pocty if "?" not in p):
            for b in sorted(skupiny[hruby_klic(a)]):
                dvojice = " / ".join(sorted((a, b)))
                if (a == b or (b in pocty and b < a) or (a in dosud and b in dosud)
                        or prevody.get((DVOJICE, dvojice), ("", ""))[1] == RUZNA):
                    continue
                kolik = f"{pocty[b]}×" if b in pocty else "v indexu"
                upozorneni.append(
                    f"podobná dvojice ({druh}): {a} ({pocty[a]}×) a {b} ({kolik}); "
                    f"sjednoť, nebo přidej do převodů řádek „{DVOJICE};{dvojice};;{RUZNA};“")
    return upozorneni


def zkontroluj_jmena(data):
    jmena, upozorneni, nezname = Jmena(), [], defaultdict(list)
    for z in data["zaznamy"]:
        for popis, o, pohlavi in osoby(z):
            jmeno = (o.get("jmeno") or {}).get("norm") or "?"
            slova = [] if "?" in jmeno else jmeno.split()
            for slovo in slova:
                if not jmena.get(slovo):
                    nezname[slovo].append(z["id"])
            znamy = jmena.get(slova[0]) if slova else None
            if znamy and pohlavi and znamy[1] != pohlavi:
                upozorneni.append(f"{z['id']}: {popis} = {jmeno}: nesedí pohlaví")
    return upozorneni + [f"křestní jméno mimo tabulku: {s} ({', '.join(m[:5])})"
                         for s, m in nezname.items()]


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cteni", nargs="+", help="soubory čtenářů nebo složky")
    p.add_argument("--priprav-prevody", type=Path, metavar="CSV",
                   help="jen vypsat zapsané podoby k převodu")
    p.add_argument("--prevody", type=Path, metavar="CSV", help="vyplněné převody")
    p.add_argument("--kniha", type=Path, help="údaje o knize (kniha.json)")
    p.add_argument("--index", type=Path, metavar="XLSX",
                   help="rozdělaný index: převzít jeho podoby příjmení a obcí")
    p.add_argument("--slovnik", type=Path, metavar="JSON",
                   help="slovník farnosti: předvyplní převody, hlídá poznámky")
    p.add_argument("--uloz-slovnik", action="store_true",
                   help="po sestavení přidat do slovníku nové jisté převody")
    p.add_argument("-o", "--vystup", type=Path, help="hlavní JSON knihy")
    a = p.parse_args()

    cteni = nacti_cteni(soubory_json(a.cteni))
    podoby = zapsane_podoby(cteni)
    z_indexu = {}
    if a.index:
        from vytvor_xlsx import podoby_z_indexu
        z_indexu = podoby_z_indexu(a.index)
    slovnik, ruzne = None, {}
    if a.uloz_slovnik and not a.slovnik:
        konec("--uloz-slovnik potřebuje --slovnik")
    if a.slovnik:
        slovnik = nacti_slovnik(a.slovnik)
        znama, ruzne = prevody_slovniku(slovnik)
        z_indexu = {**znama, **z_indexu}
    if a.priprav_prevody:
        priprav_prevody(cteni, podoby, a.priprav_prevody, z_indexu)
        return
    if not (a.prevody and a.kniha and a.vystup):
        konec("chybí --prevody, --kniha nebo -o (nebo použij --priprav-prevody)")
    prevody = {**ruzne, **nacti_prevody(a.prevody)}
    chybi = [f"{z} ({d})" for d, z in podoby if not prevody.get((d, z), ("", ""))[1]]
    if chybi:
        konec(f"v tabulce převodů není vyplněno {len(chybi)} podob: "
              + ", ".join(chybi[:20]) + "; doplň je (nové přidá --priprav-prevody)")
    kniha, chyba = nacti_json(a.kniha)
    if chyba or not isinstance(kniha, dict):
        konec(f"{a.kniha}: {chyba or 'má být objekt'}")

    hlaseni = [f"{sken}: {t}" for sken, d in cteni for t in d.get("hlaseni", [])]
    doslovne = {f"{sken}-{z['id']}": copy.deepcopy(z) for sken, d in cteni for z in d["zaznamy"]}
    data, overit = sestav(cteni, kniha, prevody)
    if slovnik:
        overit += prirad_osoby(data, slovnik, doslovne)
    chyby = over_format(data, "matrika-data/1")
    if chyby:
        konec("výsledek neodpovídá formátu:\n  " + "\n  ".join(chyby[:20]))
    jmena = Jmena()
    overit += (zkontroluj_skeny(data["skeny"])
               + zkontroluj_sled([(z["id"], z) for z in data["zaznamy"]])
               + zkontroluj_vicercata(data) + zkontroluj_jmena(data)
               + nerozhodnute_dvojice(data, prevody, z_indexu))
    for typ, radky in radky_podle_typu(data).items():
        overit += [t for t in zkontroluj_radky(radky, typ, jmena)[0]
                   if "nesedí pohlaví" not in t]
    if slovnik:
        overit += poznamky_mimo(data, slovnik) + mista_mimo(data, slovnik)
        nove, rozpory = dopln_slovnik(slovnik, prevody, podoby, jmena)
        overit += rozpory
    a.vystup.parent.mkdir(parents=True, exist_ok=True)
    a.vystup.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8", newline="\n")
    print(f"Skenů: {len(data['skeny'])}, záznamů: {len(data['zaznamy'])}, "
          f"nejistých polí: {sum(len(nejista_pole(z)) for z in data['zaznamy'])}")
    prazdne = [f"{s['id']} ({s['duvod']})" for s in data["skeny"] if "duvod" in s]
    if prazdne:
        print("Bez záznamů: " + ", ".join(prazdne))
    vypis("Škrtnuté, zdvojené a nečitelné zápisy",
          [f"{z['id']}: {z['stav_zapisu']['druh']}, {z['stav_zapisu']['duvod']}"
           for z in data["zaznamy"] if "stav_zapisu" in z])
    vicercata = [z for z in data["zaznamy"] if "vicercata" in z]
    if vicercata:
        print("Vícerčata: " + ", ".join(dict.fromkeys(
            " + ".join(sorted([z["id"], *z["vicercata"].get("sourozenci", [])], key=prirozene))
            for z in vicercata)))
    vypis("Hlášení čtenářů", hlaseni)
    vypis("K ověření", list(dict.fromkeys(overit)))
    ruzne = {z for (d, z), (_, mod) in prevody.items() if d == DVOJICE and mod == RUZNA}
    podezrela = podezrela_prijmeni(data["zaznamy"], ruzne)
    vypis("Možná přehlédnuté písmeno, porovnej s obrazem"
          + (" (prvních 60)" if podezrela[60:] else ""), podezrela[:60])
    vypis("Možná zdvojené zápisy", zdvojene_zaznamy(data["zaznamy"]))
    navrhy = neovereno(a.prevody) & set(podoby)
    if navrhy:
        print(f"Převody se značkou „{NAVRH}“, které ještě nikdo neověřil: {len(navrhy)}")
    print(f"Zapsáno: {a.vystup}")
    if a.uloz_slovnik:
        a.slovnik.write_text(json.dumps(slovnik, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8", newline="\n")
        print(f"Zapsáno: {a.slovnik} (nových podob: {nove})")


if __name__ == "__main__":
    main()
