#!/usr/bin/env python3
"""Assemble the readings into the main JSON of a book (register-data/1). Run by the coordinator.

  python build_json.py readings --dictionary dictionary.json --prepare-conversions conversions.csv
  python build_json.py readings --dictionary dictionary.json --conversions conversions.csv \\
      --book book.json -o data.json --save-dictionary

Needs no library (only --index requires openpyxl).
"""
import argparse
import copy
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
from register import (FIELD_KIND, STATUS, GivenNames, read_csv, fill_derived, rough_key, key,
                      fail, load_json, load_occupations, uncertain_fields, people, check_format,
                      get_field, natural_key, rows_by_type, json_files, utf8, print_list,
                      check_reading, check_rows, check_sequence, check_dictionary,
                      check_multiples)
from search import suspicious_surnames, duplicate_records
from suggestions import load_stems, suggest_masculine, suggest_occupation, suggest_surname

CONVERSION_COLUMNS = ["kind", "written", "orig", "modern", "occurrences", "suggested"]
SUGGESTED = "suggested"  # marks forms guessed by the script that nobody has looked at yet
KINDS = ["given_name", "surname", "occupation", "place"]
PAIR, DIFFERENT = "pair", "different"  # similar names that are not merged
OMIT, UNKNOWN = "-", "?"  # occupation: not recorded / not understood


def load_readings(files):
    result, errors, record_ids = [], [], Counter(s.stem for s in files)
    for file in files:
        data, error = load_json(file)
        found = [error] if error else check_reading(data)[0]
        errors += [f"{file.name}: {t}" for t in found]
        result.append((file.stem, data))
    errors += [f"file {s} is in the input twice" for s, n in record_ids.items() if n > 1]
    if errors:
        fail("the readings have errors, return them to the reader:\n  " + "\n  ".join(errors))
    return result


def texts(rec):
    """Yield (holder, field, kind, sex) for every converted text of a record."""
    if "place" in rec:
        yield rec, "place", FIELD_KIND["place"], None
    for _, o, sex in people(rec):
        for field, kind in FIELD_KIND.items():
            if field in o:
                yield o, field, kind, sex


def parts(kind, text):
    core = text.rstrip("? ")
    return (core.split() if kind == "given_name" else [core]) if core else []


def written_forms(readings):
    """Return {(kind, written): [records]}; a final question mark is not part of the form."""
    forms = defaultdict(list)
    for scan, data in readings:
        for rec in data["records"]:
            for o, field, kind, _ in texts(rec):
                for part in parts(kind, o[field]):
                    forms[kind, part].append(f"{scan}-{rec['id']}")
    return forms


def surname_counts(readings):
    """Return ({surname: times with a man}, {surname: times with a woman}) as written."""
    counts = {"m": Counter(), "f": Counter()}
    for _, data in readings:
        for rec in data["records"]:
            for o, field, kind, sex in texts(rec):
                if kind == "surname" and sex:
                    counts[sex][o[field].rstrip("? ")] += 1
    return counts["m"], counts["f"]


def load_conversions(path):
    """Return {(kind, written): (orig, modern)}, including rows not filled in yet."""
    conversions = {}
    for r in read_csv(path):
        if not set(CONVERSION_COLUMNS[:4]) <= set(r):
            fail(f"{path}: expected columns {';'.join(CONVERSION_COLUMNS)}")
        k = ((r["kind"] or "").strip(), (r["written"] or "").strip())
        value = ((r["orig"] or "").strip(), (r["modern"] or "").strip())
        if conversions.get(k, value) != value:
            fail(f"{path}: '{k[1]}' ({k[0]}) is there twice with different values")
        conversions[k] = value
    return conversions


def unverified(path):
    """Forms still marked as suggested in the conversions."""
    return {((r["kind"] or "").strip(), (r["written"] or "").strip())
            for r in read_csv(path) if (r.get(SUGGESTED) or "").strip()}


