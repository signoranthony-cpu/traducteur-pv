"""Traducteur PV — traduction locale FR <-> NL de PDF judiciaires (version test, Opus-MT)."""

__version__ = "0.17.0-test"
AUTHOR = "Anthony Signor"
CREDIT = f"Conception : {AUTHOR}"

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(APP_DIR)
MODELS_DIR = os.path.join(ROOT_DIR, "modeles")
GLOSSARY_DIR = os.path.join(APP_DIR, "glossaires")

PAIRS = ("fr-nl", "nl-fr")
LANG_LABEL = {"fr": "français", "nl": "néerlandais"}
