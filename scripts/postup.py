#!/usr/bin/env python3
"""Vede postup práce na knize, přiděluje skeny čtenářům a plní živý přehled prehled.html.

  python postup.py zaloz --skeny SLOŽKA --ctenaru 4 --otevri
                                                     založí postup.json a přehled
  python postup.py zaloz --skeny SLOŽKA --ctenaru 4 --bez-prehledu
  python postup.py nastav --ctenaru 6 --prehled ano  změní, co se zvolilo na začátku
  python postup.py sleduj                            obnovuje přehled samo (spusť na pozadí)
  python postup.py prirad "Čtenář 1" 0001-0012       zapíše úsek a vypíše zadání pro čtenáře
  python postup.py prirad "Čtenář 5" 0001-0012 --ukol druhe
  python postup.py zprava "Čtenář 1" "úsek hotový" --hotovo
  python postup.py faze prevod
  python postup.py                                   jen obnoví přehled a vypíše stav

Spouští se ve složce knihy. Stav skenů se pozná ze souborů čtení, nikam se nepíše ručně.
Stránku prehled.html neupravuj, je součástí skillu a bere data ze složky prehled/.
"""
import argparse
import datetime
import json
import os
import re
import statistics
import sys
import time
import webbrowser
from pathlib import Path

sys.dont_write_bytecode = True  # nenechávat __pycache__ ve složce skillu
from matrika import (DATA, STAVY_ZAPISU, klic, konec, nacti_json, nejista_pole, osoby_cesty,
                     text_jinych_cteni, utf8)

SKILL = Path(__file__).resolve().parent.parent
FAZE = {"priprava": "Příprava", "cteni": "Čtení", "kontrola": "Kontrola", "prevod": "Převod",
        "sestaveni": "Sestavení", "navrat": "Návrat k nejistým", "vzorek": "Vzorek",
        "vystupy": "Výstupy", "hotovo": "Hotovo"}
SLOVO = "záznamů"
UVOD = {"cteni": "Přepiš přidělené skeny do JSON.",
        "druhe": "Ověř hotová čtení. Četl je někdo jiný, proto čti znovu z obrazu, záznam po "
                 "záznamu, a teprve pak porovnej. Postup je v oddílu „Ověření cizího čtení“.",
        "nejiste": "Vrať se k nejistým místům v hotových čteních. Postup je v oddílu "
                   "„Návrat k nejistým místům“."}
UKOLY = {"cteni": "první čtení", "druhe": "druhé čtení", "nejiste": "nejistá místa"}
PRO_PROHLIZEC = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
STAV_SLOVY = {"svobodny": "svobodný/á", "zenaty": "ženatý", "vdana": "vdaná",
              "rozvedeny": "rozvedený/á"}
POSTUP, DATA_PREHLEDU = Path("postup.json"), Path("prehled")
PAUZA = 30 * 60  # delší mezera mezi hotovými skeny je přestávka, do tempa se nepočítá


def ted():
    return datetime.datetime.now().isoformat(timespec="seconds")


def cas(sekundy):
    return datetime.datetime.fromtimestamp(sekundy).isoformat(timespec="seconds")


def zapis(cesta, text):
    """Najednou, aby stránka ani jiný proces nečetly půlku souboru."""
    docasny = cesta.with_name(f"{cesta.name}.{os.getpid()}.tmp")
    docasny.write_text(text, encoding="utf-8", newline="\n")
    for pokus in range(20):
        try:
            os.replace(docasny, cesta)
            return
        except PermissionError:  # Windows: soubor má právě otevřený prohlížeč
            time.sleep(0.05 * (pokus + 1))
    docasny.unlink()
    konec(f"{cesta} nejde přepsat, má ho otevřený jiný program")


def nacti_postup():
    if not POSTUP.is_file():
        konec("postup.json tu není; spusť skript ve složce knihy, poprvé s příkazem zaloz")
    data, chyba = nacti_json(POSTUP)
    if chyba:
        konec(f"{POSTUP}: {chyba}")
    return data