def prepare_conversions(readings, forms, path, from_index):
    """List the written forms to convert. Whatever the file has filled in is kept."""
    conversions = load_conversions(path) if path.exists() else {}
    suggestions = unverified(path) if path.exists() else set()
    names, occupation, stems = GivenNames(), load_occupations(), load_stems()
    men, women = surname_counts(readings)
    to_suggest = []
    for kind, written in forms:
        if any(conversions.get((kind, written), ())):
            continue
        value = from_index.get((kind, written), ("", ""))
        if value[1]:
            pass  # the index in progress and the parish dictionary beat the general table
        elif kind == "given_name" and names.get(written):
            value = ("", names.get(written)[0])
        elif kind == "occupation" and key(written) in occupation:
            value = ("", occupation[key(written)])
        elif kind in ("occupation", "surname") and "?" not in written:
            to_suggest.append((kind, written))
        conversions[kind, written] = value
    for kind, written in to_suggest:
        if kind == "occupation":
            value = ("", suggest_occupation(written, stems))
        else:
            man = suggest_masculine(written, men, women[written] > men[written])
            known_name = conversions.get((kind, man), ("", ""))  # masculine form already decided
            value = (known_name[0] or man, known_name[1] or suggest_surname(man)) if man else (
                "", suggest_surname(written))
        if value[1]:
            conversions[kind, written] = value
            suggestions.add((kind, written))
    # by today's form, so that variants of one name are listed together
    rows = sorted(conversions.items(), key=lambda p: (
        KINDS.index(p[0][0]) if p[0][0] in KINDS else 9, key(p[1][1] or p[0][1]), key(p[0][1]),
        p[0][1]))
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(CONVERSION_COLUMNS)
        for k, value in rows:
            locations = list(dict.fromkeys(forms.get(k, [])))
            occurrence = f"{len(forms[k])}× ({', '.join(locations[:3])})" if locations else ""
            w.writerow([*k, *value, occurrence, SUGGESTED if k in suggestions else ""])
    similar = defaultdict(set)
    for (kind, written), (_, m) in {**from_index, **conversions}.items():
        if m:
            similar[kind, rough_key(written)].add(f"{written} → {m}")
    empty = []
    for k, (_, modern) in rows:
        if not modern:
            matches = sorted(similar[k[0], rough_key(k[1])])
            empty.append(f"{k[0]}: {k[1]}"
                         + (f" – similar: {', '.join(matches[:4])}" if matches else ""))
    print(f"Written: {path} (forms: {len(rows)}, suggestions to check: {len(suggestions)})")
    print_list("To fill in", empty)


# --- parish dictionary -----------------------------------------------------

def load_dictionary(path):
    data, error = load_json(path)
    errors = [error] if error else check_dictionary(data)
    if errors:
        fail(f"{path}: " + "\n  ".join(errors))
    return data


def dictionary_conversions(dictionary):
    conversions = {(p["kind"], p["written"]): (p.get("orig", ""), p["norm"])
                   for p in dictionary["forms"]}
    distinct = {(PAIR, " / ".join(sorted((p["a"], p["b"])))): ("", DIFFERENT)
                for p in dictionary["distinct"]}
    return conversions, distinct


def assign_people(data, dictionary, literal):
    """Identity of people from the dictionary's evidence; records are not merged, only get an id."""
    records, warnings = {rec["id"]: rec for rec in data["records"]}, []
    for person in dictionary["people"]:
        full = f"{person['given_name']} {person['surname']}"
        for d in person["evidence"]:
            if d["book"] != data["book"]["id"]:
                continue
            o = get_field(records.get(d["record"]), d["field"])
            if not isinstance(o, dict):
                warnings.append(f"person {person['id']} ({full}): evidence {d['record']} "
                                f"{d['field']} is not in the book")
                continue
            o["person_id"] = person["id"]
            if "uncertain" in d:
                o["person_uncertain"] = True
            surname = {(o.get(p) or {}).get("norm") for p in ("surname", "maiden_surname")}
            known = {person["surname"], person.get("maiden_surname")}
            name = (o.get("given_name") or {}).get("norm") or "?"
            different = "?" not in name and name != person["given_name"]
            if different or not any(p is None or "?" in p for p in surname) and not surname & known:
                warnings.append(f"person {person['id']} ({full}): evidence {d['record']} "
                                f"{d['field']} has a different name; check the identity")
            written = get_field(literal[d["record"]], d["field"]) or {}
            written = {p: written[p] for p in ("given_name", "surname") if p in written}
            if written and written not in person.setdefault("spellings", []):
                person["spellings"].append(written)
    return warnings


