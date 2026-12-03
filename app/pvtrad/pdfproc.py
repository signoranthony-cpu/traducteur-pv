"""Traduction d'un PDF en conservant la mise en page.

Principe : on repère les zones de texte (paragraphes, cellules, lignes de formulaire),
on les traduit, on efface le texte d'origine (sans toucher aux traits, cadres, images,
cachets) et on réécrit la traduction dans la même zone, en réduisant la police si besoin.
"""

import html
import re
import os
import statistics
import time
from dataclasses import dataclass, field

import pymupdf as fitz

from . import CREDIT, LANG_LABEL, __version__
from .textutils import check_translation, clearly_lang, detect_lang, looks_like_text

HEADER_NOTE = {
    "fr": "TRADUCTION AUTOMATIQUE NON OFFICIELLE – à vérifier – ne remplace pas une traduction jurée",
    "nl": "NIET-OFFICIËLE AUTOMATISCHE VERTALING – te controleren – vervangt geen beëdigde vertaling",
}
OCR_NOTE = {
    "fr": " – page scannée : texte lu par OCR",
    "nl": " – gescande pagina: tekst gelezen via OCR",
}
SCAN_NOTE = {
    "fr": "Page scannée (image) : non traduite dans cette version test.",
    "nl": "Gescande pagina (afbeelding): niet vertaald in deze testversie.",
}


@dataclass
class Unit:
    """Zone de texte traduite d'un seul tenant."""
    page: int
    rect: fitz.Rect
    line_rects: list
    text: str
    size: float
    bold: bool = False
    italic: bool = False
    serif: bool = False
    color: str = "#000000"
    align: str = "left"
    single_line: bool = True
    lead_bold: bool = False
    box: object = None
    scanned: bool = False
    extra_masks: list = field(default_factory=list)
    col: object = None
    translation: str = ""
    issues: list = field(default_factory=list)


# --------------------------------------------------------------------------
# Extraction
# --------------------------------------------------------------------------
def _span_props(spans):
    """Propriétés dominantes (pondérées par le nombre de caractères)."""
    weights = {}
    for s in spans:
        n = max(1, len(s["text"].strip()))
        key = (round(s["size"], 1), s["font"], s["flags"], s["color"])
        weights[key] = weights.get(key, 0) + n
    (size, font, flags, color), _ = max(weights.items(), key=lambda kv: kv[1])
    fname = font.lower()
    return dict(
        size=size,
        bold=bool(flags & 16) or "bold" in fname or "black" in fname or "heavy" in fname,
        italic=bool(flags & 2) or "italic" in fname or "oblique" in fname,
        serif=bool(flags & 4) or any(k in fname for k in ("times", "serif", "roman", "georgia", "garamond", "cambria", "book")),
        color="#%06x" % color,
    )


def _chunks_of_line(line, gutters=None):
    """Coupe une ligne en morceaux séparés par de grands blancs (colonnes de formulaire).
    Avec des gouttières de colonnes détectées, on ne coupe qu'aux gouttières : les grands
    blancs d'un texte justifié ne séparent pas des colonnes."""
    spans = [s for s in line["spans"] if s["text"] != ""]
    if gutters:
        chunks, cur = [], []
        for s in spans:
            if not s["text"].strip():
                if cur:
                    cur.append(s)
                continue
            if cur:
                px1 = max(_tight(x)[2] for x in cur if x["text"].strip())
                sx0 = _tight(s)[0]
                crossed = any(px1 <= g0 + 1 and sx0 >= g1 - 1 for g0, g1 in gutters)
                if crossed or sx0 - px1 > 6 * s["size"]:
                    chunks.append(cur)
                    cur = []
            cur.append(s)
        if cur:
            chunks.append(cur)
        chunks = [[x for x in c] for c in chunks]
        return _finish_chunks(chunks)
    chunks, cur = [], []
    for s in spans:
        if not s["text"].strip():
            # un long blanc ou une tabulation sépare deux colonnes
            if cur and (s["bbox"][2] - s["bbox"][0]) > 2.2 * s["size"]:
                chunks.append(cur)
                cur = []
            elif cur:
                cur.append(s)
            continue
        if cur:
            prev = cur[-1]
            gap = s["bbox"][0] - prev["bbox"][2]
            if gap > max(2.0 * s["size"], 14):
                chunks.append(cur)
                cur = []
        cur.append(s)
    if cur:
        chunks.append(cur)
    return _finish_chunks(chunks)


def _finish_chunks(chunks):
    out = []
    for c in chunks:
        while c and not c[-1]["text"].strip():
            c = c[:-1]
        if not c:
            continue
        # espace implicite entre deux morceaux séparés par un blanc (couches OCR mot par mot)
        text = ""
        for i, sp in enumerate(c):
            if i and text and not text.endswith(" ") and not sp["text"].startswith(" "):
                if sp["bbox"][0] - c[i - 1]["bbox"][2] > 0.12 * sp["size"]:
                    text += " "
            text += sp["text"]
        text = " ".join(text.split())
        if not text:
            continue
        tb = [_tight(x) for x in c if x["text"].strip()] or [tuple(x["bbox"]) for x in c]
        r = fitz.Rect(tb[0])
        for b in tb[1:]:
            r |= fitz.Rect(b)
        out.append({"text": text, "rect": r, "spans": c, "props": _span_props(c)})
    return out


