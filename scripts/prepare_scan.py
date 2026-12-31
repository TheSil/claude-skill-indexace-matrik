#!/usr/bin/env python3
"""Prepare scans for reading: an overview of the page and overlapping enlarged crops.

  python prepare_scan.py scans/ -o crops
  python prepare_scan.py scan.jpg -o crops --overview
  python prepare_scan.py scan.jpg -o crops --columns 2 --rows 5
  python prepare_scan.py scan.jpg -o crops --crop 10,40,55,50 --crop 55,40,98,50
  python prepare_scan.py scan.jpg -o crops --crop 10,40,55,50 --crop 55,40,98,50 --sheets
  python prepare_scan.py scans/ -o crops --records readings/0012.json
  python prepare_scan.py scan.jpg -o crops --strips 3-29,36-47,52-74,82-92
  python prepare_scan.py scans/ -o crops --records readings/0012.json --strips 3-29,36-47,52-74
  python prepare_scan.py scans/ -o crops --records data.json --sample 20
  python prepare_scan.py scans/ -o crops --records data.json --uncertain --sheets
  python prepare_scan.py scans/ -o crops --records readings/ --words 0012-3:40-62,0044-1:10-30
  python prepare_scan.py scans/ -o crops --records readings/ --compare 0012-3,0044-1
  python prepare_scan.py --clean crops/reader_1

--records crops every record by its saved coordinates and draws them into an overview.
--sheets puts the crops on shared sheets, each with a caption, so a small crop does not take up
  a whole image.
--strips takes only these vertical strips of the page (percent) and lays them whole on sheets.
  The margin has a height ruler in percent, with --records the record numbers at their top edge.
--words enlarges just parts of records, from various scans on a shared sheet: record:from-to from
  the left, optionally :from-to from the top, in percent of the record. The sheets made by
  --uncertain --sheets have a ruler along the top; they are reduced, only for finding the word.
--compare puts the chosen records one below another in a single image.
--clean deletes the crops this script made in the folder; it never touches scans or other files.

In a book's folder with a live dashboard it notes there what a reader has just cut out into
crops/READER/, so that the page can show the place being read. Nobody has to report anything.

The input is images, PDFs or folders. Requires Pillow, and PyMuPDF for PDF.
"""
import argparse
import json
import math
import random
import re
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp", ".jp2"}
MAX_EDGE = 2000  # longer side of the output in px; a larger image would be reduced anyway
MAX_ZOOM = 16  # small scans need more zoom, otherwise MAX_EDGE is the limit
MARGIN = 1.0  # by how many % a record's crop exceeds the saved coordinates
QUALITY = 80
MARKER = ".crops"  # folder of crops created by this script, may be cleaned
SHEET = (2000, 1790)  # a larger sheet would be reduced when read
STRIP_MAX_HEIGHT, STRIP_MAX_AREA = 2560, 3_600_000  # the same for a narrow, tall sheet
SHEET_WHOLE = 990  # whole records to return to, only for finding the place
SHEET_ZOOM = 0.9  # for a scan 5000 px wide; writing as large as in a crop of half a page
# second reading with larger writing; strips grow at most to the sheet's width
SHEET_SECOND = 1.4
SHEET_WORDS = 2.2  # single words; more zoom shows nothing new
MAX_OVERVIEW = 1000  # with sheets the overview only checks that nothing was left outside the strips
MAX_FRAMES = 1400  # frames are not read, only checked
# how much a strip widens itself, so that no line or digit beside it is cut off
STRIP_MARGIN = 0.01
OVERLAP = 0.12  # so that a line at the edge of a crop is always whole somewhere

ACTIVITY = []  # what this run cut out, for the dashboard

Image.MAX_IMAGE_PIXELS = None


def note(kind, file, page, areas):
    """Remember the areas (x0, y0, x1, y1 as a share of the scan, record id) taken from a scan."""
    ACTIVITY.append({"kind": kind, "file": file, "page": page, "areas": [
        [*(round(100 * min(1, max(0, x)), 1) for x in area), str(id_).rpartition("-")[2]]
        for *area, id_ in areas]})


