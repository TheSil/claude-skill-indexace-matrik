"""Společná pravidla: formát JSON, převodní tabulky, kontroly. Samo se nespouští."""
import csv
import datetime
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

REFERENCE = Path(__file__).resolve().parent.parent / "references"
TABULKA_JMEN = REFERENCE / "krestni-jmena.csv"
TABULKA_POVOLANI = REFERENCE / "povolani.csv"
FORMATY = {"matrika-cteni/1": "schema-cteni.json", "matrika-data/1": "schema-data.json",
           "matrika-review/1": "schema-review.json",
           "matrika-slovnik/1": "schema-slovnik.json"}

# --- sloupce xlsx -----------------------------------------------------------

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
        "příjmení (moderně)", "rodič/partner",
        "věk total", "obec", "číslo domu", "poznámka",
    ],
}
ZAKLAD = SLOUPCE  # bez nich to není index matriky; ostatní se do staršího doplní na konec
MAX_OSOB = 6
SPOLECNE = {"narozeni": ("kmotr", 4), "snatky": ("svědek", 2)}  # osob v prázdné tabulce
SLOUCENE = {"narozeni": "kmotři", "snatky": "svědci"}  # starší indexy: všichni v jedné buňce
VEK_DILY = ("R", "M", "D", "H")  # starší indexy: roky, měsíce, dny, hodiny a z nich vzorec
ZRUSENE = {"umrti": {"místo pohřbení", *VEK_DILY}}  # ve starším indexu zůstanou
DOPLNENE = {
    "narozeni": ["povolání otce"],
    "snatky": ["povolání (ž)", "povolání otce (ž)", "povolání (n)",
               "povolání rodiče (n)"],
    "umrti": ["povolání", "povolání rodiče/partnera"],
}


def sloupce(typ, osob=0):
    """Všechny sloupce listu; osob = kolik kmotrů či svědků má nejplnější záznam."""
    vysledek = list(ZAKLAD[typ])
    vysledek.insert(vysledek.index("rok") + 1, "datum")
    vysledek += DOPLNENE[typ]
    if typ in SPOLECNE:
        slovo, nejmin = SPOLECNE[typ]
        for i in range(1, min(MAX_OSOB, max(osob, nejmin)) + 1):
            vysledek += [f"{slovo} {i} jméno", f"{slovo} {i} příjmení", f"{slovo} {i} povolání"]
    return vysledek + ["záznam", "sken"]


SLOUPCE = {typ: sloupce(typ) for typ in ZAKLAD}
LISTY = {"narozeni": "Narození", "snatky": "Sňatky", "umrti": "Úmrtí"}
TYP_LISTU = {"narozeni": "narozeni", "snatek": "snatky", "umrti": "umrti"}
OSOBY = set(SLOUCENE.values())  # sloupce s více osobami

# Sloupce s křestním jménem a očekávané pohlaví (None = může být obojí).
KRESTNI = {
    "narozeni": {"jméno dítěte": None, "jméno otce": "m", "jméno matky": "ž"},
    "snatky": {"jméno (ž)": "m", "otec (ž)": "m", "jméno (n)": "ž",
               "rodič (n)": None, "bývalý manžel (n)": "m"},
    "umrti": {"jméno": None, "rodič/partner": None},
}
CISELNE = {"snímek", "folio", "rok", *VEK_DILY, "věk total",
           "číslo domu", "číslo domu (ž)", "číslo domu (n)"}
STAVY = {"stav (ž)": "vdovec", "stav (n)": "vdova"}

# --- osoby v záznamu --------------------------------------------------------

ROLE = {"dite": ("dítě", None), "otec": ("otec", "m"), "matka": ("matka", "ž"),
        "kmotri": ("kmotr", None), "zenich": ("ženich", "m"), "nevesta": ("nevěsta", "ž"),
        "svedci": ("svědek", None), "zemrely": ("zemřelý", None)}
# Kým je příbuzný osobě, u které stojí: (popis, pohlaví). „Tochter des Johann“ → otec.
VZTAHY = {"otec": ("otec", "m"), "matka": ("matka", "ž"), "manzel": ("manžel", "m"),
          "manzelka": ("manželka", "ž"), "syn": ("syn", "m"), "dcera": ("dcera", "ž"),
          "bratr": ("bratr", "m"), "sestra": ("sestra", "ž"), "ded": ("děd", "m"),
          "babicka": ("babička", "ž"), "vnuk": ("vnuk", "m"), "vnucka": ("vnučka", "ž"),
          "stryc": ("strýc", "m"), "teta": ("teta", "ž"), "synovec": ("synovec", "m"),
          "neter": ("neteř", "ž"), "zet": ("zeť", "m"), "snacha": ("snacha", "ž"),
          "tchan": ("tchán", "m"), "tchyne": ("tchyně", "ž"), "svagr": ("švagr", "m"),
          "svagrova": ("švagrová", "ž"), "otcim": ("otčím", "m"), "macecha": ("macecha", "ž"),
          "pastorek": ("pastorek", "m"), "pastorkyne": ("pastorkyně", "ž"),
          "jiny": ("příbuzný", None)}
GENITIV = {"dítě": "dítěte", "otec": "otce", "matka": "matky", "kmotr": "kmotra",
           "ženich": "ženicha", "nevěsta": "nevěsty", "svědek": "svědka", "manžel": "manžela",
           "manželka": "manželky", "syn": "syna", "dcera": "dcery", "bratr": "bratra",
           "sestra": "sestry", "děd": "děda", "babička": "babičky", "příbuzný": "příbuzného"}
POSTAVENI = "postavení"  # před českým názvem v převodech
# Co má vlastní pole a do poznámek už nepatří.
DO_POLE = {"dvojče": "vicercata", "trojče": "vicercata", "nemanželské": "dite.manzelske",
           "pozdější přípisek": "pripisky", "alias": "alias", "rozvedený": "stav"}
DRUH_POLE = {"jmeno": "jméno", "prijmeni": "příjmení", "rodne_prijmeni": "příjmení",
             "povolani": "povolání", "obec": "obec"}
# Kniha jde podle křtu či pohřbu, ale přednost má narození a úmrtí: o tolik dní se
# smí datum vrátit, než se to nahlásí.
DATA = {"narozeni": (("datum_narozeni", "datum_krtu"), 14),
        "snatek": (("datum",), 0),
        "umrti": (("datum_umrti", "datum_pohrbu"), 7)}


