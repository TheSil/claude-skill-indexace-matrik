#!/usr/bin/env python3
"""Copy a book made with the older Czech file and field names into the current format.

  python convert_book.py OLD_BOOK_FOLDER NEW_FOLDER

The old folder is only read. JSON, conversions, corrections and the progress of the work are
converted; tables and reports are copied. Crops, briefs and the dashboard are left out, because
progress.py and prepare_scan.py make them again. Works for books of both skills.
"""
import argparse
import csv
import json
import re
import shutil
import sys
from pathlib import Path

# old field → current field
FIELDS = dict(pair.split("=") for pair in """
archiv=archive byvaly=former cislo_domu=house_number cteni=reading dalsi_posty=other_posts
datum=date datum_krtu=baptism_date datum_narozeni=birth_date datum_pohrbu=burial_date
datum_umrti=death_date dite=child dny=days do=to doklady=evidence doplnit_misto=fill_place
doplnit_obec=fill_place druh=kind duvod=reason farnost=parish farnost_id=parish_id
hlaseni=remarks hodiny=hours jazyk=language jina_cteni=other_readings jmeno=given_name kdo=who
kdy=when kmotri=godparents kniha=book listovani=pagination manzelka_predchoziho=wife_of_previous
manzelky=wives manzelske=legitimate matka=mother mesice=months mimo_ciselnik=not_in_codebook
mista=places misto=place misto_pohrbeni=burial_place nadrazene=part_of nazev=name
nejiste=uncertain neplatne=revoked nevesta=bride nova=new obec=place oblast=region
oblast_id=region_id od=from osoba=person osoba_id=person_id osoba_nejista=person_uncertain
osoby=people otec=father panstvi=estate partneri=partners pisari=scribes pismo=script
pocet=count podoby=forms pohlavi=sex pole=field polozky=items popis=description poradi=order
postaveni=social_status posty=posts povolani=occupation poznamka=note poznamky=notes
pravidla=rules pravidlo=rule pribuzni=relatives pricina_umrti=cause_of_death
pridomek=noble_predicate prijmeni=surname priklad=example pripisky=annotations puvodni=original
rodne_prijmeni=maiden_surname rok=year roky=years ruzne=distinct signatura=shelfmark sirka=width
sken=scan skeny=scans snimek=image_number soubor=file sourozenci=siblings stav=marital_status
stav_zapisu=entry_state strana=page stranka_pdf=pdf_page strany=pages svedci=witnesses typ=type
urednici=officials vek=age vicercata=multiple_birth vrchnost=lordship vyrazeno=excluded
vyrez=crop vyska=height vyznam=meaning vztah=relationship vztah_zapis=relationship_text
zapis=written zapisy=spellings zaznam=record zaznamy=records zemrel=died zemrely=deceased
zenich=groom zkratka=abbreviation zkratky=abbreviations
""".split())
SAME = set("a alias b folio format id norm orig post role url x0 x1 y0 y1".split())
RELATIONSHIPS = dict(pair.split("=") for pair in """
otec=father matka=mother manzel=husband manzelka=wife syn=son dcera=daughter bratr=brother
sestra=sister ded=grandfather babicka=grandmother vnuk=grandson vnucka=granddaughter stryc=uncle
teta=aunt synovec=nephew neter=niece zet=son_in_law snacha=daughter_in_law tchan=father_in_law
tchyne=mother_in_law svagr=brother_in_law svagrova=sister_in_law otcim=stepfather
macecha=stepmother pastorek=stepson pastorkyne=stepdaughter jiny=other
""".split())
# values of enumerated fields, by the current field name
VALUES = {
    "sex": {"z": "f"},
    "page": {"vlevo": "left", "vpravo": "right", "cela": "full"},
    "type": {"narozeni": "birth", "snatek": "marriage", "umrti": "death", "soupis": "list",
             "jiny": "other"},
    "marital_status": {"svobodny": "single", "zenaty": "married_man", "vdana": "married_woman",
                       "vdovec": "widower", "vdova": "widow", "rozvedeny": "divorced"},
    "status": {"schvaleno": "approved", "opraveno": "corrected", "vratit": "reread"},
    "relationship": {**RELATIONSHIPS, "farnost": "parish", "okoli": "nearby",
                     "vzdalene": "distant"},
    "kind": {"jmeno": "given_name", "prijmeni": "surname", "povolani": "occupation",
             "obec": "place", "misto": "place", "skrtnuty": "crossed_out",
             "zdvojeny": "duplicate", "necitelny": "illegible"},
}
PLACE_KINDS = {"obec": "village", "panstvi": "estate", "farnost": "parish"}
FORMATS = {"matrika": "register", "urednici": "officials"}
FORMAT_PARTS = {"cteni": "reading", "data": "data", "review": "review", "slovnik": "dictionary"}
CONVERSION_KINDS = {"jméno": "given_name", "příjmení": "surname", "povolání": "occupation",
                    "obec": "place", "místo": "place", "dvojice": "pair"}
