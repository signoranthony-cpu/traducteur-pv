"""Installation des modèles Opus-MT : téléchargement (ou fichiers déposés à la main),
puis conversion locale au format CTranslate2 (int8)."""

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

from . import MODELS_DIR, PAIRS

SOURCES = {
    "fr-nl": [
        ("Tatoeba-MT fra-nld 2021-02-18", "https://object.pouta.csc.fi/Tatoeba-MT-models/fra-nld/opus-2021-02-18.zip"),
        ("OPUS-MT fr-nl 2019-12-05", "https://object.pouta.csc.fi/OPUS-MT-models/fr-nl/opus-2019-12-05.zip"),
    ],
    "nl-fr": [
        ("Tatoeba-MT nld-fra 2021-02-18", "https://object.pouta.csc.fi/Tatoeba-MT-models/nld-fra/opus-2021-02-18.zip"),
        ("OPUS-MT nl-fr 2020-01-24", "https://object.pouta.csc.fi/OPUS-MT-models/nl-fr/opus-2020-01-24.zip"),
    ],
}
DL_DIR = os.path.join(MODELS_DIR, "telechargements")


def is_installed(pair: str) -> bool:
    return os.path.exists(os.path.join(MODELS_DIR, pair, "model.bin"))


def _log(msg, log):
    (log or print)(msg)


# --------------------------------------------------------------------------
# Téléchargement
# --------------------------------------------------------------------------
def _download_powershell(url, dest, log, min_size=1):
    """PowerShell gère le proxy de l'entreprise avec l'authentification Windows."""
    if os.name != "nt":
        return False
    ps = (
        "$ProgressPreference='SilentlyContinue';"
        "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;"
        "$p=[Net.WebRequest]::GetSystemWebProxy();$p.Credentials=[Net.CredentialCache]::DefaultNetworkCredentials;"
        "[Net.WebRequest]::DefaultWebProxy=$p;"
        f"Invoke-WebRequest -UseBasicParsing -Uri '{url}' -OutFile '{dest.replace(chr(39), chr(39) * 2)}'"
    )
    _log("  téléchargement via PowerShell (proxy Windows), ~300 Mo : plusieurs minutes…", log)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                           capture_output=True, text=True, timeout=3600,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0 and os.path.exists(dest) and os.path.getsize(dest) >= min_size:
            return True
        _log("  échec PowerShell : " + (r.stderr or r.stdout).strip()[:300], log)
    except Exception as e:  # noqa: BLE001
        _log(f"  échec PowerShell : {e}", log)
    return False


def _download_python(url, dest, log, min_size=1_000_000):
    _log("  téléchargement direct…", log)
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done, last = 0, 0
            while True:
                buf = r.read(1 << 20)
                if not buf:
                    break
                f.write(buf)
                done += len(buf)
                if total and time.time() - last > 2:
                    _log(f"  {done / total:.0%} de {total / 1e6:.0f} Mo", log)
                    last = time.time()
        return os.path.getsize(dest) >= min_size
    except Exception as e:  # noqa: BLE001
        _log(f"  échec : {e}", log)
        return False


def find_local_zip(pair):
    folder = os.path.join(DL_DIR, pair)
    zips = sorted(glob.glob(os.path.join(folder, "*.zip")), key=os.path.getmtime, reverse=True)
    return zips[0] if zips else None


def get_zip(pair, log=None, allow_download=True):
    z = find_local_zip(pair)
    if z:
        _log(f"  archive trouvée : {z}", log)
        return z
    if not allow_download:
        return None
    os.makedirs(os.path.join(DL_DIR, pair), exist_ok=True)
    for label, url in SOURCES[pair]:
        dest = os.path.join(DL_DIR, pair, url.rsplit("/", 1)[-1])
        _log(f"  {label} : {url}", log)
        if _download_powershell(url, dest, log, min_size=1_000_000) or _download_python(url, dest, log):
            return dest
        if os.path.exists(dest):
            os.remove(dest)
    return None


