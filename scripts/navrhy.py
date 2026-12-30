"""Návrhy převodů pro koordinátora: příjmení podle pravopisu, ženské tvary, povolání podle kmene.

Nic z toho není jisté. sestav_json.py je do převodů zapíše se slovem „návrh“ v posledním sloupci.
"""
import re

from matrika import POSTAVENI, TABULKA_POVOLANI, cti_csv, klic

# Německá příjmení se nepočešťují: Schneider, Kratschmer, Mayer, Goldberg.
NEMECKE = re.compile(
    r"[üöä]|sch[lmnrwt]|ei|eu|äu|pf|ck(?!y$)|tz$|ff|mann|er$|berg|bach|b[uo]rg|dor[fp]+|feld|hoff?"
    r"|wald|stein|bauer|walt|hard|hart|fried|wolf|kopf|haus|ein|ier|ll$|ng|nd|ld|rt|lt$|rn|ehr"
    r"|ohn|dt")
CESKE = re.compile(r"[čřžšěň]|cz|rz|sky$|sk[iý]$|ek$|ik$|[aeiou]cek$|ka$|ko$|il$|al$|la$"
                   r"|ow|ova|ni?y$"
                   r"|czik|[^aeiou]j$|[^aeiou]ak$|acz$|^ss[^aeiou]|schek|schka|schik|sch?ky$"
                   r"|^kr|^hr|^chl|^dw|^mr|^tr[zž]|^prz|^pri|^wl|^zd")
PRAVIDLA = [(re.compile(a), b) for a, b in (
    (r"ß", "ss"), (r"^ss", "š"), (r"acz$", "áč"), (r"s?ch?[cč][zž]", "šč"), (r"sc[zž]", "šč"),
    (r"t[cč][zž]|tsch|cž", "č"),
    (r"czs|tzs|cts", "c"), (r"r[zž]|rsch", "ř"), (r"sch", "š"), (r"[tc]z$", "c"),
    (r"(?<=[aeiouy])tz(?=[aeiouy])", "c"), (r"cz", "č"), (r"ph", "f"), (r"th|dt", "t"),
    (r"w", "v"), (r"x", "ks"), (r"qu", "kv"), (r"([bdfgklmnprstvz])\1", r"\1"),
    (r"šč(?=[iě])|šč(?=e)", "šť"), (r"šťe|šťie", "ště"), (r"šč$", "šť"), (r"šč", "št"),
    (r"([dtnbpvmf])ie", r"\1ě"), (r"([řčžšj])ie", r"\1e"),
    (r"(?<=.)(?:[ij]?ck|[ij]?čk)[iyj]{1,2}$", "cký"), (r"(?<=.)sk[iyj]{1,2}$", "ský"),
    (r"(?<=[ntslpvhrd])(?:[iyj]|[eo]?y|ey)$", "ý"), (r"(?<=[aeou])y(?=[aeou])", "j"),
    (r"^y(?=[aeou])", "j"), (r"^g(?=[ei])", "j"), (r"[iy]k$", "ík"), (r"[iy]cek$", "íček"),
    (r"ak$", "ák"), (r"a[rř]ž?$", "ář"), (r"(?<=.)a([nčlsřv])ek$", r"á\1ek"),
    (r"(?<=.)i([nčřl])ek$", r"í\1ek"), (r"au(?=[cčdhkmnprsštvžř])", "ou"))]


def navrh_prijmeni(zapis):
    """Pravděpodobná dnešní podoba; u německých jmen a šlechtických přídomků zápis sám."""
    maly = zapis.casefold().replace("ÿ", "y")
    if " " in zapis or NEMECKE.search(maly) and not CESKE.search(maly):
        return zapis.replace("ÿ", "y")
    if not CESKE.search(maly) and not re.search(r"[wžšč]|sch|tsch", maly):
        return zapis
    for vzor, nahrada in PRAVIDLA:
        maly = vzor.sub(nahrada, maly)
    return maly[:1].upper() + maly[1:]


ZENSKE = re.compile(r"(ianae|iana|anae|ovou|ová|ova|owa|owe|ka|in|yn|a)$")
MUZSKE = {"martin", "kubin", "viktorin", "foltin", "valentin", "walentin", "czernin", "augustin"}


def navrh_muzskeho(zapis, muzske, casteji_zena):
    """Zápis mužského tvaru k ženskému, nebo None. Přednost má tvar, který v knize stojí i sám."""
    m = ZENSKE.search(zapis)
    if not casteji_zena or not m or klic(zapis) in MUZSKE:
        return None
    zaklad, mozne = zapis[:m.start()], []
    if len(zaklad) < 3:
        return None
    for s in ("", "a", "e", "y", "ý", "i", "ka", "ko", "ek", "o"):
        mozne.append(zaklad + s)
    vsuvka = re.search(r"(tz|cz|[^aeiouy])$", zaklad)
    if vsuvka:  # Hawlowa → Hawel
        mozne.append(zaklad[:vsuvka.start()] + "e" + vsuvka[0])
        mozne.append(zaklad[:vsuvka.start()] + "ie" + vsuvka[0])
    zname = [x for x in mozne if muzske.get(x)]
    if zname:
        return max(zname, key=muzske.get)
    return zaklad if m[0] not in ("a", "ka") and len(zaklad) > 3 else None


def nacti_kmeny(cesta=TABULKA_POVOLANI):
    """[(kmeny, česky, je to postavení)]; každý kmen musí být začátkem některého slova.

    Kmen s „~“ je slabý („regim“): použije se, jen když nic určitějšího nesedí.
    """
    return [(k.split(), r["česky"].strip(), r["druh"].strip() != "povolání")
            for r in cti_csv(cesta) for k in (r.get("kmeny") or "").split(",") if k.strip()]


def navrh_povolani(zapis, kmeny):
    """„civis et sutoris huius“ → „švec; postavení: měšťan“; nic nenajde → prázdný text."""
    slova = [s for s in re.split(r"[^\w]+", klic(zapis).replace("ß", "ss")) if s]
    silne, slabe = {}, {}
    for casti, cesky, postaveni in kmeny:
        nejlepsi = slabe if casti[0][0] == "~" else silne
        mista = [next((i for i, s in enumerate(slova) if s.startswith(k.lstrip("~"))), None)
                 for k in casti]
        if None in mista:
            continue
        # víc kmenů je přesnější; jinak rozhoduje, co stojí dřív: „servus apud medicum“ je sluha
        vaha = (len(casti), -min(mista), sum(map(len, casti)))
        if vaha > nejlepsi.get(postaveni, ((0,), ""))[0]:
            nejlepsi[postaveni] = (vaha, cesky)
    nejlepsi = silne or slabe
    casti = [nejlepsi[False][1]] if False in nejlepsi else []
    if True in nejlepsi:
        casti.append(f"{POSTAVENI}: {nejlepsi[True][1]}")
    return "; ".join(casti)