def _span_text(span):
    """Texte d'un morceau, en ajoutant les espaces implicites entre caractères éloignés
    (couches OCR qui positionnent chaque mot sans caractère espace)."""
    out, prev = [], None
    for ch in span.get("chars", []):
        c = ch["c"]
        if prev is not None and c != " " and prev["c"] != " ":
            if ch["bbox"][0] - prev["bbox"][2] > 0.25 * span["size"]:
                out.append(" ")
        out.append(c)
        prev = ch
    return "".join(out) if out else span.get("text", "")


def _join_lines(lines):
    text = ""
    for ln in lines:
        t = ln["text"]
        if text.endswith("-") and t[:1].islower() and len(text) > 2 and text[-2].isalpha():
            text = text[:-1] + t                      # césure en fin de ligne
        elif text:
            text += " " + t
        else:
            text = t
    return " ".join(text.split())


class Containers:
    """Cadres et cellules dessinés (traits ou rectangles) : limites naturelles du texte."""

    def __init__(self, page):
        self.h, self.v = [], []          # (y, x0, x1) et (x, y0, y1)
        pr = page.rect
        try:
            drawings = page.get_drawings()
        except Exception:  # noqa: BLE001
            drawings = []
        for dr in drawings:
            for it in dr["items"]:
                if it[0] == "l":
                    p1, p2 = it[1], it[2]
                    self._add_seg(p1.x, p1.y, p2.x, p2.y)
                elif it[0] in ("re", "qu"):
                    r = fitz.Rect(it[1]) if it[0] == "re" else it[1].rect
                    if r.width * r.height > 0.6 * pr.width * pr.height:
                        continue                  # bordure de page
                    self._add_seg(r.x0, r.y0, r.x1, r.y0)
                    self._add_seg(r.x0, r.y1, r.x1, r.y1)
                    self._add_seg(r.x0, r.y0, r.x0, r.y1)
                    self._add_seg(r.x1, r.y0, r.x1, r.y1)

    def _add_seg(self, x0, y0, x1, y1):
        if abs(y1 - y0) < 1.5 and abs(x1 - x0) > 8:
            self.h.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1)))
        elif abs(x1 - x0) < 1.5 and abs(y1 - y0) > 6:
            self.v.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1)))

    def of(self, rect):
        """Plus petite cellule fermée entourant rect, ou None."""
        cy, cx = (rect.y0 + rect.y1) / 2, (rect.x0 + rect.x1) / 2
        t = 2.5
        lefts = [x for x, y0, y1 in self.v if x <= rect.x0 + t and y0 - t <= cy <= y1 + t]
        rights = [x for x, y0, y1 in self.v if x >= rect.x1 - t and y0 - t <= cy <= y1 + t]
        tops = [y for y, x0, x1 in self.h if y <= rect.y0 + t and x0 - t <= cx <= x1 + t]
        bots = [y for y, x0, x1 in self.h if y >= rect.y1 - t and x0 - t <= cx <= x1 + t]
        if not (lefts and rights and tops and bots):
            return None
        return fitz.Rect(max(lefts), max(tops), min(rights), min(bots))


def _can_merge(par, c, box, page_w, loose=False):
    """La ligne c prolonge-t-elle le paragraphe par ?"""
    p = par[-1]
    ps, cs = p["props"]["size"], c["props"]["size"]
    if abs(ps - cs) > max(0.6, (0.32 if loose else 0.18) * max(ps, cs)):
        return False
    vgap = c["rect"].y0 - p["rect"].y1
    if not ((-0.6 * cs if loose else -2) <= vgap <= 0.9 * cs):
        return False
    x0 = par[0]["rect"].x0
    aligned = abs(c["rect"].x0 - x0) <= 3 * cs or abs(
        (c["rect"].x0 + c["rect"].x1) / 2 - (p["rect"].x0 + p["rect"].x1) / 2) <= 4
    if not aligned:
        return False
    # la ligne précédente doit être « pleine » : sinon c'est un retour à la ligne voulu
    ref = max(max(x["rect"].x1 for x in par), c["rect"].x1)
    if loose and (ref - x0) < 0.55 * page_w and not p["text"].rstrip().endswith(("-", ",")):
        return False      # colonne étroite (identité, formulaire) : une ligne = une mention
    if box is not None:
        ref = max(ref, box.x1 - 6)
    tol = max(3 * cs, 0.15 * (ref - x0))
    if p["rect"].x1 < ref - tol:
        return False
    # lignes courtes successives commençant par une majuscule : adresse, en-tête, liste
    ptxt = p["text"].rstrip()
    p_ratio = (p["rect"].x1 - x0) / max(1.0, ref - x0)
    if ((ref - x0) < 0.45 * page_w and p_ratio < 0.97 and c["text"][:1].isupper()
            and not ptxt.endswith((",", "-", "et", "en", "de"))):
        return False
    return True