def konec(zprava):
    sys.exit(f"CHYBA: {zprava}")


def utf8():
    for proud in (sys.stdout, sys.stderr):
        proud.reconfigure(encoding="utf-8")


def vypis(nadpis, texty):
    if texty:
        print(f"{nadpis} ({len(texty)}):")
        for text in texty:
            print(f"  - {text}")


def genitiv(popis):
    """„otec nevěsty“ → „ otce nevěsty“. Zemřelý je v záznamu jediný, proto se vynechá."""
    prvni, *zbytek = popis.split(" ")
    return "" if prvni == "zemřelý" else " ".join(["", GENITIV.get(prvni, prvni), *zbytek])


def osoby_cesty(z, nad="", popis_nad=""):
    """Vydá (cesta, popis, osoba, očekávané pohlaví) pro všechny osoby i jejich příbuzné."""
    for role, (popis, pohlavi) in ROLE.items() if not nad else [("pribuzni", (None, None))]:
        if role not in z:
            continue
        seznam = isinstance(z[role], list)
        for o in z[role] if seznam else [z[role]]:
            cesta = f"{nad}{role}" + (f"[{o['id']}]" if seznam else "")
            nazev = f"{popis} {o['id']}" if seznam else popis
            if nad:
                slovo, pohlavi = VZTAHY.get(o["vztah"].rstrip("?"), VZTAHY["jiny"])
                nazev = slovo + genitiv(popis_nad)
            yield cesta, nazev, o, {"m": "m", "z": "ž"}.get(o.get("pohlavi"), pohlavi)
            yield from osoby_cesty(o, f"{cesta}.", nazev) if "pribuzni" in o else ()


def osoby(z):
    for _, popis, o, pohlavi in osoby_cesty(z):
        yield popis, o, pohlavi


# --- čtení souborů a schéma -------------------------------------------------

def prirozene(cesta):
    return [int(c) if c.isdigit() else c.casefold()
            for c in re.split(r"(\d+)", str(cesta))]


def soubory_json(cesty):
    soubory = []
    for text in cesty:
        cesta = Path(text)
        if cesta.is_dir():
            soubory += sorted(cesta.glob("*.json"), key=prirozene)
        elif cesta.is_file():
            soubory.append(cesta)
        else:
            konec(f"vstup neexistuje: {cesta}")
    if not soubory:
        konec("ve vstupu není žádný soubor .json")
    return soubory


def nacti_json(cesta):
    try:
        data = json.loads(Path(cesta).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        return None, f"nelze načíst JSON ({e})"
    if isinstance(data, dict) and isinstance(data.get("zaznamy"), list):
        for z in filter(lambda z: isinstance(z, dict), data["zaznamy"]):
            zahod_zrusene(z)
    return data, None


def zahod_zrusene(z):
    """Starší čtení mají i místo pohřbení, které se už nevede."""
    z.pop("misto_pohrbeni", None)
    if isinstance(z.get("jina_cteni"), list):
        z["jina_cteni"] = [j for j in z["jina_cteni"]
                           if not (isinstance(j, dict) and j.get("pole") == "misto_pohrbeni")]
        if not z["jina_cteni"]:
            del z["jina_cteni"]


TYPY = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def ma_typ(v, typ):
    if typ in ("integer", "number"):
        return isinstance(v, int if typ == "integer" else (int, float)) and not isinstance(v, bool)
    return isinstance(v, TYPY[typ])


def chyby_schematu(v, s, koren, cesta=""):
    """Podmnožina JSON Schema, kterou používají schémata skillu."""
    if "$ref" in s:
        s = {**koren["$defs"][s["$ref"].rsplit("/", 1)[1]],
             **{k: x for k, x in s.items() if k != "$ref"}}
    zde = cesta or "kořen"
    if "oneOf" in s:  # záznamy se rozlišují podle „typ“
        for varianta in s["oneOf"]:
            cil = koren["$defs"][varianta["$ref"].rsplit("/", 1)[1]]
            if isinstance(v, dict) and v.get("typ") == cil["properties"]["typ"]["const"]:
                return chyby_schematu(v, cil, koren, cesta)
        return [f"{zde}: typ má být narozeni, snatek, nebo umrti"]
    if "const" in s and v != s["const"]:
        return [f"{zde}: má být {json.dumps(s['const'])}"]
    if "enum" in s and v not in s["enum"]:
        return [f"{zde}: {v!r} není z povolených hodnot {', '.join(map(str, s['enum']))}"]
    typy = s.get("type", [])
    typy = [typy] if isinstance(typy, str) else typy
    if typy and not any(ma_typ(v, t) for t in typy):
        return [f"{zde}: má být {' nebo '.join(typy)}, je {json.dumps(v, ensure_ascii=False)[:40]}"]
    chyby = []
    if isinstance(v, str) and "pattern" in s and not re.search(s["pattern"], v):
        popis = s.get("description", "prázdno či mezery na kraji")
        chyby.append(f"{zde}: „{v}“ nemá správný tvar ({popis})")
    if ma_typ(v, "number") and not s.get("minimum", v) <= v <= s.get("maximum", v):
        chyby.append(f"{zde}: {v} je mimo rozsah")
    if isinstance(v, dict) and "properties" in s:
        tecka = f"{cesta}." if cesta else ""
        chyby += [f"{tecka}{k}: chybí" for k in s.get("required", []) if k not in v]
        if len(v) < s.get("minProperties", 0):
            chyby.append(f"{zde}: prázdný objekt, pole raději vynech")
        for k, x in v.items():
            if k not in s["properties"]:
                chyby.append(f"{tecka}{k}: neznámé pole; povolená: {', '.join(s['properties'])}")
            else:
                chyby += chyby_schematu(x, s["properties"][k], koren, tecka + k)
    if isinstance(v, list):
        if not s.get("minItems", 0) <= len(v) <= s.get("maxItems", len(v)):
            chyby.append(f"{zde}: nesprávný počet položek ({len(v)})")
        for i, x in enumerate(v):
            chyby += chyby_schematu(x, s["items"], koren, f"{cesta}[{i}]")
    return chyby


def over_format(data, ocekavany):
    if not isinstance(data, dict) or data.get("format") != ocekavany:
        return [f"format má být „{ocekavany}“"]
    schema = json.loads((REFERENCE / FORMATY[ocekavany]).read_text(encoding="utf-8"))
    return chyby_schematu(data, schema, schema)


def zkontroluj_slovnik(data):
    chyby = over_format(data, "matrika-slovnik/1")
    if not chyby:
        dvakrat = [f"{d}: {z}" for (d, z), n in Counter(
            (p["druh"], p["zapis"]) for p in data["podoby"]).items() if n > 1]
        if dvakrat:
            chyby.append("podoby: zápis je tam dvakrát: " + ", ".join(dvakrat))
        chyby += [f"podoby: {p['zapis']}: orig patří jen k příjmení"
                  for p in data["podoby"] if "orig" in p and p["druh"] != "prijmeni"]
        for cast, pole in (("pravidla", "id"), ("osoby", "id"), ("mista", "nazev")):
            if len({p[pole] for p in data[cast]}) != len(data[cast]):
                chyby.append(f"{cast}: {pole} se opakuje")
        idcka, doklady = {o["id"] for o in data["osoby"]}, {}
        for o in data["osoby"]:
            chyby += [f"osoby: {o['id']}: partner odkazuje na osobu {p['osoba']}, která tu není"
                      for p in o.get("partneri", []) if p.get("osoba", o["id"]) not in idcka]
            for d in o["doklady"]:
                misto = (d["kniha"], d["zaznam"], d["pole"])
                if doklady.setdefault(misto, o["id"]) != o["id"]:
                    chyby.append(f"osoby: {' '.join(misto)} patří k osobě {doklady[misto]} i "
                                 f"{o['id']}")
    return chyby


# --- kontrola jednoho čtení -------------------------------------------------

def nejista_pole(z):
    """Cesty polí s otazníkem; poznámky, přípisky a jiná čtení se nepočítají."""
    def projdi(v, cesta):
        if isinstance(v, dict) and set(v) == {"orig", "norm"}:
            v = f"{v['orig']} {v['norm']}"
        if isinstance(v, dict):
            for k, x in v.items():
                yield from projdi(x, f"{cesta}.{k}" if cesta else k)
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, dict) and "id" in x:
                    yield from projdi(x, f"{cesta}[{x['id']}]")
        elif "?" in str(v):
            yield cesta
    vynech = {"poznamky", "pripisky", "jina_cteni", "stav_zapisu", "vyrez"}
    return list(projdi({k: v for k, v in z.items() if k not in vynech}, ""))