def save_activity(output, started, cleaned=False):
    """Tell the dashboard what is being read, or that a reader has cleaned up and so finished.

    A failure here must never disturb the reading.
    """
    try:
        folder = Path("dashboard")
        parts = output.resolve().relative_to(Path.cwd().resolve()).parts
        if (len(parts) != 2 if cleaned else not ACTIVITY or len(parts) < 2) or (
                parts[0] != "crops" or not folder.is_dir()):
            return
        folder /= "activity"
        folder.mkdir(exist_ok=True)
        with open(folder / f"{parts[1]}.jsonl", "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"started": round(started, 1), "ended": round(time.time(), 1),
                                "scans": ACTIVITY,
                                **({"cleaned": True} if cleaned else {})}) + "\n")
    except (OSError, ValueError):
        pass


def natural_key(path):
    return [int(c) if c.isdigit() else c.casefold()
            for c in re.split(r"(\d+)", str(path))]


def files(paths):
    result = []
    for text in paths:
        path = Path(text)
        if path.is_dir():
            result += sorted((c for c in path.iterdir()
                              if c.suffix.lower() in IMAGE_TYPES | {".pdf"}), key=natural_key)
        elif path.is_file():
            result.append(path)
        else:
            sys.exit(f"ERROR: input does not exist: {path}")
    if not result:
        sys.exit("ERROR: no image or PDF")
    return result


def pages(path, only=None):
    """Yield (name, image) pairs. only = PDF page numbers, the others are not rendered."""
    if path.suffix.lower() != ".pdf":
        with Image.open(path) as img:
            yield path.stem, ImageOps.exif_transpose(img).convert("RGB")
        return
    try:
        import fitz
    except ImportError:
        sys.exit("ERROR: PDF needs PyMuPDF (pip install pymupdf)")
    with fitz.open(path) as pdf:
        for i, page in enumerate(pdf, 1):
            if only and i not in only:
                continue
            pix = page.get_pixmap(dpi=300, alpha=False)
            yield (f"{path.stem}_p{i:03d}",
                   Image.frombytes("RGB", (pix.width, pix.height), pix.samples))


def needed_pages(file, grouped, record_ids):
    """Open only the scans and pages that hold some of the selected records."""
    pdf = file.suffix.lower() == ".pdf"
    numbers = sorted(s or 0 for (title, s), records in grouped.items()
                     if title == file.name and (s is not None) == pdf
                     and any(i in record_ids for i, _, _ in records))
    if numbers:
        for number, (title, img) in zip(numbers, pages(file, numbers)):
            yield (file.name, number if pdf else None), title, img


def enhance(img):
    """Greyscale with the background subtracted: suppresses yellowed paper, shadows and stains."""
    gray = ImageOps.grayscale(img)
    background = gray.filter(ImageFilter.GaussianBlur(max(10, min(gray.size) / 25)))
    return ImageOps.autocontrast(ImageChops.subtract(gray, background, offset=215),
                                 cutoff=(0.5, 2))


def save_crop(img, path, contrast=False, maximum=MAX_ZOOM):
    if contrast:
        img = enhance(img)
    ratio = MAX_EDGE / max(img.size)
    ratio = min(ratio, maximum)
    if ratio != 1:
        img = img.resize([max(1, round(x * ratio)) for x in img.size], Image.LANCZOS)
    img.save(path, quality=QUALITY)


def overlapping_ranges(count):
    """Split 0–1 into overlapping ranges."""
    length = 1 / (count - (count - 1) * OVERLAP)
    return [(i * length * (1 - OVERLAP), min(1, i * length * (1 - OVERLAP) + length))
            for i in range(count)]


def crop(img, x0, y0, x1, y1):
    s, v = img.size
    return img.crop((int(x0 * s), int(y0 * v), math.ceil(x1 * s), math.ceil(y1 * v)))


def parts(width, maximum=4):
    """How many pieces side by side to keep the writing large; at least two for a small scan."""
    return min(maximum, max(2, math.ceil(width / 1400)))


