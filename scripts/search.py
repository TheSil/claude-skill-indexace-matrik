#!/usr/bin/env python3
"""Search the whole book: similar surnames, suspicious readings, duplicate entries. Changes nothing.

  python search.py data.json Nowak Nowack
  python search.py readings --uncertain 0040,0041   similar surnames for every uncertain one
  python search.py readings --suspicious
  python search.py data.json --duplicates
  python search.py dictionary.json Oskolio Fegetin

The input is the main JSON, a folder of readings (then literal spellings are compared), or
a dictionary: there it finds similar places and surnames and shows nothing else.
"""
import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
from register import (record_date, rough_key, key, fail, differs_by_letter, load_json,
                      people_paths, natural_key, json_files, utf8, print_list)

DICTIONARY = "register-dictionary/1"
RARE, COMMON = 2, 5  # how many times the surname occurs in the book


def load_records(path):
    """Records from the main JSON, or from a folder of readings with ids like "0012-3"."""
    records = []
    for file in json_files([path]):
        data, error = load_json(file)
        if error or not isinstance(data, dict) or "records" not in data:
            fail(f"{file}: {error or 'not a reading or main JSON'}")
        readings = data.get("format") == "register-reading/1"
        for rec in data["records"]:
            records.append({**rec, "id": f"{file.stem}-{rec['id']}"} if readings else rec)
    return records


def text(o, field):
    """Today's form; in a reading the literal text, orig for values not converted yet."""
    v = o.get(field)
    return ((v.get("norm") or v.get("orig")) if isinstance(v, dict) else v) or ""


def occurrences(records):
    """{surname: [occurrence]}; filled-in surnames (orig null) do not count."""
    grouped = defaultdict(list)
    for rec in records:
        place = text(rec, "place")
        for path, label, o, _ in people_paths(rec):
            for field in ("surname", "maiden_surname"):
                v = o.get(field)
                if v and not (isinstance(v, dict) and v["orig"] is None):
                    grouped[text(o, field).rstrip("?")].append({
                        "id": rec["id"], "field": f"{path}.{field}", "description": label,
                        "written": v["orig"] if isinstance(v, dict) else v,
                        "given_name": text(o, "given_name"), "place": text(o, "place") or place})
    grouped.pop("", None)
    return grouped


def suspicious_surnames(records, distinct=()):
    """A rare surname differs from a common one by a letter and shares a place or a given name.

    The most frequent kind of confident mistake. distinct = decided pairs "A / B".
    """
    grouped = {p: v for p, v in occurrences(records).items() if "?" not in p}
    common = [p for p, v in grouped.items() if len(v) >= COMMON]
    findings = []
    for a, rare in grouped.items():
        if len(rare) > RARE or len(a) < 4:
            continue
        for b in common:
            if abs(len(a) - len(b)) > 1 or " / ".join(sorted((a, b))) in distinct:
                continue
            first = key(a)[1:] == key(b)[1:]  # D/V, H/K, S/L are confused most often
            if not (first or differs_by_letter(a, b)):
                continue
            places = {v["place"] for v in grouped[b]} - {""}
            names = {v["given_name"] for v in grouped[b]} - {"", "?"}
            for v in rare:
                if "?" in v["written"]:
                    continue  # this one is known already
                hit = [s for s, x in ((f"place {v['place']}", v["place"] in places),
                                      (f"{v['given_name']} is there too",
                                       v["given_name"] in names)) if x]
                if hit:
                    weight = 2 * len(hit) + 2 * first + min(len(grouped[b]), 30) / 10
                    findings.append((weight, v, a, b, len(grouped[b]), hit))
    best = {}
    for n in sorted(findings, key=lambda n: -n[0]):
        best.setdefault((n[1]["id"], n[1]["field"]), n)
    return [f"{v['id']} {v['field']}: {v['written']}, should it be {b} ({how_many}×)? "
            f"{', '.join(hit)}"
            for _, v, a, b, how_many, hit in best.values()]


def duplicate_records(records):
    """Same type, date and main person in two places of the book; skips those already resolved."""
    grouped = defaultdict(list)
    for rec in records:
        date = record_date(rec) or "?"
        main_person = [rec[r] for r in ("child", "father", "groom", "bride", "deceased")
                       if r in rec]
        who = tuple(rough_key(text(o, p)) for o in main_person for p in ("given_name", "surname"))
        if "?" not in date and "?" not in "".join(who) and sum(map(bool, who)) > 1:
            grouped[rec["type"], date, who].append(rec)
    return [", ".join(rec["id"] for rec in same) + f": {same[0]['type']} {date}, {' '.join(who)}"
            for (_, date, who), same in grouped.items()
            if len(same) > 1
            and not any("entry_state" in rec or "multiple_birth" in rec for rec in same)]