def uloz_postup(p):
    zapis(POSTUP, json.dumps(p, ensure_ascii=False, indent=1) + "\n")


# --- záznam pro přehled -----------------------------------------------------

def pro_prehled(z):
    """Záznam ze čtení převedený na obecné řádky; stránka polím matriky nerozumí."""
    def udaje(o):
        for popis, hodnota in (
                ("alias", o.get("alias")), ("rozená", o.get("rodne_prijmeni")),
                ("", o.get("vek", {}).get("zapis")),
                ("", STAV_SLOVY.get(o.get("stav"), o.get("stav"))),
                ("", o.get("povolani")),
                ("", o.get("obec")), ("č.", o.get("cislo_domu")),
                ("†", "" if o.get("zemrel") else None),
                ("nemanželské", "" if o.get("manzelske") is False else None)):
            if hodnota is not None:
                yield f"{popis} {hodnota}".strip()

    osoby = []
    for cesta, popis, o, _ in osoby_cesty(z):
        jmeno = " ".join(filter(None, (o.get("jmeno"), o.get("prijmeni"))))
        if "manzelka_predchoziho" in o:
            popis += " (manželka předchozího)"
        if jmeno or list(udaje(o)):
            osoby.append({"role": popis, "jmeno": jmeno, "udaje": list(udaje(o)),
                          "uroven": cesta.count("pribuzni")})
    dalsi = [[popis, str(z[pole])] for pole, popis in (
        ("datum_narozeni", "narození"), ("datum_krtu", "křest"), ("datum_umrti", "úmrtí"),
        ("datum_pohrbu", "pohřeb"), ("pricina_umrti", "příčina"))
        if pole in z]
    dalsi += [["přípisek", p["zapis"]] for p in z.get("pripisky", [])]
    dalsi += [["poznámka", p] for p in z.get("poznamky", [])]
    typ = {"narozeni": "narození", "snatek": "sňatek", "umrti": "úmrtí"}[z["typ"]]
    misto = " ".join(filter(None, (z.get("obec"), f"č. {z['cislo_domu']}" if "cislo_domu" in z
                                   else "")))
    return {"id": str(z["id"]), "nadpis": typ, "misto": misto,
            "datum": next((z[p] for p in DATA[z["typ"]][0] if p in z), ""),
            "osoby": osoby, "dalsi": dalsi,
            "jina": text_jinych_cteni(z),
            "stav": STAVY_ZAPISU[z["stav_zapisu"]["druh"]] if "stav_zapisu" in z else "",
            "nejiste": len(nejista_pole(z)),
            "vyrez": [{k: v[k] for k in ("x0", "y0", "x1", "y1")}
                      for v in z.get("vyrez", []) if "sken" not in v]}


def rozbor(data):
    """Kolik toho na skenu je, kolik je zapsáno a zda je sken dočtený."""
    pocet, zapsano = sum(s["pocet"] for s in data["strany"]), len(data["zaznamy"])
    hotovo = zapsano >= pocet and bool(zapsano or data.get("duvod"))
    return {"hotovo": hotovo, "dil": zapsano / pocet if pocet else 0, "zapsano": zapsano,
            "text": f"{pocet} {SLOVO}" if hotovo else f"{zapsano} z {pocet} {SLOVO}"}
# --- konec záznamu pro přehled ----------------------------------------------


# --- přehled ----------------------------------------------------------------

def obrazek(p, s):
    """Adresa skenu pro prohlížeč; PDF a TIFF převede na JPEG."""
    zdroj = Path(p["skeny_slozka"]) / s["soubor"]
    if zdroj.suffix.lower() not in PRO_PROHLIZEC:
        from priprav_sken import strany
        cil = DATA_PREHLEDU / "obr" / f"{s['id']}.jpg"
        if not cil.exists() and zdroj.is_file():
            cil.parent.mkdir(exist_ok=True)
            for i, (_, obr) in enumerate(strany(zdroj), 1):
                if i == s.get("stranka_pdf", 1):
                    obr.thumbnail((4000, 4000))
                    obr.save(cil, quality=80)
                    break
        zdroj = cil
    zdroj = zdroj.resolve()
    try:
        relativne = os.path.relpath(zdroj, Path.cwd()).replace("\\", "/")
        from urllib.parse import quote
        return quote(relativne)
    except ValueError:  # jiný disk
        return zdroj.as_uri()


