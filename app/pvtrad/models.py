"""Installation des modèles Opus-MT.

Ordre des sources :
1. archive déposée à la main dans modeles/telechargements/<paire>/ (aucun réseau) ;
2. miroir (adresse lue dans miroir.txt, fourni avec le paquet ; absent : étape ignorée) :
   modèles déjà convertis (CTranslate2 int8), contrôlés par empreinte SHA-256 fixée dans
   modeles_miroir.json : rapide, aucune conversion ;
3. serveurs de l'Université d'Helsinki : modèle d'origine, converti localement.

Seul module de l'application qui accède au réseau ; aucun document n'est jamais envoyé.
Export des modèles installés pour le miroir : python -m pvtrad.models --exporter <dossier>
"""

import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

from . import MODELS_DIR, OCR_EXT_DIR, PAIRS, ROOT_DIR, release_tag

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

_HERE = os.path.dirname(os.path.abspath(__file__))


def _mirror_root():
    """Adresse du miroir (fichier miroir.txt placé dans le paquet à sa construction)."""
    try:
        with open(os.path.join(_HERE, "miroir.txt"), encoding="utf-8") as f:
            url = f.read().strip()
    except OSError:
        return ""
    return url if url.startswith("https://") else ""


MIRROR_ROOT = _mirror_root()
MIRROR_BASE = (MIRROR_ROOT.rstrip("/") + "/modeles/") if MIRROR_ROOT else ""
MIRROR_FILE = os.path.join(_HERE, "modeles_miroir.json")
CT2_FILES = ("model.bin", "config.json", "source.spm", "target.spm")


def mirror_entries():
    """Modèles publiés sur le miroir, avec leur empreinte SHA-256 attendue."""
    try:
        with open(MIRROR_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not MIRROR_BASE:
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict) and v.get("sha256") and v.get("fichier")}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for buf in iter(lambda: f.read(1 << 20), b""):
            h.update(buf)
    return h.hexdigest()


# --------------------------------------------------------------------------
# Extension « OCR précis » (OnnxTR) : relecture des scans difficiles
# --------------------------------------------------------------------------
GITHUB_RELEASES = "https://github.com/signoranthony-cpu/traducteur-pv/releases"
OCR_EXT_FILE = "OCR-precis.zip"
OCR_EXT_MIRROR = (MIRROR_ROOT.rstrip("/") + "/extensions/" + OCR_EXT_FILE) if MIRROR_ROOT else ""


def ocr_ext_installed() -> bool:
    """OCR précis utilisable : extension installée, ou ancien paquet (0.19 et avant) qui
    contenait déjà OnnxTR et ses modèles."""
    if (os.path.isdir(os.path.join(OCR_EXT_DIR, "site-packages", "onnxtr"))
            and glob.glob(os.path.join(OCR_EXT_DIR, "modeles", "*.onnx"))):
        return True
    try:
        from . import ocr
        return ocr.onnx_available()
    except Exception:  # noqa: BLE001
        return False


def _ocr_ext_sources():
    tag = release_tag()
    return ([("miroir", OCR_EXT_MIRROR)] if OCR_EXT_MIRROR else []) + [
            (f"GitHub, version {tag}", f"{GITHUB_RELEASES}/download/{tag}/{OCR_EXT_FILE}"),
            ("GitHub, dernière version", f"{GITHUB_RELEASES}/latest/download/{OCR_EXT_FILE}")]


def _expected_sha(log):
    """Empreinte publiée avec la version sur GitHub (OCR-precis.zip.sha256), si joignable."""
    tag = release_tag()
    for url in (f"{GITHUB_RELEASES}/download/{tag}/{OCR_EXT_FILE}.sha256",
                f"{GITHUB_RELEASES}/latest/download/{OCR_EXT_FILE}.sha256"):
        dest = os.path.join(tempfile.gettempdir(), "pvtrad_ocr.sha256")
        if _download_powershell(url, dest, lambda m: None) or _download_python(url, dest, lambda m: None, min_size=10):
            try:
                with open(dest, encoding="ascii", errors="ignore") as f:
                    h = f.read().split()[0].lower()
                if len(h) == 64:
                    return h
            except (OSError, IndexError):
                pass
    return None


