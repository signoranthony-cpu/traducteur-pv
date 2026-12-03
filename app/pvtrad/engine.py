"""Moteur de traduction : Opus-MT (CTranslate2) + glossaire de corrections + cache."""

import csv
import gzip
import unicodedata
import json
import os
import re

from . import GLOSSARY_DIR, MODELS_DIR
from .textutils import is_all_caps, should_skip, split_long, split_sentences


# --------------------------------------------------------------------------
# Glossaire : corrections appliquées au texte traduit
# --------------------------------------------------------------------------
class Glossary:
    """Fichier CSV « terme produit par le modèle ; terme correct » (séparateur ;)."""

    def __init__(self, path: str | None):
        self.rules: list[tuple[re.Pattern, str]] = []
        if path and os.path.exists(path):
            with open(path, encoding="utf-8-sig", newline="") as f:
                for row in csv.reader(f, delimiter=";"):
                    if not row or row[0].strip().startswith("#") or len(row) < 2:
                        continue
                    wrong, right = row[0].strip(), row[1].strip()
                    if not wrong or wrong.lower() == "terme produit par le modèle":
                        continue
                    pat = re.compile(r"(?<![\w-])" + re.escape(wrong) + r"(?![\w-])", re.IGNORECASE)
                    self.rules.append((pat, right))
        # les expressions les plus longues d'abord
        self.rules.sort(key=lambda r: -len(r[0].pattern))

    def apply(self, text: str) -> str:
        for pat, right in self.rules:
            def repl(m, right=right):
                found = m.group(0)
                if found.isupper() and len(found) > 1:
                    return right.upper()
                if found[:1].isupper():
                    return right[:1].upper() + right[1:]
                return right
            text = pat.sub(repl, text)
        return text


# --------------------------------------------------------------------------
# Back-ends
# --------------------------------------------------------------------------
class OpusMT:
    """Modèle Opus-MT converti au format CTranslate2 (int8, CPU)."""

    def __init__(self, pair: str, threads: int = 0, beam_size: int = 4):
        import ctranslate2
        import sentencepiece as spm

        model_dir = os.path.join(MODELS_DIR, pair)
        if not os.path.exists(os.path.join(model_dir, "model.bin")):
            raise FileNotFoundError(
                f"Modèle {pair} introuvable dans {model_dir}.\n"
                "Lancez d'abord « Installer les modeles.bat »."
            )
        if threads <= 0:
            threads = max(1, min(8, (os.cpu_count() or 4) - 2))
        self.translator = ctranslate2.Translator(
            model_dir, device="cpu", compute_type="int8",
            inter_threads=1, intra_threads=threads,
        )
        self.sp_src = spm.SentencePieceProcessor(model_file=os.path.join(model_dir, "source.spm"))
        self.sp_tgt = spm.SentencePieceProcessor(model_file=os.path.join(model_dir, "target.spm"))
        self.beam_size = beam_size
        info = os.path.join(model_dir, "info.json")
        self.info = json.load(open(info, encoding="utf-8")) if os.path.exists(info) else {}

    def translate_batch(self, sentences: list[str]) -> list[str]:
        if not sentences:
            return []
        toks = [self.sp_src.encode(s, out_type=str)[:500] for s in sentences]
        longest = max(len(t) for t in toks)
        res = self.translator.translate_batch(
            toks,
            beam_size=self.beam_size,
            max_batch_size=24,
            batch_type="examples",
            max_input_length=512,
            max_decoding_length=min(512, int(longest * 2.5) + 10),
            repetition_penalty=1.1,
            no_repeat_ngram_size=0,
        )
        return [self.sp_tgt.decode(r.hypotheses[0]) for r in res]