def _group_rows(rows, containers, page_w, loose=False):
    groups, par = [], None
    for r in rows:
        if len(r) != 1:              # plusieurs morceaux sur la ligne : tableau / formulaire
            par = None
            groups.extend([c] for c in r)
            continue
        c = r[0]
        box = containers.of(par[0]["rect"]) if (par and containers) else None
        if par is not None and _can_merge(par, c, box, page_w, loose):
            par.append(c)
        else:
            par = [c]
            groups.append(par)
    return groups


def _make_unit(g, pno, page, containers):
    rect = fitz.Rect(g[0]["rect"])
    for c in g[1:]:
        rect |= c["rect"]
    spans = [s for c in g for s in (c["spans"] or [])]
    if spans:
        props = _span_props(spans)
    else:
        props = dict(g[0]["props"])
        props["size"] = statistics.median(c["props"]["size"] for c in g)
    u = Unit(page=pno, rect=rect, line_rects=[c["rect"] for c in g],
             text=_join_lines(g), single_line=len(g) == 1, **props)
    u.box = containers.of(rect) if containers else None
    # intitulé en gras en début de paragraphe (« Déclaration : », « Vraag: »…)
    first = [sp for sp in spans if sp["text"].strip()]
    if first and not u.bold and (first[0]["flags"] & 16 or "bold" in first[0]["font"].lower()):
        lead = ""
        for sp in first:
            if sp["flags"] & 16 or "bold" in sp["font"].lower():
                lead += sp["text"]
            else:
                break
        if lead.strip().endswith(":") and len(lead) <= 40:
            u.lead_bold = True
    pw = page.rect.width
    if len(g) > 1:
        centers = [(c["rect"].x0 + c["rect"].x1) / 2 for c in g]
        lefts = [c["rect"].x0 for c in g]
        if max(lefts) - min(lefts) > 6 and max(centers) - min(centers) <= 4:
            u.align = "center"
        elif len(g) > 2 and all(c["rect"].x1 > rect.x1 - 2 for c in g[:-1]):
            u.align = "justify"
    else:
        if rect.x0 > pw * 0.2 and abs(rect.x0 - (pw - rect.x1)) < 0.06 * pw:
            u.align = "center"
    return u


def _rows_from_chunks(chunks):
    """Regroupe en rangées les morceaux qui se chevauchent verticalement (toute la page)."""
    chunks = sorted(chunks, key=lambda c: (c["rect"].y0 + c["rect"].y1) / 2)
    rows = []
    for c in chunks:
        cy = (c["rect"].y0 + c["rect"].y1) / 2
        if rows:
            last = rows[-1]
            if min(x["rect"].y0 for x in last) < cy < max(x["rect"].y1 for x in last):
                last.append(c)
                continue
        rows.append([c])
    for r in rows:
        r.sort(key=lambda c: c["rect"].x0)
    return rows


def _tight(span):
    """Boîte d'un morceau sans ses espaces de début/fin (les blancs de justification
    élargissent les boîtes et masqueraient les gouttières)."""
    chars = [c for c in span.get("chars", []) if c["c"].strip()]
    if chars:
        return (chars[0]["bbox"][0], span["bbox"][1], chars[-1]["bbox"][2], span["bbox"][3])
    return tuple(span["bbox"])


def _find_gutters(lines, page):
    """Couloirs verticaux vides qui séparent des colonnes de texte (ex. PDF bilingue NL | FR)."""
    W = int(page.rect.width) + 2
    cov = [0] * W
    boxes = []
    for spans in lines:
        bx = [_tight(s) for s in spans if s["text"].strip()]
        if not bx:
            continue
        boxes.append(bx)
        for b in bx:
            for x in range(max(0, int(b[0])), min(W, int(b[2]) + 1)):
                cov[x] += 1
    if len(boxes) < 6:
        return []
    xmin = int(min(b[0] for bx in boxes for b in bx))
    xmax = int(max(b[2] for bx in boxes for b in bx))
    for tol in (1, max(1, int(0.04 * len(boxes)))):   # d'abord strict, puis tolérant (titres)
        gutters = _scan_gutters(cov, boxes, xmin, xmax, tol)
        if gutters:
            return gutters
    return []


def _scan_gutters(cov, boxes, xmin, xmax, tol):
    gutters, x = [], xmin
    while x < xmax:
        if cov[x] <= tol:
            a = x
            while x < xmax and cov[x] <= tol:
                x += 1
            if x - a >= 6:
                # bandes horizontales (même hauteur) qui ont du texte des deux côtés du couloir
                left, right = set(), set()
                for bx in boxes:
                    for b in bx:
                        band = round((b[1] + b[3]) / 2 / 4)
                        if b[2] <= a + 1:
                            left.add(band)
                        elif b[0] >= x - 1:
                            right.add(band)
                both = len(left & right)
                if both >= max(4, 0.1 * len(boxes)):
                    gutters.append((a, x))
        x += 1
    return gutters