def install_ocr_ext(log=None, allow_download=True):
    """Télécharge et installe l'extension OCR précis (environ 200 Mo). Facultative : sans elle,
    les scans sont lus par Tesseract seul."""
    _log("\n=== OCR précis (relecture des scans difficiles)", log)
    if ocr_ext_installed():
        _log("  déjà installé.", log)
        return True
    local = os.path.join(DL_DIR, OCR_EXT_FILE)
    sha = None
    if os.path.exists(local):
        z = local
        _log(f"  archive trouvée : {z}", log)
    elif not allow_download:
        return False
    else:
        os.makedirs(DL_DIR, exist_ok=True)
        _set_label("OCR précis")
        sha = _expected_sha(log)
        z = None
        for label, url in _ocr_ext_sources():
            _log(f"  source : {label}" + ("" if label == "miroir" else f" ({url})"), log)
            if _download_powershell(url, local, log, min_size=1_000_000) or _download_python(url, local, log):
                if sha and sha256(local) != sha:
                    _log("  empreinte SHA-256 incorrecte : fichier rejeté.", log)
                    os.remove(local)
                    continue
                z = local
                break
            if os.path.exists(local):
                os.remove(local)
        if not z:
            _log("  ÉCHEC : extension non téléchargée (l'OCR rapide reste disponible).\n"
                 f"  Téléchargement manuel : {GITHUB_RELEASES} ({OCR_EXT_FILE}),\n"
                 f"  à copier dans : {DL_DIR}", log)
            return False
    try:
        tmp = tempfile.mkdtemp(prefix="pvtrad_ocr_")
        with zipfile.ZipFile(z) as zf:
            bad = zf.testzip()
            if bad:
                raise RuntimeError(f"archive endommagée ({bad})")
            for n in zf.namelist():
                if ".." in n.replace("\\", "/").split("/") or n.startswith(("/", "\\")):
                    raise RuntimeError("archive refusée : chemin suspect")
            zf.extractall(tmp)
        src = os.path.join(tmp, "ocr-precis")
        if not os.path.isdir(os.path.join(src, "site-packages")):
            raise RuntimeError("archive inattendue (dossier ocr-precis/site-packages absent)")
        if os.path.exists(OCR_EXT_DIR):
            shutil.rmtree(OCR_EXT_DIR)
        os.makedirs(os.path.dirname(OCR_EXT_DIR), exist_ok=True)
        shutil.move(src, OCR_EXT_DIR)
        shutil.rmtree(tmp, ignore_errors=True)
        if z == local and sha is not None:
            os.remove(local)
        sp = os.path.join(OCR_EXT_DIR, "site-packages")
        if sp not in sys.path:
            sys.path.append(sp)                      # utilisable tout de suite
        try:
            from . import ocr
            ocr.ONNX_DIR = os.path.join(OCR_EXT_DIR, "modeles")
        except Exception:  # noqa: BLE001
            pass
        _log("  OK.", log)
        return True
    except Exception as e:  # noqa: BLE001
        _log(f"  ÉCHEC de l'installation : {e}", log)
        return False


def is_installed(pair: str) -> bool:
    return os.path.exists(os.path.join(MODELS_DIR, pair, "model.bin"))


def _log(msg, log):
    (log or print)(msg)


# Suivi chiffré des téléchargements pour l'interface : PROGRESS_HOOK(libellé, octets reçus,
# taille totale ou 0) ; libellé = ce qui est en cours (« modèle néerlandais → français »…).
PROGRESS_HOOK = None
_label = ""


def _set_label(text):
    global _label
    _label = text