class MockEngine:
    """Faux moteur pour tester la mise en page sans modèle (texte ~15 % plus long)."""

    info = {"modele": "SIMULATION (aucune traduction réelle)"}

    def translate_batch(self, sentences):
        out = []
        for s in sentences:
            words = s.split()
            extra = words[: max(1, len(words) // 7)]
            out.append("‹NL› " + " ".join(words + extra))
        return out


# --------------------------------------------------------------------------
# Mémoire de traduction : expressions traduites de façon fixe (intitulés de formulaire…)
# --------------------------------------------------------------------------
class Memory:
    """Fichier CSV « expression source ; traduction imposée »."""

    def _segment(self, words):
        """Découpe une suite de mots en expressions toutes connues (sinon None)."""
        n = len(words)
        best = [None] * (n + 1)
        best[0] = []
        for i in range(n):
            if best[i] is None:
                continue
            for j in range(i + 1, min(n, i + 6) + 1):
                k = " ".join(words[i:j]).rstrip(" :.,").lower()
                if k in self.exact and best[j] is None:
                    best[j] = best[i] + [self.exact[k]]
        return best[n]

    def __init__(self, path):
        self.entries = []          # expressions remplacées partout (au sein des phrases)
        self.exact = {}            # expressions remplacées quand elles forment tout un segment
        if path and os.path.exists(path):
            with open(path, encoding="utf-8-sig", newline="") as f:
                for row in csv.reader(f, delimiter=";"):
                    if not row or row[0].strip().startswith("#") or len(row) < 2:
                        continue
                    src, tgt = row[0].strip(), row[1].strip()
                    inline = len(row) > 2 and row[2].strip().lower().startswith("partout")
                    if not src or src.lower() == "expression source":
                        continue
                    self.exact[src.lower().rstrip(" :.,").strip()] = tgt
                    if inline:
                        pat = re.compile(r"(?<![\w])" + re.escape(src) + r"(?![\w])", re.IGNORECASE)
                        self.entries.append((pat, tgt, src.lower()))
        self.entries.sort(key=lambda e: -len(e[2]))

    def whole(self, text):
        """Traduction imposée si le segment entier est une expression connue (en capitales si
        le segment source est en capitales : rubrique « INLICHTINGEN » -> « RENSEIGNEMENTS »)."""
        t = self._whole(text)
        if t is not None and is_all_caps(text):
            t = t.upper()
        return t

    def _whole(self, text):
        key = " ".join(text.strip().rstrip(" :.,").split()).lower()
        if key in self.exact:
            t = self.exact[key]
            if text.strip()[:1].isupper():
                t = t[:1].upper() + t[1:]
            return t + (" :" if text.rstrip().endswith(":") and not t.endswith(":") else "")
        # suite de mentions connues sans séparateur (tirets perdus par l'OCR)
        words = text.replace(" - ", " ").replace(" – ", " ").split()
        if 1 < len(words) <= 12 and ":" not in text:
            seg = self._segment(words)
            if seg:
                return " - ".join(seg)
        # liste de mentions séparées par des tirets : « Vrouwelijk - gescheiden - Zonder beroep »
        parts = re.split(r"\s+[-–]\s+", text.strip())
        if len(parts) > 1:
            outs = []
            for part in parts:
                k = " ".join(part.rstrip(" :.").split()).lower()
                if k in self.exact:
                    outs.append(self.exact[k])
                elif should_skip(part) and not is_all_caps(part):
                    outs.append(part)
                else:
                    return None
            return " - ".join(outs)
        return None


# Noms de rue / lieux / NOMS en capitales : recopiés tels quels
_STREET_NL = (r"\b[A-ZÀ-Þ][\w'’-]*(?:straat|laan|weg|plein|steenweg|dreef|lei|kaai|markt|singel|baan|"
              r"dijk|gracht|wegel|park|hof|veld|berg|dries|vest)\b(?:\s+\d+\w?)?")
_STREET_FR = (r"\b(?:[Rr]ue|[Aa]venue|[Cc]haussée|[Bb]oulevard|[Pp]lace|[Cc]hemin|[Qq]uai|[Ss]quare|"
              r"[Aa]llée|[Ii]mpasse|[Rr]oute|[Dd]rève|[Cc]los|[Vv]oie)\s+(?:de\s+la\s+|de\s+l['’]|d['’]|"
              r"du\s+|des\s+|de\s+)?[A-ZÀ-Þ][\w'’-]*(?:\s+[A-ZÀ-Þ][\w'’-]*)*")
_PLACE_NL = r"(?<=\bte )[A-ZÀ-Þ][\w'’-]+(?:-[A-ZÀ-Þ][\w'’-]+)*"
_PLACE_FR = r"(?<=\bà )[A-ZÀ-Þ][\w'’-]+(?:-[A-ZÀ-Þ][\w'’-]+)*"
_CAPS = r"\b[A-ZÀ-Þ]{2,}(?:[-'’][A-ZÀ-Þ]{2,})*\b(?:\s+[A-ZÀ-Þ]{2,}\b)*"
# NOM en capitales suivi du ou des prénoms : « AOUAM Nadira », « VANSTEELANDT Suzy, Irma »
_FIRST = r"[A-ZÀ-Þ][a-zà-ÿ'’]+(?:-[A-ZÀ-Þ][a-zà-ÿ'’]+)?"
_NAME = (r"\b[A-ZÀ-Þ]{2,}(?:[-'’ ][A-ZÀ-Þ]{2,})*,?\s+" + _FIRST +
         r"(?:\s*,\s*" + _FIRST + r"|\s+" + _FIRST + r"){0,3}")
_NOT_PLACE = {"Monsieur", "Madame", "Mademoiselle", "Maître", "Mr", "Mme", "Me", "La", "Le", "Les",
              "Dhr", "Mevr", "De", "Het", "Een", "Partir", "Charge", "Titre", "Raison", "Moins", "Peine"}
_POSTCODE_PLACE = r"(?<=\b\d{4} )[A-ZÀ-Þ][\w'’-]+(?:-[A-ZÀ-Þ][\w'’-]+)*"          # « 8210 Zedelgem »
_PLACE_DATE = r"\b[A-ZÀ-Þ][a-zà-ÿ'’-]+(?:-[A-ZÀ-Þ][a-zà-ÿ'’-]+)*(?=,\s*\d{1,2}[/.-])"  # « Zwevezele, 02/11 »
# Mot à majuscule au milieu d'une phrase : en néerlandais comme en français, les noms communs
# s'écrivent en minuscules ; une majuscule en cours de phrase signale presque toujours un nom
# propre (personne, lieu, société), que le modèle a tendance à « traduire » ou déformer.
_MIDCAP = r"(?<=[^\s.!?:;(\[«\"'’-] )[A-ZÀ-Þ][a-zà-ÿ'’]+(?:-[A-ZÀ-Þ][a-zà-ÿ'’]+)*(?:\s+[A-ZÀ-Þ][a-zà-ÿ'’]+)*(?![A-Za-zÀ-ÿ\d])"
_MIDCAP_STOP = {
    # néerlandais
    "U", "Uw", "Dhr", "Mevr", "Mr", "Meester", "Koning", "Konings", "Staat", "Rijksregister", "Hof",
    "Rechtbank", "Parket", "Politie", "Wetboek", "Artikel", "Bijlage", "Verdachte", "Slachtoffer",
    "Getuige", "Inspecteur", "Hoofdinspecteur", "Commissaris", "Opsteller", "Procureur", "Onderzoeksrechter",
    "Euro", "Euros",
    # français
    "Monsieur", "Madame", "Mademoiselle", "Maître", "Roi", "Etat", "État", "Cour", "Tribunal", "Parquet",
    "Police", "Code", "Article", "Annexe", "Suspect", "Victime", "Témoin", "Commissaire", "Rédacteur",
    "Juge", "Substitut",
}
_BIGNUM = r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![\d.,]\d)"                 # « 2.080.000 », « 7.351,50 »
# Adresses web et e-mail (« www.slachtofferzorg.be » ne doit pas devenir « www.soins de la victime.be »)
_URL = r"\b(?:https?://|www\.)[^\s<>\"“”]+[^\s<>\"“”.,;:!?)\]]"
_EMAIL = r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"
# Numéros et références : n° de registre national, téléphones, n° de PV, comptes…
_CODE = (r"(?<![\w/.-])(?=(?:[\w./-]*\d){5})[A-Za-z0-9]+(?:[./-][A-Za-z0-9]+)+(?![\w])"   # 85.01.01-123.45
         r"|(?<![\w.])\d{5,}(?![\w])"                                                    # 12345678901
         r"|\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{5,}\b")                         # plaque 1ABC234
_DATE = re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}")
_EARLY = [re.compile(_URL), re.compile(_EMAIL), re.compile(_CODE)]
PROTECT = {"nl": [_STREET_NL, _STREET_FR, _PLACE_NL, _POSTCODE_PLACE, _PLACE_DATE, _BIGNUM],
           "fr": [_STREET_FR, _STREET_NL, _PLACE_FR, _POSTCODE_PLACE, _PLACE_DATE, _BIGNUM]}
