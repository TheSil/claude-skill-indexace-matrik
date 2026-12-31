"""Shared rules: JSON formats, conversion tables and checks. Not meant to be run on its own."""
import csv
import datetime
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

REFERENCES = Path(__file__).resolve().parent.parent / "references"
NAMES_TABLE = REFERENCES / "given-names.csv"
OCCUPATIONS_TABLE = REFERENCES / "occupations.csv"
FORMATS = {"register-reading/1": "schema-reading.json", "register-data/1": "schema-data.json",
           "register-review/1": "schema-review.json",
           "register-dictionary/1": "schema-dictionary.json"}

# --- xlsx columns (Czech, the user works with them) -------------------------

COLUMNS = {
    "birth": [
        "id", "snímek", "folio", "rok", "jméno dítěte", "příjmení (orig)",
        "příjmení (moderně)", "jméno otce", "jméno matky", "obec",
        "číslo domu", "poznámka",
    ],
    "marriage": [
        "id", "snímek", "folio", "rok",
        "příjmení (orig) (ž)", "příjmení (moderně) (ž)", "jméno (ž)",
        "otec (ž)", "stav (ž)", "obec (ž)", "číslo domu (ž)",
        "příjmení (orig) (n)", "příjmení (moderně) (n)", "jméno (n)",
        "rodič (n)", "stav (n)", "rodné příjmení (orig) (n)",
        "rodné příjmení (moderně) (n)", "bývalý manžel (n)", "obec (n)",
        "číslo domu (n)", "obec", "číslo domu", "poznámka",
    ],
    "death": [
        "id", "snímek", "folio", "rok", "jméno", "příjmení (orig)",
        "příjmení (moderně)", "rodič/partner",
        "věk total", "obec", "číslo domu", "poznámka",
    ],
}
# without these it is not a register index; the rest is appended to an older one
BASE_COLUMNS = COLUMNS
MAX_PEOPLE = 6
SHARED = {"birth": ("kmotr", 4), "marriage": ("svědek", 2)}  # people in an empty table
MERGED = {"birth": "kmotři", "marriage": "svědci"}  # older indexes: everyone in one cell
AGE_PARTS = ("R", "M", "D", "H")  # older indexes: years, months, days, hours and a formula
DROPPED = {"death": {"místo pohřbení", *AGE_PARTS}}  # kept when present in an older index
ADDED_COLUMNS = {
    "birth": ["povolání otce"],
    "marriage": ["povolání (ž)", "povolání otce (ž)", "povolání (n)",
                 "povolání rodiče (n)"],
    "death": ["povolání", "povolání rodiče/partnera"],
}


def columns_for(rec_type, people_count=0):
    """All columns of a sheet; people_count = godparents or witnesses in the fullest record."""
    result = list(BASE_COLUMNS[rec_type])
    result.insert(result.index("rok") + 1, "datum")
    result += ADDED_COLUMNS[rec_type]
    if rec_type in SHARED:
        word, minimum = SHARED[rec_type]
        for i in range(1, min(MAX_PEOPLE, max(people_count, minimum)) + 1):
            result += [f"{word} {i} jméno", f"{word} {i} příjmení", f"{word} {i} povolání"]
    return result + ["záznam", "sken"]


COLUMNS = {rec_type: columns_for(rec_type) for rec_type in BASE_COLUMNS}
SHEET_NAMES = {"birth": "Narození", "marriage": "Sňatky", "death": "Úmrtí"}
PEOPLE_COLUMNS = set(MERGED.values())  # columns holding several people

# Columns with a given name and the expected sex (None = either).
GIVEN_NAME_COLUMNS = {
    "birth": {"jméno dítěte": None, "jméno otce": "m", "jméno matky": "f"},
    "marriage": {"jméno (ž)": "m", "otec (ž)": "m", "jméno (n)": "f",
                 "rodič (n)": None, "bývalý manžel (n)": "m"},
    "death": {"jméno": None, "rodič/partner": None},
}
NUMERIC = {"snímek", "folio", "rok", *AGE_PARTS, "věk total",
           "číslo domu", "číslo domu (ž)", "číslo domu (n)"}
EXPECTED_STATUS = {"stav (ž)": "vdovec", "stav (n)": "vdova"}

# --- people in a record ---------------------------------------------------

ROLES = {"child": ("dítě", None), "father": ("otec", "m"), "mother": ("matka", "f"),
         "godparents": ("kmotr", None), "groom": ("ženich", "m"), "bride": ("nevěsta", "f"),
         "witnesses": ("svědek", None), "deceased": ("zemřelý", None)}
# What the relative is to the person they stand with: (label, sex). "Tochter des Johann" → father.
RELATIONSHIPS = {"father": ("otec", "m"), "mother": ("matka", "f"), "husband": ("manžel", "m"),
                 "wife": ("manželka", "f"), "son": ("syn", "m"), "daughter": ("dcera", "f"),
                 "brother": ("bratr", "m"), "sister": ("sestra", "f"), "grandfather": ("děd", "m"),
                 "grandmother": ("babička", "f"), "grandson": ("vnuk", "m"),
                 "granddaughter": ("vnučka", "f"),
                 "uncle": ("strýc", "m"), "aunt": ("teta", "f"), "nephew": ("synovec", "m"),
                 "niece": ("neteř", "f"), "son_in_law": ("zeť", "m"),
                 "daughter_in_law": ("snacha", "f"),
                 "father_in_law": ("tchán", "m"), "mother_in_law": ("tchyně", "f"),
                 "brother_in_law": ("švagr", "m"),
                 "sister_in_law": ("švagrová", "f"), "stepfather": ("otčím", "m"),
                 "stepmother": ("macecha", "f"),
                 "stepson": ("pastorek", "m"), "stepdaughter": ("pastorkyně", "f"),
                 "other": ("příbuzný", None)}
MARITAL_STATUS = {"single": "svobodný/á", "married_man": "ženatý", "married_woman": "vdaná",
                  "widower": "vdovec", "widow": "vdova", "divorced": "rozvedený/á"}
