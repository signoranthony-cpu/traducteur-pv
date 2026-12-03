"""Tests de non-régression sans modèle de traduction (traduction simulée).

    python tests/make_pv.py tests/data          # génère des PV fictifs
    python tests/run_tests.py

Vérifie : extraction/mise en page PDF, OCR (si tessdata présent), Word, mémoire de
traduction, protection des noms, contrôles qualité.
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "app"))

from pvtrad.engine import SegmentTranslator  # noqa: E402
from pvtrad.textutils import check_translation  # noqa: E402


class Echo:
    info = {"modele": "écho (test)"}

    def translate_batch(self, xs):
        return ["[T] " + x for x in xs]


def tr(pair):
    t = SegmentTranslator(pair, mock=True)
    t.engine = Echo()
    return t


def test_memory_and_names():
    t = tr("nl-fr")
    out = t.translate_paragraphs([
        "Verdachte", "Vrouwelijk - gescheiden - Zonder beroep", "Aard vaststelling : Aangifte",
        "AOUAM Nadira", "Plaats en datum geboorte : Zwevezele, 02/11/1963",
        "Hoofdstuk 3. Dader van het misdrijf", "een geldboete van 2.080.000 euro",
    ])
    assert out[0] == "Suspect", out[0]
    assert out[1] == "Féminin - divorcé(e) - Sans profession", out[1]
    assert out[2].startswith("Nature de la constatation") and "Plainte" in out[2], out[2]
    assert out[3] == "AOUAM Nadira", out[3]
    assert "Zwevezele" in out[4], out[4]
    assert out[5] == "Chapitre 3. Auteur de l'infraction", out[5]
    assert "2.080.000" in out[6], out[6]


def test_checks():
    assert check_translation("op woensdag 05/01/2022", "le jeudi 5 janvier 2022")      # jour différent
    assert not check_translation("op 05/01/2022", "le 5 janvier 2022")                   # même date
    assert check_translation("Ik heb hem niet gezien.", "Je l'ai vu.")                    # négation perdue
    assert not check_translation("de niet-retroactiviteit", "la non-rétroactivité")


def test_documents():
    from pvtrad.pdfproc import translate_pdf
    data = os.path.join(HERE, "data")
    if not os.path.isdir(data):
        print("  (pas de tests/data : lancez tests/make_pv.py tests/data)")
        return
    out = tempfile.mkdtemp()
    for name in sorted(os.listdir(data)):
        p = os.path.join(data, name)
        if name.endswith(".pdf"):
            r = translate_pdf(p, out, tr, bilingual=True)
            assert r.units > 0, name
            print(f"  {name}: {r.pages} p., {r.units} zones")
        elif name.endswith(".docx"):
            from pvtrad.docxproc import translate_docx
            r = translate_docx(p, out, tr)
            print(f"  {name}: {r.units} paragraphes")


def test_zip():
    """Archive avec sous-dossier, zip imbriqué, chemin dangereux et fichiers ignorés."""
    import tempfile, zipfile
    from pvtrad.archive import translate_zip
    from pvtrad.pdfproc import translate_pdf
    data = os.path.join(HERE, "data")
    tmp = tempfile.mkdtemp()
    inner = os.path.join(tmp, "inner.zip")
    with zipfile.ZipFile(inner, "w") as z:
        z.write(os.path.join(data, "PV_test_NL.pdf"), "b/PV_test_NL.pdf")
    src = os.path.join(tmp, "lot.zip")
    with zipfile.ZipFile(src, "w") as z:
        z.write(os.path.join(data, "PV_test_FR.pdf"), "dossier é/PV_test_FR.pdf")
        z.write(inner, "annexes.zip")
        z.writestr("../hors.pdf", "x")
        z.writestr("__MACOSX/._x.pdf", "x")
        z.writestr("lisez.txt", "x")
    tr = lambda pair: SegmentTranslator(pair, mock=True)  # noqa: E731
    out_zip, results = translate_zip(src, os.path.join(tmp, "out"),
                                     lambda f, o, p: translate_pdf(f, o, tr, progress=p))
    names = zipfile.ZipFile(out_zip).namelist()
    assert len(results) == 2 and not any(isinstance(r, Exception) for _, r in results), results
    assert "dossier é/PV_test_FR_NL.pdf" in names and "annexes/b/PV_test_NL_FR.pdf" in names, names
    assert not any("hors" in n for n in names)


def test_gui_names():
    """Aucune méthode de la fenêtre ne doit masquer une méthode interne de tkinter
    (0.18 : « _options » empêchait la fenêtre de s'ouvrir)."""
    import re
    try:
        import tkinter as tk
    except ImportError:
        print("  (tkinter absent : test ignoré)")
        return
    src = open(os.path.join(HERE, "..", "app", "pvtrad", "gui.py"), encoding="utf-8").read()
    body = src[src.index("class App(tk.Tk):"):]
    names = set(re.findall(r"^    def (\w+)\(", body, re.M)) | set(re.findall(r"self\.(\w+)\s*[:=]", body))
    clash = (names & set(dir(tk.Tk))) - {"__init__"}
    assert not clash, clash


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK", name)