def zpracuj_cteni(p, s, pamet):
    """Přečte čtení, jen když se změnilo; vrátí, zda bylo co zapsat."""
    soubor = Path(p["cteni"]) / f"{s['id']}.json"
    if not soubor.is_file():
        return pamet.pop(s["id"], None) is not None
    zmena = soubor.stat().st_mtime
    minule = pamet.get(s["id"], {})
    if minule.get("mtime") == zmena:
        return False
    data, chyba = nacti_json(soubor)
    try:
        zaznamy = [pro_prehled(z) for z in data["zaznamy"]]
        stav = rozbor(data)
        obsah = {"id": s["id"], "strany": [[x["strana"], x.get("folio", ""), x["pocet"]]
                                           for x in data["strany"]],
                 "duvod": data.get("duvod", ""), "hlaseni": data.get("hlaseni", []),
                 "zaznamy": zaznamy}
    except (KeyError, TypeError, AttributeError, IndexError):
        return False  # čtenář právě píše nebo soubor nemá správný tvar; to hlásí kontrola
    if p.get("prehled", True):
        zapis(DATA_PREHLEDU / f"{s['id']}.js",
              f"SKEN({json.dumps(obsah, ensure_ascii=False)})\n".replace("</", "<\\/"))
    pamet[s["id"]] = {
        "mtime": zmena, **stav,
        "nejiste": sum(z["nejiste"] for z in zaznamy),
        "folio": "–".join(dict.fromkeys(x[1] for x in obsah["strany"] if x[1])),
        # pozdější oprava nesmí posunout čas dokončení, počítá se z něj tempo
        "dokonceno": minule.get("dokonceno") or (zmena if stav["hotovo"] else None)}
    return True


def odhad(pamet, celkem, zacatek):
    """Sekundy do konce čtení podle posledních 40 skenů; None, dokud není z čeho počítat."""
    casy = sorted(m["dokonceno"] for m in pamet.values() if m["dokonceno"])
    zbyva = celkem - len(casy)
    if zbyva <= 0 or len(casy) < 3:
        return None
    casy = [zacatek, *casy] if 0 < zacatek < casy[0] else casy
    mezery = [b - a for a, b in zip(casy, casy[1:])][-40:]
    strop = max(PAUZA, 4 * statistics.median(mezery))
    aktivne = sum(min(m, strop) for m in mezery)
    return round(aktivne / len(mezery) * zbyva) if aktivne > 60 else None


def spocitej(p, pamet, overeno):
    # bez začátku (kniha přečtená dřív, než přehled vznikl) se čas neukazuje
    zacatek = datetime.datetime.fromisoformat(p["zacatek"]).timestamp() if p["zacatek"] else 0
    return {"precteno": sum(m["hotovo"] for m in pamet.values()), "overeno": overeno,
            "celkem": len(p["skeny"]), "zaznamu": sum(m["zapsano"] for m in pamet.values()),
            "nejiste": sum(m["nejiste"] for m in pamet.values()),
            "zbyva": odhad(pamet, len(p["skeny"]), zacatek)}