# --------------------------------------------------------------------------
# Conversion Marian -> CTranslate2
# --------------------------------------------------------------------------
def _parse_decoder_yml(path):
    """Lit decoder.yml (listes 'models' et 'vocabs') sans dépendre d'un format exact."""
    import yaml
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    return cfg.get("models", []), cfg.get("vocabs", [])


def convert_zip(pair, zip_path, log=None):
    import ctranslate2

    out_dir = os.path.join(MODELS_DIR, pair)
    tmp = tempfile.mkdtemp(prefix="pvtrad_")
    try:
        _log("  décompression…", log)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)
        dec = glob.glob(os.path.join(tmp, "**", "decoder.yml"), recursive=True)
        root = os.path.dirname(dec[0]) if dec else tmp
        models, vocabs = _parse_decoder_yml(dec[0]) if dec else ([], [])
        npz = os.path.join(root, models[0]) if models else None
        if not npz or not os.path.exists(npz):
            cands = glob.glob(os.path.join(root, "*.npz"))
            npz = max(cands, key=os.path.getsize) if cands else None
        vocab_paths = [os.path.join(root, v) for v in vocabs if os.path.exists(os.path.join(root, v))]
        if not vocab_paths:
            vocab_paths = glob.glob(os.path.join(root, "*.vocab.yml"))
        if not npz or not vocab_paths:
            raise RuntimeError("Archive inattendue : fichier .npz ou vocabulaire .yml introuvable.")
        for spm in ("source.spm", "target.spm"):
            if not os.path.exists(os.path.join(root, spm)):
                raise RuntimeError(f"Archive inattendue : {spm} introuvable.")

        _log("  conversion au format CTranslate2 (int8)… (1 à 3 minutes)", log)
        if os.path.exists(out_dir):
            shutil.rmtree(out_dir)
        conv = ctranslate2.converters.MarianConverter(npz, vocab_paths)
        conv.convert(out_dir, quantization="int8", force=True)
        for spm in ("source.spm", "target.spm"):
            shutil.copy(os.path.join(root, spm), os.path.join(out_dir, spm))
        readme = os.path.join(root, "README.md")
        if os.path.exists(readme):
            shutil.copy(readme, os.path.join(out_dir, "README_modele.md"))
        info = {
            "paire": pair,
            "modele": f"Opus-MT {pair} ({os.path.basename(zip_path)})",
            "archive": os.path.basename(zip_path),
            "installe_le": time.strftime("%Y-%m-%d %H:%M"),
            "licence": "CC-BY 4.0 / Apache-2.0 (Helsinki-NLP, Université d'Helsinki)",
        }
        with open(os.path.join(out_dir, "info.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out_dir


def smoke_test(pair, log=None):
    from .engine import OpusMT
    sample = {"fr-nl": "Le témoin a été entendu par la police.",
              "nl-fr": "De getuige werd door de politie verhoord."}[pair]
    eng = OpusMT(pair, beam_size=2)
    out = eng.translate_batch([sample])[0]
    _log(f"  test : « {sample} » → « {out} »", log)
    return out


def install(pairs=PAIRS, log=None, allow_download=True):
    ok = True
    for pair in pairs:
        _log(f"\n=== Modèle {pair.upper()}", log)
        if is_installed(pair):
            _log("  déjà installé.", log)
            continue
        z = get_zip(pair, log, allow_download)
        if not z:
            ok = False
            _log(
                "  ÉCHEC : impossible de télécharger le modèle.\n"
                "  Solution manuelle : téléchargez sur un PC connecté à Internet\n"
                f"    {SOURCES[pair][0][1]}\n"
                f"  puis copiez le fichier .zip dans le dossier :\n    {os.path.join(DL_DIR, pair)}\n"
                "  et relancez « Installer les modeles.bat ».", log)
            continue
        try:
            convert_zip(pair, z, log)
            smoke_test(pair, log)
            _log("  OK.", log)
        except Exception as e:  # noqa: BLE001
            ok = False
            _log(f"  ÉCHEC de la conversion : {e}", log)
    return ok


if __name__ == "__main__":
    good = install()
    print("\nInstallation terminée." if good else "\nInstallation incomplète (voir ci-dessus).")
    sys.exit(0 if good else 1)
