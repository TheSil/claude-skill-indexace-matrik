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
from register import (DATE_FIELDS, ENTRY_STATES, MARITAL_STATUS, STATUS, key, fail, load_json,
                      uncertain_fields, people_paths, other_readings_text, utf8)

SKILL = Path(__file__).resolve().parent.parent
PHASES = {"preparation": "Příprava", "reading": "Čtení", "check": "Kontrola",
          "conversion": "Převod",
          "assembly": "Sestavení", "revisit": "Návrat k nejistým", "sample": "Vzorek",
          "outputs": "Výstupy", "done": "Hotovo"}
UNIT = "záznamů"
INTRO = {"reading": "Přepiš přidělené skeny do JSON.",
         "second": "Ověř hotová čtení. Četl je někdo jiný, proto čti znovu z obrazu, záznam po "
         "záznamu, a teprve pak porovnej. Postup je v oddílu „Ověření cizího čtení“.",
         "uncertain": "Vrať se k nejistým místům v hotových čteních. Postup je v oddílu "
         "„Návrat k nejistým místům“."}
TASKS = {"reading": "první čtení", "second": "druhé čtení", "uncertain": "nejistá místa"}
BROWSER_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
PROGRESS, DASHBOARD_DATA = Path("progress.json"), Path("dashboard")
# how many records, or uncertain fields, one reader can handle
CHUNK_SIZE = {"second": 100, "uncertain": 50}
CONVERSION_CACHE = [0, {}]  # modification time of conversions.csv and today's forms from it
# a longer gap between finished scans is a break and does not count towards the pace
BREAK = 30 * 60


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def iso_time(seconds):
    return datetime.datetime.fromtimestamp(seconds).isoformat(timespec="seconds")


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


def for_dashboard(rec, forms=None):
    """A record of a reading as generic lines; the page knows nothing about register fields."""
    forms = forms or {}

    def today(o):
        name = [today_form(forms, kind, o.get(field)) for field, kind in
                (("given_name", "given_name"), ("surname", "surname")) if o.get(field)]
        maiden = today_form(forms, "surname", o.get("maiden_surname"))
        return " · ".join(filter(None, (
            " ".join(name) if all(name) else "", maiden and f"rozená {maiden}",
            today_form(forms, "occupation", o.get("occupation")),
            today_form(forms, "place", o.get("place")))))

    def marital_status_label(o):
        status = o.get("marital_status", "")
        return status and MARITAL_STATUS.get(status.rstrip("?"), "") + "?" * ("?" in status) or None

    def details(o):
        for label, value in (
                ("alias", o.get("alias")), ("rozená", o.get("maiden_surname")),
                ("", o.get("age", {}).get("written")),
                ("", marital_status_label(o)),
                ("", o.get("occupation")),
                ("", o.get("place")), ("č.", o.get("house_number")),
                ("†", "" if o.get("died") else None),
                ("nemanželské", "" if o.get("legitimate") is False else None)):
            if value is not None:
                yield f"{label} {value}".strip()

    people = []
    for path, label, o, _ in people_paths(rec):
        name = " ".join(filter(None, (o.get("given_name"), o.get("surname"))))
        if "wife_of_previous" in o:
            label += " (manželka předchozího)"
        if name or list(details(o)):
            people.append({"role": label, "name": name, "details": list(details(o)),
                           "level": path.count("relatives"), "today": today(o)})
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
            "placeToday": today_form(forms, "place", rec.get("place")),
            "date": next((rec[p] for p in DATE_FIELDS[rec["type"]][0] if p in rec), ""),
            "people": people, "extra": extra,
            "other": other_readings_text(rec),
            "status": ENTRY_STATES[rec["entry_state"]["kind"]] if "entry_state" in rec else "",
            "uncertain": len(uncertain_fields(rec)),
            "crop": [{k: v[k] for k in ("x0", "y0", "x1", "y1")}
                     for v in rec.get("crop", []) if "scan" not in v]}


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


def process_reading(p, s, cache, conversions=(0, {})):
    """Load a reading only if it or the conversions changed; return whether there was news."""
    file = Path(p["readings"]) / f"{s['id']}.json"
    if not file.is_file():
        return cache.pop(s["id"], None) is not None
    changed_at = file.stat().st_mtime
    last_seen = cache.get(s["id"], {})
    if last_seen.get("mtime") == changed_at and last_seen.get("conversions") == conversions[0]:
        return False
    data, error = load_json(file)
    try:
        records = [for_dashboard(rec, conversions[1]) for rec in data["records"]]
        state = analyze(data)
        content = {"id": s["id"], "pages": [[x["page"], x.get("folio", ""), x["count"]]
                                            for x in data["pages"]],
                   "reason": data.get("reason", ""), "remarks": data.get("remarks", []),
                   "records": records}
    except (KeyError, TypeError, AttributeError, IndexError):
        return False  # the reader is writing, or the file is malformed; the check reports that
    if p.get("dashboard", True):
        write_file(DASHBOARD_DATA / f"{s['id']}.js",
                   f"SCAN({json.dumps(content, ensure_ascii=False)})\n".replace("</", "<\\/"))
    cache[s["id"]] = {
        "mtime": changed_at, "conversions": conversions[0], **state,
        "uncertain": sum(rec["uncertain"] for rec in records),
        "folio": "–".join(dict.fromkeys(x[1] for x in content["pages"] if x[1])),
        # a later correction must not move the completion time, the pace is counted from it
        "completed_at": last_seen.get("completed_at") or (changed_at if state["done"] else None)}
    return True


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