GENITIVE = {"dítě": "dítěte", "otec": "otce", "matka": "matky", "kmotr": "kmotra",
            "ženich": "ženicha", "nevěsta": "nevěsty", "svědek": "svědka", "manžel": "manžela",
            "manželka": "manželky", "syn": "syna", "dcera": "dcery", "bratr": "bratra",
            "sestra": "sestry", "děd": "děda", "babička": "babičky", "příbuzný": "příbuzného"}
STATUS = "status"  # goes before the Czech term in the conversions
# Things that have their own field and do not belong in the notes.
OWN_FIELD = {"dvojče": "multiple_birth", "trojče": "multiple_birth",
             "nemanželské": "child.legitimate",
             "pozdější přípisek": "annotations", "alias": "alias", "rozvedený": "marital_status"}
FIELD_KIND = {"given_name": "given_name", "surname": "surname", "maiden_surname": "surname",
              "occupation": "occupation", "place": "place"}
# A book runs by baptism or burial, but birth and death take precedence: the date may
# step back by this many days before it is reported.
DATE_FIELDS = {"birth": (("birth_date", "baptism_date"), 14),
               "marriage": (("date",), 0),
               "death": (("death_date", "burial_date"), 7)}


def fail(message):
    sys.exit(f"ERROR: {message}")


def utf8():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")


def print_list(heading, texts):
    if texts:
        print(f"{heading} ({len(texts)}):")
        for text in texts:
            print(f"  - {text}")


def genitive(label):
    """"otec nevěsty" → " otce nevěsty". Left out for the deceased, the only one in a record."""
    first, *remainder = label.split(" ")
    return "" if first == "zemřelý" else " ".join(["", GENITIVE.get(first, first), *remainder])


def people_paths(rec, prefix="", parent_label=""):
    """Yield (path, label, person, expected sex) for all people including their relatives."""
    for role, (label, sex) in ROLES.items() if not prefix else [("relatives", (None, None))]:
        if role not in rec:
            continue
        listed = isinstance(rec[role], list)
        for o in rec[role] if listed else [rec[role]]:
            path = f"{prefix}{role}" + (f"[{o['id']}]" if listed else "")
            title = f"{label} {o['id']}" if listed else label
            if prefix:
                word, sex = RELATIONSHIPS.get(o["relationship"].rstrip("?"), RELATIONSHIPS["other"])
                title = word + genitive(parent_label)
            yield path, title, o, o.get("sex", sex)
            yield from people_paths(o, f"{path}.", title) if "relatives" in o else ()


def people(rec):
    for _, label, o, sex in people_paths(rec):
        yield label, o, sex


# --- loading files and the schema ------------------------------------------

def natural_key(path):
    return [int(c) if c.isdigit() else c.casefold()
            for c in re.split(r"(\d+)", str(path))]


def json_files(paths):
    files = []
    for text in paths:
        path = Path(text)
        if path.is_dir():
            files += sorted(path.glob("*.json"), key=natural_key)
        elif path.is_file():
            files.append(path)
        else:
            fail(f"input does not exist: {path}")
    if not files:
        fail("no .json file in the input")
    return files


def load_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        return None, f"cannot load JSON ({e})"
    if isinstance(data, dict) and isinstance(data.get("records"), list):
        for rec in filter(lambda rec: isinstance(rec, dict), data["records"]):
            drop_removed(rec)
    return data, None


def drop_removed(rec):
    """Older readings also have the burial place, which is no longer kept."""
    rec.pop("burial_place", None)
    if isinstance(rec.get("other_readings"), list):
        rec["other_readings"] = [j for j in rec["other_readings"]
                                 if not (isinstance(j, dict) and j.get("field") == "burial_place")]
        if not rec["other_readings"]:
            del rec["other_readings"]


TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def has_type(v, rec_type):
    if rec_type in ("integer", "number"):
        return isinstance(v, int if rec_type == "integer"
                          else (int, float)) and not isinstance(v, bool)
    return isinstance(v, TYPES[rec_type])


def schema_errors(v, s, root, path=""):
    """The subset of JSON Schema that the skill's schemas use."""
    if "$ref" in s:
        s = {**root["$defs"][s["$ref"].rsplit("/", 1)[1]],
             **{k: x for k, x in s.items() if k != "$ref"}}
    here = path or "root"
    if "oneOf" in s:  # records are told apart by "type"
        for variant in s["oneOf"]:
            target = root["$defs"][variant["$ref"].rsplit("/", 1)[1]]
            if isinstance(v, dict) and v.get("type") == target["properties"]["type"]["const"]:
                return schema_errors(v, target, root, path)
        return [f"{here}: type must be birth, marriage or death"]
    if "const" in s and v != s["const"]:
        return [f"{here}: must be {json.dumps(s['const'])}"]
    if "enum" in s and v not in s["enum"]:
        return [f"{here}: {v!r} is not one of the allowed values {', '.join(map(str, s['enum']))}"]
    types = s.get("type", [])
    types = [types] if isinstance(types, str) else types
    if types and not any(has_type(v, t) for t in types):
        return [f"{here}: must be {' or '.join(types)}, is "
                f"{json.dumps(v, ensure_ascii=False)[:40]}"]
    errors = []
    if isinstance(v, str) and "pattern" in s and not re.search(s["pattern"], v):
        label = s.get("description", "empty or with spaces at the ends")
        errors.append(f"{here}: '{v}' is malformed ({label})")
    if has_type(v, "number") and not s.get("minimum", v) <= v <= s.get("maximum", v):
        errors.append(f"{here}: {v} is out of range")
    if isinstance(v, dict) and "properties" in s:
        dot = f"{path}." if path else ""
        errors += [f"{dot}{k}: missing" for k in s.get("required", []) if k not in v]
        if len(v) < s.get("minProperties", 0):
            errors.append(f"{here}: empty object, leave the field out instead")
        for k, x in v.items():
            if k not in s["properties"]:
                errors.append(f"{dot}{k}: unknown field; allowed: {', '.join(s['properties'])}")
            else:
                errors += schema_errors(x, s["properties"][k], root, dot + k)
    if isinstance(v, list):
        if not s.get("minItems", 0) <= len(v) <= s.get("maxItems", len(v)):
            errors.append(f"{here}: wrong number of items ({len(v)})")
        for i, x in enumerate(v):
            errors += schema_errors(x, s["items"], root, f"{path}[{i}]")
    return errors