def fit_to_sheet(img, base_zoom, scan, zoom, contrast):
    """A crop at sheet size."""
    if contrast:
        img = enhance(img).convert("RGB")
    ratio = min(zoom or base_zoom * 5000 / max(scan.size), MAX_ZOOM,
                SHEET[0] / img.width, (SHEET[1] - 26) / img.height)
    return img.resize([max(1, round(x * ratio)) for x in img.size], Image.LANCZOS)


def with_ruler(img, p, q):
    """Put a ruler above the crop: percent of the record's width, as used by --words."""
    canvas = Image.new("RGB", (img.width, img.height + 20), "white")
    canvas.paste(img, (0, 20))
    draw, font = ImageDraw.Draw(canvas), ImageFont.load_default(size=16)
    for n in range(math.ceil(p * 20) * 5, int(q * 100) + 1, 5):
        x = (n / 100 - p) / (q - p) * img.width
        draw.line((x, 12 if n % 10 else 4, x, 20), fill="#d00000", width=2)
        if n % 10 == 0 and x < img.width - 30:
            draw.text((x + 4, 0), str(n), fill="#d00000", font=font)
    return canvas


def side_by_side(pieces):
    result = Image.new("RGB", (sum(k.width + 8 for k in pieces) - 8, pieces[0].height), "#d00000")
    x = 0
    for k in pieces:
        result.paste(k, (x, 0))
        x += k.width + 8
    return result


def save_sheet(canvas, folder, label):
    number = 1
    while (target := folder / f"sheet_{number:03d}.jpg").exists():
        number += 1
    canvas.save(target, quality=QUALITY)
    print(f"  {target}  {label}")


def with_margin(strips):
    """Widen every strip on both sides, at most to the middle of the gap to its neighbour."""
    strips = sorted(strips)
    left_bounds = [0] + [(q + p) / 2 for (_, q), (p, _) in zip(strips, strips[1:])] + [1]
    return [(min(p, max(p - STRIP_MARGIN, left_bounds[i])),
             max(q, min(q + STRIP_MARGIN, left_bounds[i + 1])))
            for i, (p, q) in enumerate(strips)]


def strip_groups(strips, img, ratio):
    """Strips side by side while they fit on a sheet; left and right pages are not mixed."""
    double_page, groups, width = img.width > 1.15 * img.height, [], 0
    for p, q in sorted(strips):
        w = (q - p) * img.width * ratio
        if not groups or width + w > SHEET[0] or (double_page and p >= 0.47 > groups[-1][0][0]):
            groups.append([])
            width = 0
        groups[-1].append((p, q))
        width += w
    return groups


def save_strips(img, records, folder, a):
    """Chosen columns of a page, whole and unrepeated. Record numbers or a ruler in the margin."""
    if a.contrast:
        img = enhance(img).convert("RGB")
    base = a.zoom or SHEET_ZOOM * 5000 / max(img.size)
    largest = base if records is None or a.zoom else SHEET_SECOND * 5000 / max(img.size)
    font, margin = ImageFont.load_default(size=24), MARGIN / 100
    for group in strip_groups(a.strips, img, base):
        ratio = min(largest, SHEET[0] / sum((q - p) * img.width for p, q in group))
        width = sum((q - p) * img.width for p, q in group) * ratio
        # share of the scan's height
        maximum = min(STRIP_MAX_HEIGHT, STRIP_MAX_AREA / width) / (img.height * ratio)
        if records is None:
            count = 1
            while overlapping_ranges(count)[0][1] > maximum:
                count += 1
            segments = [(y0, y1, []) for y0, y1 in overlapping_ranges(count)]
        else:
            segments = []
            x0, x1 = group[0][0], group[-1][1]
            for y0, y1, id_ in sorted((v["y0"] / 100, v["y1"] / 100, i) for i, v, _ in records
                                      if v["x0"] / 100 < x1 and v["x1"] / 100 > x0):
                start, end = max(0, y0 - margin), min(1, y1 + margin)
                if segments and end - segments[-1][0] <= maximum:
                    segments[-1] = (segments[-1][0], max(end, segments[-1][1]), segments[-1][2]
                                    + [(id_, y0)])
                else:
                    segments.append((start, end, [(id_, y0)]))
        for y0, y1, marks in segments:
            pieces = [crop(img, p, y0, q, y1) for p, q in group]
            picture = side_by_side([k.resize((max(1, round(k.width * ratio)),
                                              max(1, round(k.height * ratio))), Image.LANCZOS)
                                    for k in pieces])
            label = f"records {', '.join(i for i, _ in marks)}" if marks else (
                f"y {y0 * 100:.0f}–{y1 * 100:.0f} %, "
                f"strips {', '.join(f'{p * 100:g}–{q * 100:g}' for p, q in group)}")
            marks = marks or [(str(n) if n % 5 == 0 else "", n / 100)
                              for n in range(math.ceil(y0 * 100), int(y1 * 100) + 1)]
            edge = round(max(font.getlength(t) for t, _ in marks)) + 26
            canvas = Image.new("RGB", (edge + picture.width, picture.height), "white")
            canvas.paste(picture, (edge, 0))
            draw = ImageDraw.Draw(canvas)
            for text, y in marks:
                v = (y - y0) / (y1 - y0) * picture.height
                draw.line((edge - (20 if text else 10), v, edge, v), fill="#d00000", width=3)
                draw.text((2, min(max(0, v - 14), picture.height - 28)), text,
                          fill="#d00000", font=font)
            save_sheet(canvas, folder, label)