def _column_of(rect, gutters):
    cx = (rect.x0 + rect.x1) / 2
    col = 0
    for g0, g1 in gutters:
        if rect.x0 >= g1 - 1:
            col += 1
        elif rect.x1 <= g0 + 1:
            break
        else:
            return -1            # traverse une gouttière (titre centré…)
    return col if rect.x0 >= 0 and cx >= 0 else -1


def extract_units(page, pno, page_wide=False):
    """Zones de texte d'une page à texte natif.
    page_wide : couche OCR existante, souvent découpée en un bloc par ligne ou par mot ;
    on regroupe alors les lignes sur toute la page."""
    d = page.get_text("rawdict", flags=fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_MEDIABOX_CLIP)
    for b in d["blocks"]:
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                sp["text"] = _span_text(sp)
    containers = Containers(page)
    units, all_chunks = [], []
    gutters = []
    if not page_wide:
        hlines = [ln["spans"] for b in d["blocks"] if b.get("type") == 0 for ln in b["lines"]
                  if abs(ln["dir"][1]) <= 0.05 and ln["dir"][0] > 0]
        gutters = _find_gutters(hlines, page)
    if gutters:
        # mise en page en colonnes : regroupement par colonne, sur toute la page
        cols = {}
        for b in d["blocks"]:
            if b.get("type") != 0:
                continue
            for ln in b["lines"]:
                dx, dy = ln["dir"]
                if abs(dy) > 0.05 or dx < 0:
                    continue
                for c in _chunks_of_line(ln, gutters):
                    cols.setdefault(_column_of(c["rect"], gutters), []).append(c)
        for col, chunks in cols.items():
            # mots d'une même ligne éclatés en plusieurs morceaux (PDF « mot par mot ») : recollés
            merged = []
            for row in _rows_from_chunks(chunks):
                cur = [row[0]]
                for c in row[1:]:
                    if c["rect"].x0 - cur[-1]["rect"].x1 <= 6 * c["props"]["size"]:
                        cur.append(c)
                    else:
                        merged.append(_merge_chunks(cur))
                        cur = [c]
                merged.append(_merge_chunks(cur))
            for g in _group_rows(_rows_from_chunks(merged), containers, page.rect.width):
                u = _make_unit(g, pno, page, containers)
                u.col = col
                units.append(u)
        return units
    for b in d["blocks"]:
        if b.get("type") != 0:
            continue
        rows = []
        for ln in b["lines"]:
            dx, dy = ln["dir"]
            if abs(dy) > 0.05 or dx < 0:
                continue   # texte vertical / tourné : laissé tel quel
            ch = _chunks_of_line(ln)
            if ch:
                rows.append(ch)
                all_chunks.extend(ch)
        if not page_wide:
            for g in _group_rows(rows, containers, page.rect.width):
                units.append(_make_unit(g, pno, page, containers))
    if page_wide:
        # fusionne les morceaux d'une même ligne visuelle, puis regroupe en paragraphes
        merged = []
        for row in _rows_from_chunks(all_chunks):
            cur = [row[0]]
            for c in row[1:]:
                if c["rect"].x0 - cur[-1]["rect"].x1 <= 1.6 * c["props"]["size"]:
                    cur.append(c)
                else:
                    merged.append(_merge_chunks(cur))
                    cur = [c]
            merged.append(_merge_chunks(cur))
        for g in _group_rows(_rows_from_chunks(merged), None, page.rect.width, loose=True):
            units.append(_make_unit(g, pno, page, None))
    return units


def _merge_chunks(cs):
    if len(cs) == 1:
        return cs[0]
    r = fitz.Rect(cs[0]["rect"])
    for c in cs[1:]:
        r |= c["rect"]
    spans = [s for c in cs for s in (c["spans"] or [])]
    return {"text": " ".join(c["text"] for c in cs), "rect": r, "spans": spans,
            "props": _span_props(spans) if spans else cs[0]["props"]}