def obnov(p):
    """Zapíše data pro stránku; vrátí souhrn. Bez přehledu jen spočítá, co je hotové."""
    if not p.get("prehled", True):
        pamet = {}
        for s in p["skeny"]:
            zpracuj_cteni(p, s, pamet)
        return spocitej(p, pamet, 0)
    DATA_PREHLEDU.mkdir(exist_ok=True)
    sablona = (SKILL / "assets" / "prehled.html").read_text(encoding="utf-8")
    stranka = Path("prehled.html")
    if not stranka.is_file() or stranka.read_text(encoding="utf-8") != sablona:
        zapis(stranka, sablona)
    pamet_soubor = DATA_PREHLEDU / "pamet.json"
    pamet = (nacti_json(pamet_soubor)[0] or {}) if pamet_soubor.is_file() else {}
    verze = Path(__file__).stat().st_mtime
    if pamet.pop("verze", None) != verze:  # po změně skillu připravit všechny skeny znovu
        for m in pamet.values():
            m["mtime"] = None
    zmeneno = [zpracuj_cteni(p, s, pamet) for s in p["skeny"]]
    if any(zmeneno) or not pamet_soubor.is_file():
        zapis(pamet_soubor, json.dumps({**pamet, "verze": verze}))

    prideleno, overeno = {}, set()
    for u in p["useky"]:
        for id_ in u["skeny"]:
            if u["ukol"] == "cteni" or not u["hotovo"]:
                prideleno[id_] = u["kdo"]
            if u["ukol"] == "druhe" and u["hotovo"]:
                overeno.add(id_)
    skeny = []
    for s in p["skeny"]:
        m = pamet.get(s["id"])
        stav = ("overeno" if s["id"] in overeno else "precteno") if m and m["hotovo"] else (
            "cte" if m else "prideleno" if s["id"] in prideleno else "ceka")
        skeny.append({"id": s["id"], "stav": stav, "kdo": prideleno.get(s["id"], ""),
                      "obr": obrazek(p, s) if stav != "ceka" or Path(s["soubor"]).suffix.lower()
                      in PRO_PROHLIZEC else "",
                      **({k: m[k] for k in ("dil", "text", "nejiste", "folio")} if m else {}),
                      "v": m["mtime"] if m else 0})
    stavy = {s["id"]: s for s in skeny}
    agenti = []
    for u in p["useky"]:
        hotovo = [i for i in u["skeny"] if stavy[i]["stav"] in ("precteno", "overeno")]
        rozecteny = next((i for i in u["skeny"] if stavy[i]["stav"] == "cte"), None)
        dalsi = next((i for i in u["skeny"] if i not in hotovo), None)
        zpravy = [z for z in p["zpravy"] if z["kdo"] == u["kdo"] and z["kdy"] >= u["zadano"]]
        agenti.append({
            "kdo": u["kdo"], "ukol": UKOLY[u["ukol"]], "od": u["skeny"][0], "do": u["skeny"][-1],
            "celkem": len(u["skeny"]), "zadano": u["zadano"], "ukonceno": u["hotovo"],
            "hotovo": len(hotovo) if u["ukol"] == "cteni" else None,
            "sken": None if u["hotovo"] or u["ukol"] != "cteni" else rozecteny or dalsi,
            "zprava": zpravy[-1]["text"] if zpravy else ""})
        if agenti[-1]["sken"]:
            stavy[agenti[-1]["sken"]]["stav"] = "cte"
    # dočtené skeny se do hlášení píšou samy, podle času uložení čtení
    kdo_cetl = {i: u["kdo"] for u in p["useky"] if u["ukol"] == "cteni" for i in u["skeny"]}
    zpravy = p["zpravy"] + [
        {"kdy": cas(m["dokonceno"]), "kdo": kdo_cetl[i], "text": f"{i}: {m['text']}"
         + (f", nejistých {m['nejiste']}" if m["nejiste"] else "")}
        for i, m in pamet.items() if i in kdo_cetl and m["dokonceno"]]
    souhrn = spocitej(p, pamet, len(overeno))
    stav = {"kniha": p["kniha"], "slovo": SLOVO, "faze": p["faze"], "fazeNazvy": FAZE,
            "zacatek": p["zacatek"], "konec": p.get("konec"), "souhrn": souhrn,
            "skeny": skeny, "agenti": agenti,
            "zpravy": sorted(zpravy, key=lambda z: z["kdy"])[-60:]}
    text = json.dumps(stav, ensure_ascii=False).replace("</", "<\\/")
    cil = DATA_PREHLEDU / "stav.js"
    # čas zápisu se mění jen se změnou obsahu, ať je na stránce vidět, kdy se něco stalo
    if not cil.is_file() or text not in cil.read_text(encoding="utf-8"):
        zapis(cil, f"STAV({text},{json.dumps(ted())})\n")
    return souhrn