def pack_words(pieces):
    """Order words so that they fit closely: tallest first, narrower ones fill up the row."""
    remaining, order = sorted(pieces, key=lambda k: -k[1].height), []
    while remaining:
        x = 0
        for piece in list(remaining):
            if not x or x + piece[1].width <= SHEET[0]:
                order.append(piece)
                remaining.remove(piece)
                x += piece[1].width + 12
    return order


def save_sheets(pieces, folder):
    """Lay out pieces (caption, image) left to right and top to bottom; save every full sheet."""
    sheets, x, y, row = [[]], 0, 0, 0
    for caption, img in pieces:
        if x and x + img.width > SHEET[0]:
            x, y, row = 0, y + row, 0
        if y and y + img.height + 26 > SHEET[1]:
            sheets.append([])
            x = y = row = 0
        sheets[-1].append((caption, img, x, y))
        x, row = x + img.width + 12, max(row, img.height + 26)
    font = ImageFont.load_default(size=20)
    for entries in filter(None, sheets):
        canvas = Image.new("RGB", (max(x + o.width for _, o, x, _ in entries),
                                   max(y + o.height + 26 for _, o, _, y in entries)), "white")
        draw = ImageDraw.Draw(canvas)
        for caption, img, x, y in entries:
            draw.text((x + 2, y + 1), caption, fill="#d00000", font=font)
            canvas.paste(img, (x, y + 26))
        save_sheet(canvas, folder, " | ".join(dict.fromkeys(p for p, *_ in entries)))


def load_records(path):
    """Return {(scan file, PDF page): [records]} from the main JSON, a reading or their folder."""
    if path.is_dir():  # ids as in the main JSON: 0012-3
        grouped = {}
        for file in sorted(path.glob("*.json")):
            for key, records in load_records(file).items():
                grouped.setdefault(key, []).extend(
                    (f"{file.stem}-{i}", v, rec) for i, v, rec in records)
        return grouped
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        sys.exit(f"ERROR: {path}: cannot load ({e})")
    scans = {s["id"]: s for s in data["scans"]} if "scans" in data else {None: data["scan"]}
    grouped = {}
    for rec in data["records"]:
        s = scans[rec.get("scan")]
        for v in rec["crop"]:
            key = (v.get("scan", s["file"]), None if "scan" in v else s.get("pdf_page"))
            grouped.setdefault(key, []).append((str(rec["id"]), v, rec))
    return grouped


