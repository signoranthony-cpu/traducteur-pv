"""Ligne de commande : python -m pvtrad.cli fichier.pdf|fichier.docx|archive.zip [--sens fr-nl|nl-fr|auto] [--sortie DOSSIER]"""

import argparse
import os
import sys

from .engine import SegmentTranslator
from .pdfproc import translate_pdf


def main(argv=None):
    from . import CREDIT, __version__
    ap = argparse.ArgumentParser(prog="traducteur-pv",
                                 description=f"Traducteur PV {__version__} – {CREDIT}")
    ap.add_argument("pdf", nargs="+")
    ap.add_argument("--sens", default="auto", choices=["auto", "fr-nl", "nl-fr"])
    ap.add_argument("--sortie", default=None, help="dossier de sortie (défaut : à côté du PDF)")
    ap.add_argument("--bilingue", action="store_true", help="créer aussi la version bilingue (PDF)")
    ap.add_argument("--surligner", action="store_true", help="surligner les passages à vérifier")
    ap.add_argument("--forcer-ocr", action="store_true", help="ignorer la couche OCR existante")
    ap.add_argument("--simulation", action="store_true", help="test de mise en page sans modèle")
    ap.add_argument("--beam", type=int, default=4)
    a = ap.parse_args(argv)

    cache = {}

    def make(pair):
        if pair not in cache:
            cache[pair] = SegmentTranslator(pair, mock=a.simulation, beam_size=a.beam)
        return cache[pair]

    prog = lambda f, m: print(f"  [{f:4.0%}] {m}", flush=True)  # noqa: E731

    def one(path, out_dir, progress=prog):
        if path.lower().endswith(".docx"):
            from .docxproc import translate_docx
            res = translate_docx(path, out_dir, make, direction=a.sens, highlight=a.surligner, progress=progress)
            print(f"  {res.direction}: {res.paragraphs} paragraphes, {res.units} traduits, "
                  f"{len(res.flagged)} à vérifier, {res.seconds:.1f} s")
        else:
            res = translate_pdf(path, out_dir, make, direction=a.sens, bilingual=a.bilingue,
                                highlight=a.surligner, force_ocr=a.forcer_ocr, progress=progress)
            print(f"  {res.direction}: {res.pages} p., {res.units} zones, "
                  f"{len(res.flagged)} à vérifier, {res.seconds:.1f} s")
        return res

    rc = 0
    for doc in a.pdf:
        out_dir = a.sortie or os.path.join(os.path.dirname(os.path.abspath(doc)), "traductions")
        print(f"\n=== {doc}")
        try:
            if doc.lower().endswith(".zip"):
                from .archive import translate_zip
                out_zip, results = translate_zip(doc, out_dir, one, progress=prog, log=print)
                for name, r in results:
                    if isinstance(r, Exception):
                        rc = 1
                        print(f"  ERREUR ({name}) :", r, file=sys.stderr)
                if out_zip:
                    print("  ->", out_zip)
            else:
                for o in one(doc, out_dir).outputs:
                    print("  ->", o)
        except Exception as e:  # noqa: BLE001
            rc = 1
            print("  ERREUR :", e, file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())