def extend_dictionary(dictionary, conversions, forms, names):
    """Add the certain conversions of this book; return (number added, conflicts)."""
    known, distinct = dictionary_conversions(dictionary)
    added, conflicts = 0, []
    for (kind, written), (orig, modern) in conversions.items():
        if kind == PAIR and modern == DIFFERENT and (kind, written) not in distinct:
            a, b = written.split(" / ", 1)
            is_place = any(d == "place" and m in (a, b) for (d, _), (_, m) in conversions.items())
            dictionary["distinct"].append({"kind": "place" if is_place else "surname", "a": a,
                                           "b": b})
            added += 1
        if (kind, written) not in forms or "?" in written + orig + modern or kind not in KINDS:
            continue
        orig = "" if orig == written else orig
        if (kind, written) in known:
            if known[kind, written] != (orig, modern):
                conflicts.append(f"{kind} {written} → {modern}, but the dictionary has → "
                                 f"{known[kind, written][1]}; decide and fix one of them")
        # common names are not needed
        elif kind != "given_name" or (names.get(written) or ("",))[0] != modern:
            dictionary["forms"].append({"kind": kind, "written": written,
                                        **({"orig": orig} if orig else {}), "norm": modern})
            added += 1
    for location in dictionary["places"]:
        spellings = {p["written"] for p in dictionary["forms"]
                     if p["kind"] == "place" and p["norm"] == location["name"]} - {location["name"]}
        if spellings:
            location["spellings"] = sorted(spellings | set(location.get("spellings", [])))
    dictionary["forms"].sort(key=lambda p: (KINDS.index(p["kind"]), key(p["norm"]), p["written"]))
    return added, conflicts


def unlisted_notes(data, dictionary):
    allowed = dictionary["notes"]
    not_listed = defaultdict(list)
    for rec in data["records"]:
        for text in rec.get("notes", []):
            if not any(text == p or p.endswith("…") and text.startswith(p[:-1]) for p in allowed):
                not_listed[text].append(rec["id"])
    return [f"note not in the dictionary: {t} ({', '.join(m[:5])})" for t, m in not_listed.items()]


def unlisted_places(data, dictionary):
    known, not_listed = {m["name"] for m in dictionary["places"]}, Counter()
    for rec in data["records"]:
        for o, field, kind, _ in texts(rec):
            if kind == "place" and o[field]["norm"] and "?" not in o[field]["norm"]:
                not_listed[o[field]["norm"]] += o[field]["norm"] not in known
    not_listed = [f"{m} ({n}×)" for m, n in not_listed.most_common() if n]
    return ["places not in the dictionary, check them and add them to places: "
            + ", ".join(not_listed)] if not_listed else []


def convert(kind, text, conversions, which=1):
    core = parts(kind, text)
    if not core:
        return "?"
    new_text = " ".join(conversions[kind, w][which] or w for w in core)
    is_uncertain = new_text.endswith("?") or ("?" in text if which else text.endswith("?"))
    return new_text.rstrip("? ") + ("?" if is_uncertain else "")


def convert_record(rec, conversions):
    for o, field, kind, _ in list(texts(rec)):
        text = o[field]
        if kind == "given_name":
            o[field] = {"orig": text, "norm": convert(kind, text, conversions)}
            continue
        target = conversions[kind, text.rstrip("? ")][1] if text.rstrip("? ") else "?"
        if kind == "occupation" and target == OMIT:
            del o[field]
        elif kind == "occupation" and STATUS in target:  # "kovář; status: domkář"
            value = o.pop(field)
            for piece in convert(kind, text, conversions).split(";"):
                is_status = piece.strip().startswith(f"{STATUS}:")
                piece = piece.split(":", 1)[-1].strip()
                piece += "?" * (text.endswith("?") and not piece.endswith("?"))
                if piece:
                    o["social_status" if is_status else field] = {"orig": value, "norm": piece}
        elif kind == "occupation" and target == UNKNOWN and text.rstrip("? "):
            o[field] = {"orig": text, "norm": None}
        else:
            o[field] = {"orig": convert(kind, text, conversions, 0),
                        "norm": convert(kind, text, conversions)}