def _progress(done, total):
    if PROGRESS_HOOK:
        try:
            PROGRESS_HOOK(_label, done, total)
        except Exception:  # noqa: BLE001
            pass


# --------------------------------------------------------------------------
# Téléchargement
# --------------------------------------------------------------------------
def _download_powershell(url, dest, log, min_size=1):
    """PowerShell gère le proxy de l'entreprise avec l'authentification Windows. Copie par blocs
    pour pouvoir afficher la progression (octets reçus / taille totale)."""
    if os.name != "nt":
        return False
    q = lambda x: x.replace(chr(39), chr(39) * 2)  # noqa: E731
    ps = (
        "$ErrorActionPreference='Stop';"
        "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;"
        "$p=[Net.WebRequest]::GetSystemWebProxy();$p.Credentials=[Net.CredentialCache]::DefaultNetworkCredentials;"
        f"$r=[Net.WebRequest]::Create('{q(url)}');$r.Proxy=$p;$r.Timeout=60000;$r.ReadWriteTimeout=120000;"
        "$resp=$r.GetResponse();[Console]::Out.WriteLine('TOTAL '+$resp.ContentLength);"
        f"$in=$resp.GetResponseStream();$out=[IO.File]::Create('{q(dest)}');"
        "$buf=New-Object byte[] 1048576;$done=0;$sw=[Diagnostics.Stopwatch]::StartNew();"
        "try{while(($n=$in.Read($buf,0,$buf.Length)) -gt 0){$out.Write($buf,0,$n);$done+=$n;"
        "if($sw.ElapsedMilliseconds -gt 400){[Console]::Out.WriteLine('DONE '+$done);$sw.Restart()}}}"
        "finally{$out.Close();$in.Close();$resp.Close()};[Console]::Out.WriteLine('DONE '+$done)"
    )
    _log("  téléchargement via PowerShell (proxy Windows)…", log)
    try:
        proc = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        total = 0
        for line in proc.stdout:
            parts = line.split()
            if len(parts) == 2 and parts[1].lstrip("-").isdigit():
                if parts[0] == "TOTAL":
                    total = max(0, int(parts[1]))
                    _progress(0, total)
                elif parts[0] == "DONE":
                    _progress(int(parts[1]), total)
        err = proc.stderr.read()
        proc.wait(timeout=60)
        if proc.returncode == 0 and os.path.exists(dest) and os.path.getsize(dest) >= min_size:
            return True
        _log("  échec PowerShell : " + err.strip()[:300], log)
    except Exception as e:  # noqa: BLE001
        _log(f"  échec PowerShell : {e}", log)
    return False


def _download_python(url, dest, log, min_size=1_000_000):
    _log("  téléchargement direct…", log)
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done, last, last_log = 0, 0, 0
            _progress(0, total)
            while True:
                buf = r.read(1 << 20)
                if not buf:
                    break
                f.write(buf)
                done += len(buf)
                if time.time() - last > 0.4:
                    _progress(done, total)
                    last = time.time()
                if total and time.time() - last_log > 5:
                    _log(f"  {done / total:.0%} de {total / 1e6:.0f} Mo", log)
                    last_log = time.time()
            _progress(done, total)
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
    m = mirror_entries().get(pair)
    if m:
        url = MIRROR_BASE + m["fichier"]
        dest = os.path.join(DL_DIR, pair, m["fichier"])
        _log("  source : miroir (modèle déjà converti)", log)
        if _download_powershell(url, dest, log) or _download_python(url, dest, log, min_size=1):
            if sha256(dest) == m["sha256"].lower():
                _log("  empreinte SHA-256 vérifiée.", log)
                return dest
            _log("  empreinte SHA-256 incorrecte : fichier rejeté.", log)
        if os.path.exists(dest):
            os.remove(dest)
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