# --- příkazy ----------------------------------------------------------------

def soubory_skenu(slozka):
    from priprav_sken import soubory
    for soubor in soubory([slozka]):
        if soubor.suffix.lower() != ".pdf":
            yield {"soubor": soubor.name}
            continue
        try:
            import fitz
        except ImportError:
            konec("pro PDF je potřeba PyMuPDF (pip install pymupdf)")
        with fitz.open(soubor) as pdf:
            for i in range(1, len(pdf) + 1):
                yield {"soubor": soubor.name, "stranka_pdf": i}


def zaloz(a):
    if POSTUP.exists():
        konec("postup.json už tu je; pokračuj v něm, nezakládej ho znovu")
    if not a.skeny.is_dir():
        konec(f"složka skenů neexistuje: {a.skeny}")
    kniha = (nacti_json(a.kniha)[0] or {}) if a.kniha.is_file() else {}
    skeny = [{"id": f"{i:04d}", **s} for i, s in enumerate(soubory_skenu(a.skeny), 1)]
    zacatek, hotove = time.time(), {}
    if a.cteni.is_dir():  # rozdělaná kniha: jména skenů podle toho, co už je přečtené
        for soubor in sorted(a.cteni.glob("*.json")):
            data = nacti_json(soubor)[0] or {}
            hotove[soubor.stem] = {k: v for k, v in data.get("sken", {}).items()
                                   if k in ("soubor", "stranka_pdf")}
            zacatek = min(zacatek, soubor.stat().st_mtime)
    a.cteni.mkdir(parents=True, exist_ok=True)
    pouzite = [h for h in hotove.values() if h]
    if any(h and {"id": i, **h} not in skeny for i, h in hotove.items()):
        volne = [s for s in skeny if {k: v for k, v in s.items() if k != "id"} not in pouzite]
        cisla = (f"{i:04d}" for i in range(1, 100000) if f"{i:04d}" not in hotove)
        skeny = sorted([{"id": i, **h} for i, h in hotove.items() if h]
                       + [{**s, "id": next(cisla)} for s in volne], key=lambda s: s["id"])
        print("POZOR: názvy hotových čtení nejdou podle pořadí souborů; zkontroluj „skeny“ "
              "v postup.json")
    p = {"kniha": kniha.get("nazev") or Path.cwd().name, "skeny_slozka": str(a.skeny.resolve()),
         "cteni": a.cteni.as_posix(), "zacatek": cas(zacatek), "faze": "priprava",
         "prehled": not a.bez_prehledu, "ctenaru": a.ctenaru,
         "useky": [], "zpravy": [], "skeny": skeny}
    uloz_postup(p)
    print(f"Založeno: postup.json, skenů {len(skeny)} ({skeny[0]['id']} = {skeny[0]['soubor']})")
    print("Nejde-li pořadí souborů s pořadím knihy, uprav „skeny“ v postup.json ještě před "
          "přidělováním.")
    return p


def rozsah(text, p):
    platna, vysledek = [s["id"] for s in p["skeny"]], []
    for kus in text.split(","):
        m = re.fullmatch(r"\s*(\d+)(?:\s*[-–]\s*(\d+))?\s*", kus)
        if not m:
            konec(f"rozsah „{kus}“ nemá tvar 0001-0012")
        od, do = m[1].zfill(4), (m[2] or m[1]).zfill(4)
        vybrane = [i for i in platna if od <= i <= do]
        if not vybrane:
            konec(f"skeny {kus} v postup.json nejsou")
        vysledek += vybrane
    return vysledek


