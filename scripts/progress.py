#!/usr/bin/env python3
"""Track the work on a book, hand out scans to readers and feed the live dashboard.html.

  python progress.py create --scans FOLDER --readers 4 --open
                                                     creates progress.json and the dashboard
  python progress.py create --scans FOLDER --readers 4 --no-dashboard
  python progress.py configure --readers 6 --dashboard on   changes what was chosen at the start
  python progress.py watch                           keeps the dashboard fresh (run in background)
  python progress.py batch 0001-0072 --chunk 4 --second 0003,0011 --note "písař 1"
                                                     splits scans into chunks for several readers
  python progress.py close                           ends finished chunks, lists unread scans
  python progress.py assign "Čtenář 1" 0001-0004     records a chunk and its brief in briefs/
  python progress.py assign "Čtenář 7" 0025-0028 --after "Čtenář 3" --message "co stojí za zmínku"
                                                     ends the chunk of Čtenář 3 and assigns another
  python progress.py assign "Čtenář 5" 0001-0012 --task second
  python progress.py message "Čtenář 1" "úsek hotový" --done
  python progress.py phase conversion
  python progress.py                                 just refreshes the dashboard and prints status

Run it in the book's folder. The state of scans follows from the readings, nobody writes it by hand.
Names, notes and messages are shown to the user, so write them in Czech. Do not edit dashboard.html,
it is a part of the skill and takes its data from the dashboard/ folder.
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

sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
from register import (DATE_FIELDS, ENTRY_STATES, FIELD_LABELS, MARITAL_STATUS, RELATIONSHIPS,
                      STATUS, key, fail, load_json, uncertain_fields, people_paths,
                      other_readings_text, utf8)

SKILL = Path(__file__).resolve().parent.parent
PHASES = {"preparation": "Příprava", "reading": "Čtení", "check": "Kontrola čtení",
          "conversion": "Normalizace jmen", "assembly": "Spojení přepisů",
          "revisit": "Dořešení otazníků", "sample": "Namátková kontrola",
          "outputs": "Excel a zpráva", "done": "Hotovo"}
UNIT = "záznamů"
INTRO = {"reading": "Přepiš přidělené skeny do JSON.",
         "second": "Ověř hotová čtení. Četl je někdo jiný, proto čti znovu z obrazu, záznam po "
         "záznamu, a teprve pak porovnej. Postup je v oddílu „Ověření cizího čtení“.",
         "uncertain": "Vrať se k nejistým místům v hotových čteních. Postup je v oddílu "
         "„Dořešení otazníků“."}
TASKS = {"reading": "první čtení", "second": "druhé čtení", "uncertain": "otazníky"}
TASK_PHASE = {"reading": "reading", "second": "check", "uncertain": "revisit"}
BROWSER_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
PROGRESS, DASHBOARD_DATA = Path("progress.json"), Path("dashboard")
# how many records, or uncertain fields, one reader can handle
CHUNK_SIZE = {"second": 100, "uncertain": 50}
CONVERSION_CACHE = [0, {}]  # modification time of conversions.csv and today's forms from it
# a longer gap between finished scans is a break and does not count towards the pace
BREAK = 30 * 60
# calls of prepare_scan.py closer than this belong to one step of a reader (seconds)
STEP_GAP = 10
STALE = 20 * 60  # a reader without a trace for this long is no longer shown as reading
FILE_CACHE = {}  # {file: (time and size, content)} of the files below, for a running watch


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def iso_time(seconds):
    return datetime.datetime.fromtimestamp(seconds).isoformat(timespec="seconds")


def seconds(iso):
    return datetime.datetime.fromisoformat(iso).timestamp()


def write_file(path, text):
    """In one go, so that neither the page nor another process reads half a file."""
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    for attempt in range(20):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:  # Windows: the browser has the file open right now
            time.sleep(0.05 * (attempt + 1))
    temporary.unlink()
    fail(f"cannot overwrite {path}, another program has it open")


def load_progress():
    if not PROGRESS.is_file():
        fail("no progress.json here; run the script in the book's folder, the first time with "
             "'create'")
    data, error = load_json(PROGRESS)
    for _ in range(20):  # Windows: another process is replacing the file right now
        if not error or not PROGRESS.is_file():
            break
        time.sleep(0.05)
        data, error = load_json(PROGRESS)
    if error:
        fail(f"{PROGRESS}: {error}")
    return data


def set_phase(p, phase):
    """Change the phase and log its start; the dashboard counts from it how long each one took."""
    if phase != p["phase"] or not p.get("phase_log"):
        p.setdefault("phase_log", []).append([phase, now()])
    p["phase"] = phase
    p.pop("ended", None)
    if phase == "done":
        p["ended"] = now()


def save_progress(p):
    write_file(PROGRESS, json.dumps(p, ensure_ascii=False, indent=1) + "\n")


# --- a record for the dashboard --------------------------------------------

def today_forms():
    """(modification time, {(kind, written): today's form}) from the decided conversions."""
    file = Path("conversions.csv")
    try:
        changed_at = file.stat().st_mtime
        if changed_at != CONVERSION_CACHE[0]:
            from build_json import load_conversions, unverified
            suggestions = unverified(file)
            CONVERSION_CACHE[:] = changed_at, {k: m for k, (_, m) in load_conversions(file).items()
                                               if m and k not in suggestions}
    except (OSError, ValueError, KeyError, csv.Error, SystemExit):
        pass  # no such file, or it is being written: keep what was loaded last
    return CONVERSION_CACHE


def today_form(forms, kind, text):
    """Today's form of a written text; empty until all of it is decided."""
    words = (text or "").rstrip("? ")
    parts = [forms.get((kind, s), "") for s in (words.split() if kind == "given_name" else [words])]
    if not parts or not all(parts) or parts[0] in ("-", "?"):
        return ""
    new_text = " ".join(parts).replace(f"{STATUS}: ", "").replace(";", ",")
    return new_text.rstrip("? ") + "?" * ("?" in text or new_text.endswith("?"))


def differing(written, today):
    """Today's form if it differs from the written one; the page then shows it as the main text."""
    return "" if today == (written or "") else today


def with_today(label, written, today):
    """A detail of a person: a text, or its parts when today's form differs."""
    if differing(written, today):
        return {"label": label, "written": written, "today": today}
    return f"{label} {written}".strip()


def for_dashboard(rec, forms=None):
    """A record of a reading as generic lines; the page knows nothing about register fields."""
    forms = forms or {}

    def today(o, written):
        name = [today_form(forms, field, o.get(field)) for field in ("given_name", "surname")
                if o.get(field)]
        return differing(written, " ".join(name)) if all(name) else ""

    def marital_status_label(o):
        status = o.get("marital_status", "")
        return status and MARITAL_STATUS.get(status.rstrip("?"), "") + "?" * ("?" in status) or None

    def details(o):
        for label, value, *kind in (
                ("alias", o.get("alias")), ("rozená", o.get("maiden_surname"), "surname"),
                ("", o.get("age", {}).get("written")),
                ("", marital_status_label(o)),
                ("", o.get("occupation"), "occupation"),
                ("", o.get("place"), "place"), ("č.", o.get("house_number")),
                ("†", "" if o.get("died") else None),
                ("nemanželské", "" if o.get("legitimate") is False else None)):
            if value is not None:
                yield with_today(label, value, today_form(forms, kind[0], value) if kind else "")

    people = []
    for path, label, o, _ in people_paths(rec):
        name = " ".join(filter(None, (o.get("given_name"), o.get("surname"))))
        if "wife_of_previous" in o:
            label += " (manželka předchozího)"
        if name or list(details(o)):
            people.append({"path": path, "role": label, "name": name, "details": list(details(o)),
                           "level": path.count("relatives"), "today": today(o, name)})
    extra = [[label, str(rec[field])] for field, label in (
        ("birth_date", "narození"), ("baptism_date", "křest"), ("death_date", "úmrtí"),
        ("burial_date", "pohřeb"), ("cause_of_death", "příčina"))
             if field in rec]
    extra += [["přípisek", p["written"]] for p in rec.get("annotations", [])]
    extra += [["poznámka", p] for p in rec.get("notes", [])]
    rec_type = {"birth": "narození", "marriage": "sňatek", "death": "úmrtí"}[rec["type"]]
    location = " ".join(filter(None,
                               (rec.get("place"), f"č. {rec['house_number']}"
                                if "house_number" in rec
                                else "")))
    return {"id": str(rec["id"]), "heading": rec_type, "place": location,
            "placeToday": differing(rec.get("place"),
                                    today_form(forms, "place", rec.get("place"))),
            "date": next((rec[p] for p in DATE_FIELDS[rec["type"]][0] if p in rec), ""),
            "people": people, "extra": extra,
            "other": other_readings_text(rec),
            "status": ENTRY_STATES[rec["entry_state"]["kind"]] if "entry_state" in rec else "",
            "uncertain": len(uncertain_fields(rec)),
            "crop": [{k: v[k] for k in ("x0", "y0", "x1", "y1")}
                     for v in rec.get("crop", []) if "scan" not in v]}


def cached(file, parse):
    """Content of a file, parsed again only when it changes; None if it is not there."""
    try:
        s = file.stat()
        if FILE_CACHE.get(file, (None,))[0] != (s.st_mtime_ns, s.st_size):
            with open(file, encoding="utf-8-sig", newline="") as f:
                FILE_CACHE[file] = (s.st_mtime_ns, s.st_size), parse(f)
        return FILE_CACHE[file][1]
    except (OSError, ValueError, csv.Error):
        return None


def load_corrections(p):
    """{scan: its rows of corrections.csv}, in the order they were made."""
    def parse(f):
        grouped = {}
        for r in csv.DictReader(f, delimiter=";"):
            grouped.setdefault((r.get("record") or "").rpartition("-")[0], []).append(r)
        return grouped
    return cached(Path(p["readings"]).parent / "corrections.csv", parse) or {}


def corrected_field(path):
    """(label of the field, its codes in words); names have no label, they are the usual case."""
    field = "age" if ".age" in path else re.sub(r"\[\d+\]$", "", path.rpartition(".")[2])
    label = {"cause_of_death": "příčina", "folio": "folio", "alias": "alias",
             "relationship": "příbuzenství", "died": "zemřelý", "legitimate": "manželské",
             "notes": "poznámka", "sex": "pohlaví",
             "birth_date": "narození", "baptism_date": "křest", "death_date": "úmrtí",
             "burial_date": "pohřeb"}.get(field) or FIELD_LABELS.get(field) or (
                 "datum" if field.endswith("date") else "")
    names = MARITAL_STATUS | {k: v[0] for k, v in RELATIONSHIPS.items()} if field in (
        "marital_status", "relationship") else {"m": "muž", "f": "žena"} if field == "sex" else {}
    return label, names


def corrections_for_dashboard(rows):
    """What a check changed; n is the order in the scan, the page plays only the new ones."""
    result = []
    for n, r in enumerate(rows):
        if None in (r.get("field"), r.get("now")) or r["was"] == r["now"]:
            continue
        label, names = corrected_field(r["field"])

        def text(value):
            word = value.rstrip("?")
            value = names.get(word, word) + value[len(word):]
            return {"True": "ano", "False": "ne"}.get(value, "údaj" if value[:1] in "[{" and value
                                                      else value)

        result.append({"n": n, "record": r["record"].rpartition("-")[2],
                       "person": re.sub(r"\.?\bage$", "", r["field"].rpartition(".")[0]),
                       "label": label, "old": text(r["was"]), "new": text(r["now"]),
                       "why": r.get("reason") or ""})
    return result


def analyze(data):
    """How much there is on the scan, how much is recorded and whether the scan is finished."""
    count, recorded = sum(s["count"] for s in data["pages"]), len(data["records"])
    done = recorded >= count and bool(recorded or data.get("reason"))
    return {"done": done, "share": recorded / count if count else 0, "recorded": recorded,
            "text": f"{count} {UNIT}" if done else f"{recorded} z {count} {UNIT}"}
# --- end of the record for the dashboard -----------------------------------


# --- dashboard -------------------------------------------------------------

def image_url(p, s):
    """Address of the scan for the browser; converts PDF and TIFF to JPEG."""
    source = Path(p["scans_folder"]) / s["file"]
    if source.suffix.lower() not in BROWSER_TYPES:
        from prepare_scan import pages
        target = DASHBOARD_DATA / "images" / f"{s['id']}.jpg"
        if not target.exists() and source.is_file():
            target.parent.mkdir(exist_ok=True)
            for _, img in pages(source, [s.get("pdf_page", 1)]):
                img.thumbnail((4000, 4000))
                img.save(target, quality=80)
                break
        source = target
    source = source.resolve()
    try:
        relative = os.path.relpath(source, Path.cwd()).replace("\\", "/")
        from urllib.parse import quote
        return quote(relative)
    except ValueError:  # another drive
        return source.as_uri()


def process_reading(p, s, cache, conversions=(0, {}), corrections=()):
    """Load a reading only if something about it changed; return whether there was news."""
    file = Path(p["readings"]) / f"{s['id']}.json"
    if not file.is_file():
        return cache.pop(s["id"], None) is not None
    changed_at = file.stat().st_mtime
    last_seen = cache.get(s["id"], {})
    if (last_seen.get("mtime") == changed_at and last_seen.get("conversions") == conversions[0]
            and last_seen.get("corrections") == len(corrections)):
        return False
    data, error = load_json(file)
    try:
        records = [for_dashboard(rec, conversions[1]) for rec in data["records"]]
        state = analyze(data)
        content = {"id": s["id"], "pages": [[x["page"], x.get("folio", ""), x["count"]]
                                            for x in data["pages"]],
                   "reason": data.get("reason", ""), "remarks": data.get("remarks", []),
                   "records": records, "changes": corrections_for_dashboard(corrections),
                   "corrections": len(corrections)}
    except (KeyError, TypeError, AttributeError, IndexError):
        return False  # the reader is writing, or the file is malformed; the check reports that
    if p.get("dashboard", True):
        write_file(DASHBOARD_DATA / f"{s['id']}.js",
                   f"SCAN({json.dumps(content, ensure_ascii=False)})\n".replace("</", "<\\/"))
    cache[s["id"]] = {
        "mtime": changed_at, "conversions": conversions[0], "corrections": len(corrections),
        **state,
        "uncertain": sum(rec["uncertain"] for rec in records),
        "folio": "–".join(dict.fromkeys(x[1] for x in content["pages"] if x[1])),
        # a later correction must not move the completion time, the pace is counted from it
        "completed_at": last_seen.get("completed_at") or (changed_at if state["done"] else None)}
    return True


def load_activity(who):
    """What a reader has cut out so far; prepare_scan.py notes it, nobody reports it."""
    def parse(f):
        calls = []
        for line in f:
            try:
                calls.append(json.loads(line))
            except ValueError:
                pass  # just being written
        return calls
    return cached(DASHBOARD_DATA / "activity" / f"{reader_folder(who)}.jsonl", parse) or []


def chunk_activity(u, ids):
    """(steps, scans read again) of a chunk. The last step is what the reader has open now.

    In one step a reader checks one scan and reads the next one for the first time. The page shows
    them in this order: [{"scan", "kind", "areas", "at"}].
    """
    since = seconds(u["assigned_at"])
    until = seconds(u["finished"]) if u["finished"] else None
    calls = [c for c in load_activity(u["who"])
             if not c.get("cleaned") and c["ended"] >= since
             and (until is None or c["started"] <= until)]
    again = {ids.get((s["file"], s["page"])) for c in calls for s in c["scans"]
             if s["kind"] == "second"}
    first = len(calls) - 1
    while first > 0 and calls[first]["started"] - calls[first - 1]["ended"] <= STEP_GAP:
        first -= 1
    step = {}
    if calls and time.time() - calls[-1]["ended"] < STALE:
        for c in calls[first:]:
            for s in c["scans"]:
                id_ = ids.get((s["file"], s["page"]))
                if id_:
                    item = step.setdefault((id_, s["kind"]), {
                        "scan": id_, "kind": s["kind"], "at": c["started"], "areas": []})
                    item["areas"] += [x for x in s["areas"] if x not in item["areas"]]
    return list(step.values()), again


def estimate(cache, total, started):
    """Seconds to the end of reading by the last 40 scans; None until there is enough to go on."""
    times = sorted(m["completed_at"] for m in cache.values() if m["completed_at"])
    remaining = total - len(times)
    if remaining <= 0 or len(times) < 3:
        return None
    times = [started, *times] if 0 < started < times[0] else times
    intervals = [b - a for a, b in zip(times, times[1:])][-40:]
    ceiling = max(BREAK, 4 * statistics.median(intervals))
    active_time = sum(min(m, ceiling) for m in intervals)
    return round(active_time / len(intervals) * remaining) if active_time > 60 else None


def modified(path):
    """When the file changed; 0 if a reader has deleted or is replacing it right now."""
    try:
        return path.stat().st_mtime
    except OSError:
        return 0


def chunk_state(p, u):
    """(when the reader started, when it finished, silent) of a chunk.

    The coordinator logs the end, or the reader cleans up the crops. What the reader leaves in the
    folder, or whether the folder stays, does not matter. A silent reader has left no trace for
    a long time: it either ended without cleaning up, or it is no longer running.
    """
    folder = Path("crops") / reader_folder(u["who"])
    since = seconds(u["assigned_at"])
    calls = [c for c in load_activity(u["who"]) if c["ended"] >= since]
    readings = [Path(p["readings"]) / f"{i}.json" for i in u["scans"]
                ] if u["task"] == "reading" else []
    # in a batch a chunk waits for a free reader; a started one has a crops folder or a reading
    started = iso_time(calls[0]["started"]) if calls else u["assigned_at"] if (
        u["finished"] or folder.is_dir() or any(f.is_file() for f in readings)) else None
    if u["finished"]:
        return started, u["finished"], False
    # os.walk does not mind that the reader is deleting the folder
    kept = [(modified(Path(where, name)), Path(name).suffix)
            for where, _, names in os.walk(folder) for name in names]
    if all(f.is_file() for f in readings):
        if calls and (calls[-1].get("cleaned") or not folder.is_dir()):
            return started, iso_time(calls[-1]["ended"]), False
        # crops deleted by other means; an empty folder may also wait for the first crops
        left = modified(folder)
        if not any(suffix == ".jpg" for _, suffix in kept) and since <= left < time.time() - 60:
            return started, iso_time(left), False
    traces = [c["ended"] for c in calls] + [t for t, _ in kept] + [
        modified(f) for f in readings]
    traces = [t for t in traces if t >= since]
    return started, None, bool(traces) and time.time() - max(traces) > STALE


def chunks_left(p, chunks):
    """Estimate for chunks [(started, finished)]: seconds left since the last finished one."""
    done = [(seconds(a), seconds(b)) for a, b in chunks if b]
    if not done or len(done) == len(chunks):
        return {}
    at = max(b for _, b in done)
    usual = statistics.mean(b - a for a, b in done)
    running = [at - seconds(a) for a, b in chunks if a and not b]
    # the first ones to finish are the short ones, so the time of the running ones counts as well
    usual = min(2 * usual, usual + sum(running) / len(done))
    if usual < 30:
        return {}
    # readers take the waiting chunks one by one, each as soon as it is free
    free = sorted(max(usual - t, usual / 4) for t in running)
    free += [0] * ((p.get("readers") or 1) - len(free))
    for _ in range(len(chunks) - len(done) - len(running)):
        free.sort()
        free[0] += usual
    return {"remaining": round(max(free)), "when": iso_time(at)}


def last_round(p, states, task):
    """(number, chunks) of the last round; scans returned to again start another one."""
    number, chunks, finished_scans = 0, [], set()
    for u, (started, finished, silent) in zip(p["chunks"], states):
        if u["task"] != task or silent:
            continue
        if not chunks or task == "uncertain" and finished_scans & set(u["scans"]):
            number, chunks, finished_scans = number + 1, [], set()
        chunks.append((started, finished))
        if finished:
            finished_scans |= set(u["scans"])
    return number, chunks


def work_steps(p, states, summary):
    """(times when each phase ran, what is running now with its own counter).

    The coordinator announces its own steps. What the readers do is known from their chunks, so
    two steps running at once both show, whatever was announced.
    """
    log, spans = p.get("phase_log") or [], {phase: [] for phase in PHASES if phase != "done"}
    for i, (phase, since) in enumerate(log):
        if phase != "done":
            spans[phase].append([since, log[i + 1][1] if i + 1 < len(log) else p.get("ended")])
    for u, (started, finished, silent) in zip(p["chunks"], states):
        if started and not silent:
            spans[TASK_PHASE[u["task"]]].append([started, finished or p.get("ended")])
    for phase, times in spans.items():
        merged = []
        for since, until in sorted(times, key=lambda x: x[0]):
            if merged and (merged[-1][1] is None or since <= merged[-1][1]):
                merged[-1][1] = until and merged[-1][1] and max(until, merged[-1][1])
            else:
                merged.append([since, until])
        spans[phase] = merged
    running = []
    for phase, times in spans.items():
        if not times or times[-1][1]:
            continue
        task = next((t for t, own in TASK_PHASE.items() if own == phase), None)
        step = {"phase": phase, "readers": sum(
            u["task"] == task and bool(started) and not finished and not silent
            for u, (started, finished, silent) in zip(p["chunks"], states))}
        if phase == "reading":
            step |= {"done": summary["read"], "total": summary["total"], "unit": "skenů",
                     "remaining": summary["remaining"]}
        elif phase == "conversion":
            step |= conversion_progress()
        elif task:
            number, chunks = last_round(p, states, task)
            if chunks:
                step |= {"done": sum(bool(b) for _, b in chunks), "total": len(chunks),
                         "unit": "úseků", **chunks_left(p, chunks)}
            if number > 1:
                step["round"] = number
        running.append(step)
    return spans, running


def conversion_progress():
    rows = cached(Path("conversions.csv"), lambda f: list(csv.DictReader(f, delimiter=";")))
    if not rows or "suggested" not in rows[0]:
        return {}
    return {"done": sum(not (r["suggested"] or "").strip() for r in rows), "total": len(rows),
            "unit": "podob jmen a míst"}


def last_change(p, cache):
    """What changed last in the book's folder; shows that the work is going on."""
    files = [(s.stat().st_mtime, s.name) for v in ("*.json", "*.csv", "*.xlsx")
             for s in Path().glob(v) if s.name != PROGRESS.name]
    files += [(m["mtime"], f"{p['readings']}/{i}.json") for i, m in cache.items() if m["mtime"]]
    changed_at, title = max(files, default=(0, ""))
    return [iso_time(changed_at), title] if title else None


def summarize(p, cache, verified):
    # without a start (book read before the dashboard existed) no time is shown
    started = datetime.datetime.fromisoformat(p["started"]).timestamp() if p["started"] else 0
    return {"read": sum(m["done"] for m in cache.values()), "verified": verified,
            "total": len(p["scans"]), "records": sum(m["recorded"] for m in cache.values()),
            "uncertain": sum(m["uncertain"] for m in cache.values()),
            "remaining": estimate(cache, len(p["scans"]), started)}


def refresh(p):
    """Write the page's data; return the summary. Without a dashboard only count what is done."""
    if not p.get("dashboard", True):
        cache = {}
        for s in p["scans"]:
            process_reading(p, s, cache)
        return summarize(p, cache, 0)
    DASHBOARD_DATA.mkdir(exist_ok=True)
    template = (SKILL / "assets" / "dashboard.html").read_text(encoding="utf-8")
    page_file = Path("dashboard.html")
    if not page_file.is_file() or page_file.read_text(encoding="utf-8") != template:
        write_file(page_file, template)
    cache_file = DASHBOARD_DATA / "cache.json"
    cache = (load_json(cache_file)[0] or {}) if cache_file.is_file() else {}
    version = Path(__file__).stat().st_mtime
    if cache.pop("version", None) != version:  # after a change of the skill prepare all scans again
        for m in cache.values():
            m["mtime"] = None
    conversions = today_forms()
    corrections = load_corrections(p)
    changed = [process_reading(p, s, cache, conversions, corrections.get(s["id"], ()))
               for s in p["scans"]]
    if any(changed) or not cache_file.is_file():
        write_file(cache_file, json.dumps({**cache, "version": version}))

    assigned, verified, chunk_states = {}, set(), [chunk_state(p, u) for u in p["chunks"]]
    chunk_ends = [finished for _, finished, _ in chunk_states]
    for u, (_, finished, silent) in zip(p["chunks"], chunk_states):
        for id_ in u["scans"]:
            if u["task"] == "reading" or not (finished or silent):
                assigned[id_] = u["who"]
            if u["task"] == "second" and finished:
                verified.add(id_)
    ids = {(s["file"], s.get("pdf_page")): s["id"] for s in p["scans"]}
    activity, checked = [], set()
    for u, finished in zip(p["chunks"], chunk_ends):
        step, again = chunk_activity({**u, "finished": finished}, ids)
        activity.append(step)
        checked |= again
    open_now = {x["scan"] for step, finished in zip(activity, chunk_ends) if not finished
                for x in step}
    scans = []
    for s in p["scans"]:
        m = cache.get(s["id"])
        state = ("verified" if s["id"] in verified else "read") if m and m["done"] else (
            "reading" if m else "assigned" if s["id"] in assigned else "waiting")
        scans.append({"id": s["id"], "status": state, "who": assigned.get(s["id"], ""),
                      "image": image_url(p, s) if state != "waiting"
                      or Path(s["file"]).suffix.lower()
                      in BROWSER_TYPES else "",
                      **({k: m[k] for k in ("share", "text", "uncertain", "folio")} if m else {}),
                      "checked": bool(m) and s["id"] in checked - open_now,
                      "changes": m["corrections"] if m else 0,
                      "v": m["mtime"] if m else 0})
    states = {s["id"]: s for s in scans}
    agents, again = [], []
    for u, (started, finished, silent), step in zip(p["chunks"], chunk_states, activity):
        done = [i for i in u["scans"] if states[i]["status"] in ("read", "verified")]
        in_progress = next((i for i in u["scans"] if states[i]["status"] == "reading"), None)
        extra = next((i for i in u["scans"] if i not in done), None)
        at_work = bool(started) and not finished and not silent
        messages = [m for m in p["messages"]
                    if m["who"] == u["who"] and m["when"] >= u["assigned_at"]]
        agents.append({
            "who": u["who"], "task": TASKS[u["task"]], "from": u["scans"][0], "to": u["scans"][-1],
            "total": len(u["scans"]), "assigned_at": u["assigned_at"], "finished": finished,
            "done": len(done) if u["task"] == "reading" else None,
            "has_started": bool(started),
            "scan": in_progress or extra if at_work and u["task"] == "reading" else None,
            "message": messages[-1]["text"] if messages else "",
            **({"silent": True} if silent else {}),
            **({"scans": u["scans"]} if step else {}),
            **({"activity": step} if step and not finished else {})})
        if agents[-1]["scan"]:
            states[agents[-1]["scan"]]["status"] = "reading"
        if at_work and u["task"] != "reading":
            again += [x["scan"] for x in step] or u["scans"]
    for i in again:  # without the activity it is not known where in the chunk the reader is
        states[i]["status"] = "reading"
    # finished scans log themselves by the time their reading was saved
    read_by = {i: u["who"] for u in p["chunks"] if u["task"] == "reading" for i in u["scans"]}
    messages = p["messages"] + [
        {"when": iso_time(m["completed_at"]), "who": read_by[i], "text": f"{i}: {m['text']}"
         + (f", nejistých {m['uncertain']}" if m["uncertain"] else "")}
        for i, m in cache.items() if i in read_by and m["completed_at"]]
    messages += [{"when": k, "who": u["who"],
                  "text": f"{TASKS[u['task']]} {u['scans'][0]}–{u['scans'][-1]} hotové"}
                 for u, k in zip(p["chunks"], chunk_ends) if k and u["task"] != "reading"]
    summary = summarize(p, cache, len(verified))
    spans, running = work_steps(p, chunk_states, summary)
    state = {"book": p["book"], "unit": UNIT, "phase": p["phase"], "phaseNames": PHASES,
             "started": p["started"], "ended": p.get("ended"), "summary": summary,
             "phaseTimes": spans, "running": running,
             "changed": last_change(p, cache), "conversions": conversions[0],
             "todayForms": len(conversions[1]),
             "scans": scans, "agents": agents,
             "messages": sorted(messages, key=lambda m: m["when"])[-60:]}
    text = json.dumps(state, ensure_ascii=False).replace("</", "<\\/")
    target = DASHBOARD_DATA / "state.js"
    # the time changes only with the content, so that the page shows when something happened
    if not target.is_file() or text not in target.read_text(encoding="utf-8"):
        write_file(target, f"STATE({text},{json.dumps(now())})\n")
    return summary


# --- commands --------------------------------------------------------------

def scan_files(folder):
    from prepare_scan import files
    for file in files([folder]):
        if file.suffix.lower() != ".pdf":
            yield {"file": file.name}
            continue
        try:
            import fitz
        except ImportError:
            fail("PDF needs PyMuPDF (pip install pymupdf)")
        with fitz.open(file) as pdf:
            for i in range(1, len(pdf) + 1):
                yield {"file": file.name, "pdf_page": i}


def create(a):
    if PROGRESS.exists():
        fail("progress.json already exists; continue with it, do not create it again")
    if not a.scans.is_dir():
        fail(f"folder of scans does not exist: {a.scans}")
    book = (load_json(a.book)[0] or {}) if a.book.is_file() else {}
    scans = [{"id": f"{i:04d}", **s} for i, s in enumerate(scan_files(a.scans), 1)]
    started, done_items = time.time(), {}
    if a.readings.is_dir():  # a book in progress: scan names follow what has been read already
        for file in sorted(a.readings.glob("*.json")):
            data = load_json(file)[0] or {}
            done_items[file.stem] = {k: v for k, v in data.get("scan", {}).items()
                                     if k in ("file", "pdf_page")}
            started = min(started, file.stat().st_mtime)
    a.readings.mkdir(parents=True, exist_ok=True)
    used = [h for h in done_items.values() if h]
    if any(h and {"id": i, **h} not in scans for i, h in done_items.items()):
        free = [s for s in scans if {k: v for k, v in s.items() if k != "id"} not in used]
        numbers = (f"{i:04d}" for i in range(1, 100000) if f"{i:04d}" not in done_items)
        scans = sorted([{"id": i, **h} for i, h in done_items.items() if h]
                       + [{**s, "id": next(numbers)} for s in free], key=lambda s: s["id"])
        print("WARNING: names of finished readings do not follow the order of files; check 'scans' "
              "in progress.json")
    p = {"book": book.get("name") or Path.cwd().name, "scans_folder": str(a.scans.resolve()),
         "readings": a.readings.as_posix(), "started": iso_time(started), "phase": "preparation",
         "dashboard": not a.no_dashboard, "readers": a.readers,
         "phase_log": [["preparation", now()]],
         "chunks": [], "messages": [], "scans": scans}
    save_progress(p)
    print(f"Created: progress.json, scans {len(scans)} ({scans[0]['id']} = {scans[0]['file']})")
    print("If the order of files is not the order of the book, edit 'scans' in progress.json "
          "before assigning anything.")
    return p


def scan_range(text, p):
    valid, result = [s["id"] for s in p["scans"]], []
    for piece in text.split(","):
        m = re.fullmatch(r"\s*(\d+)(?:\s*[-–]\s*(\d+))?\s*", piece)
        if not m:
            fail(f"range '{piece}' is not like 0001-0012")
        start, end = m[1].zfill(4), (m[2] or m[1]).zfill(4)
        selected = [i for i in valid if start <= i <= end]
        if not selected:
            fail(f"scans {piece} are not in progress.json")
        result += selected
    return result


def reader_folder(who):
    """"Čtenář 1" → "reader_1"; the name is shown to the user, the folder is not."""
    return re.sub(r"^ctenar(?=_)", "reader", re.sub(r"\W+", "_", key(who)).strip("_"))


def brief(p, u):
    """Complete text for a subagent, so that every reader gets the same."""
    scans = {s["id"]: s for s in p["scans"]}
    folder = Path.cwd()
    rows = [
        f"# {u['who']}: {TASKS[u['task']]}", "", INTRO[u["task"]], "",
        "- Skill nespouštěj, SKILL.md nečti a další agenty nespouštěj. Koordinátor je někdo jiný.",
        f"- Skripty: {SKILL / 'scripts'}", f"- Pracuj ve složce {folder}",
        f"- Skeny (jen ke čtení): {p['scans_folder']}",
        "- Pravidla knihy a písaři: book.json a výpis `check_json.py dictionary.json "
        f"--for-reader {','.join(u['scans'])}`; jinak slovník neotvírej",
        f"- Vlastní výřezy a pomocné soubory jen do crops/{reader_folder(u['who'])}/",
        f"- Čtení piš do {p['readings']}/ a ulož každý sken hned, jak ho dočteš."]
    if u.get("note"):
        rows.append(f"- K úseku: {u['note']}")
    rows += ["", "Tvoje skeny (v tomto pořadí):"]
    for i in u["scans"]:
        s = scans[i]
        rows.append(f"- {p['readings']}/{i}.json ← {s['file']}"
                    + (f", stránka PDF {s['pdf_page']}" if "pdf_page" in s else "")
                    + (f", snímek {s['image_number']}" if "image_number" in s else ""))
    return "\n".join(rows)


def chunk_content(p, scans):
    """Number of records and uncertain fields in the chunk's finished readings."""
    records = []
    for id_ in scans:
        file = Path(p["readings"]) / f"{id_}.json"
        if file.is_file():
            records += (load_json(file)[0] or {}).get("records", [])
    return len(records), sum(for_dashboard(rec)["uncertain"] for rec in records)


def add_chunk(p, who, task, scans, note):
    """Record a chunk and write its brief; return the short text for the subagent."""
    u = {"who": who, "task": task, "scans": scans, "assigned_at": now(), "finished": None}
    if note:
        u["note"] = note
    p["chunks"].append(u)
    if p["phase"] == "preparation":
        set_phase(p, "reading")
    file = brief_file(u)
    file.parent.mkdir(exist_ok=True)
    write_file(file, brief(p, u) + "\n")
    return instruction(who, file.resolve())


def brief_file(u):
    return Path("briefs") / f"{reader_folder(u['who'])}_{u['task']}_{u['scans'][0]}.md"


def instruction(who, file):
    paths = file, SKILL / "references" / "reader.md", SKILL / "references" / "format.md"
    return (f"Jsi {who}. Přečti si celé tyto soubory, všechny v jednom kroku, a řiď se jimi:\n"
            + "\n".join(f"- {c}" for c in paths))


def split_chunks(p, scans, task, per_chunk):
    """Consecutive scans to chunks: first reading by number of scans, the rest by content."""
    chunks, load = [], 0
    for id_ in scans:
        weight = 1 if task == "reading" else max(1, chunk_content(p, [id_])[task == "uncertain"])
        if not chunks or load + weight > per_chunk:
            chunks.append([])
            load = 0
        chunks[-1].append(id_)
        load += weight
    return chunks


def batch(p, a):
    """Split scans into chunks in advance, so that starting the next reader takes one step."""
    if not p.get("readers"):
        fail("the number of readers is not set: configure --readers N")
    handed_out = {i for u in p["chunks"] if not u["finished"] and u["task"] == "reading"
                  for i in u["scans"]}
    names = [u["who"] for u in p["chunks"]] + [s.stem for s in Path("briefs").glob("reader_*.md")]
    number = max((int(m[1]) for j in names if (m := re.match(r"\D+(\d+)", j))), default=0)
    chunks = []
    for task, text in (("reading", a.scan_range), ("second", a.second), ("uncertain", a.uncertain)):
        scans = scan_range(text, p) if text else []
        if task == "uncertain":  # only finished scans with a question mark
            scans = [i for i in scans if chunk_content(p, [i])[1]]
        invalid = [i for i in scans if i in handed_out
                   or (Path(p["readings"]) / f"{i}.json").is_file() == (task == "reading")]
        if invalid:
            reason = "already assigned or read" if task == "reading" else "not read yet"
            fail(f"{task}: {reason}: scans {', '.join(invalid)}")
        chunks += [(task, u) for u in split_chunks(p, scans, task, CHUNK_SIZE.get(task, a.chunk))]
    if not chunks:
        fail("give a range, --second or --uncertain; without uncertain places there is nothing to "
             "assign")
    texts = []
    for task, chunk in chunks:  # only now, so that an error leaves nothing written
        number += 1
        add_chunk(p, f"Čtenář {number}", task, chunk, a.note)
        texts.append(f"Čtenář {number}, {TASKS[task]} {chunk[0]}–{chunk[-1]}: "
                     f"{brief_file(p['chunks'][-1]).name}")
    p["messages"].append({"when": now(), "who": "Koordinátor",
                          "text": f"rozdáno úseků: {len(texts)}"})
    if p["phase"] == "reading" and not a.scan_range and all(
            (Path(p["readings"]) / f"{s['id']}.json").is_file() for s in p["scans"]):
        set_phase(p, "revisit" if a.uncertain else "check")
    print(f"Each line is one reader, at most {p['readers']} may run at once. "
          "Send them only this text with their name and file:\n")
    print(instruction("Čtenář N", Path("briefs").resolve() / "FILE") + "\n")
    print("\n".join(texts) + "\n")


def close(p):
    """End chunks that have all their readings; release unread scans for the next batch."""
    for u in p["chunks"]:
        if u["finished"]:
            continue
        missing = [i for i in u["scans"] if not (Path(p["readings"]) / f"{i}.json").is_file()]
        if missing:
            print(f"UNREAD {u['who']}: {','.join(missing)}; assign them again")
            u["scans"] = [i for i in u["scans"] if i not in missing]
        u["finished"] = chunk_state(p, u)[1] or now()
    p["chunks"] = [u for u in p["chunks"] if u["scans"]]


def assign(p, a):
    scans = scan_range(a.scan_range, p)
    if a.after:
        finish(p, a.after, a.message or "úsek hotový")
    elif a.message:
        fail("--message goes with --after")
    for u in p["chunks"]:
        overlap = [i for i in scans if i in u["scans"]]
        if overlap and u["task"] == a.task and not chunk_state(p, u)[1]:
            fail(f"{overlap[0]} is being read by {u['who']}; end their chunk first: "
                 f"message \"{u['who']}\" \"…\" --done")
        if overlap and a.task == "second" and u["task"] == "reading" and u["who"] == a.who:
            fail(f"{a.who} read {overlap[0]} the first time; the second reading belongs to someone "
                 "else")
    reading_now = {u["who"] for u in p["chunks"] if not chunk_state(p, u)[1]} - {a.who}
    if p.get("readers") and len(reading_now) >= p["readers"]:
        fail(f"at most {p['readers']} may read at once and these do: "
             f"{', '.join(sorted(reading_now))}; "
             "wait until one finishes, or ask the user and change it: configure --readers N")
    text = add_chunk(p, a.who, a.task, scans, a.note)
    p["messages"].append({"when": now(), "who": "Koordinátor",
                          "text": f"{a.who}: {TASKS[a.task]} {scans[0]}–{scans[-1]}"})
    if a.task != "reading":
        print("In the chunk: {} records, {} uncertain fields".format(*chunk_content(p, scans)))
    print("Brief for the reader, pass these lines on unchanged:\n")
    print(text + "\n")


def finish(p, who, text):
    own = [u for u in p["chunks"] if u["who"] == who and not u["finished"]]
    if not own:
        fail(f"{who} has no open chunk")
    for u in own:
        u["finished"] = now()
    p["messages"].append({"when": now(), "who": who, "text": text})


def message(p, a):
    if a.done:
        finish(p, a.who, a.text)
    else:
        p["messages"].append({"when": now(), "who": a.who, "text": a.text})


def watch(a):
    """Refresh the page until the book is done or nothing happens for three hours."""
    if not load_progress().get("dashboard", True):
        fail("the dashboard is off; turn it on: configure --dashboard on")
    print("Refreshing the dashboard; ends with the phase 'done' or after 3 quiet hours.",
          flush=True)
    idle_since, last_seen, failures = time.time(), None, 0
    while True:
        p = load_progress()
        if not p.get("dashboard", True):
            print("The dashboard is off, watching ended.")
            return
        try:
            summary, failures = refresh(p), 0
        except OSError:  # a file changed or disappeared under our hands, the next round sees it
            failures += 1
            if failures > 20:
                raise
            time.sleep(a.interval)
            continue
        state = (summary, p)
        if state != last_seen:
            idle_since, last_seen = time.time(), state
        if p["phase"] == "done" or time.time() - idle_since > 3 * 3600:
            print("Watching ended.")
            return
        time.sleep(a.interval)


def positive_int(text):
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError("must be an integer from 1")
    return int(text)


def main():
    utf8()
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = ap.add_subparsers(dest="command")
    c = commands.add_parser("create", help="create the progress file and the dashboard")
    c.add_argument("--scans", type=Path, required=True, help="folder of scans")
    c.add_argument("--readings", type=Path, default=Path("readings"))
    c.add_argument("--book", type=Path, default=Path("book.json"))
    c.add_argument("--readers", type=positive_int, help="how many readers may read at once")
    c.add_argument("--open", action="store_true", help="open the dashboard in the browser")
    c.add_argument("--no-dashboard", action="store_true",
                   help="the user does not want the dashboard")
    c = commands.add_parser("configure", help="change the number of readers or the dashboard")
    c.add_argument("--readers", type=positive_int)
    c.add_argument("--dashboard", choices=("on", "off"))
    c = commands.add_parser("batch", help="split scans into chunks in advance")
    c.add_argument("scan_range", nargs="?", help="scans for the first reading: 0001-0072")
    c.add_argument("--chunk", type=positive_int, default=4, help="scans per reader (first reading)")
    c.add_argument("--second", help="scans for the second reading: 0003,0011")
    c.add_argument("--uncertain", help="scans to return to for uncertain places")
    c.add_argument("--note", help="what applies to the whole batch (in Czech)")
    commands.add_parser("close", help="end the batch's chunks and list unread scans")
    c = commands.add_parser("assign", help="assign a chunk and print its brief")
    c.add_argument("who")
    c.add_argument("scan_range", help="0001-0012 or 0003,0007")
    c.add_argument("--task", choices=TASKS, default="reading")
    c.add_argument("--note",
                   help="what applies to this chunk only: years, scribe, place (in Czech)")
    c.add_argument("--after", metavar="WHO", help="first end this reader's chunk")
    c.add_argument("--message", help="with --after: what the finished reader reported (in Czech)")
    c = commands.add_parser("message", help="log what an agent reported")
    c.add_argument("who")
    c.add_argument("text")
    c.add_argument("--done", action="store_true", help="the agent finished the chunk")
    c = commands.add_parser("phase", help="move on to the next phase")
    c.add_argument("phase", choices=PHASES)
    c = commands.add_parser("watch", help="keep the dashboard fresh")
    c.add_argument("--interval", type=float, default=4, help="seconds between checks")
    a = ap.parse_args()

    if a.command == "watch":
        watch(a)
        return
    p = create(a) if a.command == "create" else load_progress()
    if a.command == "assign":
        assign(p, a)
    elif a.command == "batch":
        batch(p, a)
    elif a.command == "close":
        close(p)
    elif a.command == "message":
        message(p, a)
    elif a.command == "configure":
        p["readers"] = a.readers or p.get("readers")
        if a.dashboard:
            p["dashboard"] = a.dashboard == "on"
    elif a.command == "phase":
        set_phase(p, a.phase)
    if a.command not in (None, "create"):
        save_progress(p)
    s = refresh(p)
    print(f"{p['phase']}: {s['read']} of {s['total']} scans read, "
          f"entries {s['records']}, uncertain fields {s['uncertain']}"
          + (f", about {s['remaining'] // 60} min of reading left" if s["remaining"] else ""))
    if p.get("dashboard", True) and a.command in ("create", "configure"):
        print(f"Dashboard: {Path('dashboard.html').resolve()}")
        if a.command == "configure" and a.dashboard or a.command == "create" and a.open:
            webbrowser.open(Path("dashboard.html").resolve().as_uri())


if __name__ == "__main__":
    main()