def print_similar(records, wanted):
    """Surnames that may be the same one, with places and given names."""
    grouped = occurrences(records)
    for name in wanted:
        h = rough_key(name)
        without_first = key(name)[1:]
        matches = [(p, v) for p, v in grouped.items()
                   if any(rough_key(x) == h or differs_by_letter(x, name)
                          or key(x)[1:] == without_first
                          for x in {p, *(w["written"] for w in v)})]
        print(f"{name}: similar surnames: {len(matches)}")
        for p, v in sorted(matches, key=lambda x: -len(x[1])):
            def top(field, maximum):
                return ", ".join(f"{t} {n}×" for t, n in
                                 Counter(w[field] for w in v if w[field]).most_common(maximum))
            record_ids = sorted({w["id"] for w in v}, key=natural_key)
            print(f"  {p} {len(v)}× | written: {top('written', 6)} | places: {top('place', 4)} | "
                  f"names: {top('given_name', 5)} | "
                  f"{', '.join(record_ids[:6])}{' …' if record_ids[6:] else ''}")


def similar_to_uncertain(records, scans):
    """For every uncertain surname a line with the most frequent similar certain ones."""
    grouped = {p: v for p, v in occurrences(records).items() if "?" not in p}
    for rec in records:
        if rec["id"].rpartition("-")[0] not in scans:
            continue
        for path, _, o, _ in people_paths(rec):
            for field in ("surname", "maiden_surname"):
                written = text(o, field)
                if "?" not in written:
                    continue
                full = f"{path}.{field}"
                spelled = {t for t in (written.replace("?", ""), *(
                    j["reading"].replace("?", "") for j in rec.get("other_readings", [])
                    if j["field"] == full)) if len(t) > 1}
                matches = []
                for p, v in grouped.items():
                    v = [w for w in v if w["id"] != rec["id"] and "?" not in w["written"]]
                    if v and any(rough_key(p) == rough_key(t) or differs_by_letter(p, t)
                                 or key(p)[1:] == key(t)[1:] for t in spelled):
                        matches.append((len(v), p, v))
                listed = []
                for n, p, v in sorted(matches, key=lambda s: (-s[0], s[1]))[:5]:
                    places = [place for place, _ in
                              Counter(w["place"] for w in v if w["place"]).most_common(2)]
                    listed.append(f"{p} {n}× ({', '.join([*places, v[0]['id']])})")
                print(f"{rec['id']} {full} {written}: {'; '.join(listed) or 'nothing similar'}")


def search_dictionary(data, wanted):
    """Similar places and spellings of surnames from the dictionary."""
    for word in wanted:
        def fits(x):
            return rough_key(x) == rough_key(word) or differs_by_letter(x, word)
        locations = [f"{m['name']} ({m.get('relationship', 'relationship not given')})"
                     for m in data.get("places", [])
                     if any(map(fits, [m["name"], *m.get("spellings", [])]))]
        locations += [f"{p['written']} → {p['norm']}" for p in data.get("forms", [])
                      if p["kind"] == "place" and fits(p["written"]) and not locations]
        surname = [f"{p['written']} → {p['norm']}" for p in data.get("forms", [])
                   if p["kind"] == "surname" and fits(p["written"])]
        print(f"{word}: places: {', '.join(locations) or 'none'} | "
              f"surnames: {', '.join(surname[:8]) or 'none'}")


def main():
    utf8()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", type=Path, help="data.json, folder of readings, or dictionary.json")
    p.add_argument("surname", nargs="*", help="surnames to find similar ones for")
    p.add_argument("--suspicious", action="store_true", help="possibly misread letters")
    p.add_argument("--uncertain", metavar="SCANS",
                   help="similar surnames for the uncertain ones on these scans")
    p.add_argument("--duplicates", action="store_true", help="the same entry in two places")
    a = p.parse_args()
    if not (a.surname or a.suspicious or a.duplicates or a.uncertain):
        fail("give a surname, --uncertain, --suspicious or --duplicates")
    if a.input.is_file() and (data := load_json(a.input)[0] or {}).get("format") == DICTIONARY:
        search_dictionary(data, a.surname)
        return
    records = load_records(a.input)
    print_similar(records, a.surname)
    if a.uncertain:
        similar_to_uncertain(records, {s.strip() for s in a.uncertain.split(",")})
    if a.suspicious:
        print_list("Compare with the image", suspicious_surnames(records) or ["none"])
    if a.duplicates:
        print_list("Possible duplicate entries", duplicate_records(records) or ["none"])


if __name__ == "__main__":
    main()