_NUMTOK = re.compile(r"\d(?:[\d./-]*\d)?")


def _lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# Pays (féminins ou à voyelle : « en France », « en Irak ») : la préposition « en » est juste
_FR_COUNTRIES_EN = {
    "Belgique", "France", "Allemagne", "Albanie", "Tchéquie", "République tchèque", "Roumanie",
    "Bulgarie", "Pologne", "Turquie", "Italie", "Espagne", "Algérie", "Tunisie", "Ukraine", "Russie",
    "Slovaquie", "Hongrie", "Serbie", "Syrie", "Grèce", "Suisse", "Autriche", "Géorgie", "Arménie",
    "Érythrée", "Somalie", "Guinée", "Irlande", "Angleterre", "Écosse", "Lituanie", "Lettonie",
    "Estonie", "Croatie", "Slovénie", "Bosnie", "Macédoine", "Moldavie", "Libye", "Égypte", "Chine",
    "Inde", "Afrique du Sud", "Mauritanie", "Côte d'Ivoire", "Flandre", "Wallonie", "Europe",
    "Afghanistan", "Iran", "Irak", "Israël", "Ouzbékistan", "Équateur", "Uruguay",
}


def _fix_city_preposition(out, values):
    """« en Charleroi », « en Gand » (nom de ville protégé : le modèle ne voit pas que c'est une
    ville) -> « à Charleroi ». Les pays (« en France ») ne sont pas touchés."""
    for v in values:
        if not v or not v[:1].isupper() or v.isupper() or v in _FR_COUNTRIES_EN or " " in v.strip():
            continue
        out = re.sub(r"\b([Ee])n (?=" + re.escape(v) + r"\b)", lambda m: "À " if m.group(1) == "E" else "à ", out)
    return out


