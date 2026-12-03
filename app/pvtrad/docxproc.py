"""Traduction d'un document Word (.docx) en conservant la mise en forme.

Chaque paragraphe (corps, tableaux, zones de texte, en-têtes et pieds de page) est traduit
d'un bloc. Le texte traduit reprend la mise en forme de son paragraphe ; quand un paragraphe
commence par un intitulé dans une autre mise en forme (« Déclaration : » en gras), cet
intitulé est traduit séparément et garde sa mise en forme.
"""

import os
import time

from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from . import CREDIT, LANG_LABEL, __version__
from .textutils import check_translation, clearly_lang, detect_lang

W_P, W_R, W_T = qn("w:p"), qn("w:r"), qn("w:t")
NOTE = {
    "fr": "TRADUCTION AUTOMATIQUE NON OFFICIELLE – à vérifier – ne remplace pas une traduction jurée",
    "nl": "NIET-OFFICIËLE AUTOMATISCHE VERTALING – te controleren – vervangt geen beëdigde vertaling",
}


class DocxResult:
    def __init__(self):
        self.paragraphs = 0
        self.units = 0
        self.flagged = []
        self.outputs = []
        self.seconds = 0.0
        self.direction = ""
        self.same_lang = 0


def _runs(p):
    """Runs de texte directs du paragraphe (y compris dans les liens et révisions)."""
    out = []
    for child in p:
        if child.tag == W_R:
            out.append(child)
        elif child.tag in (qn("w:hyperlink"), qn("w:ins"), qn("w:smartTag"), qn("w:fldSimple")):
            out.extend(c for c in child if c.tag == W_R)
    return out


def _run_text(r):
    parts = []
    for c in r:
        if c.tag == W_T:
            parts.append(c.text or "")
        elif c.tag == qn("w:tab"):
            parts.append("\t")
        elif c.tag in (qn("w:br"), qn("w:cr")):
            parts.append("\n")
    return "".join(parts)


def _fmt_key(r):
    rpr = r.find(qn("w:rPr"))
    if rpr is None:
        return ""
    keep = [c for c in rpr if c.tag not in (qn("w:lang"), qn("w:noProof"), qn("w:rFonts"),
                                             qn("w:szCs"), qn("w:bCs"), qn("w:iCs"))]
    return "".join(sorted(c.tag + str(sorted(c.attrib.items())) for c in keep))


def _set_run_text(r, text):
    """Remplace le texte d'un run (garde images, champs et mise en forme)."""
    for c in list(r):
        if c.tag in (W_T, qn("w:tab"), qn("w:br"), qn("w:cr")):
            r.remove(c)
    if text:
        lines = text.split("\n")
        for i, line in enumerate(lines):
            if i:
                r.append(OxmlElement("w:br"))
            t = OxmlElement("w:t")
            t.set(qn("xml:space"), "preserve")
            t.text = line
            r.append(t)


def _highlight(r):
    rpr = r.find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        r.insert(0, rpr)
    h = OxmlElement("w:highlight")
    h.set(qn("w:val"), "yellow")
    rpr.append(h)


def _all_paragraphs(doc):
    parts = [doc.element.body]
    for s in doc.sections:
        for hf in (s.header, s.footer, s.first_page_header, s.first_page_footer,
                   s.even_page_header, s.even_page_footer):
            try:
                if not hf.is_linked_to_previous:
                    parts.append(hf._element)
            except Exception:  # noqa: BLE001
                pass
    seen = set()
    for part in parts:
        for p in part.iter(W_P):
            if id(p) not in seen:
                seen.add(id(p))
                yield p


class _Item:
    __slots__ = ("runs", "text", "translation", "issues", "lead", "lead_runs")

    def __init__(self, runs, text):
        self.runs, self.text = runs, text
        self.translation, self.issues, self.lead, self.lead_runs = "", [], None, []