def is_ct2_zip(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        names = {os.path.basename(n) for n in z.namelist()}
    return all(f in names for f in CT2_FILES)


def install_ct2_zip(pair, zip_path, log=None):
    """Archive d'un modèle déjà converti (miroir ou export) : simple décompression."""
    out_dir = os.path.join(MODELS_DIR, pair)
    tmp = tempfile.mkdtemp(prefix="pvtrad_")
    try:
        _log("  décompression du modèle converti…", log)
        with zipfile.ZipFile(zip_path) as z:
            for n in z.namelist():
                if ".." in n.replace("\\", "/").split("/") or n.startswith(("/", "\\")):
                    raise RuntimeError("Archive refusée : chemin suspect.")
            z.extractall(tmp)
        hit = glob.glob(os.path.join(tmp, "**", "model.bin"), recursive=True)
        if not hit:
            raise RuntimeError("Archive inattendue : model.bin introuvable.")
        if os.path.exists(out_dir):
            shutil.rmtree(out_dir)
        shutil.copytree(os.path.dirname(hit[0]), out_dir)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out_dir


def export_models(dest, pairs=PAIRS, log=None):
    """Crée les archives des modèles installés + modeles_miroir.json (à publier sur le miroir)."""
    os.makedirs(dest, exist_ok=True)
    manifest = {}
    for pair in pairs:
        src = os.path.join(MODELS_DIR, pair)
        if not is_installed(pair):
            _log(f"  {pair} : non installé, ignoré.", log)
            continue
        name = f"opusmt-{pair}-ct2-int8.zip"
        path = os.path.join(dest, name)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(os.listdir(src)):
                if os.path.isfile(os.path.join(src, f)):
                    z.write(os.path.join(src, f), f"{pair}/{f}")
        manifest[pair] = {"fichier": name, "sha256": sha256(path), "taille": os.path.getsize(path)}
        _log(f"  {name} : {manifest[pair]['taille'] / 1e6:.0f} Mo, SHA-256 {manifest[pair]['sha256']}", log)
    with open(os.path.join(dest, "modeles_miroir.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    _log(f"\nFichiers prêts dans {dest}\n"
         "- les .zip vont sur le miroir, dans le dossier modeles/\n"
         "- modeles_miroir.json remplace app/pvtrad/modeles_miroir.json dans le dépôt.", log)
    return manifest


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


def install(pairs=PAIRS, log=None, allow_download=True, ocr=True):
    ok = True
    for pair in pairs:
        _log(f"\n=== Modèle {pair.upper()}", log)
        if is_installed(pair):
            _log("  déjà installé.", log)
            continue
        _set_label({"fr-nl": "modèle français → néerlandais", "nl-fr": "modèle néerlandais → français"}[pair])
        z = get_zip(pair, log, allow_download)
        if not z:
            ok = False
            _log(
                "  ÉCHEC : impossible de télécharger le modèle.\n"
                "  Solution manuelle : téléchargez sur un PC connecté à Internet\n"
                + "".join(f"    {u}\n" for _, u in SOURCES[pair][:1])
                + f"  puis copiez le fichier .zip dans le dossier :\n    {os.path.join(DL_DIR, pair)}\n"
                "  et relancez « Installer les modeles.bat ».", log)
            continue
        try:
            if is_ct2_zip(z):
                install_ct2_zip(pair, z, log)
            else:
                _log("  conversion du modèle (une à deux minutes)…", log)
                convert_zip(pair, z, log)
            smoke_test(pair, log)
            _log("  OK.", log)
        except Exception as e:  # noqa: BLE001
            ok = False
            _log(f"  ÉCHEC de la conversion : {e}", log)
    if ocr:
        install_ocr_ext(log, allow_download)     # facultatif : n'empêche pas de traduire
    return ok


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--exporter":
        export_models(sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT_DIR, "export-modeles"))
        sys.exit(0)
    good = install()
    print("\nInstallation terminée." if good else "\nInstallation incomplète (voir ci-dessus).")
    sys.exit(0 if good else 1)
