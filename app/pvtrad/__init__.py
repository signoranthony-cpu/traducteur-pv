"""Traducteur PV — traduction locale FR <-> NL de PDF judiciaires (version test, Opus-MT)."""

__version__ = "0.20.0-test"
AUTHOR = "Anthony Signor"
CREDIT = f"Conception : {AUTHOR}"

import os
import re
import sys

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(APP_DIR)
MODELS_DIR = os.path.join(ROOT_DIR, "modeles")
GLOSSARY_DIR = os.path.join(APP_DIR, "glossaires")

# Extension « OCR précis » (OnnxTR) : téléchargée au premier démarrage dans extensions\ocr-precis
# (bibliothèques dans site-packages, modèles dans modeles), ou fournie dans le paquet complet.
OCR_EXT_DIR = os.path.join(ROOT_DIR, "extensions", "ocr-precis")
_ext_sp = os.path.join(OCR_EXT_DIR, "site-packages")
if os.path.isdir(_ext_sp) and _ext_sp not in sys.path:
    sys.path.append(_ext_sp)


def release_tag(version=None):
    """Nom de la release GitHub d'une version : « 0.19.0-test » -> « 0.19 »."""
    v = (version or __version__).split("-")[0]
    return re.sub(r"\.0$", "", v)

PAIRS = ("fr-nl", "nl-fr")
LANG_LABEL = {"fr": "français", "nl": "néerlandais"}