def repair_numbers(src, out):
    """Filet de sécurité : un long nombre de la source (n° de registre national, de compte, de
    téléphone…) altéré par le modèle (chiffre ajouté, perdu ou inversé) est remis à l'identique."""
    src_nums = [n for n in _NUMTOK.findall(src) if sum(c.isdigit() for c in n) >= 5]
    if not src_nums:
        return out
    for n in src_nums:
        if n in out:
            continue
        cands = [m for m in _NUMTOK.finditer(out)
                 if m.group(0) not in src and sum(c.isdigit() for c in m.group(0)) >= 4
                 and _lev(re.sub(r"\D", "", m.group(0)), re.sub(r"\D", "", n)) <= 2]
        if cands:
            m = cands[0]
            out = out[:m.start()] + n + out[m.end():]
    return out
_PH = re.compile(r"(?<!\d)70(\d)(\d)(\d)(?!\d)")


# --------------------------------------------------------------------------
# Traducteur de segments (paragraphes)
# --------------------------------------------------------------------------
_HEADING = {
    "nl": re.compile(r"^\s*(Boek|Titel|Hoofdstuk|Afdeling|Onderafdeling|Deel|BOEK|TITEL|HOOFDSTUK|AFDELING|"
                     r"ONDERAFDELING|DEEL)\s+([0-9IVXLC]+(?:bis|ter)?)\.?\s*(.*)$", re.S),
    "fr": re.compile(r"^\s*(Livre|Titre|Chapitre|Section|Sous-section|Partie|LIVRE|TITRE|CHAPITRE|SECTION|"
                     r"SOUS-SECTION|PARTIE)\s+([0-9IVXLC]+(?:er|re|ER|RE|bis|ter)?)\.?\s*(.*)$", re.S),
}
_HEAD_MAP = {"Boek": "Livre", "Titel": "Titre", "Hoofdstuk": "Chapitre", "Afdeling": "Section",
             "Onderafdeling": "Sous-section", "Deel": "Partie"}
_HEAD_FEM = {"Section", "Sous-section", "Partie"}


def _heading_label(word, num, src, tgt):
    if word.isupper():
        n = num if re.fullmatch(r"[IVXLC]+", num) else num.lower()
        lab = _heading_label(word.capitalize(), n, src, tgt)
        head, _, rest = lab.partition(" ")
        return head.upper() + " " + rest
    if src == "nl":
        fr = _HEAD_MAP[word]
        if num in ("1", "I"):
            num = num + ("re" if fr in _HEAD_FEM else "er")
        return f"{fr} {num}."
    inv = {v: k for k, v in _HEAD_MAP.items()}
    num = re.sub(r"(er|re)$", "", num)
    return f"{inv[word]} {num}."


class _Span:
    """Petit équivalent d'un objet re.Match (start/end/group)."""

    def __init__(self, a, b, text):
        self._a, self._b, self._t = a, b, text

    def start(self):
        return self._a

    def end(self):
        return self._b

    def group(self, i=0):
        return self._t


# --------------------------------------------------------------------------
# Rubrique en capitales ou nom de famille ?
# --------------------------------------------------------------------------
_LEX_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lexique")
_LEX: dict = {}
_LEX_MAX = 100_000           # rang maximal pour qu'un mot compte comme « mot de la langue »
_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’][A-Za-zÀ-ÖØ-öø-ÿ]+)*")
# particules de noms de famille : « VAN DAELE », « DE BACKER », « LE GALL »
_PARTICLES = {"van", "de", "der", "den", "ter", "ten", "vande", "vanden", "vander", "le", "la", "du",
              "des", "di", "da", "dos", "del", "della", "el", "al", "ben", "bin", "mc", "mac", "d"}