def pole_podle_cesty(z, cesta):
    """„kmotri[2].prijmeni“ → hodnota; v závorce je id osoby. Chybí-li, None."""
    for cast in re.findall(r"[a-z_]+|\[\d+\]", cesta):
        if cast[0] == "[" and isinstance(z, list):
            z = next((o for o in z if o["id"] == int(cast[1:-1])), None)
        else:
            z = z.get(cast) if isinstance(z, dict) else None
    return z


def chyba_data(text):
    """Neexistující datum; s otazníkem se neposuzuje."""
    if "?" in text or len(text) <= 7:
        spatny = "?" not in text and len(text) == 7 and not 1 <= int(text[5:]) <= 12
        return "takový měsíc není" if spatny else None
    try:
        datetime.date(*map(int, text.split("-")))
    except ValueError:
        return "takové datum neexistuje"


def zkontroluj_cteni(data):
    """Vrátí (chyby, k ověření) pro jeden soubor čtenáře."""
    chyby = over_format(data, "matrika-cteni/1")
    if chyby:
        return chyby, []
    overit, zaznamy = [], data["zaznamy"]
    strany = {s["strana"]: s["pocet"] for s in data["strany"]}
    if len(strany) != len(data["strany"]) or "cela" in strany and len(strany) > 1:
        chyby.append("strany: má být „cela“, nebo „vlevo“ a „vpravo“, každá jednou")
    zapsano = Counter(z["strana"] for z in zaznamy)
    for strana in {**strany, **zapsano}:
        if strany.get(strana) != zapsano[strana]:
            chyby.append(f"strana {strana}: napočítáno {strany.get(strana, 0)}, zapsáno "
                         f"{zapsano[strana]}; vrať se ke skenu a najdi rozdíl")
    if not zaznamy and "duvod" not in data:
        chyby.append("sken bez záznamů musí mít „duvod“")
    if len({z["id"] for z in zaznamy}) != len(zaznamy):
        chyby.append("id záznamu se opakuje")
    for z in zaznamy:
        zde = f"záznam {z['id']}"
        for v in z["vyrez"]:
            if not (v["x0"] < v["x1"] and v["y0"] < v["y1"]):
                chyby.append(f"{zde}: výřez musí mít x0 < x1 a y0 < y1")
            elif "sken" not in v and not 1 <= v["y1"] - v["y0"] <= 60:
                overit.append(f"{zde}: podezřelá výška výřezu ({v['y1'] - v['y0']:.0f} %)")
        for j in z.get("jina_cteni", []):
            cil = pole_podle_cesty(z, j["pole"])
            if cil is None:
                chyby.append(f"{zde}: jina_cteni: pole „{j['pole']}“ v záznamu není")
            elif "?" not in str(cil):
                chyby.append(f"{zde}: {j['pole']} má jiné možné čtení, ale chybí v něm otazník")
        for role in ("kmotri", "svedci"):
            seznam = z.get(role, [])
            if len({o["id"] for o in seznam}) != len(seznam):
                chyby.append(f"{zde}: {role}: id osoby se opakuje")
            if seznam and "manzelka_predchoziho" in seznam[0]:
                chyby.append(f"{zde}: {role}: první osoba nemůže být manželka předchozího")
        for cesta, popis, o, pohlavi in osoby_cesty(z):
            blizci = o.get("pribuzni", [])
            if len({p["id"] for p in blizci}) != len(blizci):
                chyby.append(f"{zde}: {cesta}.pribuzni: id osoby se opakuje")
            if o.get("vztah") == "jiny" and "vztah_zapis" not in o:
                chyby.append(f"{zde}: {cesta}: vztah „jiny“ potřebuje vztah_zapis")
            vztahy = Counter(p["vztah"] for p in blizci)
            overit += [f"{zde}: {popis}: {VZTAHY[v][0]} je tam {n}×" for v, n in vztahy.items()
                       if n > 1 and v in ("otec", "matka", "manzel", "manzelka")]
            opacny = {"m": "manzel", "ž": "manzelka"}.get(pohlavi)
            if opacny in vztahy:
                overit.append(f"{zde}: {popis}: pohlaví nesedí k příbuznému "
                              f"„{VZTAHY[opacny][0]}“; vztah říká, kým je příbuzný jí či jemu, "
                              "ne naopak")
        if "vicercata" in z:
            zapsane = {str(x["id"]): x for x in zaznamy}
            zdejsi = [s for s in z["vicercata"].get("sourozenci", []) if "-" not in s]
            for s in zdejsi:
                if s not in zapsane or s == str(z["id"]) or zapsane[s]["typ"] != "narozeni":
                    chyby.append(f"{zde}: vicercata: záznam {s} není sourozenec na tomto skenu")
                elif str(z["id"]) not in zapsane[s].get("vicercata", {}).get("sourozenci", []):
                    chyby.append(f"{zde}: vicercata: záznam {s} neodkazuje zpátky")
        for zacatek, pole in DO_POLE.items():
            if pole.startswith("dite") and z["typ"] != "narozeni":
                continue
            if any(p.startswith(zacatek) for p in z.get("poznamky", [])):
                overit.append(f"{zde}: „{zacatek}“ nepatří do poznámky, má pole {pole}")
        for pole in DATA[z["typ"]][0]:
            if pole in z and chyba_data(z[pole]):
                overit.append(f"{zde}: {pole} {z[pole]}: {chyba_data(z[pole])}")
        if not any(p in z for p in DATA[z["typ"]][0]):
            overit.append(f"{zde}: chybí datum")
    for a, b in zip(zaznamy, zaznamy[1:]):
        x, y = a["vyrez"][0], b["vyrez"][0]
        if a["strana"] == b["strana"] and "sken" not in x and "sken" not in y:
            if str(b["id"]) in a.get("vicercata", {}).get("sourozenci", []):
                continue  # dvojčata mohou stát v jednom zápisu
            # u šikmých řádků se rámečky trochu překrývají vždy; vadí až většina plochy
            sirka = min(x["x1"], y["x1"]) - max(x["x0"], y["x0"])
            vyska = min(x["y1"], y["y1"]) - max(x["y0"], y["y0"])
            mensi = min((v["x1"] - v["x0"]) * (v["y1"] - v["y0"]) for v in (x, y))
            if sirka > 0 and vyska > 0 and sirka * vyska > 0.6 * mensi:
                overit.append(f"záznamy {a['id']} a {b['id']}: výřezy se z větší části překrývají")
            elif sirka > 0 and y["y0"] + y["y1"] < x["y0"] + x["y1"]:
                overit.append(f"záznamy {a['id']} a {b['id']}: výřezy jdou proti pořadí")
    hacky = sorted(set(re.findall(r"\w*(?:čz|řz)\w*", json.dumps(zaznamy, ensure_ascii=False),
                                  re.IGNORECASE)))
    if hacky:
        overit.append("znaménko nad cz, rz patří druhému písmenu (cž, rž): " + ", ".join(hacky))
    return chyby, overit + zkontroluj_sled([(f"záznam {z['id']}", z) for z in zaznamy])


