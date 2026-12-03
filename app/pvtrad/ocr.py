"""Reconnaissance de texte (OCR) locale pour les pages scannées.

Stratégie hybride :
- Tesseract 5 (rapide) lit chaque page ;
- si la lecture est de qualité médiocre (polices difficiles, fonds gris, impressions
  d'écran de documents d'identité…), la page est relue par OnnxTR (plus lent, plus précis).
"""

import glob
import importlib.util
import os
import re
import statistics
import threading

import pymupdf as fitz

from . import MODELS_DIR, OCR_EXT_DIR

# Aucun accès réseau : les bibliothèques d'OCR ne doivent jamais tenter de télécharger
# un modèle ni d'envoyer de télémétrie (les modèles sont fournis dans modeles\ocr).
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["DO_NOT_TRACK"] = "1"

TESSDATA = os.path.join(MODELS_DIR, "ocr", "tessdata")
LANGS = "nld+fra"
DPI = 300
MIN_LINE_CONF = 0.60          # lignes moins sûres : « bruit » (photo, capture tournée, tampon)
_API = None
_LOCK = threading.Lock()


# modèles OnnxTR : extension « OCR précis » (0.20+), sinon ancien emplacement
ONNX_DIR = os.path.join(OCR_EXT_DIR, "modeles")
if not glob.glob(os.path.join(ONNX_DIR, "*.onnx")):
    ONNX_DIR = os.path.join(MODELS_DIR, "ocr", "onnxtr")
_PRED = None
last_engine = {}          # numéro de page -> moteur utilisé (pour le rapport)


def available() -> bool:
    return tess_available() or onnx_available()


def tess_available() -> bool:
    return all(os.path.exists(os.path.join(TESSDATA, f"{l}.traineddata")) for l in LANGS.split("+"))


def onnx_available() -> bool:
    """OCR précis installé : modèles présents et bibliothèque OnnxTR importable."""
    try:
        lib = importlib.util.find_spec("onnxtr") is not None
    except (ImportError, ValueError):
        lib = False
    return lib and bool(glob.glob(os.path.join(ONNX_DIR, "*fast_base*.onnx"))) and bool(
        glob.glob(os.path.join(ONNX_DIR, "parseq*.onnx")))


def _predictor():
    global _PRED
    if _PRED is None:
        import glob
        from onnxtr.models import fast_base, ocr_predictor, parseq
        det_path = glob.glob(os.path.join(ONNX_DIR, "*fast_base*.onnx"))[0]
        rec_path = glob.glob(os.path.join(ONNX_DIR, "parseq*.onnx"))[0]
        _PRED = ocr_predictor(det_arch=fast_base(model_path=det_path),
                              reco_arch=parseq(model_path=rec_path),
                              assume_straight_pages=True, detect_orientation=False,
                              detect_language=False)
    return _PRED


def _onnx_lines(page, dpi=DPI):
    """Lignes OnnxTR : liste de dict(words, confs)."""
    import numpy as np
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csRGB, alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3).copy()
    res = _predictor()([img])
    W, H = page.rect.width, page.rect.height
    mat = page.derotation_matrix
    lines = []
    for block in res.pages[0].blocks:
        for line in block.lines:
            words, confs = [], []
            for w in line.words:
                (x0, y0), (x1, y1) = w.geometry
                if w.value.strip():
                    words.append((w.value, fitz.Rect(x0 * W, y0 * H, x1 * W, y1 * H) * mat))
                    confs.append(float(getattr(w, "confidence", 1.0)))
            if words:
                lines.append({"words": words, "confs": confs})
    return lines


def _quality(lines):
    """(confiance moyenne pondérée par la longueur, part de lignes douteuses)."""
    if not lines:
        return 0.0, 1.0
    tot = sum(len(w) for ln in lines for w, _ in ln["words"]) or 1
    wconf = sum(c * len(w) for ln in lines for (w, _), c in zip(ln["words"], ln["confs"])) / tot
    bad = sum(1 for ln in lines if statistics.mean(ln["confs"]) < MIN_LINE_CONF) / len(lines)
    return wconf, bad