def describe_record(rec):
    """All values of a record on one line, for comparing with the image."""
    def values_of(path, v):
        if isinstance(v, dict):
            if set(v) == {"orig", "norm"}:
                yield f"{path}: {v['orig']} → {v['norm']}"
            else:
                for k, x in v.items():
                    if k != "id":
                        yield from values_of(f"{path}.{k}" if path else k, x)
        elif isinstance(v, list):
            for i, x in enumerate(v, 1):
                yield from values_of(f"{path}[{x.get('id', i) if isinstance(x, dict) else i}]", x)
        else:
            yield f"{path}: {v}"
    return " | ".join(values_of("", {k: v for k, v in rec.items()
                                     if k not in ("crop", "scan", "order", "page", "type")}))


def uncertain_fields(rec):
    """Fields with a question mark; other_readings and notes merely accompany them."""
    label = describe_record({k: v for k, v in rec.items() if k not in ("other_readings", "notes")})
    return [part for part in label.split(" | ") if "?" in part]


def crop_records(grouped, scans, folder, a):
    contrast, sample, uncertain, pieces = a.contrast, a.sample, a.uncertain, []
    everything = sorted({i for listed in grouped.values() for i, _, rec in listed
                         if not uncertain or uncertain_fields(rec)}, key=natural_key)
    whole_strips = a.strips and not (uncertain or sample)  # whole pages, not selected records
    if uncertain:
        print(f"Records with a question mark: {len(everything)}")
    selected = set(random.sample(everything, min(sample, len(everything))) if sample
                   else everything)
    found_keys, printed = set(), set()
    for file in scans:
        for key, title, img in needed_pages(file, grouped, selected):
            records = [x for x in grouped[key] if x[0] in selected]
            found_keys.add(key)
            print(f"{title} ({img.width}×{img.height} px)")
            note("uncertain" if uncertain else "second", *key,
                 [(p, 0, q, 1, "") for p, q in a.strips] if whole_strips else
                 [(*(v[k] / 100 for k in ("x0", "y0", "x1", "y1")), i) for i, v, _ in records])
            for order, (id_, v, rec) in enumerate(records):
                x0, x1 = max(0, v["x0"] - MARGIN) / 100, min(100, v["x1"] + MARGIN) / 100
                y0, y1 = max(0, v["y0"] - MARGIN) / 100, min(100, v["y1"] + MARGIN) / 100
                if sample and id_ not in printed:
                    print(f"  SAMPLE {id_}: {describe_record(rec)}")
                if uncertain and id_ not in printed:
                    print(f"  UNCERTAIN {id_}: {' | '.join(uncertain_fields(rec))}")
                    print(f"    whole record: {describe_record(rec)}")
                    for j in rec.get("other_readings", []):
                        print(f"    also possible: {j['field']} = {j['reading']}")
                printed.add(id_)
                segments = [(x0 + p * (x1 - x0), x0 + q * (x1 - x0))
                            for p, q in overlapping_ranges(parts((x1 - x0) * img.width))]
                if whole_strips:
                    continue
                if a.strips:
                    segments = [(max(x0, p), min(x1, q)) for p, q in a.strips
                                if min(x1, q) > max(x0, p)]
                    if not segments:
                        print(f"  WARNING: record {id_} lies in none of the strips")
                        continue
                if uncertain and a.sheets and not a.strips:
                    whole = crop(img, x0, y0, x1, y1)
                    ratio = min(1, SHEET_WHOLE / whole.width)
                    whole = whole.resize([max(1, round(c * ratio)) for c in whole.size],
                                         Image.LANCZOS)
                    pieces.append((id_, with_ruler(whole, 0, 1)))
                    continue
                if a.strips or a.sheets:
                    crops = [crop(img, p, y0, q, y1) for p, q in segments]
                    pieces += [(id_, fit_to_sheet(v_, SHEET_ZOOM, img, a.zoom, contrast))
                               for v_ in ([side_by_side(crops)] if a.strips else crops)]
                    continue
                for c, (p, q) in enumerate(segments, 1):
                    segment = f"{order + 1}{'abcd'[c - 1]}{'_contrast' if contrast else ''}"
                    target = folder / f"{title}_rec{id_}_{segment}.jpg"
                    save_crop(crop(img, p, y0, q, y1), target, contrast)
                    print(f"  {target}  record {id_}")
            if whole_strips:
                save_strips(img, records, folder, a)
            if not (sample or uncertain):
                target = folder / ("frames.jpg" if len(grouped) == 1 else f"{title}_frames.jpg")
                draw_frames(img, records).save(target, quality=QUALITY)
                print(f"  {target}  overview with crops")
    save_sheets(pieces, folder)
    missing = [s for (s, _), x in grouped.items() if {i for i, _, _ in x} & selected
               and s not in {n for n, _ in found_keys}]
    if missing:
        sys.exit("ERROR: scans missing in the input: " + ", ".join(sorted(set(missing))))