def chunk_end(p, u):
    """When the reader finished: the coordinator logged it, or the reader cleaned up the crops."""
    folder = Path("crops") / reader_folder(u["who"])
    if u["finished"] or not folder.is_dir() or next(folder.rglob("*.jpg"), None):
        return u["finished"]
    if u["task"] == "reading" and not all((Path(p["readings"]) / f"{i}.json").is_file()
                                          for i in u["scans"]):
        return None
    cleaned = iso_time(folder.stat().st_mtime)
    return cleaned if cleaned >= u["assigned_at"] else None


def phase_progress(p, chunk_ends):
    """How much of a phase after reading is done and remains; None if it cannot be counted."""
    phase_log = p.get("phase_log")
    if p["phase"] in ("preparation", "reading", "done") or not phase_log:
        return None
    if p["phase"] == "conversion" and Path("conversions.csv").is_file():
        with open("conversions.csv", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f, delimiter=";"))
        if rows and "suggested" in rows[0]:
            return {"done": sum(not (r["suggested"] or "").strip() for r in rows),
                    "total": len(rows), "unit": "projitých podob jmen a míst"}
    start = phase_log[-1][1]
    chunks = [(u["assigned_at"], k) for u, k in zip(p["chunks"], chunk_ends) if not k or k >= start]
    if not chunks:
        return None
    done_items = sorted(k for _, k in chunks if k)
    result = {"done": len(done_items), "total": len(chunks), "unit": "hotových úseků čtenářů"}
    if done_items and len(done_items) < len(chunks):
        # chunks are of similar size and readers take them from the queue one by one
        seconds = [datetime.datetime.fromisoformat(t).timestamp() for t in done_items]
        started = datetime.datetime.fromisoformat(min(t for t, _ in chunks)).timestamp()
        free_since, durations = [started] * min(p.get("readers") or 1, len(chunks)), []
        for t in seconds:
            free_since.sort()
            durations.append(max(0, t - free_since.pop(0)))
            free_since.append(t)
        remaining, chunk = len(chunks) - len(done_items), statistics.mean(durations)
        free_since = sorted(free_since)[:remaining]  # when the chunks running now started
        work = remaining * chunk - sum(min(chunk, seconds[-1] - v) for v in free_since)
        # running chunks take longer than expected
        last = max(chunk - (seconds[-1] - free_since[-1]), chunk / 4)
        result |= {"remaining": round(max(work / len(free_since), last)), "when": done_items[-1]}
    return result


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
    changed = [process_reading(p, s, cache, conversions) for s in p["scans"]]
    if any(changed) or not cache_file.is_file():
        write_file(cache_file, json.dumps({**cache, "version": version}))

    assigned, verified, chunk_ends = {}, set(), [chunk_end(p, u) for u in p["chunks"]]
    for u, finished in zip(p["chunks"], chunk_ends):
        for id_ in u["scans"]:
            if u["task"] == "reading" or not finished:
                assigned[id_] = u["who"]
            if u["task"] == "second" and finished:
                verified.add(id_)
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
                      "v": m["mtime"] if m else 0})
    states = {s["id"]: s for s in scans}
    agents, again = [], []
    for u, finished in zip(p["chunks"], chunk_ends):
        done = [i for i in u["scans"] if states[i]["status"] in ("read", "verified")]
        in_progress = next((i for i in u["scans"] if states[i]["status"] == "reading"), None)
        extra = next((i for i in u["scans"] if i not in done), None)
        # in a batch a chunk waits for a free reader; a started one has a crops folder or a reading
        has_started = (Path("crops") / reader_folder(u["who"])).is_dir() or (
            u["task"] == "reading" and bool(done))
        messages = [m for m in p["messages"]
                    if m["who"] == u["who"] and m["when"] >= u["assigned_at"]]
        agents.append({
            "who": u["who"], "task": TASKS[u["task"]], "from": u["scans"][0], "to": u["scans"][-1],
            "total": len(u["scans"]), "assigned_at": u["assigned_at"], "finished": finished,
            "done": len(done) if u["task"] == "reading" else None,
            "has_started": has_started,
            "scan": in_progress or extra if has_started and not finished and u["task"] == "reading"
                    else None,
            "message": messages[-1]["text"] if messages else ""})
        if agents[-1]["scan"]:
            states[agents[-1]["scan"]]["status"] = "reading"
        if has_started and not finished and u["task"] != "reading":
            again += u["scans"]
    for i in again:  # second reading and the return to uncertain places show on the whole chunk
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
    state = {"book": p["book"], "unit": UNIT, "phase": p["phase"], "phaseNames": PHASES,
             "started": p["started"], "ended": p.get("ended"), "summary": summary,
             "phaseLog": p.get("phase_log", []), "progress": phase_progress(p, chunk_ends),
             "changed": last_change(p, cache), "conversions": conversions[0],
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
        u["finished"] = chunk_end(p, u) or now()
    p["chunks"] = [u for u in p["chunks"] if u["scans"]]


def assign(p, a):
    scans = scan_range(a.scan_range, p)
    if a.after:
        finish(p, a.after, a.message or "úsek hotový")
    elif a.message:
        fail("--message goes with --after")
    for u in p["chunks"]:
        overlap = [i for i in scans if i in u["scans"]]
        if overlap and u["task"] == a.task and not u["finished"]:
            fail(f"{overlap[0]} is being read by {u['who']}; end their chunk first: "
                 f"message \"{u['who']}\" \"…\" --done")
        if overlap and a.task == "second" and u["task"] == "reading" and u["who"] == a.who:
            fail(f"{a.who} read {overlap[0]} the first time; the second reading belongs to someone "
                 "else")
    reading_now = {u["who"] for u in p["chunks"] if not u["finished"]} - {a.who}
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
    idle_since, last_seen = time.time(), None
    while True:
        p = load_progress()
        if not p.get("dashboard", True):
            print("The dashboard is off, watching ended.")
            return
        summary = refresh(p)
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