def _api():
    global _API
    if _API is None:
        from tesserocr import PSM, PyTessBaseAPI
        _API = PyTessBaseAPI(path=TESSDATA + os.sep, lang=LANGS, psm=PSM.AUTO)
    return _API


def page_is_blank(page) -> bool:
    """Page sans encre (verso blanc d'un scan) : rien à lire."""
    # 72 ppp et seuil clair : un texte fin ou pâle doit compter comme de l'encre
    pix = page.get_pixmap(dpi=72, colorspace=fitz.csGRAY, alpha=False)
    s = pix.samples
    if not s:
        return True
    ink = sum(1 for b in s if b < 200)
    return ink / len(s) < 0.002


def ocr_page(page, dpi: int = DPI, pno=None):
    """Renvoie (lignes, lignes_écartées, facteur_taille) en coordonnées PDF."""
    engine, factor = "tesseract", 1.15
    lines = _tess_lines(page, dpi) if tess_available() else []
    wconf, bad = _quality(lines)
    if onnx_available() and (not lines or ((wconf < 0.85 or bad > 0.2) and bad < 0.6)):
        lines = _onnx_lines(page, dpi)
        engine, factor = "onnxtr", 1.05
    if pno is not None:
        last_engine[pno] = engine
    return _select(lines) + (factor,)


def _tess_lines(page, dpi):
    from PIL import Image
    from tesserocr import RIL

    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    scale = 72.0 / dpi
    mat = page.derotation_matrix
    lines, rejected = [], []
    with _LOCK:
        api = _api()
        api.SetImage(img)
        api.Recognize()
        it = api.GetIterator()
        cur = None
        while True:
            if it.IsAtBeginningOf(RIL.TEXTLINE):
                if cur and cur["words"]:
                    lines.append(cur)
                cur = {"words": [], "confs": []}
            word = it.GetUTF8Text(RIL.WORD)
            box = it.BoundingBox(RIL.WORD)
            if word and word.strip() and box and cur is not None:
                x0, y0, x1, y1 = box
                r = fitz.Rect(x0 * scale, y0 * scale, x1 * scale, y1 * scale) * mat
                cur["words"].append((word.strip(), r))
                cur["confs"].append(it.Confidence(RIL.WORD) / 100.0)
            if not it.Next(RIL.WORD):
                break
        if cur and cur["words"]:
            lines.append(cur)
    return lines


def _select(lines):
    """Écarte les lignes douteuses ; renvoie (lignes gardées, rectangles écartés)."""
    rejected = []
    kept = []
    heights = [statistics.median(w[1].height for w in ln["words"]) for ln in lines] or [10]
    body_h = statistics.median(heights)
    for ln, h in zip(lines, heights):
        r = fitz.Rect(ln["words"][0][1])
        for _, wr in ln["words"][1:]:
            r |= wr
        ln["rect"] = r
        ln["conf"] = statistics.mean(ln["confs"])
        # texte tourné (captures d'écran, photos) : boîtes hautes et étroites, ou démesurées
        vertical = sum(1 for w, wr in ln["words"] if len(w) >= 3 and wr.height > wr.width)
        if (ln["conf"] < MIN_LINE_CONF or vertical > len(ln["words"]) / 3
                or (h > 2.2 * body_h and len(lines) > 5 and ln["conf"] < 0.85)):
            rejected.append(r)
        else:
            kept.append(ln)
    return kept, rejected