def check_format(data, expected_format):
    if not isinstance(data, dict) or data.get("format") != expected_format:
        return [f"format must be '{expected_format}'"]
    schema = json.loads((REFERENCES / FORMATS[expected_format]).read_text(encoding="utf-8"))
    return schema_errors(data, schema, schema)


def check_dictionary(data):
    errors = check_format(data, "register-dictionary/1")
    if not errors:
        twice = [f"{kind}: {written}" for (kind, written), n in Counter(
            (p["kind"], p["written"]) for p in data["forms"]).items() if n > 1]
        if twice:
            errors.append("forms: written form listed twice: " + ", ".join(twice))
        errors += [f"forms: {p['written']}: orig belongs to surnames only"
                   for p in data["forms"] if "orig" in p and p["kind"] != "surname"]
        for part, field in (("rules", "id"), ("people", "id"), ("places", "name")):
            if len({p[field] for p in data[part]}) != len(data[part]):
                errors.append(f"{part}: {field} is repeated")
        record_ids, evidence = {o["id"] for o in data["people"]}, {}
        for o in data["people"]:
            errors += [f"people: {o['id']}: partner refers to person {p['person']}, who is not here"
                       for p in o.get("partners", []) if p.get("person", o["id"]) not in record_ids]
            for d in o["evidence"]:
                location = (d["book"], d["record"], d["field"])
                if evidence.setdefault(location, o["id"]) != o["id"]:
                    errors.append(f"people: {' '.join(location)} belongs to both person "
                                  f"{evidence[location]} and "
                                  f"{o['id']}")
    return errors


# --- checking one reading --------------------------------------------------

def uncertain_fields(rec):
    """Paths of fields with a question mark; notes, annotations and other readings do not count."""
    def walk(v, path):
        if isinstance(v, dict) and set(v) == {"orig", "norm"}:
            v = f"{v['orig']} {v['norm']}"
        if isinstance(v, dict):
            for k, x in v.items():
                yield from walk(x, f"{path}.{k}" if path else k)
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, dict) and "id" in x:
                    yield from walk(x, f"{path}[{x['id']}]")
        elif "?" in str(v):
            yield path
    skip = {"notes", "annotations", "other_readings", "entry_state", "crop"}
    return list(walk({k: v for k, v in rec.items() if k not in skip}, ""))


def get_field(rec, path):
    """"godparents[2].surname" → value; the brackets hold the person's id. None if missing."""
    for part in re.findall(r"[a-z_]+|\[\d+\]", path):
        if part[0] == "[" and isinstance(rec, list):
            rec = next((o for o in rec if o["id"] == int(part[1:-1])), None)
        else:
            rec = rec.get(part) if isinstance(rec, dict) else None
    return rec


def date_error(text):
    """A date that does not exist; one with a question mark is not judged."""
    if "?" in text or len(text) <= 7:
        is_invalid = "?" not in text and len(text) == 7 and not 1 <= int(text[5:]) <= 12
        return "no such month" if is_invalid else None
    try:
        datetime.date(*map(int, text.split("-")))
    except ValueError:
        return "no such date"