CONVERSION_COLUMNS = {"druh": "kind", "zápis": "written", "orig": "orig", "moderně": "modern",
                      "výskyt": "occurrences", "návrh": "suggested"}
CORRECTION_COLUMNS = {"záznam": "record", "pole": "field", "bylo": "was", "je": "now",
                      "důvod": "reason", "kdy": "when"}
PHASES = {"priprava": "preparation", "cteni": "reading", "kontrola": "check",
          "prevod": "conversion", "sestaveni": "assembly", "navrat": "revisit",
          "vzorek": "sample", "vystupy": "outputs", "hotovo": "done"}
TASKS = {"cteni": "reading", "druhe": "second", "nejiste": "uncertain"}
FILES = {"kniha.json": "book.json", "slovnik.json": "dictionary.json",
         "prevody.csv": "conversions.csv", "opravy.csv": "corrections.csv",
         "postup.json": "progress.json", "zprava.md": "report.md"}
LEFT_OUT = {"prehled.html", "prehled", "vyrezy", "zadani"}


def convert_path(path):
    """"kmotri[1].prijmeni" → "godparents[1].surname"."""
    return re.sub(r"[a-z_]+", lambda m: FIELDS.get(m[0], m[0]), path)


def convert_format(text):
    skill, _, part = text.partition("-")
    part, _, version = part.partition("/")
    return f"{FORMATS.get(skill, skill)}-{FORMAT_PARTS.get(part, part)}/{version}"


def convert_term(text):
    """Marks inside a converted form: "kovář; postavení: domkář", "mimo: zámecký správce"."""
    return re.sub(r"^mimo:", "unlisted:", re.sub(r"\bpostavení:", "status:", text))


def convert_value(field, value, parent):
    if not isinstance(value, str):
        return value
    if field == "format":
        return convert_format(value)
    if field == "field":
        return convert_path(value)
    if parent == "places" and field == "kind":
        return PLACE_KINDS.get(value, value)
    if parent == "forms" and field == "norm":
        return convert_term(value)
    if field in VALUES:
        core = value.rstrip("?")
        return VALUES[field].get(core, core) + value[len(core):]
    return value


def convert(o, parent="", unknown=None):
    """Convert a reading, main data, review, dictionary or book details."""
    if isinstance(o, list):
        return [convert(x, parent, unknown) for x in o]
    if not isinstance(o, dict):
        return o
    result = {}
    for k, v in o.items():
        field = FIELDS.get(k, k)
        if k == "stav" and parent == "items":
            field = "status"
        if unknown is not None and field == k and k not in SAME and k not in FIELDS.values():
            unknown.add(k)
        if isinstance(v, (dict, list)):
            result[field] = convert(v, field, unknown)
        else:
            result[field] = convert_value(field, v, parent)
    # a reading or a correction of an enumerated field holds the old code too
    for k in ("reading", "original", "new"):
        if "field" in result and isinstance(result.get(k), str):
            last = result["field"].removesuffix(".norm").rpartition(".")[2]
            if last in ("marital_status", "relationship", "sex"):
                result[k] = convert_value(last, result[k], parent)
    return result