def _snap_sizes(units):
    """Taille de police bruitée (OCR) : on aligne sur le corps du texte."""
    sizes = [u.size for u in units for _ in range(max(1, len(u.text) // 20))]
    if sizes:
        body = statistics.median(sizes)
        for u in units:
            if abs(u.size - body) <= 0.3 * body:
                u.size = body


def extract_units_ocr(page, pno):
    """Zones de texte d'une page scannée (OCR)."""
    from .ocr import ocr_rows
    rows, rejected = ocr_rows(page, pno)
    units = [_make_unit(g, pno, page, None) for g in _group_rows(rows, None, page.rect.width, loose=True)]
    noise = [u for u in units if not looks_like_text(u.text)]
    units = [u for u in units if looks_like_text(u.text)]
    rejected = list(rejected) + [r for u in noise for r in u.line_rects]
    # morceaux de ligne écartés (OCR peu sûr) collés à une ligne traduite : à masquer aussi,
    # sinon ils resteraient visibles à côté de la traduction
    for rj in rejected:
        for u in units:
            hit = False
            for lr in u.line_rects:
                v = min(lr.y1, rj.y1) - max(lr.y0, rj.y0)
                gap = max(rj.x0 - lr.x1, lr.x0 - rj.x1)
                if v > 0.5 * min(lr.height, rj.height) and gap < 3 * lr.height:
                    u.extra_masks.append(rj)
                    hit = True
                    break
            if hit:
                break
    _snap_sizes(units)
    for u in units:
        u.scanned = True
    return units


def _visible_text_len(page):
    n = 0
    try:
        for span in page.get_texttrace():
            if span.get("type", 0) != 3 and span.get("opacity", 1) > 0:
                n += sum(1 for ch in span["chars"] if chr(ch[0]).strip())
    except Exception:  # noqa: BLE001
        n = len(page.get_text("text").strip())
    return n


_GOOD_WORD = re.compile(r"[^\W\d_]{2,}(?:['’\-][^\W\d_]+)*[.,;:!?)»]*$")


def has_text_layer(page) -> bool:
    """La page scannée contient-elle déjà une couche de texte OCR exploitable ?"""
    words = page.get_text("text").split()
    if len(words) < 8:
        return False
    good = sum(1 for w in words if _GOOD_WORD.match(w.lstrip("«(\"'")))
    if good / len(words) < 0.5:
        return False
    # mots collés (espaces absents dans la couche OCR) : couche inutilisable
    glued = sum(1 for w in words if len(w) >= 18 and w.isalpha())
    avg = sum(len(w) for w in words) / len(words)
    return glued / len(words) < 0.03 and avg < 9


def page_is_scan(page) -> bool:
    """Page dont le texte se lit sur une image ou un dessin, et non dans le texte du PDF :
    - scan (image pleine page), avec ou sans couche OCR invisible ;
    - image collée dans un PDF généré, accompagnée seulement d'un code-barres ou d'un en-tête ;
    - texte « vectorisé » (lettres converties en tracés : impression en PDF « comme image »).
    Contrôle : si le texte réel du PDF est trop peu abondant par rapport à ce qui est dessiné
    sur la page, la page passe à l'OCR."""
    visible = _visible_text_len(page)
    if visible >= 600:
        return False
    area = page.rect.width * page.rect.height
    covered = 0.0
    for img in page.get_image_info():
        r = fitz.Rect(img["bbox"]) & page.rect
        covered += r.width * r.height
    if covered > 0.5 * area and visible < 400:
        return True
    if covered > 0.25 * area and visible < 150:
        return True
    try:
        items = sum(len(d["items"]) for d in page.get_cdrawings())
    except Exception:  # noqa: BLE001
        items = 0
    # des milliers de petits tracés et presque pas de texte : lettres dessinées
    return items > 2000 and visible < 400


# --------------------------------------------------------------------------
# Réécriture
# --------------------------------------------------------------------------
def _limits(u, others, page):
    """Zone dans laquelle la traduction peut déborder sans recouvrir autre chose."""
    margin = 18
    right = page.rect.x1 - margin
    bottom = page.rect.y1 - margin
    for o in others:
        if o is u:
            continue
        r = o.rect
        v_overlap = min(r.y1, u.rect.y1) - max(r.y0, u.rect.y0) > 1
        h_overlap = min(r.x1, u.rect.x1) - max(r.x0, u.rect.x0) > 1
        if v_overlap and r.x0 >= u.rect.x1 - 1:
            right = min(right, r.x0 - 3)
        if h_overlap and r.y0 >= u.rect.y1 - 1:
            bottom = min(bottom, r.y0 - 1)
    if u.box is not None:
        right = min(right, u.box.x1 - 2)
        bottom = min(bottom, u.box.y1 - 1)
    right = max(right, u.rect.x1)
    bottom = max(bottom, u.rect.y1)
    return right, bottom


def _html(u: Unit, text: str):
    t = html.escape(text)
    if u.lead_bold and ":" in text[:45]:
        i = text.index(":") + 1
        t = f"<b>{html.escape(text[:i])}</b>{html.escape(text[i:])}"
    if u.bold:
        t = f"<b>{t}</b>"
    if u.italic:
        t = f"<i>{t}</i>"
    family = "serif" if u.serif else "sans-serif"
    css = (f"* {{margin:0; padding:0; font-family:{family}; font-size:{u.size:.1f}px;"
           f" line-height:1.12; color:{u.color}; text-align:{u.align};}}")
    return t, css


def write_unit(page, u: Unit, others):
    text = u.translation
    content, css = _html(u, text)
    right, bottom = _limits(u, others, page)
    base = fitz.Rect(u.rect.x0, u.rect.y0 - 0.5, u.rect.x1 + 1, u.rect.y1 + 1.5)
    if u.single_line:
        # une ligne : on autorise d'abord l'élargissement à droite (même hauteur)
        candidates = [
            (base, 1),
            (fitz.Rect(base.x0, base.y0, right, base.y1), 1),
            (fitz.Rect(base.x0, base.y0, right, max(base.y1, min(bottom, base.y1 + u.size * 1.3))), 0.85),
            (fitz.Rect(base.x0, base.y0, right, base.y1), 0.5),
        ]
    else:
        candidates = [
            (base, 1),
            (base, 0.9),
            (fitz.Rect(base.x0, base.y0, max(base.x1, min(right, base.x1 + 4)), bottom), 0.9),
            (fitz.Rect(base.x0, base.y0, max(base.x1, min(right, base.x1 + 4)), bottom), 0.55),
        ]
    if u.align == "center" and u.single_line:
        # garder le centrage : élargir symétriquement
        cx = (u.rect.x0 + u.rect.x1) / 2
        half = min(cx - 18, page.rect.x1 - 18 - cx)
        wide = fitz.Rect(cx - half, base.y0, cx + half, base.y1)
        candidates = [(base, 1), (wide, 1), (wide, 0.5)]
    for rect, scale_low in candidates:
        spare, scale = _htmlbox(page, rect, content, css, scale_low)
        if spare >= 0:
            return scale
    # dernier recours : réduction forte dans la zone élargie
    rect = fitz.Rect(base.x0, base.y0, right, bottom)
    spare, scale = _htmlbox(page, rect, content, css, 0)
    return scale


def _htmlbox(page, rect, content, css, scale_low):
    """insert_htmlbox, en contournant une erreur d'arrondi de PyMuPDF
    (« assert scale >= scale_low » avec scale = 0.8999999…)."""
    try:
        return page.insert_htmlbox(rect, content, css=css, scale_low=scale_low)
    except AssertionError:
        return page.insert_htmlbox(rect, content, css=css, scale_low=max(0, scale_low - 0.01))


UNCHANGED_NOTE = {
    "fr": "Page laissée telle quelle (déjà en français ou sans texte traduisible)",
    "nl": "Pagina ongewijzigd gelaten (reeds in het Nederlands of zonder vertaalbare tekst)",
}


def _header(page, tgt, ocr=False, unchanged=False):
    if unchanged:
        r = fitz.Rect(10, 1.5, page.rect.width - 10, 9)
        page.insert_htmlbox(r, html.escape(UNCHANGED_NOTE[tgt]),
                            css="* {font-family:sans-serif; font-size:5.5px; color:#666666; text-align:center;}")
        return
    note = HEADER_NOTE[tgt] + (OCR_NOTE[tgt] if ocr else "")
    r = fitz.Rect(10, 1.5, page.rect.width - 10, 9)
    page.insert_htmlbox(r, html.escape(note),
                        css="* {font-family:sans-serif; font-size:5.5px; color:#b00000; text-align:center;}")


# --------------------------------------------------------------------------
# Traitement d'un document
# --------------------------------------------------------------------------
class Result:
    def __init__(self):
        self.pages = 0
        self.scan_pages = []
        self.ocr_pages = []
        self.layer_pages = []
        self.same_lang_pages = []
        self.blank_pages = []
        self.units = 0
        self.flagged: list[Unit] = []
        self.outputs = []
        self.seconds = 0.0
        self.direction = ""


def translate_pdf(src_path, out_dir, make_translator, direction="auto",
                  bilingual=False, highlight=False, progress=None, cancel=None, force_ocr=False):
    """make_translator(pair) -> SegmentTranslator.  progress(fraction, message)."""
    t0 = time.time()
    progress = progress or (lambda f, m: None)
    res = Result()
    src_doc = fitz.open(src_path)
    if src_doc.needs_pass:
        raise ValueError("PDF protégé par mot de passe.")
    res.pages = len(src_doc)

    from . import ocr
    ocr_ok = ocr.available()
    progress(0.0, "Analyse de la mise en page…")
    pages_units, scans, ocr_pages, layer_pages = [], [], [], []
    n = max(1, len(src_doc))
    for pno, page in enumerate(src_doc):
        if cancel and cancel():
            raise InterruptedError("Annulé")
        if page_is_scan(page):
            if not force_ocr and has_text_layer(page):
                # PDF déjà passé à l'OCR : on réutilise sa couche de texte (bien plus rapide)
                progress(0.4 * pno / n, f"Page scannée {pno + 1}/{n} : texte OCR existant réutilisé…")
                units = [u for u in extract_units(page, pno, page_wide=True) if u.text.strip()]
                _snap_sizes(units)
                for u in units:
                    u.scanned = True
                pages_units.append(units)
                ocr_pages.append(pno)
                layer_pages.append(pno)
            elif ocr.page_is_blank(page):
                pages_units.append([])          # verso blanc : rien à lire
                res.blank_pages.append(pno)
            elif ocr_ok:
                progress(0.4 * pno / n, f"Lecture de la page scannée {pno + 1}/{n} (OCR)…")
                pages_units.append([u for u in extract_units_ocr(page, pno) if u.text.strip()])
                ocr_pages.append(pno)
            else:
                scans.append(pno)
                pages_units.append([])
        else:
            pages_units.append([u for u in extract_units(page, pno) if u.text.strip()])
    res.scan_pages = scans
    res.ocr_pages = ocr_pages
    res.layer_pages = layer_pages

    if direction == "auto":
        sample = " ".join(u.text for us in pages_units for u in us)[:20000]
        lang = detect_lang(sample)
        if lang is None:
            if not sample.strip():
                raise ValueError("Aucun texte lisible dans ce document (pages scannées sans OCR disponible).")
            raise ValueError("Langue du document non reconnue : choisissez le sens "
                             "(Français -> Néerlandais ou Néerlandais -> Français) manuellement.")
        direction = "fr-nl" if lang == "fr" else "nl-fr"
    res.direction = direction
    src_lang, tgt_lang = direction.split("-")

    # Zones déjà dans la langue cible (dossiers mixtes FR/NL) : laissées telles quelles
    skipped_pages = []
    for pno, units in enumerate(pages_units):
        page_text = " ".join(u.text for u in units)
        if units and clearly_lang(page_text, tgt_lang, min_hits=6) and not clearly_lang(page_text, src_lang, 3):
            skipped_pages.append(pno)
            pages_units[pno] = []
        else:
            # colonne entièrement dans la langue cible (document bilingue) : laissée telle quelle
            keep_cols = set()
            for col in {u.col for u in units if u.col is not None and u.col != -1}:
                ctext = " ".join(u.text for u in units if u.col == col)
                if clearly_lang(ctext, tgt_lang, min_hits=6) and not clearly_lang(ctext, src_lang, 3):
                    keep_cols.add(col)
            pages_units[pno] = [u for u in units if u.col not in keep_cols and not clearly_lang(u.text, tgt_lang)]
    res.same_lang_pages = skipped_pages

    progress(0.42, f"Chargement du modèle {direction.upper()}…")
    translator = make_translator(direction)
    if hasattr(translator, "learn_names"):
        translator.learn_names([u.text for us in pages_units for u in us], reset=True)

    # Traduction page par page (lot par page : bon compromis vitesse / suivi)
    for pno, units in enumerate(pages_units):
        if cancel and cancel():
            raise InterruptedError("Annulé")
        progress(0.45 + 0.45 * pno / n, f"Traduction page {pno + 1}/{n}…")

        def on_item(i, k, pno=pno):
            if cancel and cancel():
                raise InterruptedError("Annulé")
            progress(0.45 + 0.45 * (pno + i / max(k, 1)) / n,
                     f"Traduction page {pno + 1}/{n} – passage {i}/{k}…")
        translator.on_item = on_item
        if units:
            outs = translator.translate_paragraphs([u.text for u in units])
            for u, t in zip(units, outs):
                u.translation = t
                if t != u.text:
                    u.issues = check_translation(u.text, t)
        res.units += len(units)

    progress(0.92, "Composition du PDF traduit…")
    out_doc = fitz.open(src_path)
    for pno, page in enumerate(out_doc):
        units = [u for u in pages_units[pno] if u.translation and u.translation != u.text]
        if pno in ocr_pages and units:
            # page scannée : on retire l'éventuelle couche de texte invisible,
            # on masque le texte de l'image et on écrit la traduction par-dessus
            page.add_redact_annot(page.rect, fill=False)
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE,
                                  graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                                  text=fitz.PDF_REDACT_TEXT_REMOVE)
            for u in units:
                # on masque toute la zone (et pas ligne par ligne) : plus sûr quand la
                # géométrie de la couche OCR est approximative
                pad = 0.2 * u.size
                for lr in u.line_rects + [u.rect] + u.extra_masks:
                    page.draw_rect(fitz.Rect(lr.x0 - pad, lr.y0 - pad, lr.x1 + pad, lr.y1 + pad),
                                   color=None, fill=(1, 1, 1), overlay=True)
            for u in units:
                if highlight and u.issues:
                    page.draw_rect(u.rect, color=None, fill=(1, 0.93, 0.3), fill_opacity=0.45, overlay=True)
                write_unit(page, u, units)
        elif units:
            for u in units:
                for lr in u.line_rects:
                    inset = 0.12 * lr.height
                    r = fitz.Rect(lr.x0 - 0.3, lr.y0 + inset, lr.x1 + 0.3, lr.y1 - inset)
                    page.add_redact_annot(r, fill=False)
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE,
                                  graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                                  text=fitz.PDF_REDACT_TEXT_REMOVE)
            for u in units:
                if highlight and u.issues:
                    page.draw_rect(u.rect, color=None, fill=(1, 0.93, 0.3), fill_opacity=0.45, overlay=False)
                write_unit(page, u, units)
        if pno in scans:
            r = fitz.Rect(30, 14, page.rect.width - 30, 30)
            page.draw_rect(r, color=(0.8, 0, 0), fill=(1, 0.9, 0.9), width=0.8)
            page.insert_htmlbox(r + (4, 3, -4, -2), html.escape(SCAN_NOTE[tgt_lang]),
                                css="* {font-family:sans-serif; font-size:9px; color:#a00000; text-align:center;}")
        if pno not in res.blank_pages:
            _header(page, tgt_lang, ocr=pno in ocr_pages, unchanged=not units and pno not in scans)
        for u in pages_units[pno]:
            if u.issues:
                res.flagged.append(u)

    meta = out_doc.metadata or {}
    meta.update({"title": f"Traduction automatique {direction.upper()} – {os.path.basename(src_path)}",
                 "creator": f"Traducteur PV {__version__} – {CREDIT}",
                 "producer": f"Traducteur PV {__version__} – "
                             f"{(getattr(translator.engine, 'info', {}) or {}).get('modele', 'Opus-MT')}"})
    out_doc.set_metadata(meta)

    base = os.path.splitext(os.path.basename(src_path))[0]
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{base}_{tgt_lang.upper()}.pdf")
    # chaque zone réécrite embarque sa police : on fusionne/sous-ensemble pour garder un
    # fichier de taille comparable à l'original
    try:
        out_doc.subset_fonts()
    except Exception:  # noqa: BLE001
        pass
    out_doc.save(out_path, garbage=4, deflate=True, use_objstms=1)
    res.outputs.append(out_path)

    if bilingual:
        progress(0.96, "Création de la version bilingue…")
        bi = fitz.open()
        gap = 12
        for pno in range(len(src_doc)):
            r0 = src_doc[pno].rect
            r1 = out_doc[pno].rect
            h = max(r0.height, r1.height)
            p = bi.new_page(width=r0.width + r1.width + gap, height=h)
            p.show_pdf_page(fitz.Rect(0, 0, r0.width, r0.height), src_doc, pno)
            p.show_pdf_page(fitz.Rect(r0.width + gap, 0, r0.width + gap + r1.width, r1.height), out_doc, pno)
            p.draw_line((r0.width + gap / 2, 0), (r0.width + gap / 2, h), color=(0.6, 0.6, 0.6), width=0.5)
        bi_path = os.path.join(out_dir, f"{base}_{src_lang.upper()}-{tgt_lang.upper()}_bilingue.pdf")
        bi.save(bi_path, garbage=4, deflate=True, use_objstms=1)
        res.outputs.append(bi_path)

    res.seconds = time.time() - t0
    rep_path = os.path.join(out_dir, f"{base}_{tgt_lang.upper()}_rapport.txt")
    write_report(rep_path, src_path, res, translator)
    res.outputs.append(rep_path)
    progress(1.0, "Terminé")
    return res


def write_report(path, src_path, res: Result, translator):
    s, t = res.direction.split("-")
    info = getattr(translator.engine, "info", {}) or {}
    lines = [
        "TRADUCTEUR PV – rapport de traduction automatique",
        f"Traducteur PV {__version__} – {CREDIT}",
        "=" * 60,
        f"Document source : {os.path.basename(src_path)}",
        f"Sens            : {LANG_LABEL[s]} → {LANG_LABEL[t]}",
        f"Modèle          : {info.get('modele', 'Opus-MT')}",
        f"Pages           : {res.pages}  (scannées : {len(res.ocr_pages)}, dont "
        f"{len(res.layer_pages)} avec texte OCR existant réutilisé ; "
        f"scannées non traduites : {len(res.scan_pages)})",
        f"Zones traduites : {res.units}",
        f"Durée           : {res.seconds:.0f} s",
        "",
        "AVERTISSEMENT : traduction automatique destinée à la compréhension du document.",
        "Elle ne remplace pas une traduction par un traducteur juré : toute pièce de procédure",
        "officielle à joindre au dossier ou à communiquer à une partie doit être traduite",
        "par un traducteur juré.",
        "",
    ]
    if res.scan_pages:
        lines.append("Pages scannées non traduites : " + ", ".join(str(p + 1) for p in res.scan_pages))
        lines.append("")
    if res.blank_pages:
        lines.append(f"Pages blanches ignorées : {len(res.blank_pages)}")
    try:
        from .ocr import last_engine
        precise = [p + 1 for p in res.ocr_pages if last_engine.get(p) == "onnxtr"]
        if precise:
            lines.append("Pages relues par l'OCR précis (lecture rapide jugée insuffisante) : "
                         + ", ".join(map(str, precise)))
    except Exception:  # noqa: BLE001
        pass
        lines.append("")
    if res.same_lang_pages:
        lines.append(f"Pages déjà en {LANG_LABEL[t]}, laissées telles quelles : "
                     + ", ".join(str(p + 1) for p in res.same_lang_pages))
        lines.append("")
    lines.append(f"PASSAGES À VÉRIFIER ({len(res.flagged)}) – surlignés en jaune dans le PDF traduit")
    lines.append("-" * 60)
    for u in res.flagged:
        lines.append(f"[page {u.page + 1}] " + " | ".join(u.issues))
        lines.append(f"  Source     : {u.text}")
        lines.append(f"  Traduction : {u.translation}")
        lines.append("")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines))