def check_reading(data):
    """Return (errors, things to check) for one reader's file."""
    errors = check_format(data, "register-reading/1")
    if errors:
        return errors, []
    to_check, records = [], data["records"]
    pages = {s["page"]: s["count"] for s in data["pages"]}
    if len(pages) != len(data["pages"]) or "full" in pages and len(pages) > 1:
        errors.append("pages: must be 'full', or 'left' and 'right', each once")
    recorded = Counter(rec["page"] for rec in records)
    for page in {**pages, **recorded}:
        if pages.get(page) != recorded[page]:
            errors.append(f"page {page}: counted {pages.get(page, 0)}, recorded "
                          f"{recorded[page]}; go back to the scan and find the difference")
    if not records and "reason" not in data:
        errors.append("a scan without records must have 'reason'")
    if len({rec["id"] for rec in records}) != len(records):
        errors.append("record id is repeated")
    for rec in records:
        here = f"record {rec['id']}"
        for v in rec["crop"]:
            if not (v["x0"] < v["x1"] and v["y0"] < v["y1"]):
                errors.append(f"{here}: a crop must have x0 < x1 and y0 < y1")
            elif "scan" not in v and not 1 <= v["y1"] - v["y0"] <= 60:
                to_check.append(f"{here}: suspicious crop height ({v['y1'] - v['y0']:.0f} %)")
        for j in rec.get("other_readings", []):
            target = get_field(rec, j["field"])
            if target is None:
                errors.append(f"{here}: other_readings: there is no field '{j['field']}' in the "
                              "record")
            elif "?" not in str(target):
                errors.append(f"{here}: {j['field']} has another possible reading but no question "
                              "mark")
        for role in ("godparents", "witnesses"):
            listed = rec.get(role, [])
            if len({o["id"] for o in listed}) != len(listed):
                errors.append(f"{here}: {role}: person id is repeated")
            if listed and "wife_of_previous" in listed[0]:
                errors.append(f"{here}: {role}: the first person cannot be the wife of the "
                              "previous one")
        for path, label, o, sex in people_paths(rec):
            relations = o.get("relatives", [])
            if len({p["id"] for p in relations}) != len(relations):
                errors.append(f"{here}: {path}.relatives: person id is repeated")
            if o.get("relationship") == "other" and "relationship_text" not in o:
                errors.append(f"{here}: {path}: relationship 'other' needs relationship_text")
            relationships = Counter(p["relationship"] for p in relations)
            to_check += [f"{here}: {label}: {RELATIONSHIPS[v][0]} appears {n}×" for v,
                         n in relationships.items()
                         if n > 1 and v in ("father", "mother", "husband", "wife")]
            opposite = {"m": "husband", "f": "wife"}.get(sex)
            if opposite in relationships:
                to_check.append(f"{here}: {label}: the sex does not fit the relative "
                                f"'{RELATIONSHIPS[opposite][0]}'; the relationship says what the "
                                "relative is to this person, "
                                "not the other way round")
        if "multiple_birth" in rec:
            written_records = {str(x["id"]): x for x in records}
            local_ids = [s for s in rec["multiple_birth"].get("siblings", []) if "-" not in s]
            for s in local_ids:
                if (s not in written_records or s == str(rec["id"])
                    or written_records[s]["type"] != "birth"):
                    errors.append(f"{here}: multiple_birth: record {s} is not a sibling on this "
                                  "scan")
                elif str(rec["id"]) not in written_records[s].get("multiple_birth",
                                                                  {}).get("siblings", []):
                    errors.append(f"{here}: multiple_birth: record {s} does not link back")
        for beginning, field in OWN_FIELD.items():
            if field.startswith("child") and rec["type"] != "birth":
                continue
            if any(p.startswith(beginning) for p in rec.get("notes", [])):
                to_check.append(f"{here}: '{beginning}' does not belong in the notes, it has the "
                                f"field {field}")
        for field in DATE_FIELDS[rec["type"]][0]:
            if field in rec and date_error(rec[field]):
                to_check.append(f"{here}: {field} {rec[field]}: {date_error(rec[field])}")
        if not any(p in rec for p in DATE_FIELDS[rec["type"]][0]):
            to_check.append(f"{here}: missing date")
    for a, b in zip(records, records[1:]):
        x, y = a["crop"][0], b["crop"][0]
        if a["page"] == b["page"] and "scan" not in x and "scan" not in y:
            if str(b["id"]) in a.get("multiple_birth", {}).get("siblings", []):
                continue  # twins may share one entry
            # on slanted lines the frames always overlap a little; only most of the area matters
            width = min(x["x1"], y["x1"]) - max(x["x0"], y["x0"])
            height = min(x["y1"], y["y1"]) - max(x["y0"], y["y0"])
            smaller = min((v["x1"] - v["x0"]) * (v["y1"] - v["y0"]) for v in (x, y))
            if width > 0 and height > 0 and width * height > 0.6 * smaller:
                to_check.append(f"records {a['id']} and {b['id']}: the crops overlap for the most "
                                "part")
            elif width > 0 and y["y0"] + y["y1"] < x["y0"] + x["y1"]:
                to_check.append(f"records {a['id']} and {b['id']}: the crops go against the order")
    misplaced_carons = sorted(set(re.findall(r"\w*(?:čz|řz)\w*",
                                             json.dumps(records, ensure_ascii=False),
                                             re.IGNORECASE)))
    if misplaced_carons:
        to_check.append("the mark over cz, rz belongs to the second letter (cž, rž): "
                        + ", ".join(misplaced_carons))
    return errors, to_check + check_sequence([(f"record {rec['id']}", rec) for rec in records])


def check_sequence(records):
    """Dates should follow one another, separately for each place and type."""
    warnings, previous = [], {}
    for location, rec in records:
        field, tolerance = DATE_FIELDS[rec["type"]]
        text = next((rec[p] for p in field if p in rec), "?")
        if "?" in text or len(text) < 10 or date_error(text):
            continue
        place = rec.get("place")
        section = (rec["type"], place["norm"] if isinstance(place, dict) else place)
        date = datetime.date(*map(int, text.split("-")))
        if section in previous and (previous[section] - date).days > tolerance:
            warnings.append(f"{location}: date {text} follows {previous[section]}; a new section, "
                            "a late entry, or a misreading?")
        previous[section] = date
    return warnings


def parents_of(rec):
    """Parents' signature for finding twins; None when it is uncertain or empty."""
    parts = [norm(rec.get("father", {}), "given_name"), norm(rec.get("father", {})),
             norm(rec.get("mother", {}), "given_name"),
             norm(rec.get("mother", {})) or norm(rec.get("mother", {}), "maiden_surname")]
    return None if "?" in "".join(parts) or sum(map(bool, parts)) < 2 else parts


def day(rec):
    text = next((rec[p] for p in DATE_FIELDS[rec["type"]][0] if p in rec), "?")
    if "?" in text or len(text) < 10 or date_error(text):
        return None
    return datetime.date(*map(int, text.split("-")))


def check_multiples(data):
    """Links between twins in the whole book: they exist, go both ways and the parents match."""
    records = {rec["id"]: rec for rec in data["records"] if rec["type"] == "birth"}
    to_check = []
    for id_, rec in records.items():
        if "multiple_birth" not in rec:
            continue
        links = rec["multiple_birth"].get("siblings", [])
        for s in links:
            other = records.get(s)
            if other is None or s == id_:
                to_check.append(f"{id_}: multiple birth: there is no birth record {s} in the book")
                continue
            if id_ not in other.get("multiple_birth", {}).get("siblings", []):
                to_check.append(f"{id_}: multiple birth: {s} does not link back")
            elif other["multiple_birth"]["count"] != rec["multiple_birth"]["count"] and id_ < s:
                to_check.append(f"{id_} and {s}: multiple birth: the numbers of children differ")
            mine, theirs = parents_of(rec), parents_of(other)
            if id_ < s and mine and theirs and mine != theirs:
                to_check.append(f"{id_} and {s}: multiple birth with differently written parents")
            if id_ < s and day(rec) and day(other) and abs((day(rec) - day(other)).days) > 1:
                to_check.append(f"{id_} and {s}: multiple birth with different dates")
        missing = rec["multiple_birth"]["count"] - 1 - len(links)
        if missing:
            to_check.append(f"{id_}: multiple birth: " + (f"missing link to a sibling ({missing})"
                                                          if missing > 0
                                                          else "more links than children"))
    # same parents and date, but no link
    by_parents = defaultdict(list)
    for rec in records.values():
        if parents_of(rec) and day(rec):
            by_parents[tuple(parents_of(rec))].append(rec)
    for children in by_parents.values():
        children.sort(key=day)
        for a, b in zip(children, children[1:]):
            if ((day(b) - day(a)).days <= 1
                and b["id"] not in a.get("multiple_birth", {}).get("siblings", [])):
                to_check.append(f"{a['id']} and {b['id']}: same parents and date: twins, "
                                "or a duplicate entry?")
    return to_check


