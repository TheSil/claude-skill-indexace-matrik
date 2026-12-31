#!/usr/bin/env python3
"""Vede postup práce na knize, přiděluje skeny čtenářům a plní živý přehled prehled.html.

  python postup.py zaloz --skeny SLOŽKA --ctenaru 4 --otevri
                                                     založí postup.json a přehled
  python postup.py zaloz --skeny SLOŽKA --ctenaru 4 --bez-prehledu
  python postup.py nastav --ctenaru 6 --prehled ano  změní, co se zvolilo na začátku
  python postup.py sleduj                            obnovuje přehled samo (spusť na pozadí)
  python postup.py davka 0001-0072 --usek 4 --druhe 0003,0011 --poznamka "písař 1"
                                                     rozdělí skeny na úseky předem, pro víc čtenářů
  python postup.py uzavri                            ukončí dočtené úseky, vypíše nedočtené
  python postup.py prirad "Čtenář 1" 0001-0004       zapíše úsek a zadání do zadani/
  python postup.py prirad "Čtenář 7" 0025-0028 --po "Čtenář 3" --zprava "co stojí za zmínku"
                                                     ukončí úsek Čtenáře 3 a přidělí další
  python postup.py prirad "Čtenář 5" 0001-0012 --ukol druhe
  python postup.py zprava "Čtenář 1" "úsek hotový" --hotovo
  python postup.py faze prevod
  python postup.py                                   jen obnoví přehled a vypíše stav

Spouští se ve složce knihy. Stav skenů se pozná ze souborů čtení, nikam se nepíše ručně.
Stránku prehled.html neupravuj, je součástí skillu a bere data ze složky prehled/.
"""
import argparse
import csv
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
V_USEKU = {"druhe": 100, "nejiste": 50}  # kolik záznamů, resp. nejistých polí unese jeden čtenář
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


def nastav_fazi(p, faze):
    """Změní krok a zapíše, kdy začal; přehled z toho počítá, jak dlouho který trval."""
    if faze != p["faze"] or not p.get("faze_zapis"):
        p.setdefault("faze_zapis", []).append([faze, ted()])
    p["faze"] = faze
    p.pop("konec", None)
    if faze == "hotovo":
        p["konec"] = ted()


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
            for _, obr in strany(zdroj, [s.get("stranka_pdf", 1)]):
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


def konec_useku(p, u):
    """Kdy čtenář skončil: zapsal to koordinátor, nebo po sobě čtenář uklidil výřezy."""
    slozka = Path("vyrezy") / slozka_ctenare(u["kdo"])
    if u["hotovo"] or not slozka.is_dir() or next(slozka.rglob("*.jpg"), None):
        return u["hotovo"]
    if u["ukol"] == "cteni" and not all((Path(p["cteni"]) / f"{i}.json").is_file()
                                        for i in u["skeny"]):
        return None
    uklizeno = cas(slozka.stat().st_mtime)
    return uklizeno if uklizeno >= u["zadano"] else None


def prubeh(p, konce):
    """Kolik je z kroku po čtení hotovo a kolik zbývá; None, nedá-li se to spočítat."""
    zapis_fazi = p.get("faze_zapis")
    if p["faze"] in ("priprava", "cteni", "hotovo") or not zapis_fazi:
        return None
    if p["faze"] == "prevod" and Path("prevody.csv").is_file():
        with open("prevody.csv", encoding="utf-8-sig", newline="") as f:
            radky = list(csv.DictReader(f, delimiter=";"))
        if radky and "návrh" in radky[0]:
            return {"hotovo": sum(not (r["návrh"] or "").strip() for r in radky),
                    "celkem": len(radky), "co": "projitých podob jmen a míst"}
    od = zapis_fazi[-1][1]
    useky = [(u["zadano"], k) for u, k in zip(p["useky"], konce) if not k or k >= od]
    if not useky:
        return None
    hotove = sorted(k for _, k in useky if k)
    vysledek = {"hotovo": len(hotove), "celkem": len(useky), "co": "hotových úseků čtenářů"}
    if hotove and len(hotove) < len(useky):
        # úseky jsou podobně velké a čtenáři je berou z fronty jeden po druhém
        sekundy = [datetime.datetime.fromisoformat(t).timestamp() for t in hotove]
        zacatek = datetime.datetime.fromisoformat(min(z for z, _ in useky)).timestamp()
        volno, trvani = [zacatek] * min(p.get("ctenaru") or 1, len(useky)), []
        for t in sekundy:
            volno.sort()
            trvani.append(max(0, t - volno.pop(0)))
            volno.append(t)
        zbyva, usek = len(useky) - len(hotove), statistics.mean(trvani)
        volno = sorted(volno)[:zbyva]  # kdy začaly úseky, které teď běží
        prace = zbyva * usek - sum(min(usek, sekundy[-1] - v) for v in volno)
        posledni = max(usek - (sekundy[-1] - volno[-1]), usek / 4)  # běžící úseky se protáhnou
        vysledek |= {"zbyva": round(max(prace / len(volno), posledni)), "kdy": hotove[-1]}
    return vysledek