def zkontroluj_sled(zaznamy):
    """Data mají jít po sobě, v každé obci a typu zvlášť."""
    upozorneni, predchozi = [], {}
    for misto, z in zaznamy:
        pole, vule = DATA[z["typ"]]
        text = next((z[p] for p in pole if p in z), "?")
        if "?" in text or len(text) < 10 or chyba_data(text):
            continue
        obec = z.get("obec")
        oddil = (z["typ"], obec["norm"] if isinstance(obec, dict) else obec)
        datum = datetime.date(*map(int, text.split("-")))
        if oddil in predchozi and (predchozi[oddil] - datum).days > vule:
            upozorneni.append(f"{misto}: datum {text} následuje po {predchozi[oddil]}; nový oddíl, "
                              "dodatečný zápis, nebo chyba čtení?")
        predchozi[oddil] = datum
    return upozorneni


def rodice(z):
    """Podpis rodičů pro hledání dvojčat; None, když je nejistý nebo prázdný."""
    casti = [norm(z.get("otec", {}), "jmeno"), norm(z.get("otec", {})),
             norm(z.get("matka", {}), "jmeno"),
             norm(z.get("matka", {})) or norm(z.get("matka", {}), "rodne_prijmeni")]
    return None if "?" in "".join(casti) or sum(map(bool, casti)) < 2 else casti


def den(z):
    text = next((z[p] for p in DATA[z["typ"]][0] if p in z), "?")
    if "?" in text or len(text) < 10 or chyba_data(text):
        return None
    return datetime.date(*map(int, text.split("-")))


def zkontroluj_vicercata(data):
    """Odkazy mezi dvojčaty v celé knize: existují, vedou oběma směry a rodiče sedí."""
    zaznamy = {z["id"]: z for z in data["zaznamy"] if z["typ"] == "narozeni"}
    overit = []
    for id_, z in zaznamy.items():
        if "vicercata" not in z:
            continue
        odkazy = z["vicercata"].get("sourozenci", [])
        for s in odkazy:
            druhy = zaznamy.get(s)
            if druhy is None or s == id_:
                overit.append(f"{id_}: vícerčata: záznam narození {s} v knize není")
                continue
            if id_ not in druhy.get("vicercata", {}).get("sourozenci", []):
                overit.append(f"{id_}: vícerčata: {s} neodkazuje zpátky")
            elif druhy["vicercata"]["pocet"] != z["vicercata"]["pocet"] and id_ < s:
                overit.append(f"{id_} a {s}: vícerčata: nesouhlasí počet dětí")
            if id_ < s and rodice(z) and rodice(druhy) and rodice(z) != rodice(druhy):
                overit.append(f"{id_} a {s}: vícerčata mají různě zapsané rodiče")
            if id_ < s and den(z) and den(druhy) and abs((den(z) - den(druhy)).days) > 1:
                overit.append(f"{id_} a {s}: vícerčata mají různé datum")
        chybi = z["vicercata"]["pocet"] - 1 - len(odkazy)
        if chybi:
            overit.append(f"{id_}: vícerčata: " + (f"chybí odkaz na sourozence ({chybi})"
                          if chybi > 0 else "víc odkazů, než kolik je dětí"))
    # stejní rodiče a datum, ale žádný odkaz
    podle_rodicu = defaultdict(list)
    for z in zaznamy.values():
        if rodice(z) and den(z):
            podle_rodicu[tuple(rodice(z))].append(z)
    for deti in podle_rodicu.values():
        deti.sort(key=den)
        for a, b in zip(deti, deti[1:]):
            if ((den(b) - den(a)).days <= 1
                    and b["id"] not in a.get("vicercata", {}).get("sourozenci", [])):
                overit.append(f"{a['id']} a {b['id']}: stejní rodiče a datum: dvojčata, "
                              "nebo zdvojený zápis?")
    return overit