def zadani(p, u):
    """Úplný text pro subagenta, aby každý čtenář dostal totéž."""
    skeny = {s["id"]: s for s in p["skeny"]}
    slozka = Path.cwd()
    jmeno = re.sub(r"\W+", "_", klic(u["kdo"])).strip("_")
    ctenar = SKILL / "references" / "ctenar.md"
    radky = [
        f"Jsi {u['kdo']}. {UVOD[u['ukol']]}", "",
        "- Skill nespouštěj, SKILL.md nečti a další agenty nespouštěj. Koordinátor je někdo jiný.",
        f"- Nejdřív si celé přečti {ctenar} a řiď se tím.",
        f"- Skripty: {SKILL / 'scripts'}", f"- Pracuj ve složce {slozka}",
        f"- Skeny (jen ke čtení): {p['skeny_slozka']}",
        "- Pravidla knihy a písaři: slovnik.json (jen přes --pro-ctenare), kniha.json",
        f"- Vlastní výřezy a pomocné soubory jen do vyrezy/{jmeno}/",
        f"- Čtení piš do {p['cteni']}/ a ulož každý sken hned, jak ho dočteš."]
    if u.get("poznamka"):
        radky.append(f"- K úseku: {u['poznamka']}")
    radky += ["", "Tvoje skeny (v tomto pořadí):"]
    for i in u["skeny"]:
        s = skeny[i]
        radky.append(f"- {p['cteni']}/{i}.json ← {s['soubor']}"
                     + (f", stránka PDF {s['stranka_pdf']}" if "stranka_pdf" in s else "")
                     + (f", snímek {s['snimek']}" if "snimek" in s else ""))
    return "\n".join(radky)


def prirad(p, a):
    skeny = rozsah(a.rozsah, p)
    for u in p["useky"]:
        spolecne = [i for i in skeny if i in u["skeny"]]
        if spolecne and u["ukol"] == a.ukol and not u["hotovo"]:
            konec(f"{spolecne[0]} už čte {u['kdo']}; nejdřív jeho úsek ukonči: "
                  f"zprava \"{u['kdo']}\" \"…\" --hotovo")
        if spolecne and a.ukol == "druhe" and u["ukol"] == "cteni" and u["kdo"] == a.kdo:
            konec(f"{a.kdo} četl {spolecne[0]} poprvé; druhé čtení patří někomu jinému")
    ctou = {u["kdo"] for u in p["useky"] if not u["hotovo"]} - {a.kdo}
    if p.get("ctenaru") and len(ctou) >= p["ctenaru"]:
        konec(f"najednou smí číst {p['ctenaru']} a už čtou: {', '.join(sorted(ctou))}; "
              "počkej, až někdo skončí, nebo se zeptej uživatele a změň to: nastav --ctenaru N")
    u = {"kdo": a.kdo, "ukol": a.ukol, "skeny": skeny, "zadano": ted(), "hotovo": None}
    if a.poznamka:
        u["poznamka"] = a.poznamka
    p["useky"].append(u)
    if p["faze"] == "priprava":
        p["faze"] = "cteni"
    p["zpravy"].append({"kdy": u["zadano"], "kdo": "Koordinátor",
                        "text": f"{a.kdo}: {UKOLY[a.ukol]} {skeny[0]}–{skeny[-1]}"})
    print("Zadání pro čtenáře, předej ho celé a beze změny:\n")
    print(zadani(p, u))
    print()


def zprava(p, a):
    p["zpravy"].append({"kdy": ted(), "kdo": a.kdo, "text": a.text})
    if a.hotovo:
        moje = [u for u in p["useky"] if u["kdo"] == a.kdo and not u["hotovo"]]
        if not moje:
            konec(f"{a.kdo} nemá žádný otevřený úsek")
        for u in moje:
            u["hotovo"] = ted()