def build(readings, book, conversions):
    scans, records, assigned_sections = [], [], set()
    sections = book.pop("fill_place", None) or []
    for i, section in enumerate(sections):
        if not {"from", "to", "place"} <= set(section):
            fail("book.json: fill_place expects items {from, to, place}")
    for scan, data in readings:
        scans.append({"id": scan, **data["scan"], "pages": data["pages"],
                      **({"reason": data["reason"]} if "reason" in data else {})})
        for order, rec in enumerate(data["records"], 1):
            number = rec.pop("id")
            convert_record(rec, conversions)
            for role in [r for r, h in rec.items() if h in ({}, []) and r != "child"]:
                del rec[role]
            if "place" not in rec:
                here = natural_key(scan)
                for i, section in enumerate(sections):
                    if natural_key(section["from"]) <= here <= natural_key(section["to"]):
                        rec["place"] = {"orig": None, "norm": section["place"]}
                        assigned_sections.add(i)
            rec = {"id": f"{scan}-{number}", "scan": scan, "type": rec.pop("type"), "order": order,
                   **rec}
            if "siblings" in rec.get("multiple_birth", {}):
                rec["multiple_birth"]["siblings"] = [s if "-" in s else f"{scan}-{s}"
                                                     for s in rec["multiple_birth"]["siblings"]]
            fill_derived(rec)
            records.append(rec)
    unused = [f"book.json: fill_place {sections[i]['from']}–{sections[i]['to']} filled nothing"
              for i in range(len(sections)) if i not in assigned_sections]
    book = {k: v for k, v in book.items() if v is not None}
    return {"format": "register-data/1", "book": book, "scans": scans,
            "records": records}, unused


# --- checking the whole book -----------------------------------------------

def check_scans(scans):
    warnings, places_of = [], defaultdict(list)
    for s in scans:
        if s.get("image_number") is not None:
            places_of[s["image_number"]].append(s)
    for image_number, same in sorted(places_of.items()):
        folios = [tuple(x.get("folio") for x in s["pages"]) for s in same]
        if len(set(folios)) < len(folios):
            warnings.append(f"image {image_number} is here more than once: "
                            + ", ".join(s["id"] for s in same))
    numbers = sorted(places_of)
    intervals = [str(a + 1) if b - a == 2 else f"{a + 1}–{b - 1}"
                 for a, b in zip(numbers, numbers[1:]) if b - a > 1]
    if intervals:
        warnings.append("images missing in the sequence: " + ", ".join(intervals))
    return warnings


def undecided_pairs(data, conversions, from_index):
    """Similar but differently converted surnames and places that are still undecided."""
    added = {"surname": Counter(), "place": Counter()}
    for rec in data["records"]:
        for o, field, kind, _ in texts(rec):
            if kind in added and o[field]["norm"]:
                added[kind][o[field]["norm"]] += 1
    warnings = []
    for kind, counts in added.items():
        existing = {modern for (d, _), (_, modern) in from_index.items() if d == kind}
        groups = defaultdict(set)
        for p in {*counts, *existing}:
            if "?" not in p:
                groups[rough_key(p)].add(p)
        for a in sorted(p for p in counts if "?" not in p):
            for b in sorted(groups[rough_key(a)]):
                pair = " / ".join(sorted((a, b)))
                if (a == b or (b in counts and b < a) or (a in existing and b in existing)
                    or conversions.get((PAIR, pair), ("", ""))[1] == DIFFERENT):
                    continue
                how_many = f"{counts[b]}×" if b in counts else "in the index"
                warnings.append(
                    f"similar pair ({kind}): {a} ({counts[a]}×) and {b} ({how_many}); "
                    f"unify them, or add the line '{PAIR};{pair};;{DIFFERENT};' to the conversions")
    return warnings