# intitulés dont la valeur est un nom : jamais traduite
_NAME_LABELS = {"naam", "voornaam", "voornamen", "familienaam", "geboortenaam", "meisjesnaam", "roepnaam",
                "bijnaam", "nom", "prénom", "prénoms", "prenom", "prenoms", "nom de famille",
                "nom de naissance", "nom de jeune fille", "surnom", "alias"}


def _plain(w):
    return unicodedata.normalize("NFKD", w).encode("ascii", "ignore").decode()


def lexicon(lang):
    """{mot: rang} des mots les plus fréquents de la langue (wordfreq, voir lexique/)."""
    if lang not in _LEX:
        lex = {}
        try:
            with gzip.open(os.path.join(_LEX_DIR, f"{lang}.txt.gz"), "rt", encoding="utf-8") as f:
                for i, w in enumerate(f):
                    w = w.strip()
                    lex.setdefault(w, i)
                    lex.setdefault(_plain(w), i)          # « qualite » (capitales sans accents)
        except OSError:
            pass
        _LEX[lang] = lex
    return _LEX[lang]


class SegmentTranslator:
    def __init__(self, pair: str, mock: bool = False, beam_size: int = 4):
        self.pair = pair
        self.src, self.tgt = pair.split("-")
        self.engine = MockEngine() if mock else OpusMT(pair, beam_size=beam_size)
        self.glossary = Glossary(os.path.join(GLOSSARY_DIR, f"corrections_{pair}.csv"))
        self.memory = Memory(os.path.join(GLOSSARY_DIR, f"memoire_{pair}.csv"))
        self.keep = set()
        keep_path = os.path.join(GLOSSARY_DIR, "ne_pas_traduire.txt")
        if os.path.exists(keep_path):
            with open(keep_path, encoding="utf-8-sig") as f:
                self.keep = {l.strip().lower() for l in f if l.strip() and not l.startswith("#")}
        self.protect = [re.compile(p) for p in PROTECT[self.src]]
        self.caps = re.compile(_CAPS)
        self.names = re.compile(_NAME)
        self.midcap = re.compile(_MIDCAP)
        self.user_names = []
        names_path = os.path.join(GLOSSARY_DIR, "noms_proteges.txt")
        if os.path.exists(names_path):
            with open(names_path, encoding="utf-8-sig") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        self.user_names.append(re.compile(r"(?<![\w])" + re.escape(line) + r"(?![\w])",
                                                          re.IGNORECASE))
            self.user_names.sort(key=lambda r: -len(r.pattern))
        self.cache: dict[str, str] = {}
        self.on_item = None
        self.lex = lexicon(self.src)
        self.tlex = lexicon(self.tgt)
        self._lexical_cache: dict[str, bool] = {}
        self.doc_names: set[str] = set()
        self.doc_fullnames: set[str] = set()

    # ---------------------------------------------------------------- noms / rubriques
    def learn_names(self, texts, reset=False):
        """Relève les noms de famille du document (« VERSTRAETEN Jan », « Naam : VAN DAELE ») :
        ils ne seront jamais pris pour une rubrique à traduire, même seuls sur une ligne."""
        if reset:
            self.doc_names = set()
            self.doc_fullnames = set()
            self.cache = {}
        for t in texts:
            found = [m.group(0) for m in self.names.finditer(t)]
            for m in re.finditer(r"(?im)^\s*([^:\n]{2,30}?)\s*:\s*([^\n]+)$", t):
                if " ".join(m.group(1).lower().split()) in _NAME_LABELS:
                    found.append(m.group(2))
            for f in found:
                caps = re.match(r"[A-ZÀ-Þ'’ -]+(?=\s|,|$)", f.strip())
                if caps and " " in caps.group(0).strip():
                    self.doc_fullnames.add(" ".join(caps.group(0).lower().split()))
                for w in _WORD.findall(f):
                    if not w.isupper() or len(w) < 2:
                        continue
                    lw = w.lower()
                    if lw in _PARTICLES or lw in self.memory.exact or self.lex.get(lw, 1 << 30) < 20_000 \
                            or self.tlex.get(lw, 1 << 30) < 20_000:
                        continue
                    self.doc_names.add(lw)

    def _lexical(self, w):
        """Mot de la langue source (ou composé de tels mots : « slachtoffer|bejegening »)."""
        w = w.lower().strip("'’")
        if w in self._lexical_cache:
            return self._lexical_cache[w]
        ok = self.lex.get(w, 1 << 30) < _LEX_MAX or w in self.memory.exact
        if not ok and len(w) >= 10:
            for i in range(5, len(w) - 4):
                left, right = w[:i], w[i:]
                lefts = {left}
                if left.endswith(("s", "e")):
                    lefts.add(left[:-1])
                if any(self.lex.get(x, 1 << 30) < _LEX_MAX and len(x) >= 5 for x in lefts) and \
                        (self.lex.get(right, 1 << 30) < _LEX_MAX or (len(right) >= 10 and self._lexical(right))):
                    ok = True
                    break
        self._lexical_cache[w] = ok
        return ok

    def _name_spans(self, text):
        """Positions des noms dans un segment en capitales : mots relevés dans le document ou
        absents du lexique, avec leurs particules (« VAN DAELE »)."""
        words = list(_WORD.finditer(text))
        spans = []
        for i, m in enumerate(words):
            lw = m.group(0).lower()
            if lw in _PARTICLES or len(lw) < 3:
                continue
            if lw in self.doc_names or not self._lexical(lw):
                starts, j, a = [], i - 1, m.start()
                while j >= 0 and words[j].group(0).lower() in _PARTICLES and \
                        text[words[j].end():a].strip() in ("", "'", "’"):
                    a = words[j].start()
                    starts.append(a)
                    j -= 1
                # particules rattachées au nom seulement si c'est un nom connu du document
                # (« VAN DAELE ») ou si le segment commence par elles ; sinon « VERHOOR VAN
                # VERSTRAETEN » garde son « van » (= « de ») à traduire
                known = [x for x in starts if " ".join(text[x:m.end()].lower().split()) in self.doc_fullnames]
                if known:
                    a = known[0]
                elif starts and text[:starts[-1]].strip() == "":
                    a = starts[-1]
                else:
                    a = m.start()
                spans.append((a, m.end()))
        merged = []
        for a, b in spans:
            if merged and text[merged[-1][1]:a].strip() in ("", "-"):
                merged[-1] = (merged[-1][0], b)
            else:
                merged.append((a, b))
        return merged

    def _looks_target(self, text):
        """Passage déjà dans la langue cible (citation en français dans un PV néerlandais,
        souvent en capitales et sans mots-outils) : laissé tel quel."""
        mine = other = 0
        for w in _WORD.findall(text.lower()):
            if len(w) < 3 or w in self.doc_names:
                continue
            in_src = self.lex.get(w, 1 << 30) < 60_000
            in_tgt = self.tlex.get(w, 1 << 30) < 60_000
            if in_tgt and not in_src:
                mine += 1
            elif in_src and not in_tgt:
                other += 1
        return mine >= 2 and other == 0 or mine >= 4 and mine >= 4 * other

    def _nationality(self, w):
        """Adjectif de nationalité ou de langue (majuscule en néerlandais) : à traduire."""
        lw = w.lower()
        return (self.src == "nl" and len(lw) >= 5 and lw.endswith(("se", "sche", "ische"))
                and self.lex.get(lw, 1 << 30) < 60_000)

    def _caps_kind(self, text):
        """'caps' : rubrique ou texte en capitales à traduire ; 'keep' : nom(s), sigle, code."""
        rest = text
        for a, b in reversed(self._name_spans(text)):
            rest = rest[:a] + " " + rest[b:]
        sig = [w for w in _WORD.findall(rest) if len(w) >= 3 and w.lower() not in _PARTICLES]
        return "caps" if sig else "keep"

    # ---------------------------------------------------------------- marqueurs
    def _mask(self, text, caps_mode):
        """Remplace expressions imposées et noms protégés par des marqueurs numériques
        (que le modèle recopie tels quels), pour garder le contexte de la phrase."""
        if _PH.search(text):
            return text, []          # collision improbable avec un vrai nombre : pas de marqueurs
        spans = []

        def take(m, value):
            for a, b, _ in spans:
                if m.start() < b and m.end() > a:
                    return
            spans.append((m.start(), m.end(), value))

        for pat in _EARLY:                       # adresses web, e-mails, numéros, références
            for m in pat.finditer(text):
                if not _DATE.fullmatch(m.group(0)):
                    take(m, m.group(0))
        for pat in self.user_names:
            for m in pat.finditer(text):
                take(m, m.group(0))
        for pat, tgt, _ in self.memory.entries:
            for m in pat.finditer(text):
                take(m, tgt)
        if caps_mode:
            for a, b in self._name_spans(text):
                take(_Span(a, b, text[a:b]), text[a:b].upper())
        if not caps_mode:
            for m in self.names.finditer(text):
                # « DUPONT Jean, Eerste Inspecteur » : le grade n'est pas un prénom
                parts = m.group(0).split(",")
                keep = [parts[0]]
                for part in parts[1:]:
                    w = part.strip()
                    if w.lower() in self.memory.exact or w.split()[0] in _MIDCAP_STOP or \
                            self.lex.get(w.split()[0].lower(), 1 << 30) < 5_000:
                        break
                    keep.append(part)
                val = ",".join(keep).rstrip()
                take(_Span(m.start(), m.start() + len(val), val), val)
            for m in self.midcap.finditer(text):
                words = m.group(0).split()
                # on retire les mots « institutionnels » en tête (traduits normalement), et les
                # adjectifs de nationalité ou de langue (« Belgische », « Franse », « Nederlandse »)
                while words and (words[0] in _MIDCAP_STOP or words[0].lower() in self.memory.exact
                                 or self._nationality(words[0])):
                    words = words[1:]
                if words and not any(w in _MIDCAP_STOP or self._nationality(w) for w in words):
                    phrase = " ".join(words)
                    start = m.start() + m.group(0).index(phrase)
                    take(_Span(start, start + len(phrase), phrase), phrase)
        for pat in self.protect:
            for m in pat.finditer(text):
                if m.group(0).split()[0] not in _NOT_PLACE:
                    take(m, m.group(0))
        if not caps_mode:
            for m in self.caps.finditer(text):
                take(m, m.group(0))
        spans.sort()
        out, last, values = [], 0, []
        for a, b, v in spans:
            out.append(text[last:a])
            out.append(f"70{len(values) + 100:03d}"[-5:])
            values.append(v)
            last = b
        out.append(text[last:])
        return "".join(out), values

    @staticmethod
    def _unmask(text, values):
        found = set()

        def rep(m):
            i = int(m.group(1) + m.group(2) + m.group(3)) - 100
            if 0 <= i < len(values):
                found.add(i)
                return values[i]
            return m.group(0)
        out = _PH.sub(rep, text)
        return out, len(found) == len(values)

    # ---------------------------------------------------------------- découpage
    def _prepare(self, paragraph: str):
        """Liste de (texte_source, mode) ; mode : 'keep', 'fixed:<trad>', 'caps', 'text'."""
        units = []
        # sommaire : « Intitulé ........ 38 » -> on traduit l'intitulé, on garde pointillés et page
        m = re.match(r"^(.*?\S)(\s*[.…_]{4,}\s*)(\d{1,4})\s*$", paragraph, re.S)
        if m:
            return self._prepare(m.group(1)) + [(m.group(2).strip() + " " + m.group(3), "keep")]
        # numéro de note de bas de page en tête : « 18 Zie bijvoorbeeld… »
        m = re.match(r"^(\d{1,3})\s+(?=[A-ZÀ-Þ«“\"(])(.+)$", paragraph, re.S)
        if m and len(m.group(2)) > 3:
            return [(m.group(1), "keep")] + self._prepare(m.group(2))
        # titres de structure : « Hoofdstuk 3. Dader van het misdrijf » -> « Chapitre 3. … »
        m = _HEADING[self.src].match(paragraph)
        if m:
            label = _heading_label(m.group(1), m.group(2), self.src, self.tgt)
            rest = m.group(3).strip()
            return [(m.group(1) + " " + m.group(2), "fixed:" + label)] + (self._prepare(rest) if rest else [])
        whole = self.memory.whole(paragraph)
        if whole is not None:
            return [(paragraph.strip(), "fixed:" + whole)]
        # citation : « “Ik wens mij uit te drukken in de Nederlandse taal. » -> guillemets gardés
        m = re.match(r"^(\s*[«“„\"]\s*)(\S.*?)(\s*[»”\"]?\s*)$", paragraph, re.S)
        if m and len(m.group(2)) > 3:
            inner = self._prepare(m.group(2))
            return [(m.group(1).strip(), "keep")] + inner + ([(m.group(3).strip(), "keep")] if m.group(3).strip() else [])
        # plusieurs intitulés sur une ligne : « Nationaliteit: Belg Beroep: Burgerlijke stand: ongehuwd »
        multi = self._split_labels(paragraph)
        if multi:
            return [u for part in multi for u in self._prepare(part)]
        lab = self._label(paragraph)
        if lab is not None:
            return lab
        for sent in split_sentences(paragraph):
            lab = self._label(sent) if sent.strip() != paragraph.strip() else None
            if lab is not None:
                units.extend(lab)
                continue
            for chunk in split_long(sent):
                fixed = self.memory.whole(chunk)
                if fixed is not None:
                    units.append((chunk, "fixed:" + fixed))
                elif self._looks_target(chunk):
                    units.append((chunk, "keep"))
                elif is_all_caps(chunk) and len(chunk.split()) == 1:
                    units.append((chunk, self._caps_kind(chunk)))   # « INLICHTINGEN » / « VERSTRAETEN »
                elif should_skip(chunk) or chunk.strip(" .:;,").lower() in self.keep:
                    units.append((chunk, "keep"))
                elif is_all_caps(chunk):
                    units.append((chunk, self._caps_kind(chunk)))
                else:
                    units.append((chunk, "text"))
        return units

    def _split_labels(self, text):
        """Découpe une ligne qui contient plusieurs intitulés connus suivis de « : »
        (« Nationaliteit: Belg Beroep: Burgerlijke stand: ongehuwd »)."""
        if text.count(":") < 2 or "\n" in text:
            return None
        cuts, prev = [], 0
        for c in [m.start() for m in re.finditer(r":", text)]:
            seg = text[prev:c]
            words = list(re.finditer(r"\S+", seg))
            for k in range(min(len(words), 5), 0, -1):
                start = prev + words[-k].start()
                cand = text[start:c].strip()
                if cand[:1].isupper() and self.memory.whole(cand) is not None:
                    cuts.append(start)
                    break
            prev = c + 1
        if len(cuts) < 2 or text[:cuts[0]].strip():
            return None
        return [text[a:b].strip() for a, b in zip(cuts, cuts[1:] + [len(text)])]

    def _label(self, text):
        """Intitulé connu suivi de « : » (« Gemeente : 8020 Oostkamp ») -> unités, sinon None."""
        m = re.match(r"^\s*([^:]{1,60}?)\s*:\s*(\S.*)$", text, re.S)
        if m:
            label = self.memory.whole(m.group(1))
            if label is not None:
                if " ".join(m.group(1).lower().split()) in _NAME_LABELS:
                    return [(m.group(1), "fixed:" + label + " :"), (m.group(2), "keep")]
                return [(m.group(1), "fixed:" + label + " :")] + self._prepare(m.group(2))
        return None

    def _translate_raw(self, texts):
        return self.engine.translate_batch(texts) if texts else []

    def _translate_segments(self, segs):
        """segs : liste de (texte, caps). Traduit avec marqueurs, repli sans marqueurs."""
        masked, vals = [], []
        for text, caps in segs:
            base = text.lower() if caps else text
            if caps:
                base = base[:1].upper() + base[1:]
            m, v = self._mask(base, caps)
            masked.append(m)
            vals.append(v)
        # segments réduits à des noms protégés (plus aucun mot à traduire) : pas de modèle
        need = [i for i, m in enumerate(masked) if re.search(r"[^\W\d_]", m)]
        outs_need = self._translate_raw([masked[i] for i in need])
        outs = list(masked)
        for i, o in zip(need, outs_need):
            outs[i] = o
        results, retry = [None] * len(segs), []
        for i, (out, v) in enumerate(zip(outs, vals)):
            restored, ok = self._unmask(out.strip(), v)
            if ok:
                results[i] = restored
            else:
                retry.append(i)
        if retry:
            # le modèle a perdu un marqueur : on traduit sans marqueurs (puis mémoire en post-édition)
            # (segment en capitales avec des noms : laissé tel quel plutôt que de « traduire » un nom)
            caps_names = {i for i in retry if segs[i][1] and vals[i]}
            for i in caps_names:
                results[i] = segs[i][0].lower()
            retry = [i for i in retry if i not in caps_names]
            plain = self._translate_raw([segs[i][0].lower() if segs[i][1] else segs[i][0] for i in retry])
            for i, out in zip(retry, plain):
                results[i] = out.strip()
        final = []
        for (text, caps), r, v in zip(segs, results, vals):
            r = repair_numbers(text, self.glossary.apply(r))
            if self.tgt == "fr":
                r = _fix_city_preposition(r, v)
            if text.strip()[:1].isupper() and r[:1].islower():
                r = r[:1].upper() + r[1:]
            final.append(r.upper() if caps else r)
        return final

    def translate_paragraphs(self, paragraphs: list[str]) -> list[str]:
        """Traduit une liste de paragraphes (en lot, avec cache)."""
        self.learn_names(paragraphs)
        plans = [self._prepare(p) for p in paragraphs]
        todo = []
        for plan in plans:
            for text, mode in plan:
                if mode in ("text", "caps") and (text, mode) not in self.cache and (text, mode) not in todo:
                    todo.append((text, mode))
        for key, out in zip(todo, self._translate_segments([(t, m == "caps") for t, m in todo])):
            self.cache[key] = out
        results = []
        for plan in plans:
            parts = []
            for text, mode in plan:
                if mode == "keep":
                    parts.append(text)
                elif mode.startswith("fixed:"):
                    parts.append(mode[6:])
                else:
                    parts.append(self.cache[(text, mode)])
            results.append(" ".join(parts))
        return results