# --- převodní tabulky -------------------------------------------------------

def klic(text):
    """Tvar pro porovnávání: bez diakritiky, velikosti písmen a teček."""
    rozlozeny = unicodedata.normalize("NFKD", text.casefold())
    bez = "".join(z for z in rozlozeny if not unicodedata.combining(z))
    return bez.strip(" .:,")


def hruby_klic(text):
    """Stejný pro pravopisné varianty: Körber = Korber, Hynek = Hinek, Schuberth = Schubert."""
    k = klic(text)
    for a, b in (("th", "t"), ("dt", "t"), ("ck", "k"), ("y", "i"), ("w", "v"), ("ie", "i")):
        k = k.replace(a, b)
    return re.sub(r"(.)\1", r"\1", k)


def lisi_se_pismenem(a, b):
    """Rozdíl jediného písmene u slov aspoň o pěti písmenech: možná chyba čtení."""
    x, y = hruby_klic(a), hruby_klic(b)
    if x == y or min(len(x), len(y)) < 5 or abs(len(x) - len(y)) > 1:
        return False
    i = 0
    while i < min(len(x), len(y)) and x[i] == y[i]:
        i += 1
    return x[i + 1:] == y[i + 1:] or x[i:] == y[i + 1:] or x[i + 1:] == y[i:]