# --- conversion tables -----------------------------------------------------

def key(text):
    """Form used for comparing: no diacritics, letter case or full stops."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    rest = "".join(c for c in decomposed if not unicodedata.combining(c))
    return rest.strip(" .:,")


def rough_key(text):
    """Same for spelling variants: Körber = Korber, Hynek = Hinek, Schuberth = Schubert."""
    k = key(text)
    for a, b in (("th", "t"), ("dt", "t"), ("ck", "k"), ("y", "i"), ("w", "v"), ("ie", "i")):
        k = k.replace(a, b)
    return re.sub(r"(.)\1", r"\1", k)


def differs_by_letter(a, b):
    """A single-letter difference in words of at least five letters: possibly a misreading."""
    x, y = rough_key(a), rough_key(b)
    if x == y or min(len(x), len(y)) < 5 or abs(len(x) - len(y)) > 1:
        return False
    i = 0
    while i < min(len(x), len(y)) and x[i] == y[i]:
        i += 1
    return x[i + 1:] == y[i + 1:] or x[i:] == y[i + 1:] or x[i + 1:] == y[i:]


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


class GivenNames:
    """Table of given names; an unknown spelling is also tried by its rough form."""

    def __init__(self, path=NAMES_TABLE):
        self.exact, rough = {}, defaultdict(set)
        for r in read_csv(path):
            value = (r["name"].strip(), r["sex"].strip())
            for variant in [value[0], *(r["variants"] or "").split(",")]:
                k = key(variant)
                if not k:
                    continue
                if self.exact.setdefault(k, value)[0] != value[0]:
                    fail(f"given names table: '{variant.strip()}' is listed under both "
                         f"{self.exact[k][0]} and {value[0]}")
                rough[rough_key(variant)].add(value)
        self.rough = {k: next(iter(h)) for k, h in rough.items() if len(h) == 1 and len(k) > 3}

    def get(self, word):
        return self.exact.get(key(word)) or self.rough.get(rough_key(word))


def load_occupations(path=OCCUPATIONS_TABLE):
    """Return {key of the written form: Czech occupation, or "status: domkář"}."""
    mapping = {}
    # zahradník is both an occupation and a status; the bare word goes to the row with spellings
    for r in sorted(read_csv(path), key=lambda r: not r["spellings"]):
        target = r["czech"].strip()
        if r["kind"].strip() != "occupation":
            target = f"{STATUS}: {target}"
        for written in [r["czech"], *(r["spellings"] or "").split(",")]:
            if (key(written) and mapping.setdefault(key(written), target) != target
                and written != r["czech"]):
                fail(f"occupations table: '{written.strip()}' is there twice")
    return mapping


# --- derived data and review -----------------------------------------------

def record_year(rec):
    """Birth takes precedence over baptism and death over burial."""
    text = record_date(rec)
    return to_number(text[:4]) if text else None


def relatives(o, *relationships):
    """Relatives with the given relationships, in the order of the relationships."""
    return [p for v in relationships for p in o.get("relatives", [])
            if p["relationship"].rstrip("?") == v]


def is_married_woman(o):
    return o.get("marital_status",
                 "").rstrip("?") in ("widow", "married_woman") or bool(relatives(o, "husband"))


def same_surname(o, married=False):
    """Relatives the person can take a surname from. A married woman does not have her father's."""
    married = married or is_married_woman(o)
    return relatives(o, "husband", *(() if married else ("father",)), "wife", "son",
                     *(() if married else ("brother", "mother")))


def fill_derived(rec, skip=()):
    """Fill in the year and the surnames that are not written with the person (orig = null)."""
    if "year" not in skip:
        rec.pop("year", None)
        if record_year(rec) is not None:
            rec["year"] = record_year(rec)

    def fill(path, person, field, sources):
        if (person.get(field) or {}).get("orig") or f"{path}.{field}" in skip:
            return
        person.pop(field, None)
        filled = next((norm(o, p) for o, p in sources if norm(o, p)), None)
        if filled:
            person[field] = {"orig": None, "norm": filled}

    previous = None
    for path, _, o, _ in people_paths(rec):
        if "relationship" in o:
            continue
        if path == "child":
            continue
        married = (is_married_woman(o) or "wife_of_previous" in o
                   or path == "mother" and rec.get("child", {}).get("legitimate") is not False)
        sources = [(p, "surname") for p in same_surname(o, married)]
        if o.get("wife_of_previous"):
            sources.insert(0, (previous, "surname"))
        fill(path, o, "surname", sources)
        # a married woman's maiden surname is her father's surname
        if married:
            fill(path, o, "maiden_surname", [(p, "surname") for p in relatives(o, "father")])
        previous = o
    if "child" in rec:
        father, mother = rec.get("father", {}), rec.get("mother", {})
        fill("child", rec["child"], "surname",
             [(father, "surname"), (mother, "surname"), (mother, "maiden_surname")])


def set_field(rec, path, value):
    parts = re.findall(r"[a-z_]+|\[\d+\]", path)
    for i, part in enumerate(parts[:-1]):
        if part[0] == "[":
            person_id = int(part[1:-1])
            target = next((o for o in rec if o["id"] == person_id), None)
            if target is None:
                target = {"id": person_id}
                rec.append(target)
            rec = target
        else:
            rec = rec.setdefault(part, [] if parts[i + 1][0] == "[" else {})
    if value is None and parts[-1] not in ("orig", "norm"):
        rec.pop(parts[-1], None)
    else:
        rec[parts[-1]] = value
        if parts[-1] in ("orig", "norm"):
            rec.setdefault("orig" if parts[-1] == "norm" else "norm", None)


