"""Outils texte : détection de langue, découpage en phrases, contrôles de qualité."""

import re
from collections import Counter

# --------------------------------------------------------------------------
# Détection FR / NL (mots-outils non ambigus entre les deux langues)
# --------------------------------------------------------------------------
_FR = set("""le la les des du est une un que qui dans pour par sur pas au aux ce cette
il elle nous vous ont été avec sont mais ou où son sa ses leur je ne lui avons avez
était être fait dont selon auprès lors après chez""".split())
_NL = set("""het een van is dat op te zijn met voor niet die aan er door als bij ook
wordt werd heeft hij zij ik wij ze naar uit dit deze werden hebben kan om tot zich
geen maar nog over dan onder heb ben was""".split())

_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+")


def lang_scores(text: str) -> tuple[int, int]:
    fr = nl = 0
    for w in _WORD.findall(text.lower()):
        if w in _FR:
            fr += 1
        elif w in _NL:
            nl += 1
    return fr, nl


def detect_lang(text: str) -> str | None:
    """Renvoie 'fr', 'nl' ou None si indécidable."""
    fr, nl = lang_scores(text)
    if fr + nl < 5:
        return None
    return "fr" if fr >= nl else "nl"


def clearly_lang(text: str, lang: str, min_hits: int = 3) -> bool:
    """Le texte est-il nettement dans la langue donnée ? (prudent : en cas de doute, non)"""
    fr, nl = lang_scores(text)
    mine, other = (fr, nl) if lang == "fr" else (nl, fr)
    return mine >= min_hits and mine >= 3 * max(other, 1) - (1 if other == 0 else 0)


# --------------------------------------------------------------------------
# Découpage en phrases
# --------------------------------------------------------------------------
_ABBR = {
    # français
    "art", "arts", "al", "m", "mm", "mme", "mmes", "mlle", "me", "dr", "pr", "st", "ste",
    "n", "no", "nos", "p", "pp", "cf", "cfr", "ex", "etc", "vol", "réf", "tél", "tel",
    "av", "bd", "boul", "ch", "c", "civ", "pén", "proc", "inst", "crim", "corr",
    "j", "jur", "mon", "b", "a", "r", "e", "l", "s", "t", "ca", "env", "min", "max",
    "sp", "pv", "c.i.cr", "c.p", "c.civ", "a.r", "s.p.f",
    # néerlandais
    "dhr", "mevr", "mr", "nr", "nrs", "blz", "bv", "bijv", "enz", "o.a", "i.p.v", "m.b.t",
    "t.a.v", "z", "zg", "resp", "ger", "sv", "sw", "wb", "k.b", "b.s", "sr", "str",
}
_SPLIT_CANDIDATE = re.compile(r"([.!?…]+[»\"')\]]*)(\s+)(?=[«\"'(\[]?[A-ZÀ-ÖØ-Þ0-9])")


def split_sentences(text: str) -> list[str]:
    """Découpe prudemment un paragraphe en phrases (gère les abréviations courantes)."""
    text = text.strip()
    if not text:
        return []
    out, start = [], 0
    for m in _SPLIT_CANDIDATE.finditer(text):
        end = m.end(1)
        before = text[start:m.start(1)]
        last = before.split()[-1] if before.split() else ""
        token = last.lower().rstrip(".")
        if m.group(1).startswith(".") and (
            token in _ABBR
            or (len(last) == 1 and last.isalpha())          # initiale : « J. DUPONT »
            or re.fullmatch(r"(?:[A-Za-z]\.)+[A-Za-z]?", last)  # sigles : « A.R. »
            or last.isdigit() and len(last) <= 2               # « le 3. » / numérotation
        ):
            continue
        out.append(text[start:end].strip())
        start = m.end(2)
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return [s for s in out if s]


def split_long(sentence: str, max_chars: int = 400) -> list[str]:
    """Coupe une phrase trop longue pour le modèle (sur ; puis , )."""
    if len(sentence) <= max_chars:
        return [sentence]
    for sep in ("; ", ": ", ", "):
        parts = sentence.split(sep)
        if len(parts) > 1:
            chunks, cur = [], ""
            for i, p in enumerate(parts):
                piece = p + (sep.rstrip() if i < len(parts) - 1 else "")
                if cur and len(cur) + len(piece) + 1 > max_chars:
                    chunks.append(cur)
                    cur = piece
                else:
                    cur = (cur + " " + piece).strip()
            if cur:
                chunks.append(cur)
            if all(len(c) <= max_chars for c in chunks):
                return chunks
            return [c2 for c in chunks for c2 in split_long(c, max_chars)]
    # aucun séparateur : coupe brutale sur les espaces
    words, chunks, cur = sentence.split(), [], ""
    for w in words:
        if cur and len(cur) + len(w) + 1 > max_chars:
            chunks.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        chunks.append(cur)
    return chunks


# --------------------------------------------------------------------------
# Segments à ne pas traduire
# --------------------------------------------------------------------------
_LETTER = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
_CODE_LIKE = re.compile(r"^[\w./\-:+#°@]+$")


