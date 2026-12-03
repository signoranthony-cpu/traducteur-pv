"""Moteur de traduction : Opus-MT (CTranslate2) + glossaire de corrections + cache."""

import csv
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
                    self.exact[src.lower().rstrip(" :.").strip()] = tgt
                    if inline:
                        pat = re.compile(r"(?<![\w])" + re.escape(src) + r"(?![\w])", re.IGNORECASE)
                        self.entries.append((pat, tgt, src.lower()))
        self.entries.sort(key=lambda e: -len(e[2]))

    def whole(self, text):
        """Traduction imposée si le segment entier est une expression connue."""
        key = " ".join(text.strip().rstrip(" :.").split()).lower()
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
                elif should_skip(part):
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
_MIDCAP = r"(?<=[^\s.!?:;(\[«\"'’-] )[A-ZÀ-Þ][a-zà-ÿ'’]+(?:-[A-ZÀ-Þ][a-zà-ÿ'’]+)*(?:\s+[A-ZÀ-Þ][a-zà-ÿ'’]+)*"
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
PROTECT = {"nl": [_STREET_NL, _STREET_FR, _PLACE_NL, _POSTCODE_PLACE, _PLACE_DATE, _BIGNUM],
           "fr": [_STREET_FR, _STREET_NL, _PLACE_FR, _POSTCODE_PLACE, _PLACE_DATE, _BIGNUM]}
_PH = re.compile(r"(?<!\d)70(\d)(\d)(\d)(?!\d)")


# --------------------------------------------------------------------------
# Traducteur de segments (paragraphes)
# --------------------------------------------------------------------------
_HEADING = {
    "nl": re.compile(r"^\s*(Boek|Titel|Hoofdstuk|Afdeling|Onderafdeling|Deel)\s+([0-9IVXLC]+(?:bis|ter)?)\.?\s*(.*)$", re.S),
    "fr": re.compile(r"^\s*(Livre|Titre|Chapitre|Section|Sous-section|Partie)\s+([0-9IVXLC]+(?:er|re|bis|ter)?)\.?\s*(.*)$", re.S),
}
_HEAD_MAP = {"Boek": "Livre", "Titel": "Titre", "Hoofdstuk": "Chapitre", "Afdeling": "Section",
             "Onderafdeling": "Sous-section", "Deel": "Partie"}
_HEAD_FEM = {"Section", "Sous-section", "Partie"}


def _heading_label(word, num, src, tgt):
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

        for pat in self.user_names:
            for m in pat.finditer(text):
                take(m, m.group(0))
        for pat, tgt, _ in self.memory.entries:
            for m in pat.finditer(text):
                take(m, tgt)
        if not caps_mode:
            for m in self.names.finditer(text):
                take(m, m.group(0))
            for m in self.midcap.finditer(text):
                words = m.group(0).split()
                # on retire les mots « institutionnels » en tête (traduits normalement)
                while words and (words[0] in _MIDCAP_STOP or words[0].lower() in self.memory.exact):
                    words = words[1:]
                if words and not any(w in _MIDCAP_STOP for w in words):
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
                elif should_skip(chunk) or chunk.strip(" .:;,").lower() in self.keep:
                    units.append((chunk, "keep"))
                else:
                    units.append((chunk, "caps" if is_all_caps(chunk) else "text"))
        return units

    def _label(self, text):
        """Intitulé connu suivi de « : » (« Gemeente : 8020 Oostkamp ») -> unités, sinon None."""
        m = re.match(r"^\s*([^:]{1,60}?)\s*:\s*(\S.*)$", text, re.S)
        if m:
            label = self.memory.whole(m.group(1))
            if label is not None:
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
            plain = self._translate_raw([segs[i][0].lower() if segs[i][1] else segs[i][0] for i in retry])
            for i, out in zip(retry, plain):
                results[i] = out.strip()
        final = []
        for (text, caps), r in zip(segs, results):
            r = self.glossary.apply(r)
            if text.strip()[:1].isupper() and r[:1].islower():
                r = r[:1].upper() + r[1:]
            final.append(r.upper() if caps else r)
        return final

    def translate_paragraphs(self, paragraphs: list[str]) -> list[str]:
        """Traduit une liste de paragraphes (en lot, avec cache)."""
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