def apply_review(data, review):
    """Apply the corrections to a copy of the data; return (data, warnings, status counts)."""
    errors = check_format(review, "register-review/1")
    if not errors and review["book"] != data["book"]["id"]:
        errors.append(f"the review belongs to book {review['book']}, the data to "
                      f"{data['book']['id']}")
    if errors:
        fail("review: " + "\n  ".join(errors))
    data = json.loads(json.dumps(data))
    records = {rec["id"]: rec for rec in data["records"]}
    last = {(p["record"], p.get("field")): p for p in review["items"]}  # the last one applies
    warnings, changed = [], defaultdict(set)
    applied = Counter()
    for (id_, field), p in last.items():
        here = f"{id_}{' ' + field if field else ''}"
        if id_ not in records:
            warnings.append(f"review {here}: no such record in the data")
            continue
        if field:
            current = get_field(records[id_], field)
            if "original" in p and current != p["original"]:
                warnings.append(f"review {here}: the transcription has changed meanwhile "
                                f"({p['original']} → {current}); not applied, check again")
                continue
            if isinstance(current, (dict, list)):
                warnings.append(f"review {here}: not a simple value; not applied")
                continue
        applied[p["status"]] += 1
        if p["status"] == "reread":
            warnings.append(f"review {here}: read again"
                            + (f" ({p['note']})" if "note" in p else ""))
        elif p["status"] == "corrected":
            if not field or "new" not in p:
                warnings.append(f"review {here}: the correction lacks a field or a new value; not "
                                "applied")
                continue
            changed[id_].add(field)
    for id_, paths in changed.items():
        for field in sorted(paths):
            set_field(records[id_], field, last[id_, field]["new"])
            if field.endswith(".orig") and field[:-4] + "norm" not in paths:
                warnings.append(f"review {id_} {field}: orig corrected but not norm; check it")
        fill_derived(records[id_], paths | {re.sub(r"\.(orig|norm)$", "", c) for c in paths})
    errors = check_format(data, "register-data/1")
    if errors:
        fail("after the review the data do not match the format:\n  " + "\n  ".join(errors[:20]))
    return data, warnings, applied


# --- xlsx row from a record ------------------------------------------------

def occupation_text(o):
    p = o.get("occupation")
    if not p:
        return ""
    return p["norm"] or f"„{(p['orig'] or '').rstrip('? ')}“?"


def norm(o, field="surname"):
    return (o.get(field) or {}).get("norm") or ""


def person_text(o):
    full = " ".join(x for x in (norm(o, "given_name"), norm(o)) if x)
    husband = occupation_text(next(iter(relatives(o, "husband")), {}))
    return ", ".join(x for x in (full, occupation_text(o),
                                 f"manžel {husband}" if husband else "") if x)


def relative_label(p):
    relationship = p["relationship"].rstrip("?")
    if relationship in ("", "other"):
        label = p.get("relationship_text")
    else:
        label = RELATIONSHIPS[relationship][0]
    return (label or "příbuzný") + ("?" if "?" in p["relationship"] else "")


def status_text(o):
    """Marital status for the table; an unmarried person has the cell empty."""
    status = o.get("marital_status", "")
    label = MARITAL_STATUS.get(status.rstrip("?"), "")
    return label * (not status.startswith("single")) + "?" * ("?" in status)


def to_number(v):
    return int(v) if isinstance(v, str) and re.fullmatch(r"0|[1-9]\d*", v) else v


def automatic_columns(columns):
    """Columns not written from data; age is a formula only in an older index with R, M, D, H."""
    return {"id", "věk total"} if set(AGE_PARTS) <= set(columns) else {"id"}


def total_age(age):
    """Age in years. An uncertain number gives text with a question mark, an illegible one "?"."""
    segments = [(str(age[k]), d) for k, d in (("years", 1), ("months", 12), ("days", 365.25),
                                              ("hours", 8766)) if k in age]
    if not segments:
        return "?" if "?" in age.get("written", "") else None
    if any(not re.fullmatch(r"[\d.]+\??", t) for t, _ in segments):
        return "?"
    years = round(sum(float(t.rstrip("?")) / d for t, d in segments), 4)
    years = int(years) if years.is_integer() else years
    return f"{years}?".replace(".", ",") if any("?" in t for t, _ in segments) else years


def field_label(path, rec):
    found = [(c, label) for c, label, _, _ in people_paths(rec)
             if path == c or path.startswith(f"{c}.")]
    return max(found, key=lambda n: len(n[0]))[1] if found else path.replace("_", " ")


ENTRY_STATES = {"crossed_out": "škrtnuto", "duplicate": "zapsáno dvakrát",
                "illegible": "nečitelné"}


def record_date(rec):
    """Birth takes precedence over baptism and death over burial."""
    return next((rec[p] for p in DATE_FIELDS[rec["type"]][0] if p in rec), None)


def people_columns(rec_type, listed, notes):
    """Each godparent and witness in columns of their own; those who do not fit go to the note."""
    r = {MERGED[rec_type]: "; ".join(map(person_text, listed))}
    word = SHARED[rec_type][0]
    for i, o in enumerate(listed[:MAX_PEOPLE], 1):
        husband = occupation_text(next(iter(relatives(o, "husband")), {}))
        r |= {f"{word} {i} jméno": norm(o, "given_name"), f"{word} {i} příjmení": norm(o),
              f"{word} {i} povolání": occupation_text(o)
              or (f"manžel {husband}" if husband else "")}
    if listed[MAX_PEOPLE:]:
        notes.append(f"další {MERGED[rec_type]}: "
                     + ", ".join(map(person_text, listed[MAX_PEOPLE:])))
    return r


# What fields with another possible reading are called in the note.
FIELD_LABELS = {"house_number": "číslo domu", "place": "obec", "occupation": "povolání",
                "folio": "folio", "age": "věk", "maiden_surname": "rodné příjmení",
                "marital_status": "stav"}