def posledni_zmena(p, pamet):
    """Co se ve složce knihy změnilo naposledy; je z toho vidět, že práce běží."""
    soubory = [(s.stat().st_mtime, s.name) for v in ("*.json", "*.csv", "*.xlsx")
               for s in Path().glob(v) if s.name != POSTUP.name]
    soubory += [(m["mtime"], f"{p['cteni']}/{i}.json") for i, m in pamet.items() if m["mtime"]]
    zmena, nazev = max(soubory, default=(0, ""))
    return [cas(zmena), nazev] if nazev else None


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

    prideleno, overeno, konce = {}, set(), [konec_useku(p, u) for u in p["useky"]]
    for u, ukonceno in zip(p["useky"], konce):
        for id_ in u["skeny"]:
            if u["ukol"] == "cteni" or not ukonceno:
                prideleno[id_] = u["kdo"]
            if u["ukol"] == "druhe" and ukonceno:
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
    agenti, znovu = [], []
    for u, ukonceno in zip(p["useky"], konce):
        hotovo = [i for i in u["skeny"] if stavy[i]["stav"] in ("precteno", "overeno")]
        rozecteny = next((i for i in u["skeny"] if stavy[i]["stav"] == "cte"), None)
        dalsi = next((i for i in u["skeny"] if i not in hotovo), None)
        # v dávce čeká úsek na volného čtenáře; začatý má složku výřezů nebo první čtení
        zacal = (Path("vyrezy") / slozka_ctenare(u["kdo"])).is_dir() or (
            u["ukol"] == "cteni" and bool(hotovo))
        zpravy = [z for z in p["zpravy"] if z["kdo"] == u["kdo"] and z["kdy"] >= u["zadano"]]
        agenti.append({
            "kdo": u["kdo"], "ukol": UKOLY[u["ukol"]], "od": u["skeny"][0], "do": u["skeny"][-1],
            "celkem": len(u["skeny"]), "zadano": u["zadano"], "ukonceno": ukonceno,
            "hotovo": len(hotovo) if u["ukol"] == "cteni" else None,
            "zacal": zacal,
            "sken": rozecteny or dalsi if zacal and not ukonceno and u["ukol"] == "cteni"
                    else None,
            "zprava": zpravy[-1]["text"] if zpravy else ""})
        if agenti[-1]["sken"]:
            stavy[agenti[-1]["sken"]]["stav"] = "cte"
        if zacal and not ukonceno and u["ukol"] != "cteni":
            znovu += u["skeny"]
    for i in znovu:  # druhé čtení a návrat k nejistým jsou vidět na celém úseku
        stavy[i]["stav"] = "cte"
    # dočtené skeny se do hlášení píšou samy, podle času uložení čtení
    kdo_cetl = {i: u["kdo"] for u in p["useky"] if u["ukol"] == "cteni" for i in u["skeny"]}
    zpravy = p["zpravy"] + [
        {"kdy": cas(m["dokonceno"]), "kdo": kdo_cetl[i], "text": f"{i}: {m['text']}"
         + (f", nejistých {m['nejiste']}" if m["nejiste"] else "")}
        for i, m in pamet.items() if i in kdo_cetl and m["dokonceno"]]
    zpravy += [{"kdy": k, "kdo": u["kdo"],
                "text": f"{UKOLY[u['ukol']]} {u['skeny'][0]}–{u['skeny'][-1]} hotové"}
               for u, k in zip(p["useky"], konce) if k and u["ukol"] != "cteni"]
    souhrn = spocitej(p, pamet, len(overeno))
    stav = {"kniha": p["kniha"], "slovo": SLOVO, "faze": p["faze"], "fazeNazvy": FAZE,
            "zacatek": p["zacatek"], "konec": p.get("konec"), "souhrn": souhrn,
            "fazeZapis": p.get("faze_zapis", []), "prubeh": prubeh(p, konce),
            "zmena": posledni_zmena(p, pamet),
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
         "faze_zapis": [["priprava", ted()]],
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


def slozka_ctenare(kdo):
    return re.sub(r"\W+", "_", klic(kdo)).strip("_")


def zadani(p, u):
    """Úplný text pro subagenta, aby každý čtenář dostal totéž."""
    skeny = {s["id"]: s for s in p["skeny"]}
    slozka = Path.cwd()
    radky = [
        f"# {u['kdo']}: {UKOLY[u['ukol']]}", "", UVOD[u["ukol"]], "",
        "- Skill nespouštěj, SKILL.md nečti a další agenty nespouštěj. Koordinátor je někdo jiný.",
        f"- Skripty: {SKILL / 'scripts'}", f"- Pracuj ve složce {slozka}",
        f"- Skeny (jen ke čtení): {p['skeny_slozka']}",
        "- Pravidla knihy a písaři: kniha.json a výpis `zkontroluj_json.py slovnik.json "
        f"--pro-ctenare {','.join(u['skeny'])}`; jinak slovník neotvírej",
        f"- Vlastní výřezy a pomocné soubory jen do vyrezy/{slozka_ctenare(u['kdo'])}/",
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


def obsah_useku(p, skeny):
    """Kolik je v hotových čteních úseku záznamů a nejistých polí."""
    zaznamy = []
    for id_ in skeny:
        soubor = Path(p["cteni"]) / f"{id_}.json"
        if soubor.is_file():
            zaznamy += (nacti_json(soubor)[0] or {}).get("zaznamy", [])
    return len(zaznamy), sum(pro_prehled(z)["nejiste"] for z in zaznamy)


def pridej_usek(p, kdo, ukol, skeny, poznamka):
    """Zapíše úsek a zadání do souboru; vrátí krátký text pro subagenta."""
    u = {"kdo": kdo, "ukol": ukol, "skeny": skeny, "zadano": ted(), "hotovo": None}
    if poznamka:
        u["poznamka"] = poznamka
    p["useky"].append(u)
    if p["faze"] == "priprava":
        nastav_fazi(p, "cteni")
    soubor = soubor_zadani(u)
    soubor.parent.mkdir(exist_ok=True)
    zapis(soubor, zadani(p, u) + "\n")
    return pokyn(kdo, soubor.resolve())


def soubor_zadani(u):
    return Path("zadani") / f"{slozka_ctenare(u['kdo'])}_{u['ukol']}_{u['skeny'][0]}.md"


def pokyn(kdo, soubor):
    cesty = soubor, SKILL / "references" / "ctenar.md", SKILL / "references" / "format.md"
    return (f"Jsi {kdo}. Přečti si celé tyto soubory, všechny v jednom kroku, a řiď se jimi:\n"
            + "\n".join(f"- {c}" for c in cesty))


def rozdel(p, skeny, ukol, na_usek):
    """Po sobě jdoucí skeny na úseky, první čtení podle počtu skenů, ostatní podle obsahu."""
    useky, plno = [], 0
    for id_ in skeny:
        vaha = 1 if ukol == "cteni" else max(1, obsah_useku(p, [id_])[ukol == "nejiste"])
        if not useky or plno + vaha > na_usek:
            useky.append([])
            plno = 0
        useky[-1].append(id_)
        plno += vaha
    return useky


def davka(p, a):
    """Rozdělí skeny na úseky předem, aby na spuštění dalšího čtenáře stačil jeden krok."""
    if not p.get("ctenaru"):
        konec("není nastavený počet čtenářů: nastav --ctenaru N")
    rozdane = {i for u in p["useky"] if not u["hotovo"] and u["ukol"] == "cteni"
               for i in u["skeny"]}
    jmena = [u["kdo"] for u in p["useky"]] + [s.stem for s in Path("zadani").glob("ctenar_*.md")]
    cislo = max((int(m[1]) for j in jmena if (m := re.match(r"\D+(\d+)", j))), default=0)
    useky = []
    for ukol, text in (("cteni", a.rozsah), ("druhe", a.druhe), ("nejiste", a.nejiste)):
        skeny = rozsah(text, p) if text else []
        if ukol == "nejiste":  # jen přečtené skeny s otazníkem
            skeny = [i for i in skeny if obsah_useku(p, [i])[1]]
        spatne = [i for i in skeny if i in rozdane
                  or (Path(p["cteni"]) / f"{i}.json").is_file() == (ukol == "cteni")]
        if spatne:
            duvod = "už rozdané nebo přečtené" if ukol == "cteni" else "ještě nedočtené"
            konec(f"{UKOLY[ukol]}: {duvod} skeny {', '.join(spatne)}")
        useky += [(ukol, u) for u in rozdel(p, skeny, ukol, V_USEKU.get(ukol, a.usek))]
    if not useky:
        konec("zadej rozsah, --druhe nebo --nejiste; bez nejistých míst není co rozdat")
    texty = []
    for ukol, usek in useky:  # až teď, při chybě se nic nezapíše
        cislo += 1
        pridej_usek(p, f"Čtenář {cislo}", ukol, usek, a.poznamka)
        texty.append(f"Čtenář {cislo}, {UKOLY[ukol]} {usek[0]}–{usek[-1]}: "
                     f"{soubor_zadani(p['useky'][-1]).name}")
    p["zpravy"].append({"kdy": ted(), "kdo": "Koordinátor", "text": f"rozdáno úseků: {len(texty)}"})
    if p["faze"] == "cteni" and not a.rozsah and all(
            (Path(p["cteni"]) / f"{s['id']}.json").is_file() for s in p["skeny"]):
        nastav_fazi(p, "navrat" if a.nejiste else "kontrola")
    print(f"Každý řádek je jeden čtenář, najednou jich smí běžet {p['ctenaru']}. "
          "Pošli mu jen tento text s jeho jménem a souborem:\n")
    print(pokyn("Čtenář N", Path("zadani").resolve() / "SOUBOR") + "\n")
    print("\n".join(texty) + "\n")


def uzavri(p):
    """Ukončí úseky, které mají všechna čtení; nedočtené skeny uvolní pro další dávku."""
    for u in p["useky"]:
        if u["hotovo"]:
            continue
        chybi = [i for i in u["skeny"] if not (Path(p["cteni"]) / f"{i}.json").is_file()]
        if chybi:
            print(f"NEDOČTENO {u['kdo']}: {','.join(chybi)}; přiděl je znovu")
            u["skeny"] = [i for i in u["skeny"] if i not in chybi]
        u["hotovo"] = konec_useku(p, u) or ted()
    p["useky"] = [u for u in p["useky"] if u["skeny"]]


def prirad(p, a):
    skeny = rozsah(a.rozsah, p)
    if a.po:
        ukonci(p, a.po, a.zprava or "úsek hotový")
    elif a.zprava:
        konec("--zprava patří k --po")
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
    text = pridej_usek(p, a.kdo, a.ukol, skeny, a.poznamka)
    p["zpravy"].append({"kdy": ted(), "kdo": "Koordinátor",
                        "text": f"{a.kdo}: {UKOLY[a.ukol]} {skeny[0]}–{skeny[-1]}"})
    if a.ukol != "cteni":
        print("V úseku: {} záznamů, nejistých polí {}".format(*obsah_useku(p, skeny)))
    print("Zadání pro čtenáře, předej tyto řádky beze změny:\n")
    print(text + "\n")


def ukonci(p, kdo, text):
    moje = [u for u in p["useky"] if u["kdo"] == kdo and not u["hotovo"]]
    if not moje:
        konec(f"{kdo} nemá žádný otevřený úsek")
    for u in moje:
        u["hotovo"] = ted()
    p["zpravy"].append({"kdy": ted(), "kdo": kdo, "text": text})


def zprava(p, a):
    if a.hotovo:
        ukonci(p, a.kdo, a.text)
    else:
        p["zpravy"].append({"kdy": ted(), "kdo": a.kdo, "text": a.text})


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
    c = prikazy.add_parser("davka", help="rozdělit skeny na úseky předem")
    c.add_argument("rozsah", nargs="?", help="skeny k prvnímu čtení: 0001-0072")
    c.add_argument("--usek", type=pocet, default=4, help="skenů na jednoho čtenáře (první čtení)")
    c.add_argument("--druhe", help="skeny k druhému čtení: 0003,0011")
    c.add_argument("--nejiste", help="skeny k návratu k nejistým místům")
    c.add_argument("--poznamka", help="co platí pro celou dávku")
    prikazy.add_parser("uzavri", help="ukončit úseky dávky a vypsat nedočtené skeny")
    c = prikazy.add_parser("prirad", help="přidělit úsek a vypsat zadání")
    c.add_argument("kdo")
    c.add_argument("rozsah", help="0001-0012 nebo 0003,0007")
    c.add_argument("--ukol", choices=UKOLY, default="cteni")
    c.add_argument("--poznamka", help="co platí jen pro tento úsek: roky, písař, obec")
    c.add_argument("--po", metavar="KDO", help="nejdřív ukončit úsek tohoto čtenáře")
    c.add_argument("--zprava", help="k --po: co ukončený čtenář ohlásil")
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
    elif a.prikaz == "davka":
        davka(p, a)
    elif a.prikaz == "uzavri":
        uzavri(p)
    elif a.prikaz == "zprava":
        zprava(p, a)
    elif a.prikaz == "nastav":
        p["ctenaru"] = a.ctenaru or p.get("ctenaru")
        if a.prehled:
            p["prehled"] = a.prehled == "ano"
    elif a.prikaz == "faze":
        nastav_fazi(p, a.faze)
    if a.prikaz not in (None, "zaloz"):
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
