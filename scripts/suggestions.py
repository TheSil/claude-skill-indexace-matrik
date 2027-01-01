"""Suggested conversions: surnames by spelling, feminine forms, occupations by word stem.

None of this is certain. build_json.py writes them to the conversions marked "suggested".
"""
import re

from register import STATUS, OCCUPATIONS_TABLE, read_csv, key

# German surnames are not made Czech: Schneider, Kratschmer, Mayer, Goldberg.
GERMAN = re.compile(
    r"[üöä]|sch[lmnrwt]|ei|eu|äu|pf|ck(?!y$)|tz$|ff|mann|er$|berg|bach|b[uo]rg|dor[fp]+|feld|hoff?"
    r"|wald|stein|bauer|walt|hard|hart|fried|wolf|kopf|haus|ein|ier|ll$|ng|nd|ld|rt|lt$|rn|ehr"
    r"|ohn|dt|tt$")
CZECH = re.compile(r"[čřžšěň]|cz|rz|sky$|sk[iý]$|ek$|ik$|[aeiou]cek$|ka$|ko$|il$|al$|la$"
                   r"|ow|ova|ni?y$"
                   r"|czik|[^aeiou]j$|[^aeiou]ak$|acz$|^ss[^aeiou]|schek|schka|schik|sch?ky$"
                   r"|^kr|^hr|^chl|^dw|^mr|^tr[zž]|^prz|^pri|^wl|^zd")
RULES = [(re.compile(a), b) for a, b in (
    (r"ij$", "j"), (r"uo(?=[^aeiouy])", "ů"),
    (r"(?:ss|ß)(?=ek$|i[kl]$|k[ao]$)", "š"), (r"ß", "ss"), (r"^ss", "š"), (r"acz$", "áč"),
    (r"s?ch?[cč][zž]", "šč"), (r"sc[zž]", "šč"),
    (r"t[cč][zž]|tsch|cž|čz", "č"),
    (r"czs|tzs|cts", "c"), (r"r[zž]|rsch", "ř"), (r"sch", "š"), (r"[tc]z$", "c"),
    (r"(?<=[aeiouy])tz(?=[aeiouy])", "c"),
    (r"cz(?=l|ian$)|(?<=i)cz(?=a$)", "c"), (r"cz", "č"), (r"ph", "f"), (r"th|dt", "t"),
    (r"w", "v"), (r"x", "ks"), (r"qu", "kv"), (r"([bdfgklmnprstvz])\1", r"\1"),
    (r"šč(?=[iě])|šč(?=e)", "šť"), (r"šťe|šťie", "ště"), (r"šč$", "šť"), (r"šč", "št"),
    (r"([dtnbpvmf])ie", r"\1ě"), (r"([řčžšj])ie", r"\1e"),
    (r"(?<=.)(?:[ij]?ck|[ij]?čk)[iyj]{1,2}$", "cký"), (r"(?<=.)sk[iyj]{1,2}$", "ský"),
    (r"(?<=[ntslpvhrd])(?:[iyj]|[eo]?y|ey)$", "ý"), (r"(?<=[aeou])y(?=[aeou])", "j"),
    (r"^y(?=[aeou])", "j"), (r"^g(?=[ei])", "j"),
    (r"(?<=[aeiouyě])g(?=[kdtsčc])", "j"), (r"[iy]k$", "ík"), (r"[iy]cek$", "íček"),
    (r"ak$", "ák"), (r"a[rř]ž?$", "ář"), (r"(?<=.)a([nčlsřv])ek$", r"á\1ek"),
    (r"(?<=.)i([nčřl])ek$", r"í\1ek"), (r"au(?=[cčdhkmnprsštvžř])", "ou"))]


def suggest_surname(written):
    """Probable form of today; German names and nobles' predicates stay as written."""
    lower_text = written.casefold().replace("ÿ", "y").replace("ż", "ž")
    if " " in written or GERMAN.search(lower_text) and not CZECH.search(lower_text):
        return written.replace("ÿ", "y")
    if not CZECH.search(lower_text) and not re.search(r"[wžšč]|sch|tsch", lower_text):
        return written
    for pattern, replacement in RULES:
        lower_text = pattern.sub(replacement, lower_text)
    return lower_text[:1].upper() + lower_text[1:]


FEMININE = re.compile(r"(ianae|iana|anae|ovou|ová|ova|owa|owe|ka|in|yn|a)$")
MASCULINE = {"martin", "kubin", "viktorin", "foltin", "valentin", "walentin", "czernin", "augustin"}


def suggest_masculine(written, masculine, mostly_female):
    """Masculine written form for a feminine one, or None. One found on its own in the book wins."""
    m = FEMININE.search(written)
    if not mostly_female or not m or key(written) in MASCULINE:
        return None
    base, possible = written[:m.start()], []
    if len(base) < 3:
        return None
    for s in ("", "a", "e", "y", "ý", "i", "ka", "ko", "ek", "o"):
        possible.append(base + s)
    cluster = re.search(r"(tz|cz|[^aeiouy])$", base)
    if cluster:  # Hawlowa → Hawel
        possible.append(base[:cluster.start()] + "e" + cluster[0])
        possible.append(base[:cluster.start()] + "ie" + cluster[0])
    matching = [x for x in possible if masculine.get(x)]
    if matching:
        return max(matching, key=masculine.get)
    return base if m[0] not in ("a", "ka") and len(base) > 3 else None


def load_stems(path=OCCUPATIONS_TABLE):
    """[(stems, Czech term, whether it is a status)]; each stem must begin some word.

    A stem with "~" is weak ("regim"): used only when nothing more specific fits.
    """
    return [(k.split(), r["czech"].strip(), r["kind"].strip() != "occupation")
            for r in read_csv(path) for k in (r.get("stems") or "").split(",") if k.strip()]


def suggest_occupation(written, stems):
    """"civis et sutoris huius" → "švec; status: měšťan"; finds nothing → empty text."""
    words = [s for s in re.split(r"[^\w]+", key(written).replace("ß", "ss")) if s]
    strong, weak = {}, {}
    for parts, czech, is_status in stems:
        best = weak if parts[0][0] == "~" else strong
        locations = [next((i for i, s in enumerate(words) if s.startswith(k.lstrip("~"))), None)
                     for k in parts]
        if None in locations:
            continue
        # more stems are more precise; otherwise the first wins: "servus apud medicum" is a servant
        weight = (len(parts), -min(locations), sum(map(len, parts)))
        if weight > best.get(is_status, ((0,), ""))[0]:
            best[is_status] = (weight, czech)
    best = strong or weak
    parts = [best[False][1]] if False in best else []
    if True in best:
        parts.append(f"{STATUS}: {best[True][1]}")
    return "; ".join(parts)
