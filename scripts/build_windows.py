"""Construit le paquet Windows portable (zip, sans installation) de Traducteur PV.

Fonctionne depuis Linux ou Windows, avec Python >= 3.10 et un accès Internet :
    python scripts/build_windows.py            # -> dist/TraducteurPV-<version>.zip

Le paquet contient : Python 3.12 autonome (python-build-standalone), les bibliothèques
compilées pour Windows x64, les DLL d'exécution Microsoft, l'application, les modèles
d'OCR rapide (Tesseract tessdata_fast FR/NL). L'OCR précis (OnnxTR) est une extension
séparée, dist/OCR-precis.zip, téléchargée au premier démarrage (incluse dans le paquet complet).

Modèles de traduction : inclus si modeles/fr-nl et modeles/nl-fr sont installés dans le
dépôt (paquet « complet », zip -> TraducteurPV-complet.zip) ; sinon
l'utilisateur les installe avec « Installer les modeles.bat ».
"""

import glob
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
OUT = os.path.join(DIST, "TraducteurPV")
CACHE = os.path.join(DIST, "_cache")

PYTHON_URL = ("https://github.com/astral-sh/python-build-standalone/releases/download/20241206/"
              "cpython-3.12.8+20241206-x86_64-pc-windows-msvc-install_only.tar.gz")

# Versions testées (Windows x64, CPython 3.12)
PACKAGES = [
    # PDF, traduction, Word
    "pymupdf==2.2", "ctranslate2==4.9.1", "sentencepiece==0.2.3", "numpy==2.5.5", "pyyaml==6.0.4",
    "python-docx==1.2.0", "lxml==6.2.1", "typing_extensions==4.16.0",
    # OCR rapide (Tesseract)
    "tesserocr==2.13.0", "pillow==13.0.0",
    # divers (langdetect)
    "six==1.17.0", "packaging==26.4",
    # glisser-déposer dans la fenêtre (extension Tcl tkdnd, binaires inclus)
    "tkinterdnd2==0.7.0",
]
# OCR précis (OnnxTR) : extension séparée « OCR-precis.zip », téléchargée au premier démarrage
# (paquet léger) ou incluse dans le paquet complet. Doit rester compatible avec numpy ci-dessus.
OCR_PACKAGES = [
    "onnxtr==0.10.0", "onnxruntime==1.32.0", "opencv-python-headless==5.1.0.95", "scipy==1.18.1",
    "pypdfium2==5.15.2", "pyclipper==1.4.0", "rapidfuzz==3.14.6", "huggingface_hub==2.5.0",
    "httpx2==2.17.0", "httpcore2==2.17.0", "h11==0.16.0", "idna==3.20", "truststore==0.10.5",
    "filelock==4.3.2", "tqdm==4.70.1", "anyascii==0.3.3", "defusedxml==0.7.1",
    "flatbuffers==25.12.19", "protobuf==7.36.2",
]
EXT_NAME = "ocr-precis"
SDIST_ONLY = ["langdetect==1.0.9"]          # pur Python, construit localement en wheel
MSVC_RUNTIME = "msvc-runtime==14.51.36231"   # msvcp140.dll & co (exigé par ctranslate2)

TESSDATA = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/"
ONNX_MODELS = [
    "https://github.com/felixdittrich92/OnnxTR/releases/download/v0.0.1/rep_fast_base-1b89ebf9.onnx",
    "https://github.com/felixdittrich92/OnnxTR/releases/download/v0.9.0/parseq-06b6a44c.onnx",
]

PIP_WIN = ["--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.12",
           "--implementation", "cp", "--no-deps"]


def run(cmd):
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)