def check_names(data):
    names, warnings, unknown = GivenNames(), [], defaultdict(list)
    for rec in data["records"]:
        for label, o, sex in people(rec):
            name = (o.get("given_name") or {}).get("norm") or "?"
            words = [] if "?" in name else name.split()
            for word in words:
                if not names.get(word):
                    unknown[word].append(rec["id"])
            known_name = names.get(words[0]) if words else None
            if known_name and sex and known_name[1] != sex:
                warnings.append(f"{rec['id']}: {label} = {name}: the sex does not fit")
    return warnings + [f"given name not in the table: {s} ({', '.join(m[:5])})"
                       for s, m in unknown.items()]


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("readings", nargs="+", help="readers' files or folders")
    p.add_argument("--prepare-conversions", type=Path, metavar="CSV",
                   help="only list the written forms to convert")
    p.add_argument("--conversions", type=Path, metavar="CSV", help="filled-in conversions")
    p.add_argument("--book", type=Path, help="book details (book.json)")
    p.add_argument("--index", type=Path, metavar="XLSX",
                   help="index in progress: take over its forms of surnames and places")
    p.add_argument("--dictionary", type=Path, metavar="JSON",
                   help="parish dictionary: pre-fills conversions, watches the notes")
    p.add_argument("--save-dictionary", action="store_true",
                   help="add new certain conversions to the dictionary afterwards")
    p.add_argument("-o", "--output", type=Path, help="main JSON of the book")
    a = p.parse_args()

    readings = load_readings(json_files(a.readings))
    forms = written_forms(readings)
    from_index = {}
    if a.index:
        from build_xlsx import forms_from_index
        from_index = forms_from_index(a.index)
    dictionary, distinct = None, {}
    if a.save_dictionary and not a.dictionary:
        fail("--save-dictionary needs --dictionary")
    if a.dictionary:
        dictionary = load_dictionary(a.dictionary)
        known, distinct = dictionary_conversions(dictionary)
        from_index = {**known, **from_index}
    if a.prepare_conversions:
        prepare_conversions(readings, forms, a.prepare_conversions, from_index)
        return
    if not (a.conversions and a.book and a.output):
        fail("missing --conversions, --book or -o (or use --prepare-conversions)")
    conversions = {**distinct, **load_conversions(a.conversions)}
    missing = [f"{written} ({kind})" for kind, written in forms
               if not conversions.get((kind, written), ("", ""))[1]]
    if missing:
        fail(f"the conversions lack values for {len(missing)} forms: "
             + ", ".join(missing[:20]) + "; fill them in (--prepare-conversions adds new ones)")
    book, error = load_json(a.book)
    if error or not isinstance(book, dict):
        fail(f"{a.book}: {error or 'must be an object'}")

    remarks = [f"{scan}: {t}" for scan, d in readings for t in d.get("remarks", [])]
    literal = {f"{scan}-{rec['id']}": copy.deepcopy(rec) for scan, d in readings
               for rec in d["records"]}
    data, to_check = build(readings, book, conversions)
    if dictionary:
        to_check += assign_people(data, dictionary, literal)
    errors = check_format(data, "register-data/1")
    if errors:
        fail("the result does not match the format:\n  " + "\n  ".join(errors[:20]))
    names = GivenNames()
    to_check += (check_scans(data["scans"])
                 + check_sequence([(rec["id"], rec) for rec in data["records"]])
                 + check_multiples(data) + check_names(data)
                 + undecided_pairs(data, conversions, from_index))
    for rec_type, rows in rows_by_type(data).items():
        to_check += [t for t in check_rows(rows, rec_type, names)[0]
                     if "the sex does not fit" not in t]
    if dictionary:
        to_check += unlisted_notes(data, dictionary) + unlisted_places(data, dictionary)
        added, conflicts = extend_dictionary(dictionary, conversions, forms, names)
        to_check += conflicts
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8", newline="\n")
    print(f"Scans: {len(data['scans'])}, records: {len(data['records'])}, "
          f"uncertain fields: {sum(len(uncertain_fields(rec)) for rec in data['records'])}")
    empty = [f"{s['id']} ({s['reason']})" for s in data["scans"] if "reason" in s]
    if empty:
        print("Without records: " + ", ".join(empty))
    print_list("Crossed-out, duplicate and illegible entries",
               [f"{rec['id']}: {rec['entry_state']['kind']}, {rec['entry_state']['reason']}"
                for rec in data["records"] if "entry_state" in rec])
    multiples = [rec for rec in data["records"] if "multiple_birth" in rec]
    if multiples:
        print("Multiple births: " + ", ".join(dict.fromkeys(
            " + ".join(sorted([rec["id"], *rec["multiple_birth"].get("siblings", [])],
                              key=natural_key))
            for rec in multiples)))
    print_list("Readers' remarks", remarks)
    print_list("To check", list(dict.fromkeys(to_check)))
    distinct = {written for (kind, written), (_, modern) in conversions.items()
                if kind == PAIR and modern == DIFFERENT}
    suspicious_list = suspicious_surnames(data["records"], distinct)
    print_list("Possibly misread letter, compare with the image"
               + (" (first 60)" if suspicious_list[60:] else ""), suspicious_list[:60])
    print_list("Possible duplicate entries", duplicate_records(data["records"]))
    suggestions = unverified(a.conversions) & set(forms)
    if suggestions:
        print(f"Conversions marked '{SUGGESTED}' that nobody has checked yet: {len(suggestions)}")
    print(f"Written: {a.output}")
    if a.save_dictionary:
        a.dictionary.write_text(json.dumps(dictionary, ensure_ascii=False, indent=1) + "\n",
                                encoding="utf-8", newline="\n")
        print(f"Written: {a.dictionary} (new forms: {added})")


if __name__ == "__main__":
    main()