def convert_progress(p):
    """progress.json: who read what and when; paths and texts stay."""
    def scan(s):
        return {FIELDS.get(k, k): v for k, v in s.items()}

    result = {
        "book": p["kniha"], "scans_folder": p["skeny_slozka"], "readings": "readings",
        "started": p.get("zacatek"), "phase": PHASES[p["faze"]],
        "dashboard": p.get("prehled", True), "readers": p.get("ctenaru"),
        "phase_log": [[PHASES[k], when] for k, when in p.get("faze_zapis", [])],
        "chunks": [{"who": u["kdo"], "task": TASKS[u["ukol"]], "scans": u["skeny"],
                    "assigned_at": u["zadano"], "finished": u["hotovo"],
                    **({"note": u["poznamka"]} if "poznamka" in u else {})} for u in p["useky"]],
        "messages": [{"when": z["kdy"], "who": z["kdo"], "text": z["text"]} for z in p["zpravy"]],
        "scans": [scan(s) for s in p["skeny"]]}
    if p.get("konec"):
        result["ended"] = p["konec"]
    return result


def convert_csv(source, target, columns, convert_row):
    with open(source, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    if not rows:
        return
    header = [columns.get(c, c) for c in rows[0]]
    with open(target, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(header)
        for row in rows[1:]:
            w.writerow(convert_row(dict(zip(header, row))).values())


def conversion_row(r):
    r["kind"] = CONVERSION_KINDS.get(r["kind"], r["kind"])
    r["modern"] = "different" if r["kind"] == "pair" and r["modern"] == "různá" else (
        convert_term(r["modern"]))
    if r.get("suggested"):
        r["suggested"] = "suggested"
    return r


def correction_row(r):
    r["field"] = convert_path(r["field"])
    return r


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8", newline="\n")


def convert_book(old, new):
    """Convert the folder; return the unknown fields and the names of files left out."""
    unknown, left_out = set(), []
    (new / "readings").mkdir(parents=True)
    readings = (read_json(old / "postup.json").get("cteni", "cteni")
                if (old / "postup.json").is_file() else "cteni")
    for source in sorted((old / readings).glob("*.json")):
        target = new / "readings" / source.name
        write_json(target, convert(read_json(source), unknown=unknown))
        shutil.copystat(source, target)  # the dashboard counts the pace from the times
    for source in sorted(old.iterdir()):
        target = new / FILES.get(source.name, source.name)
        if source.is_dir():
            if source.name != Path(readings).parts[0]:
                left_out.append(source.name + "/")
            continue
        if source.name in LEFT_OUT:
            left_out.append(source.name)
            continue
        if source.name == "postup.json":
            write_json(target, convert_progress(read_json(source)))
        elif source.name == "prevody.csv":
            convert_csv(source, target, CONVERSION_COLUMNS, conversion_row)
        elif source.name == "opravy.csv":
            convert_csv(source, target, CORRECTION_COLUMNS, correction_row)
        elif source.suffix == ".json":
            write_json(target, convert(read_json(source), unknown=unknown))
        else:
            shutil.copy2(source, target)
            continue
        shutil.copystat(source, target)
    cache = old / "prehled" / "pamet.json"
    if cache.is_file():  # when each scan was finished; later corrections must not move it
        (new / "dashboard").mkdir()
        write_json(new / "dashboard" / "cache.json", {
            i: {"mtime": None, "completed_at": m["dokonceno"]}
            for i, m in read_json(cache).items() if isinstance(m, dict) and m.get("dokonceno")})
    return unknown, left_out


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("old", type=Path, help="folder of the book in the older format")
    p.add_argument("new", type=Path, help="new folder; must not exist yet")
    a = p.parse_args()
    if not (a.old / "kniha.json").is_file():
        sys.exit(f"ERROR: {a.old} is not a book in the older format, there is no kniha.json")
    if a.new.exists():
        sys.exit(f"ERROR: {a.new} already exists")
    unknown, left_out = convert_book(a.old, a.new)
    print(f"Readings: {len(list((a.new / 'readings').glob('*.json')))}")
    if left_out:
        print("Left out: " + ", ".join(left_out))
    if unknown:
        print("CHECK: unknown fields kept as they were: " + ", ".join(sorted(unknown)))
    print(f"Written: {a.new}. Check it with check_json.py.")


if __name__ == "__main__":
    main()