def words(grouped, scans, folder, text, a):
    """Selected parts of records enlarged on shared sheets, also from various scans."""
    locations = []
    for piece in filter(None, (k.strip() for k in text.split(","))):
        hit = re.fullmatch(r"([^:]+):([\d.]+)-([\d.]+)(?::([\d.]+)-([\d.]+))?", piece)
        x0, x1, y0, y1 = [float(c) / 100 for c in (*(hit[2], hit[3]), hit[4] or 0,
                                                   hit[5] or 100)] if hit else (0,) * 4
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            sys.exit(f"ERROR: --words does not understand '{piece}', expected e.g. 0012-3:40-62 or "
                     "0012-3:40-62:0-50")
        locations.append((hit[1], x0, x1, y0, y1))
    wanted, pieces, found_ids = {m[0] for m in locations}, [], set()
    for file in scans:
        for key, _, img in needed_pages(file, grouped, wanted):
            areas = []
            for id_, v, _ in grouped[key]:
                if id_ in found_ids:
                    continue  # a record on two scans: the first part counts
                x, y = max(0, v["x0"] - MARGIN) / 100, max(0, v["y0"] - MARGIN) / 100
                s, h = min(100, v["x1"] + MARGIN) / 100 - x, min(100, v["y1"] + MARGIN) / 100 - y
                for i, x0, x1, y0, y1 in locations:
                    if i == id_:
                        found_ids.add(i)
                        area = (x + max(0, x0 - .01) * s, y + y0 * h,
                                x + min(1, x1 + .01) * s, y + y1 * h)
                        piece = crop(img, *area)
                        areas.append((*area, i))
                        pieces.append((i, fit_to_sheet(piece, SHEET_WORDS, img, a.zoom,
                                                       a.contrast)))
            note("words", *key, areas)
    if wanted - found_ids:
        sys.exit("ERROR: the record or its scan is not here: "
                 + ", ".join(sorted(wanted - found_ids)))
    save_sheets(pack_words(pieces), folder)


def compare(grouped, scans, folder, record_ids):
    """Selected records from various scans one below another, each with its number."""
    strips, width = {}, 1800
    for file in scans:
        for key, _, img in needed_pages(file, grouped, record_ids):
            note("compare", *key, [(*(v[k] / 100 for k in ("x0", "y0", "x1", "y1")), i)
                                   for i, v, _ in grouped[key] if i in record_ids])
            for id_, v, _ in grouped[key]:
                if id_ in record_ids:
                    piece = crop(img, max(0, v["x0"] - MARGIN) / 100,
                                 max(0, v["y0"] - MARGIN) / 100,
                                 min(100, v["x1"] + MARGIN) / 100, min(100, v["y1"] + MARGIN) / 100)
                    strips.setdefault(id_, []).append(
                        piece.resize((width, round(piece.height * width / piece.width)),
                                     Image.LANCZOS))
    missing = [i for i in record_ids if i not in strips]
    if missing:
        sys.exit("ERROR: the record or its scan is not here: " + ", ".join(missing))
    height = sum(p.height + 40 for i in record_ids for p in strips[i])
    canvas = Image.new("RGB", (width, height), "white")
    draw, font, y = ImageDraw.Draw(canvas), ImageFont.load_default(size=28), 0
    for i in record_ids:
        for strip in strips[i]:
            draw.text((10, y + 3), i, fill="#d00000", font=font)
            canvas.paste(strip, (0, y + 40))
            y += strip.height + 40
    target = folder / f"compare_{'_'.join(record_ids[:4])}.jpg"
    if canvas.height > 3000:
        print("WARNING: the image is tall, the writing will shrink; compare fewer records at once")
    canvas.save(target, quality=QUALITY)
    print(f"  {target}")