def ocr_rows(page, pno=None):
    """Lignes OCR -> rangées de morceaux (même structure que pour le texte natif)."""
    lines, rejected, factor = ocr_page(page, pno=pno)
    chunks = []
    for ln in lines:
        words = sorted(ln["words"], key=lambda w: w[1].x0)
        h = statistics.median(w[1].height for w in words)
        cur = [words[0]]
        for w in words[1:]:
            if w[1].x0 - cur[-1][1].x1 > 2.5 * h:
                chunks.append(_mk_chunk(cur, h, factor))
                cur = [w]
            else:
                cur.append(w)
        chunks.append(_mk_chunk(cur, h, factor))
    chunks = [c for c in chunks if c is not None]
    # regroupe en rangées les morceaux qui se chevauchent verticalement
    chunks.sort(key=lambda c: (c["rect"].y0 + c["rect"].y1) / 2)
    rows = []
    for c in chunks:
        cy = (c["rect"].y0 + c["rect"].y1) / 2
        if rows:
            last = rows[-1]
            if min(x["rect"].y0 for x in last) < cy < max(x["rect"].y1 for x in last):
                last.append(c)
                continue
        rows.append([c])
    out = []
    for r in rows:
        r.sort(key=lambda c: c["rect"].x0)
        merged = [r[0]]
        for c in r[1:]:
            prev = merged[-1]
            if c["rect"].x0 - prev["rect"].x1 <= 2.5 * max(prev["props"]["size"], c["props"]["size"]) / 1.05:
                merged[-1] = {"text": prev["text"] + " " + c["text"], "rect": prev["rect"] | c["rect"],
                              "spans": None, "props": prev["props"]}
            else:
                merged.append(c)
        out.append(merged)
    return out, rejected


_OCR_FIX = [(re.compile(r"\bPRO\s*[JI1l|]?\s?USTITIA\b"), "PRO JUSTITIA")]


def _clean_words(words):
    """Bords de cadres lus comme des caractères : « [BETROKKENE(N) », « (VEILIGHEIDSFOUILLE »,
    « Wijk | » -> on retire le caractère parasite (et les « mots » qui ne sont que cela).
    Renvoie (mots, indices des mots raccourcis : leur boîte inclut le trait du cadre)."""
    words = [w for w in words if not (len(w[0]) <= 2 and set(w[0]) <= set("|[]{}!"))]
    trimmed = set()
    if not words:
        return words, trimmed
    text = " ".join(w[0] for w in words)
    first, last = words[0][0], words[-1][0]
    if first[:1] in "[{|" or (first[:1] == "(" and ")" not in text):
        if len(first) > 1:
            words[0] = (first[1:].lstrip("|"), words[0][1])
            trimmed.add(0)
    if last[-1:] in "]}|" and not (last[-1:] == "]" and "[" in text):
        if len(last) > 1:
            words[-1] = (last[:-1].rstrip("|"), words[-1][1])
            trimmed.add(len(words) - 1)
    return words, trimmed


def _mk_chunk(words, h, factor=1.15):
    words, trimmed = _clean_words(list(words))
    if not words:
        return None
    # hauteur propre au morceau (une ligne Tesseract peut mêler un grand titre et du petit texte) ;
    # un mot collé à un trait de cadre a une boîte trop haute (le trait dépasse les lettres)
    hs = [w[1].height for i, w in enumerate(words) if i not in trimmed]
    if hs:
        # hauteurs très disparates (boîte de mot gonflée par un logo, un trait) : la plus petite
        h = min(hs) if max(hs) > 1.8 * min(hs) else statistics.median(hs)
    else:
        h = min(h, statistics.median(w[1].height for w in words) * 0.45)
    r = fitz.Rect(words[0][1])
    for _, wr in words[1:]:
        r |= wr
    text = " ".join(w[0] for w in words)
    for pat, rep in _OCR_FIX:
        text = pat.sub(rep, text)
    # hauteur des boîtes de mots Tesseract ≈ hauteur des capitales/ascendantes
    size = round(max(6.0, min(28.0, h * factor)) * 2) / 2
    return {"text": text, "rect": r, "spans": None,
            "props": dict(size=size, bold=False, italic=False, serif=False, color="#000000")}