def other_readings_text(rec):
    """"otec nevěsty: možná Podesswa / Podeschwa"; what the table does not show is left out."""
    grouped = {}
    for j in rec.get("other_readings", []):
        person, _, field = j["field"].rpartition(".")
        if person.endswith("age"):
            person, field = person[:-4], "age"
        if field in ("cause_of_death", "relationship_text", "relationship", "alias"):
            continue
        who = field_label(person, rec) if person else ""
        if field.endswith("date"):
            label = "datum"
        elif field in FIELD_LABELS:
            label = FIELD_LABELS[field] + (genitive(who) if who else "")
        elif who.startswith("zemřelý"):
            label = "příjmení" if field == "surname" else "jméno"
        else:
            label = who or field.replace("_", " ")
        reading = j["reading"]
        if field == "marital_status":
            reading = MARITAL_STATUS.get(reading.rstrip("?"), reading)
        grouped.setdefault(label, []).append(reading)
    return [f"{label}: možná {' / '.join(dict.fromkeys(c))}" for label, c in grouped.items()]


def to_row(rec, scan):
    """Return (sheet type, {column: value}). The table is a simplified picture of the record."""
    rec_type = rec["type"]
    o = lambda role: rec.get(role, {})
    notes = list(rec.get("notes", []))
    r = {"snímek": scan.get("image_number"), "folio": to_number(rec.get("folio")),
         "rok": rec.get("year"),
         "datum": record_date(rec), "záznam": rec["id"], "sken": scan["file"],
         "obec": norm(rec, "place"), "číslo domu": to_number(rec.get("house_number"))}

    def surname(person, replacement=()):
        """orig null = not written with the person, the table shows the relative's written form."""
        p = person.get("surname") or {}
        orig = p.get("orig") or next((x["surname"]["orig"] for x in replacement
                                      if norm(x) and norm(x) == p.get("norm")
                                      and x["surname"]["orig"]), None)
        return orig, p.get("norm")

    if rec_type == "birth":
        child, father, mother = o("child"), o("father"), o("mother")
        orig, modern = surname(child, (father, mother))
        if orig is None and norm(mother, "maiden_surname") == modern and modern:
            orig = mother["maiden_surname"]["orig"]
        r |= {"jméno dítěte": norm(child, "given_name"), "příjmení (orig)": orig,
              "příjmení (moderně)": modern, "jméno otce": norm(father, "given_name"),
              "jméno matky": norm(mother, "given_name"), "povolání otce": occupation_text(father),
              **people_columns(rec_type, rec.get("godparents", []), notes)}
        if child.get("legitimate") is False and "nemanželské" not in notes:
            notes.insert(0, "nemanželské")
        if "multiple_birth" in rec:
            v = rec["multiple_birth"]
            label = {2: "dvojče", 3: "trojče", 4: "čtyřče"}.get(v["count"], "vícerčata")
            notes = [p for p in notes if p != label] + [label + "?" * ("uncertain" in v)]
        if occupation_text(mother):
            notes.append(f"povolání matky: {occupation_text(mother)}")
    elif rec_type == "marriage":
        groom, bride = o("groom"), o("bride")
        first = lambda person, *relationships: next(iter(relatives(person, *relationships)), {})
        father, parent = first(groom, "father"), first(bride, "father", "mother")
        former = first(bride, "husband")
        for mark, person in (("ž", groom), ("n", bride)):
            orig, modern = surname(person, same_surname(person))
            r |= {f"příjmení (orig) ({mark})": orig, f"příjmení (moderně) ({mark})": modern,
                  f"jméno ({mark})": norm(person, "given_name"),
                  f"obec ({mark})": norm(person, "place"),
                  f"číslo domu ({mark})": to_number(person.get("house_number")),
                  f"povolání ({mark})": occupation_text(person),
                  f"stav ({mark})": status_text(person)}
            if person.get("marital_status", "").startswith("divorced"):
                notes.append("rozvedený" if mark == "ž" else "rozvedená")
                del r[f"stav ({mark})"]
        maiden = bride.get("maiden_surname") or {}
        r |= {"otec (ž)": norm(father, "given_name"), "rodič (n)": norm(parent, "given_name"),
              "rodné příjmení (orig) (n)": maiden.get("orig") or (parent.get("surname") or {}).get(
                  "orig") if maiden else None,
              "rodné příjmení (moderně) (n)": maiden.get("norm"),
              "bývalý manžel (n)": norm(former, "given_name"),
              "povolání otce (ž)": occupation_text(father),
              "povolání rodiče (n)": occupation_text(parent),
              **people_columns(rec_type, rec.get("witnesses", []), notes)}
        for label, person in (("ženich", groom), ("nevěsta", bride)):
            for p in person.get("relatives", []):
                if p is father or p is parent:
                    continue
                word = relative_label(p)
                if p["relationship"] not in ("father", "mother", "husband", "wife"):
                    notes.append(f"{word}{genitive(label)}: {person_text(p)}")
                elif p is former and occupation_text(p):
                    notes.append(f"bývalý manžel: {occupation_text(p)}")
                elif occupation_text(p):
                    notes.append(f"{word}{genitive(label)}: {occupation_text(p)}")
    else:
        deceased = o("deceased")
        closest = next(iter(relatives(deceased, "husband", "wife", "father", "mother")), {})
        for p in deceased.get("relatives", []):  # the column holds one, the others go to the note
            if p is not closest:
                notes.append(f"{relative_label(p)}: {person_text(p)}")
        orig, modern = surname(deceased, same_surname(deceased))
        age = deceased.get("age", {})
        r |= {"jméno": norm(deceased, "given_name"), "příjmení (orig)": orig,
              "příjmení (moderně)": modern, "rodič/partner": norm(closest, "given_name"),
              "R": age.get("years"), "M": age.get("months"), "D": age.get("days"),
              "H": age.get("hours"), "věk total": total_age(age),
              "povolání": occupation_text(deceased),
              "povolání rodiče/partnera": occupation_text(closest)}
    for path, label, person, _ in people_paths(rec):
        if "alias" in person:
            main_person = path in ("child", "father", "groom", "bride", "deceased")
            notes.append(("" if main_person else f"{label} ") + f"alias {person['alias']}")
        if "relationship" in person and person.get("marital_status", "").startswith("widow"):
            notes.append(f"{label} {status_text(person)}")
    notes += [f"přípisek: {p['written']}" for p in rec.get("annotations", [])]
    notes += other_readings_text(rec)
    if "entry_state" in rec:  # the reason is in the JSON
        notes.insert(0, ENTRY_STATES[rec["entry_state"]["kind"]])
    r["poznámka"] = "; ".join(notes)
    return rec_type, {k: v for k, v in r.items() if v not in (None, "")}