def cti_csv(cesta):
    with open(cesta, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


class Jmena:
    """Tabulka křestních jmen; neznámý pravopis zkusí najít i podle hrubého tvaru."""

    def __init__(self, cesta=TABULKA_JMEN):
        self.presne, hrube = {}, defaultdict(set)
        for r in cti_csv(cesta):
            hodnota = (r["jméno"].strip(), r["pohlaví"].strip())
            for varianta in [hodnota[0], *(r["varianty"] or "").split(",")]:
                k = klic(varianta)
                if not k:
                    continue
                if self.presne.setdefault(k, hodnota)[0] != hodnota[0]:
                    konec(f"tabulka jmen: „{varianta.strip()}“ je u jména "
                          f"{self.presne[k][0]} i {hodnota[0]}")
                hrube[hruby_klic(varianta)].add(hodnota)
        self.hrube = {k: next(iter(h)) for k, h in hrube.items() if len(h) == 1 and len(k) > 3}

    def get(self, slovo):
        return self.presne.get(klic(slovo)) or self.hrube.get(hruby_klic(slovo))


def nacti_povolani(cesta=TABULKA_POVOLANI):
    """Vrátí {klíč zápisu: české povolání, nebo „postavení: domkář“}."""
    mapa = {}
    # zahradník je povolání i postavení; samotné slovo patří řádku, který má zápisy
    for r in sorted(cti_csv(cesta), key=lambda r: not r["zápisy"]):
        cil = r["česky"].strip()
        if r["druh"].strip() != "povolání":
            cil = f"{POSTAVENI}: {cil}"
        for zapis in [r["česky"], *(r["zápisy"] or "").split(",")]:
            if (klic(zapis) and mapa.setdefault(klic(zapis), cil) != cil
                    and zapis != r["česky"]):
                konec(f"tabulka povolání: „{zapis.strip()}“ je tam dvakrát")
    return mapa


# --- odvozené údaje a review ------------------------------------------------

def rok_zaznamu(z):
    """Přednost má narození před křtem a úmrtí před pohřbem."""
    text = datum_zaznamu(z)
    return cislo(text[:4]) if text else None


def pribuzni(o, *vztahy):
    """Příbuzní osoby s danými vztahy, v pořadí vztahů."""
    return [p for v in vztahy for p in o.get("pribuzni", []) if p["vztah"].rstrip("?") == v]


def je_vdana(o):
    return o.get("stav", "").startswith(("vdova", "vdana")) or bool(pribuzni(o, "manzel"))


def stejne_prijmeni(o, vdana=False):
    """Příbuzní, po kterých lze osobě doplnit příjmení. Vdaná ho nemá po otci."""
    vdana = vdana or je_vdana(o)
    return pribuzni(o, "manzel", *(() if vdana else ("otec",)), "manzelka", "syn",
                    *(() if vdana else ("bratr", "matka")))


def dopln_odvozene(z, vynech=()):
    """Doplní rok a příjmení, která u osoby nejsou zapsaná (orig = null)."""
    if "rok" not in vynech:
        z.pop("rok", None)
        if rok_zaznamu(z) is not None:
            z["rok"] = rok_zaznamu(z)

    def dopln(cesta, osoba, pole, zdroje):
        if (osoba.get(pole) or {}).get("orig") or f"{cesta}.{pole}" in vynech:
            return
        osoba.pop(pole, None)
        doplneno = next((norm(o, p) for o, p in zdroje if norm(o, p)), None)
        if doplneno:
            osoba[pole] = {"orig": None, "norm": doplneno}

    predchozi = None
    for cesta, _, o, _ in osoby_cesty(z):
        if "vztah" in o:
            continue
        if cesta == "dite":
            continue
        vdana = (je_vdana(o) or "manzelka_predchoziho" in o
                 or cesta == "matka" and z.get("dite", {}).get("manzelske") is not False)
        zdroje = [(p, "prijmeni") for p in stejne_prijmeni(o, vdana)]
        if o.get("manzelka_predchoziho"):
            zdroje.insert(0, (predchozi, "prijmeni"))
        dopln(cesta, o, "prijmeni", zdroje)
        # rodné příjmení vdané ženy je příjmení jejího otce
        if vdana:
            dopln(cesta, o, "rodne_prijmeni", [(p, "prijmeni") for p in pribuzni(o, "otec")])
        predchozi = o
    if "dite" in z:
        otec, matka = z.get("otec", {}), z.get("matka", {})
        dopln("dite", z["dite"], "prijmeni",
              [(otec, "prijmeni"), (matka, "prijmeni"), (matka, "rodne_prijmeni")])


def nastav_pole(z, cesta, hodnota):
    casti = re.findall(r"[a-z_]+|\[\d+\]", cesta)
    for i, cast in enumerate(casti[:-1]):
        if cast[0] == "[":
            cislo_ = int(cast[1:-1])
            cil = next((o for o in z if o["id"] == cislo_), None)
            if cil is None:
                cil = {"id": cislo_}
                z.append(cil)
            z = cil
        else:
            z = z.setdefault(cast, [] if casti[i + 1][0] == "[" else {})
    if hodnota is None and casti[-1] not in ("orig", "norm"):
        z.pop(casti[-1], None)
    else:
        z[casti[-1]] = hodnota
        if casti[-1] in ("orig", "norm"):
            z.setdefault("orig" if casti[-1] == "norm" else "norm", None)


def pouzij_review(data, review):
    """Promítne opravy do kopie dat; vrátí (data, upozornění, počty stavů)."""
    chyby = over_format(review, "matrika-review/1")
    if not chyby and review["kniha"] != data["kniha"]["id"]:
        chyby.append(f"review patří ke knize {review['kniha']}, data ke {data['kniha']['id']}")
    if chyby:
        konec("review: " + "\n  ".join(chyby))
    data = json.loads(json.dumps(data))
    zaznamy = {z["id"]: z for z in data["zaznamy"]}
    posledni = {(p["zaznam"], p.get("pole")): p for p in review["polozky"]}  # platí poslední
    upozorneni, zmeneno = [], defaultdict(set)
    platne = Counter()
    for (id_, pole), p in posledni.items():
        zde = f"{id_}{' ' + pole if pole else ''}"
        if id_ not in zaznamy:
            upozorneni.append(f"review {zde}: takový záznam v datech není")
            continue
        if pole:
            ted = pole_podle_cesty(zaznamy[id_], pole)
            if "puvodni" in p and ted != p["puvodni"]:
                upozorneni.append(f"review {zde}: přepis se mezitím změnil ({p['puvodni']} → "
                                  f"{ted}); nepoužito, zkontroluj znovu")
                continue
            if isinstance(ted, (dict, list)):
                upozorneni.append(f"review {zde}: není jednoduchá hodnota; nepoužito")
                continue
        platne[p["stav"]] += 1
        if p["stav"] == "vratit":
            upozorneni.append(f"review {zde}: přečíst znovu"
                              + (f" ({p['poznamka']})" if "poznamka" in p else ""))
        elif p["stav"] == "opraveno":
            if not pole or "nova" not in p:
                upozorneni.append(f"review {zde}: oprava nemá pole nebo novou hodnotu; nepoužito")
                continue
            zmeneno[id_].add(pole)
    for id_, cesty in zmeneno.items():
        for pole in sorted(cesty):
            nastav_pole(zaznamy[id_], pole, posledni[id_, pole]["nova"])
            if pole.endswith(".orig") and pole[:-4] + "norm" not in cesty:
                upozorneni.append(f"review {id_} {pole}: opraven zápis, ale ne norm; ověř ji")
        dopln_odvozene(zaznamy[id_], cesty | {re.sub(r"\.(orig|norm)$", "", c) for c in cesty})
    chyby = over_format(data, "matrika-data/1")
    if chyby:
        konec("po použití review data neodpovídají formátu:\n  " + "\n  ".join(chyby[:20]))
    return data, upozorneni, platne


# --- řádek xlsx ze záznamu --------------------------------------------------

def text_povolani(o):
    p = o.get("povolani")
    if not p:
        return ""
    return p["norm"] or f"„{(p['orig'] or '').rstrip('? ')}“?"


def norm(o, pole="prijmeni"):
    return (o.get(pole) or {}).get("norm") or ""


def text_osoby(o):
    cele = " ".join(x for x in (norm(o, "jmeno"), norm(o)) if x)
    manzel = text_povolani(next(iter(pribuzni(o, "manzel")), {}))
    return ", ".join(x for x in (cele, text_povolani(o),
                                 f"manžel {manzel}" if manzel else "") if x)


def popis_pribuzneho(p):
    vztah = p["vztah"].rstrip("?")
    popis = p.get("vztah_zapis") if vztah in ("", "jiny") else VZTAHY[vztah][0]
    return (popis or "příbuzný") + ("?" if "?" in p["vztah"] else "")


def cislo(v):
    return int(v) if isinstance(v, str) and re.fullmatch(r"0|[1-9]\d*", v) else v


def automaticke(sloupce):
    """Sloupce, které se nepíší z dat; věk je vzorec jen ve starším indexu s R, M, D, H."""
    return {"id", "věk total"} if set(VEK_DILY) <= set(sloupce) else {"id"}


def vek_celkem(vek):
    """Věk v rocích. Nejisté číslo dá text s otazníkem, nečitelné jen „?“."""
    dily = [(str(vek[k]), d) for k, d in (("roky", 1), ("mesice", 12), ("dny", 365.25),
                                          ("hodiny", 8766)) if k in vek]
    if not dily:
        return "?" if "?" in vek.get("zapis", "") else None
    if any(not re.fullmatch(r"[\d.]+\??", t) for t, _ in dily):
        return "?"
    roky = round(sum(float(t.rstrip("?")) / d for t, d in dily), 4)
    roky = int(roky) if roky.is_integer() else roky
    return f"{roky}?".replace(".", ",") if any("?" in t for t, _ in dily) else roky


def popis_pole(cesta, z):
    nalez = [(c, popis) for c, popis, _, _ in osoby_cesty(z)
             if cesta == c or cesta.startswith(f"{c}.")]
    return max(nalez, key=lambda n: len(n[0]))[1] if nalez else cesta.replace("_", " ")


STAVY_ZAPISU = {"skrtnuty": "škrtnuto", "zdvojeny": "zapsáno dvakrát",
                "necitelny": "nečitelné"}


def datum_zaznamu(z):
    """Přednost má narození před křtem a úmrtí před pohřbem."""
    return next((z[p] for p in DATA[z["typ"]][0] if p in z), None)


def sloupce_osob(typ, seznam, poznamky):
    """Každý kmotr a svědek ve vlastních sloupcích; kdo se nevejde, jde do poznámky."""
    r = {SLOUCENE[typ]: "; ".join(map(text_osoby, seznam))}
    slovo = SPOLECNE[typ][0]
    for i, o in enumerate(seznam[:MAX_OSOB], 1):
        manzel = text_povolani(next(iter(pribuzni(o, "manzel")), {}))
        r |= {f"{slovo} {i} jméno": norm(o, "jmeno"), f"{slovo} {i} příjmení": norm(o),
              f"{slovo} {i} povolání": text_povolani(o) or (f"manžel {manzel}" if manzel else "")}
    if seznam[MAX_OSOB:]:
        poznamky.append(f"další {SLOUCENE[typ]}: " + ", ".join(map(text_osoby, seznam[MAX_OSOB:])))
    return r


# Pole s možným jiným čtením, jak se jmenují v poznámce.
POPIS_POLE = {"cislo_domu": "číslo domu", "obec": "obec",
              "povolani": "povolání", "folio": "folio", "vek": "věk",
              "rodne_prijmeni": "rodné příjmení"}


def text_jinych_cteni(z):
    """„otec nevěsty: možná Podesswa / Podeschwa“; co v tabulce není, se neuvádí."""
    podle = {}
    for j in z.get("jina_cteni", []):
        osoba, _, pole = j["pole"].rpartition(".")
        if osoba.endswith("vek"):
            osoba, pole = osoba[:-4], "vek"
        if pole in ("pricina_umrti", "vztah_zapis", "vztah", "alias"):
            continue
        kdo = popis_pole(osoba, z) if osoba else ""
        if pole.startswith("datum"):
            popis = "datum"
        elif pole in POPIS_POLE:
            popis = POPIS_POLE[pole] + (genitiv(kdo) if kdo else "")
        elif kdo.startswith("zemřelý"):
            popis = "příjmení" if pole == "prijmeni" else "jméno"
        else:
            popis = kdo or pole.replace("_", " ")
        podle.setdefault(popis, []).append(j["cteni"])
    return [f"{popis}: možná {' / '.join(dict.fromkeys(c))}" for popis, c in podle.items()]


def na_radek(z, sken):
    """Vrátí (typ listu, {sloupec: hodnota}). Tabulka je zjednodušený obraz záznamu."""
    typ = TYP_LISTU[z["typ"]]
    o = lambda role: z.get(role, {})
    poznamky = list(z.get("poznamky", []))
    r = {"snímek": sken.get("snimek"), "folio": cislo(z.get("folio")), "rok": z.get("rok"),
         "datum": datum_zaznamu(z), "záznam": z["id"], "sken": sken["soubor"],
         "obec": norm(z, "obec"), "číslo domu": cislo(z.get("cislo_domu"))}

    def prijmeni(osoba, nahrada=()):
        """orig null = u osoby nezapsáno, v tabulce se ukáže zápis příbuzného."""
        p = osoba.get("prijmeni") or {}
        orig = p.get("orig") or next((x["prijmeni"]["orig"] for x in nahrada
                                      if norm(x) and norm(x) == p.get("norm")
                                      and x["prijmeni"]["orig"]), None)
        return orig, p.get("norm")

    if typ == "narozeni":
        dite, otec, matka = o("dite"), o("otec"), o("matka")
        orig, mod = prijmeni(dite, (otec, matka))
        if orig is None and norm(matka, "rodne_prijmeni") == mod and mod:
            orig = matka["rodne_prijmeni"]["orig"]
        r |= {"jméno dítěte": norm(dite, "jmeno"), "příjmení (orig)": orig,
              "příjmení (moderně)": mod, "jméno otce": norm(otec, "jmeno"),
              "jméno matky": norm(matka, "jmeno"), "povolání otce": text_povolani(otec),
              **sloupce_osob(typ, z.get("kmotri", []), poznamky)}
        if dite.get("manzelske") is False and "nemanželské" not in poznamky:
            poznamky.insert(0, "nemanželské")
        if "vicercata" in z:
            v = z["vicercata"]
            popis = {2: "dvojče", 3: "trojče", 4: "čtyřče"}.get(v["pocet"], "vícerčata")
            poznamky = [p for p in poznamky if p != popis] + [popis + "?" * ("nejiste" in v)]
        if text_povolani(matka):
            poznamky.append(f"povolání matky: {text_povolani(matka)}")
    elif typ == "snatky":
        zenich, nevesta = o("zenich"), o("nevesta")
        prvni = lambda osoba, *vztahy: next(iter(pribuzni(osoba, *vztahy)), {})
        otec, rodic = prvni(zenich, "otec"), prvni(nevesta, "otec", "matka")
        byvaly = prvni(nevesta, "manzel")
        for zn, osoba in (("ž", zenich), ("n", nevesta)):
            orig, mod = prijmeni(osoba, stejne_prijmeni(osoba))
            r |= {f"příjmení (orig) ({zn})": orig, f"příjmení (moderně) ({zn})": mod,
                  f"jméno ({zn})": norm(osoba, "jmeno"), f"obec ({zn})": norm(osoba, "obec"),
                  f"číslo domu ({zn})": cislo(osoba.get("cislo_domu")),
                  f"povolání ({zn})": text_povolani(osoba),
                  f"stav ({zn})": osoba.get("stav", "").replace("svobodny", "")}
            if osoba.get("stav", "").startswith("rozvedeny"):
                poznamky.append("rozvedený" if zn == "ž" else "rozvedená")
                del r[f"stav ({zn})"]
        rodne = nevesta.get("rodne_prijmeni") or {}
        r |= {"otec (ž)": norm(otec, "jmeno"), "rodič (n)": norm(rodic, "jmeno"),
              "rodné příjmení (orig) (n)": rodne.get("orig") or (rodic.get("prijmeni") or {}).get(
                  "orig") if rodne else None,
              "rodné příjmení (moderně) (n)": rodne.get("norm"),
              "bývalý manžel (n)": norm(byvaly, "jmeno"),
              "povolání otce (ž)": text_povolani(otec),
              "povolání rodiče (n)": text_povolani(rodic),
              **sloupce_osob(typ, z.get("svedci", []), poznamky)}
        for popis, osoba in (("ženich", zenich), ("nevěsta", nevesta)):
            for p in osoba.get("pribuzni", []):
                if p is otec or p is rodic:
                    continue
                slovo = popis_pribuzneho(p)
                if p["vztah"] not in ("otec", "matka", "manzel", "manzelka"):
                    poznamky.append(f"{slovo}{genitiv(popis)}: {text_osoby(p)}")
                elif p is byvaly and text_povolani(p):
                    poznamky.append(f"bývalý manžel: {text_povolani(p)}")
                elif text_povolani(p):
                    poznamky.append(f"{slovo}{genitiv(popis)}: {text_povolani(p)}")
    else:
        zemrely = o("zemrely")
        blizky = next(iter(pribuzni(zemrely, "manzel", "manzelka", "otec", "matka")), {})
        for p in zemrely.get("pribuzni", []):  # do sloupce se vejde jeden, ostatní do poznámky
            if p is not blizky:
                poznamky.append(f"{popis_pribuzneho(p)}: {text_osoby(p)}")
        orig, mod = prijmeni(zemrely, stejne_prijmeni(zemrely))
        vek = zemrely.get("vek", {})
        r |= {"jméno": norm(zemrely, "jmeno"), "příjmení (orig)": orig,
              "příjmení (moderně)": mod, "rodič/partner": norm(blizky, "jmeno"),
              "R": vek.get("roky"), "M": vek.get("mesice"), "D": vek.get("dny"),
              "H": vek.get("hodiny"), "věk total": vek_celkem(vek),
              "povolání": text_povolani(zemrely),
              "povolání rodiče/partnera": text_povolani(blizky)}
    for cesta, popis, osoba, _ in osoby_cesty(z):
        if "alias" in osoba:
            hlavni = cesta in ("dite", "otec", "zenich", "nevesta", "zemrely")
            poznamky.append(("" if hlavni else f"{popis} ") + f"alias {osoba['alias']}")
        if "vztah" in osoba and osoba.get("stav", "").startswith(("vdova", "vdovec")):
            poznamky.append(f"{popis} {osoba['stav']}")
    poznamky += [f"přípisek: {p['zapis']}" for p in z.get("pripisky", [])]
    poznamky += text_jinych_cteni(z)
    if "stav_zapisu" in z:  # důvod je v JSON
        poznamky.insert(0, STAVY_ZAPISU[z["stav_zapisu"]["druh"]])
    r["poznámka"] = "; ".join(poznamky)
    return typ, {k: v for k, v in r.items() if v not in (None, "")}


def radky_podle_typu(data):
    skeny = {s["id"]: s for s in data["skeny"]}
    listy = defaultdict(list)
    for z in data["zaznamy"]:
        typ, radek = na_radek(z, skeny[z["sken"]])
        listy[typ].append((z["id"], radek))
    return listy


# --- kontrola řádků (společná pro JSON i hotový xlsx) -----------------------

# Sova, Slova a Kova jsou mužská příjmení, proto -ova bez čárky až od tří hlásek před ní.
PRECHYLENE = re.compile(r"(\wová|\w{3}o[vw]a)\??$")


def normalizuj_jmeno(text, jmena):
    """Převede známé varianty; vrátí (text, neznámá slova, pohlaví prvního jména)."""
    jadro = text.rstrip("? ")
    pripona = "?" if text.endswith("?") else ""
    if not jadro or "?" in jadro:
        return text, [], None
    slova, nezname, pohlavi = [], [], None
    # Nejisté čtení může být jen zlomek („R?“), proto se nehlásí jako nové jméno.
    for i, slovo in enumerate(jadro.split()):
        nalez = jmena.get(slovo)
        if nalez:
            slova.append(nalez[0])
            pohlavi = nalez[1] if i == 0 else pohlavi
        else:
            slova.append(slovo)
            if not pripona:
                nezname.append(slovo)
    return " ".join(slova) + pripona, nezname, pohlavi


def zkontroluj_osoby(misto, sloupec, text, jmena):
    """Platí i pro ručně psané buňky, kde osoby nejsou rozdělené na části."""
    upozorneni = []
    for osoba in text.split(";"):
        slova = osoba.split(",")[0].split()
        if not slova:
            upozorneni.append(f"{misto}: {sloupec}: osoba bez jména („{osoba.strip()}“)")
            continue
        if len(slova) > 1 and PRECHYLENE.search(slova[-1]):
            upozorneni.append(f"{misto}: {sloupec}: {slova[-1]} vypadá přechýleně")
        znamy = jmena.get(slova[0]) if "?" not in slova[0] else None
        if znamy and len(slova) > 1 and slova[0] not in (znamy[0], *znamy[0].split()):
            upozorneni.append(f"{misto}: {sloupec}: {slova[0]} → {znamy[0]}")
    return upozorneni


def zkontroluj_radky(zaznamy, typ, jmena):
    """Vrátí (upozornění, nenormalizovaná jména, neznámá jména)."""
    upozorneni = []
    prevody, nezname = Counter(), defaultdict(list)
    moderni = defaultdict(lambda: defaultdict(list))
    predchozi_rok = {}
    for misto, z in zaznamy:
        krestni = KRESTNI[typ] | {s: None for s in z if re.fullmatch(r"\w+ \d jméno", s)}
        for sloupec, ocekavane in krestni.items():
            if sloupec not in z:
                continue
            puvodni = str(z[sloupec])
            novy, neznama, pohlavi = normalizuj_jmeno(puvodni, jmena)
            if novy != puvodni:
                prevody[f"{puvodni} → {novy}"] += 1
            for slovo in neznama:
                nezname[slovo].append(misto)
            if ocekavane and pohlavi and pohlavi != ocekavane:
                upozorneni.append(f"{misto}: {sloupec} = {novy}: nesedí pohlaví")
        for sloupec, hodnota in z.items():
            text = str(hodnota)
            if sloupec in OSOBY and text != "?":
                upozorneni += zkontroluj_osoby(misto, sloupec, text, jmena)
            if "příjmení" in sloupec and PRECHYLENE.search(text):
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
            obec = z.get("obec")
            if not 1500 <= rok <= 1960:
                upozorneni.append(f"{misto}: podezřelý rok {rok}")
            elif rok < predchozi_rok.get(obec, 0):
                upozorneni.append(f"{misto}: rok {rok} následuje po {predchozi_rok[obec]}")
            predchozi_rok[obec] = rok
        if typ == "umrti":
            for sloupec, strop in (("R", 110), ("M", 24), ("D", 366), ("H", 48)):
                v = z.get(sloupec)
                if isinstance(v, (int, float)) and not 0 <= v <= strop:
                    upozorneni.append(f"{misto}: podezřelý věk {sloupec} = {v}")
                elif isinstance(v, str) and not re.fullmatch(r"\d*\?*\d*\?*", v):
                    upozorneni.append(f"{misto}: věk {sloupec} = {v}: čeká se jen číslo")
    for orig, varianty in moderni.items():
        if len(varianty) > 1:
            popis = "; ".join(f"{m} ({', '.join(mista[:5])})" for m, mista in varianty.items())
            upozorneni.append(f"příjmení „{orig}“ má více moderních podob: {popis}")
    return upozorneni, prevody, nezname