def clean(folder):
    """Delete crops made by this script in the folder and its subfolders, and empty folders."""
    if folder.is_dir():
        save_activity(folder, time.time(), cleaned=True)
    own_folders = [marker.parent for marker in folder.rglob(MARKER)]
    if not own_folders:
        sys.exit(f"ERROR: {folder} was not created by this script, nothing deleted")
    deleted = [s for v in own_folders for s in v.glob("*.jpg") if s.is_file()]
    total_size = sum(s.stat().st_size for s in deleted)
    for s in deleted:
        s.unlink()
    for v in sorted(own_folders, key=lambda v: -len(v.parts)):
        if v != folder and [x.name for x in v.iterdir()] == [MARKER]:
            (v / MARKER).unlink()
            # the folder itself stays: the dashboard can tell from it that the reader has finished
            v.rmdir()
    print(f"Deleted crops: {len(deleted)} ({total_size / 1e6:.0f} MB)")


def draw_frames(img, records):
    ratio = min(MAX_FRAMES / max(img.size), 3)
    img = img.resize([round(x * ratio) for x in img.size], Image.LANCZOS)
    draw, font = ImageDraw.Draw(img), ImageFont.load_default(size=max(img.size) // 50)
    for i, (id_, v, _) in enumerate(records):
        color = ("#d00000", "#0050d0")[i % 2]
        x0, x1 = (v[k] / 100 * img.width for k in ("x0", "x1"))
        y0, y1 = (v[k] / 100 * img.height for k in ("y0", "y1"))
        draw.rectangle((x0, y0, x1, y1), outline=color, width=3)
        draw.text((x0 + 6, y0 + 4), id_, fill=color, font=font)
    return img


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    started = time.time()
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", nargs="*")
    p.add_argument("-o", "--output", type=Path, help="folder for the crops")
    p.add_argument("--overview", action="store_true", help="only the whole page, no crops")
    p.add_argument("--columns", type=int, help="crops side by side (automatic by default)")
    p.add_argument("--rows", type=int, help="crops one below another (automatic by default)")
    p.add_argument("--crop", action="append", metavar="x0,y0,x1,y1",
                   help="a crop in percent of the scan; may be repeated")
    p.add_argument("--records", type=Path, metavar="JSON",
                   help="crop records by the coordinates in a reading or the main JSON")
    p.add_argument("--sample", type=int, default=0, metavar="N",
                   help="with --records: only N random records, with their transcription")
    p.add_argument("--uncertain", action="store_true",
                   help="with --records: only records with a question mark, listing the uncertain "
                   "fields")
    p.add_argument("--compare", metavar="ID,ID…",
                   help="with --records: these records one below another in a single image")
    p.add_argument("--words", metavar="ID:x0-x1,…",
                   help="with --records: enlarge only these parts of records")
    p.add_argument("--sheets", action="store_true",
                   help="with --crop and --records: put the crops on shared sheets")
    p.add_argument("--strips", metavar="x0-x1,…",
                   help="only these vertical strips of the page in percent, laid whole on sheets")
    p.add_argument("--zoom", type=float, help="with --sheets and --strips: your own zoom, e.g. 3")
    p.add_argument("--clean", type=Path, metavar="FOLDER", help="delete the crops made")
    p.add_argument("--contrast", action="store_true", help="greyscale with the ink enhanced")
    a = p.parse_args()

    if a.clean:
        clean(a.clean)
        return
    if not a.input or not a.output:
        p.error("missing a scan or -o FOLDER")
    areas = []
    for text in a.crop or []:
        try:
            x0, y0, x1, y1 = area = [float(x) / 100 for x in text.split(",")]
        except ValueError:
            sys.exit("ERROR: --crop expects four numbers x0,y0,x1,y1")
        areas.append((text, area))
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            sys.exit("ERROR: --crop must be within 0–100 and x0<x1, y0<y1")
    if any(n is not None and n < 1 for n in (a.columns, a.rows)):
        sys.exit("ERROR: --columns and --rows must be at least 1")

    if (a.sample or a.uncertain or a.compare or a.words) and not a.records:
        sys.exit("ERROR: --sample, --uncertain, --compare and --words go with --records")
    if a.sheets and not (a.records or areas):
        sys.exit("ERROR: --sheets goes with --crop or --records")
    if a.zoom is not None and not (0 < a.zoom and (a.sheets or a.strips)):
        sys.exit("ERROR: --zoom is a positive number for --sheets or --strips")
    if a.strips:
        try:
            a.strips = [tuple(float(x) / 100 for x in strip.split("-"))
                        for strip in a.strips.split(",")]
            if not all(0 <= x < y <= 1 for x, y in a.strips):
                raise ValueError
            a.strips = with_margin(a.strips)
        except ValueError:
            sys.exit("ERROR: --strips expects ranges in percent, e.g. 15-29,37-47")
    a.output.mkdir(parents=True, exist_ok=True)
    if not any(a.output.iterdir()):  # only our own empty folder, never a folder of scans
        (a.output / MARKER).touch()
    prepare(a, areas)
    save_activity(a.output, started)


def prepare(a, areas):
    """Make what the checked options ask for."""
    if a.words:
        words(load_records(a.records), files(a.input), a.output, a.words, a)
        return
    if a.compare:
        compare(load_records(a.records), files(a.input), a.output,
                [i.strip() for i in a.compare.split(",")])
        return
    if a.records:
        grouped, scans = load_records(a.records), files(a.input)
        if a.uncertain and not any(Path(v).is_dir() for v in a.input):  # only the listed scans
            titles = {s.name for s in scans}
            grouped = {k: records for k, records in grouped.items() if k[0] in titles}
        crop_records(grouped, scans, a.output, a)
        return
    short_name = (a.overview or a.strips) and len(files(a.input)) == 1  # predictable name
    # does not overwrite the crop without enhancement
    suffix = "_contrast.jpg" if a.contrast else ".jpg"
    for file in files(a.input):
        for number, (title, img) in enumerate(pages(file), 1):
            s, v = img.size
            print(f"{title} ({s}×{v} px)")
            note("words" if areas else "overview" if a.overview else "first", file.name,
                 number if file.suffix.lower() == ".pdf" else None,
                 [(*area, "") for _, area in areas] or [(p, 0, q, 1, "") for p, q in a.strips or ()]
                 or [(0, 0, 1, 1, "")])
            if a.strips:
                save_strips(img, None, a.output, a)
            if a.sheets:
                save_sheets(pack_words(
                    [(text, fit_to_sheet(crop(img, *area), SHEET_WORDS, img, a.zoom, a.contrast))
                     for text, area in areas]), a.output)
                continue
            for text, area in areas:
                target = a.output / f"{title}_crop_{text.replace(',', '-')}{suffix}"
                save_crop(crop(img, *area), target, a.contrast)
                print(f"  {target}")
            if areas:
                continue
            target = a.output / ("overview.jpg" if short_name else f"{title}_overview{suffix}")
            if a.strips:
                img.thumbnail((MAX_OVERVIEW, MAX_OVERVIEW))
                img.save(target, quality=QUALITY)
            else:
                save_crop(img, target, a.contrast, 3)
            print(f"  {target}  whole page")
            if a.overview or a.strips:
                continue
            # A landscape image is almost always a double page. Crops are wider than tall,
            # so that a record stays whole on its line.
            column_count = a.columns or (2 if s > 1.15 * v or s < 1500 else 1)
            row_count = a.rows or max(1, math.ceil(v / (s / column_count) / 0.6))
            for r, (y0, y1) in enumerate(overlapping_ranges(row_count), 1):
                for c, (x0, x1) in enumerate(overlapping_ranges(column_count), 1):
                    target = a.output / f"{title}_r{r}_c{c}{suffix}"
                    save_crop(crop(img, x0, y0, x1, y1), target, a.contrast)
                    print(f"  {target}  x {x0:.0%}–{x1:.0%}, y {y0:.0%}–{y1:.0%}")


if __name__ == "__main__":
    main()