def sleduj(a):
    """Obnovuje stránku, dokud kniha není hotová nebo se tři hodiny nic neděje."""
    if not nacti_postup().get("prehled", True):
        konec("přehled je vypnutý; zapne ho: nastav --prehled ano")
    print("Přehled se obnovuje; skončí s fází hotovo nebo po 3 hodinách klidu.", flush=True)
    klid, minule = time.time(), None
    while True:
        p = nacti_postup()
        if not p.get("prehled", True):
            print("Přehled je vypnutý, sledování skončilo.")
            return
        souhrn = obnov(p)
        stav = (souhrn, p)
        if stav != minule:
            klid, minule = time.time(), stav
        if p["faze"] == "hotovo" or time.time() - klid > 3 * 3600:
            print("Sledování skončilo.")
            return
        time.sleep(a.interval)


def pocet(text):
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError("má být celé číslo od 1")
    return int(text)


def main():
    utf8()
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    prikazy = ap.add_subparsers(dest="prikaz")
    c = prikazy.add_parser("zaloz", help="založit postup a přehled")
    c.add_argument("--skeny", type=Path, required=True, help="složka se skeny")
    c.add_argument("--cteni", type=Path, default=Path("cteni"))
    c.add_argument("--kniha", type=Path, default=Path("kniha.json"))
    c.add_argument("--ctenaru", type=pocet, help="kolik čtenářů smí číst najednou")
    c.add_argument("--otevri", action="store_true", help="otevřít přehled v prohlížeči")
    c.add_argument("--bez-prehledu", action="store_true", help="uživatel přehled nechce")
    c = prikazy.add_parser("nastav", help="změnit počet čtenářů nebo přehled")
    c.add_argument("--ctenaru", type=pocet)
    c.add_argument("--prehled", choices=("ano", "ne"))
    c = prikazy.add_parser("prirad", help="přidělit úsek a vypsat zadání")
    c.add_argument("kdo")
    c.add_argument("rozsah", help="0001-0012 nebo 0003,0007")
    c.add_argument("--ukol", choices=UKOLY, default="cteni")
    c.add_argument("--poznamka", help="co platí jen pro tento úsek: roky, písař, obec")
    c = prikazy.add_parser("zprava", help="zapsat, co agent ohlásil")
    c.add_argument("kdo")
    c.add_argument("text")
    c.add_argument("--hotovo", action="store_true", help="agent svůj úsek dokončil")
    c = prikazy.add_parser("faze", help="přejít na další krok")
    c.add_argument("faze", choices=FAZE)
    c = prikazy.add_parser("sleduj", help="obnovovat přehled samo")
    c.add_argument("--interval", type=float, default=4, help="sekund mezi kontrolami")
    a = ap.parse_args()

    if a.prikaz == "sleduj":
        sleduj(a)
        return
    p = zaloz(a) if a.prikaz == "zaloz" else nacti_postup()
    if a.prikaz == "prirad":
        prirad(p, a)
    elif a.prikaz == "zprava":
        zprava(p, a)
    elif a.prikaz == "nastav":
        p["ctenaru"] = a.ctenaru or p.get("ctenaru")
        if a.prehled:
            p["prehled"] = a.prehled == "ano"
    elif a.prikaz == "faze":
        p["faze"] = a.faze
        p.pop("konec", None)
        if a.faze == "hotovo":
            p["konec"] = ted()
    if a.prikaz in ("prirad", "zprava", "faze", "nastav"):
        uloz_postup(p)
    s = obnov(p)
    print(f"{FAZE[p['faze']]}: přečteno {s['precteno']} z {s['celkem']} skenů, "
          f"{SLOVO} {s['zaznamu']}, nejistých polí {s['nejiste']}"
          + (f", zbývá asi {s['zbyva'] // 60} min čtení" if s["zbyva"] else ""))
    if p.get("prehled", True) and a.prikaz in ("zaloz", "nastav"):
        print(f"Přehled: {Path('prehled.html').resolve()}")
        if a.prikaz == "nastav" and a.prehled or a.prikaz == "zaloz" and a.otevri:
            webbrowser.open(Path("prehled.html").resolve().as_uri())


if __name__ == "__main__":
    main()