def should_skip(text: str) -> bool:
    t = text.strip()
    if not _LETTER.search(t):
        return True                                   # chiffres, ponctuation, dates
    if len(t.split()) == 1 and ("@" in t or t.lower().startswith(("http", "www."))):
        return True                                   # adresse e-mail ou web seule
    if re.fullmatch(r"(?:B-|BE-)?\d{4}\s+[A-ZÀ-Þ][\w'’ -]{1,40}", t):
        return True                                   # « 8020 Oostkamp » : code postal + localité
    words = t.split()
    if len(words) == 1:
        w = words[0].strip(".,:;()")
        if w.isupper() or any(ch.isdigit() for ch in w):
            return True                               # NOM, référence, plaque, n° de notice
        if _CODE_LIKE.match(w) and sum(ch.isdigit() for ch in w) >= 2:
            return True
    return False


def is_all_caps(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return len(letters) >= 4 and all(c.isupper() for c in letters)


# --------------------------------------------------------------------------
# Contrôles qualité (signalement des segments suspects)
# --------------------------------------------------------------------------
_NUM = re.compile(r"\d+")
_MONTHS = {
    # français
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "août": 8, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12,
    "decembre": 12,
    # néerlandais
    "januari": 1, "februari": 2, "maart": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7,
    "augustus": 8, "oktober": 10, "october": 10,
}
_DAYS = {
    "lundi": 1, "mardi": 2, "mercredi": 3, "jeudi": 4, "vendredi": 5, "samedi": 6, "dimanche": 7,
    "maandag": 1, "dinsdag": 2, "woensdag": 3, "donderdag": 4, "vrijdag": 5, "zaterdag": 6, "zondag": 7,
}
_DAY_NAME = {1: "lundi/maandag", 2: "mardi/dinsdag", 3: "mercredi/woensdag", 4: "jeudi/donderdag",
             5: "vendredi/vrijdag", 6: "samedi/zaterdag", 7: "dimanche/zondag"}


def _numbers(text: str) -> Counter:
    """Nombres d'un texte, mois écrits en lettres convertis (5 janvier = 05/01)."""
    vals = [str(int(n)) for n in _NUM.findall(text)]
    for w in _WORD.findall(text.lower()):
        if w in _MONTHS:
            vals.append(str(_MONTHS[w]))
    return Counter(vals)


def _days(text: str) -> set:
    return {_DAYS[w] for w in _WORD.findall(text.lower()) if w in _DAYS}


def check_translation(src: str, tgt: str) -> list[str]:
    issues = []
    missing = _numbers(src) - _numbers(tgt)
    if missing:
        issues.append("nombre ou date absent(s) : " + ", ".join(sorted(missing)))
    ds, dt = _days(src), _days(tgt)
    if ds != dt:
        issues.append("jour de la semaine différent : " + ", ".join(_DAY_NAME[d] for d in sorted(ds ^ dt)))
    strip_lead = lambda t: re.sub(r"[.…_]{4,}", " ", t)  # noqa: E731  (pointillés de sommaire)
    ls, lt = len(strip_lead(src).strip()), len(strip_lead(tgt).strip())
    if ls >= 30:
        ratio = lt / max(ls, 1)
        if ratio < 0.55:
            issues.append(f"traduction anormalement courte ({ratio:.0%})")
        elif ratio > 2.0:
            issues.append(f"traduction anormalement longue ({ratio:.0%})")
    def max_rep(text):
        ws = re.findall(r"[^\W\d_]+", text.lower())
        if len(ws) < 9:
            return 0
        grams = Counter(tuple(ws[i:i + 3]) for i in range(len(ws) - 2))
        return grams.most_common(1)[0][1]
    # une répétition n'est suspecte que si l'original ne se répète pas autant
    rt = max_rep(tgt)
    if rt >= 3 and rt > max_rep(src) + 1:
        issues.append("répétition suspecte")
    neg = r"(?<![\w-])(ne|n'|n’|pas|jamais|aucun|aucune|rien|non|sans|ni|niet|geen|nooit|niets|nergens|noch|zonder)(?![\w-])"
    if re.search(neg, src.lower()) and not re.search(neg, tgt.lower()):
        # « niet-retroactiviteit » -> « non-rétroactivité » : préfixe, pas une négation de phrase
        if not re.search(r"\b(non|niet)-", tgt.lower()):
            issues.append("négation possiblement perdue")
    return issues


_GOODW = re.compile(r"[^\W\d_]{3,}")


def looks_like_text(text: str) -> bool:
    """Écarte le « bruit » OCR (photos, captures tournées) : trop peu de vrais mots."""
    toks = [t for t in text.split() if any(c.isalpha() for c in t)]
    if not toks:
        return False
    # suites de lettres interminables : pointillés ou traits lus comme du texte
    good = sum(1 for t in toks if _GOODW.search(t) and sum(c.isalpha() for c in t) <= 25)
    return good >= 1 and good / len(toks) >= 0.4