def rows_by_type(data):
    scans = {s["id"]: s for s in data["scans"]}
    sheets = defaultdict(list)
    for rec in data["records"]:
        rec_type, row = to_row(rec, scans[rec["scan"]])
        sheets[rec_type].append((rec["id"], row))
    return sheets


# --- checking rows (shared by the JSON and a finished xlsx) ----------------

# Sova, Slova and Kova are masculine surnames, so an unaccented -ova needs three sounds before it.
FEMININE_ENDING = re.compile(r"(\wová|\w{3}o[vw]a)\??$")


def normalize_name(text, names):
    """Convert known variants; return (text, unknown words, sex of the first name)."""
    core = text.rstrip("? ")
    suffix = "?" if text.endswith("?") else ""
    if not core or "?" in core:
        return text, [], None
    words, unknown, sex = [], [], None
    # An uncertain reading may be a mere fragment ("R?"), so it is not reported as a new name.
    for i, word in enumerate(core.split()):
        found = names.get(word)
        if found:
            words.append(found[0])
            sex = found[1] if i == 0 else sex
        else:
            words.append(word)
            if not suffix:
                unknown.append(word)
    return " ".join(words) + suffix, unknown, sex


def check_people(location, column, text, names):
    """Works for hand-written cells too, where people are not split into parts."""
    warnings = []
    for person in text.split(";"):
        words = person.split(",")[0].split()
        if not words:
            warnings.append(f"{location}: {column}: person without a name ('{person.strip()}')")
            continue
        if len(words) > 1 and FEMININE_ENDING.search(words[-1]):
            warnings.append(f"{location}: {column}: {words[-1]} looks like a feminine form")
        known_name = names.get(words[0]) if "?" not in words[0] else None
        if known_name and len(words) > 1 and words[0] not in (known_name[0],
                                                              *known_name[0].split()):
            warnings.append(f"{location}: {column}: {words[0]} → {known_name[0]}")
    return warnings


def check_rows(records, rec_type, names):
    """Return (warnings, names that are not normalized, unknown names)."""
    warnings = []
    conversions, unknown = Counter(), defaultdict(list)
    modern_forms = defaultdict(lambda: defaultdict(list))
    previous_year = {}
    for location, rec in records:
        given_name_columns = GIVEN_NAME_COLUMNS[rec_type] | {s: None for s in rec
                                                             if re.fullmatch(r"\w+ \d jméno", s)}
        for column, expected in given_name_columns.items():
            if column not in rec:
                continue
            original = str(rec[column])
            new_text, unknown_words, sex = normalize_name(original, names)
            if new_text != original:
                conversions[f"{original} → {new_text}"] += 1
            for word in unknown_words:
                unknown[word].append(location)
            if expected and sex and sex != expected:
                warnings.append(f"{location}: {column} = {new_text}: the sex does not fit")
        for column, value in rec.items():
            text = str(value)
            if column in PEOPLE_COLUMNS and text != "?":
                warnings += check_people(location, column, text, names)
            if "příjmení" in column and FEMININE_ENDING.search(text):
                warnings.append(f"{location}: {column} = {text}: looks like a feminine form")
            if "(orig)" in column:
                counterpart = column.replace("(orig)", "(moderně)")
                if counterpart not in rec:
                    warnings.append(f"{location}: missing {counterpart} for '{text}'")
                elif "?" not in text and "?" not in str(rec[counterpart]):
                    modern_forms[text][str(rec[counterpart])].append(location)
            if "(moderně)" in column and column.replace("(moderně)", "(orig)") not in rec:
                warnings.append(f"{location}: {column} is filled in but (orig) is missing")
            if column in EXPECTED_STATUS and text.rstrip("?") not in ("", EXPECTED_STATUS[column]):
                warnings.append(f"{location}: {column} = {text}: only '{EXPECTED_STATUS[column]}' "
                                "is expected")
            if column in NUMERIC and isinstance(value, str) and not re.search(r"\d|\?", text):
                warnings.append(f"{location}: {column} = {text}: not a number")
        year = rec.get("rok")
        if year is None:
            warnings.append(f"{location}: missing year")
        elif isinstance(year, int):
            place = rec.get("obec")
            if not 1500 <= year <= 1960:
                warnings.append(f"{location}: suspicious year {year}")
            elif year < previous_year.get(place, 0):
                warnings.append(f"{location}: year {year} follows {previous_year[place]}")
            previous_year[place] = year
        if rec_type == "death":
            for column, ceiling in (("R", 110), ("M", 24), ("D", 366), ("H", 48)):
                v = rec.get(column)
                if isinstance(v, (int, float)) and not 0 <= v <= ceiling:
                    warnings.append(f"{location}: suspicious age {column} = {v}")
                elif isinstance(v, str) and not re.fullmatch(r"\d*\?*\d*\?*", v):
                    warnings.append(f"{location}: age {column} = {v}: only a number is expected")
    for orig, variants in modern_forms.items():
        if len(variants) > 1:
            label = "; ".join(f"{m} ({', '.join(locations[:5])})" for m,
                              locations in variants.items())
            warnings.append(f"surname '{orig}' has several modern forms: {label}")
    return warnings, conversions, unknown