def fetch(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    print("téléchargement", url)
    with urllib.request.urlopen(url, timeout=300) as r, open(dest + ".part", "wb") as f:
        shutil.copyfileobj(r, f)
    os.replace(dest + ".part", dest)
    return dest


def main():
    from pvtrad_version import VERSION  # noqa: E402  (voir plus bas)

    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)

    # 1. Python autonome
    tgz = fetch(PYTHON_URL, os.path.join(CACHE, "python-win.tar.gz"))
    with tarfile.open(tgz) as t:
        t.extractall(OUT)                   # -> OUT/python
    py = os.path.join(OUT, "python")
    for pattern in ("**/*.pdb",):
        for f in glob.glob(os.path.join(py, pattern), recursive=True):
            os.remove(f)
    for d in ("Lib/test", "Lib/idlelib", "Lib/ensurepip", "Lib/lib2to3", "Lib/turtledemo",
              "include", "libs", "Scripts", "tcl/tk8.6/demos"):
        shutil.rmtree(os.path.join(py, d), ignore_errors=True)
    sp = os.path.join(py, "Lib", "site-packages")

    # 2. Bibliothèques Windows
    run([sys.executable, "-m", "pip", "install", "-q", "--target", sp, *PIP_WIN, *PACKAGES])
    wheels = os.path.join(CACHE, "wheels")
    run([sys.executable, "-m", "pip", "wheel", "-q", "--no-deps", "-w", wheels, *SDIST_ONLY])
    run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--target", sp,
         *glob.glob(os.path.join(wheels, "langdetect-*.whl"))])

    # 3. DLL d'exécution Microsoft, à côté de python.exe
    msvc = os.path.join(CACHE, "msvc")
    run([sys.executable, "-m", "pip", "download", "-q", "-d", msvc, *PIP_WIN, MSVC_RUNTIME])
    with zipfile.ZipFile(glob.glob(os.path.join(msvc, "msvc_runtime-*.whl"))[0]) as z:
        for n in z.namelist():
            if n.lower().endswith(".dll") and "/data/" in n:
                with z.open(n) as src, open(os.path.join(py, os.path.basename(n)), "wb") as dst:
                    shutil.copyfileobj(src, dst)

    # 4. Allègement
    dnd = os.path.join(sp, "tkinterdnd2", "tkdnd")
    for d in os.listdir(dnd):
        if d != "win-x64":
            shutil.rmtree(os.path.join(dnd, d), ignore_errors=True)
    for d in ("pymupdf/layout", "pymupdf/mupdf-devel", "pymupdf4llm", "bin"):
        shutil.rmtree(os.path.join(sp, d), ignore_errors=True)
    for f in glob.glob(os.path.join(sp, "cv2", "opencv_videoio_ffmpeg*.dll")):
        os.remove(f)

    # 4b. Extension « OCR précis » (bibliothèques + modèles OnnxTR), construite à part
    ext = os.path.join(DIST, "ext", EXT_NAME)
    shutil.rmtree(os.path.join(DIST, "ext"), ignore_errors=True)
    ext_sp = os.path.join(ext, "site-packages")
    # --no-compile : pas de .pyc horodatés, l'archive reste identique d'une version à l'autre
    run([sys.executable, "-m", "pip", "install", "-q", "--no-compile", "--target", ext_sp, *PIP_WIN, *OCR_PACKAGES])
    for f in glob.glob(os.path.join(ext_sp, "cv2", "opencv_videoio_ffmpeg*.dll")):
        os.remove(f)
    for d in glob.glob(os.path.join(ext_sp, "scipy", "**", "tests"), recursive=True):
        shutil.rmtree(d, ignore_errors=True)
    shutil.rmtree(os.path.join(ext_sp, "bin"), ignore_errors=True)
    for f in glob.glob(os.path.join(ext_sp, "*.whl")):
        os.remove(f)
    os.makedirs(os.path.join(ext, "modeles"), exist_ok=True)
    for url in ONNX_MODELS:
        shutil.copy(fetch(url, os.path.join(CACHE, url.rsplit("/", 1)[-1])), os.path.join(ext, "modeles"))

    # 5. Application, lanceurs, modèles d'OCR
    shutil.copytree(os.path.join(ROOT, "app"), os.path.join(OUT, "app"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    for bat in glob.glob(os.path.join(ROOT, "*.bat")):
        shutil.copy(bat, OUT)
    shutil.copytree(os.path.join(ROOT, "outils"), os.path.join(OUT, "outils"))
    with open(os.path.join(ROOT, "LISEZMOI.txt"), encoding="utf-8") as f:
        txt = f.read().replace("\r\n", "\n")
    with open(os.path.join(OUT, "LISEZMOI.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(txt)
    for pair in ("fr-nl", "nl-fr"):
        d = os.path.join(OUT, "modeles", "telechargements", pair)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "LISEZ-MOI.txt"), "w", newline="\r\n") as f:
            f.write("Deposer ici l'archive .zip du modele (voir LISEZMOI.txt).\n")
    td = os.path.join(OUT, "modeles", "ocr", "tessdata")
    os.makedirs(td, exist_ok=True)
    for lang in ("fra", "nld"):
        shutil.copy(fetch(TESSDATA + f"{lang}.traineddata", os.path.join(CACHE, f"{lang}.traineddata")), td)
    shutil.copy(fetch(TESSDATA + "LICENSE", os.path.join(CACHE, "LICENSE-tessdata")),
                os.path.join(td, "LICENSE-tessdata.txt"))

    # 5b. Modèles de traduction déjà installés (paquet complet)
    complet = all(os.path.exists(os.path.join(ROOT, "modeles", p, "model.bin")) for p in ("fr-nl", "nl-fr"))
    if complet:
        for p in ("fr-nl", "nl-fr"):
            shutil.copytree(os.path.join(ROOT, "modeles", p), os.path.join(OUT, "modeles", p))
        shutil.copytree(ext, os.path.join(OUT, "extensions", EXT_NAME))
        print("modèles de traduction et OCR précis inclus (paquet complet)")

    # 6. Pré-compilation (si l'interpréteur de construction est un Python 3.12)
    if sys.version_info[:2] == (3, 12):
        # bibliothèque standard figée : « unchecked-hash » (le plus rapide) ; l'application, elle,
        # n'est PAS précompilée : une mise à jour copiée par-dessus doit toujours être prise en compte
        run([sys.executable, "-m", "compileall", "-q", "--invalidation-mode", "unchecked-hash",
             os.path.join(py, "Lib")])

    # 7. Zip
    # noms fixes : le lien « dernière version » de GitHub pointe vers TraducteurPV.zip
    zip_path = os.path.join(DIST, "TraducteurPV-complet.zip" if complet else "TraducteurPV.zip")
    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for d, _, files in os.walk(OUT):
            for f in files:
                p = os.path.join(d, f)
                z.write(p, os.path.relpath(p, DIST))
    print(f"\nPaquet prêt : {zip_path} ({os.path.getsize(zip_path) / 1e6:.0f} Mo)")

    # 8. Extension OCR précis seule (téléchargée au premier démarrage) + empreinte SHA-256
    import hashlib
    ext_zip = os.path.join(DIST, "OCR-precis.zip")
    if os.path.exists(ext_zip):
        os.remove(ext_zip)
    # archive reproductible (ordre et dates fixes) : même empreinte tant que les bibliothèques
    # de l'OCR précis ne changent pas, donc une copie sur le miroir reste valable
    paths = sorted(os.path.join(d, f) for d, _, files in os.walk(ext) for f in files)
    with zipfile.ZipFile(ext_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in paths:
            info = zipfile.ZipInfo(os.path.relpath(p, os.path.dirname(ext)).replace(os.sep, "/"),
                                   date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(p, "rb") as f:
                z.writestr(info, f.read(), compresslevel=6)
    h = hashlib.sha256()
    with open(ext_zip, "rb") as f:
        for buf in iter(lambda: f.read(1 << 20), b""):
            h.update(buf)
    with open(ext_zip + ".sha256", "w") as f:
        f.write(h.hexdigest() + "  OCR-precis.zip\n")
    print(f"Extension prête : {ext_zip} ({os.path.getsize(ext_zip) / 1e6:.0f} Mo)")


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(ROOT, "app"))
    import pvtrad
    sys.modules["pvtrad_version"] = type(sys)("pvtrad_version")
    sys.modules["pvtrad_version"].VERSION = pvtrad.__version__
    main()