def translate_docx(src_path, out_dir, make_translator, direction="auto", highlight=False,
                   progress=None, cancel=None):
    t0 = time.time()
    progress = progress or (lambda f, m: None)
    res = DocxResult()
    doc = Document(src_path)

    progress(0.0, "Lecture du document Word…")
    items = []
    for p in _all_paragraphs(doc):
        runs = [r for r in _runs(p) if _run_text(r)]
        if not runs:
            continue
        text = "".join(_run_text(r) for r in runs)
        if not text.strip():
            continue
        it = _Item(runs, text)
        # intitulé de début dans une mise en forme différente, terminé par « : »
        k0 = _fmt_key(runs[0])
        lead_runs = []
        for r in runs:
            if _fmt_key(r) == k0:
                lead_runs.append(r)
            else:
                break
        lead = "".join(_run_text(r) for r in lead_runs)
        if 0 < len(lead_runs) < len(runs) and lead.strip().endswith(":") and len(lead) <= 60:
            it.lead, it.lead_runs = lead, lead_runs
        items.append(it)
    res.paragraphs = len(items)

    if direction == "auto":
        lang = detect_lang(" ".join(i.text for i in items)[:20000])
        if lang is None:
            raise ValueError("Langue du document non reconnue : choisissez le sens manuellement.")
        direction = "fr-nl" if lang == "fr" else "nl-fr"
    res.direction = direction
    src_lang, tgt_lang = direction.split("-")

    todo = []
    for it in items:
        if clearly_lang(it.text, tgt_lang):
            res.same_lang += 1
            continue
        todo.append(it)
    res.units = len(todo)

    progress(0.05, f"Chargement du modèle {direction.upper()}…")
    tr = make_translator(direction)
    if hasattr(tr, "learn_names"):
        tr.learn_names([line for it in todo for line in it.text.split("\n")], reset=True)

    # textes à traduire : intitulé et suite séparément quand il y a un intitulé
    texts = []
    for it in todo:
        if it.lead:
            texts.append(it.lead.strip())
            texts.append(it.text[len(it.lead):].strip())
        else:
            texts.append(it.text)
    outs, step = [], 40
    for i in range(0, len(texts), step):
        if cancel and cancel():
            raise InterruptedError("Annulé")
        progress(0.08 + 0.85 * i / max(1, len(texts)), f"Traduction {i}/{len(texts)} paragraphes…")
        # les retours à la ligne internes sont traduits ligne par ligne
        chunk = texts[i:i + step]
        flat, idx = [], []
        for t in chunk:
            lines = t.split("\n")
            idx.append(len(lines))
            flat.extend(lines)
        tr_flat = tr.translate_paragraphs([l if l.strip() else l for l in flat])
        pos = 0
        for n in idx:
            outs.append("\n".join(tr_flat[pos:pos + n]))
            pos += n

    progress(0.94, "Écriture du document traduit…")
    k = 0
    for it in todo:
        if it.lead:
            lead_t, body_t = outs[k], outs[k + 1]
            k += 2
            it.translation = (lead_t + " " + body_t).strip()
            if not lead_t.rstrip().endswith(":"):
                lead_t = lead_t.rstrip() + " :"
            _set_run_text(it.lead_runs[0], lead_t + " ")
            for r in it.lead_runs[1:]:
                _set_run_text(r, "")
            rest = it.runs[len(it.lead_runs):]
            _set_run_text(rest[0], body_t)
            for r in rest[1:]:
                _set_run_text(r, "")
        else:
            it.translation = outs[k]
            k += 1
            _set_run_text(it.runs[0], it.translation)
            for r in it.runs[1:]:
                _set_run_text(r, "")
        it.issues = check_translation(it.text, it.translation) if it.translation != it.text else []
        if it.issues:
            res.flagged.append(it)
            if highlight:
                for r in it.runs:
                    _highlight(r)

    # mention en tête de document
    body = doc.element.body
    first = body.find(W_P)
    note_p = OxmlElement("w:p")
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    col = OxmlElement("w:color")
    col.set(qn("w:val"), "B00000")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "14")
    rpr.append(col)
    rpr.append(sz)
    r.append(rpr)
    t = OxmlElement("w:t")
    t.text = NOTE[tgt_lang]
    r.append(t)
    note_p.append(r)
    if first is not None:
        first.addprevious(note_p)
    else:
        body.insert(0, note_p)

    doc.core_properties.title = f"Traduction automatique {direction.upper()} – {os.path.basename(src_path)}"
    doc.core_properties.comments = f"Traducteur PV {__version__} ({CREDIT}) – traduction automatique non officielle"

    base = os.path.splitext(os.path.basename(src_path))[0]
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{base}_{tgt_lang.upper()}.docx")
    doc.save(out_path)
    res.outputs.append(out_path)
    res.seconds = time.time() - t0

    rep = os.path.join(out_dir, f"{base}_{tgt_lang.upper()}_rapport.txt")
    lines = [
        "TRADUCTEUR PV – rapport de traduction automatique (Word)",
        f"Traducteur PV {__version__} – {CREDIT}",
        "=" * 60,
        f"Document source : {os.path.basename(src_path)}",
        f"Sens            : {LANG_LABEL[src_lang]} → {LANG_LABEL[tgt_lang]}",
        f"Paragraphes     : {res.paragraphs} (traduits : {res.units} ; déjà en {LANG_LABEL[tgt_lang]} : {res.same_lang})",
        f"Durée           : {res.seconds:.0f} s",
        "",
        "AVERTISSEMENT : traduction automatique destinée à la compréhension du document.",
        "Elle ne remplace pas une traduction par un traducteur juré : toute pièce de procédure",
        "officielle à joindre au dossier ou à communiquer à une partie doit être traduite",
        "par un traducteur juré.",
        "",
        f"PASSAGES À VÉRIFIER ({len(res.flagged)})",
        "-" * 60,
    ]
    for it in res.flagged:
        lines += [" | ".join(it.issues), f"  Source     : {it.text}", f"  Traduction : {it.translation}", ""]
    with open(rep, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines))
    res.outputs.append(rep)
    progress(1.0, "Terminé")
    return res
