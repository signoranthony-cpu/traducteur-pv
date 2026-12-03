"""Archives .zip : traduction de tous les PDF et documents Word qu'elles contiennent.

Le zip est décompressé dans un dossier temporaire local (supprimé ensuite, même en cas
d'erreur ou d'annulation) ; les traductions et rapports sont rassemblés dans un nouveau zip
« <nom>_traductions.zip », avec la même arborescence que l'archive d'origine.
"""

import os
import shutil
import tempfile
import zipfile

DOC_EXT = (".pdf", ".docx")
MAX_TOTAL = 4 * 1024 ** 3          # garde-fou : 4 Go décompressés au maximum
MAX_DEPTH = 2                      # zip dans un zip : un niveau d'imbrication accepté


def _member_name(info):
    """Nom de fichier lisible : les zip créés par l'Explorateur Windows encodent les noms
    en page de code OEM (850 en Belgique) sans le signaler ; Python les lit comme cp437."""
    name = info.filename
    if not info.flag_bits & 0x800:
        try:
            name = name.encode("cp437").decode("cp850")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return name.replace("\\", "/")


def _safe_rel(name):
    """Chemin relatif sûr (pas de « .. », pas de chemin absolu), ou None."""
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts) or ":" in parts[0]:
        return None
    return os.path.join(*parts)


def _skip(rel):
    base = os.path.basename(rel)
    return (rel.startswith("__MACOSX") or base.startswith(("~$", "._")) or base.lower() == "thumbs.db")


def list_documents(zip_path):
    """Noms (lisibles) des PDF / .docx contenus dans l'archive (sans les zip imbriqués)."""
    with zipfile.ZipFile(zip_path) as z:
        return [_member_name(i) for i in z.infolist()
                if not i.is_dir() and _member_name(i).lower().endswith(DOC_EXT)
                and not _skip(_member_name(i))]


def extract_documents(zip_path, dest, depth=0, log=None):
    """Décompresse les PDF / .docx (et les zip imbriqués) dans dest ; renvoie leurs chemins."""
    found, total = [], 0
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            name = _member_name(info)
            rel = _safe_rel(name)
            if rel is None or _skip(rel):
                continue
            low = rel.lower()
            if not (low.endswith(DOC_EXT) or (low.endswith(".zip") and depth < MAX_DEPTH - 1)):
                continue
            total += info.file_size
            if total > MAX_TOTAL:
                raise ValueError("Archive trop volumineuse une fois décompressée (plus de 4 Go).")
            if info.flag_bits & 0x1:
                raise ValueError("Archive protégée par mot de passe : décompressez-la d'abord.")
            target = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            if low.endswith(".zip"):
                sub = os.path.splitext(target)[0]
                try:
                    found += extract_documents(target, sub, depth + 1, log)
                except zipfile.BadZipFile:
                    if log:
                        log(f"   archive illisible ignorée : {rel}")
                os.remove(target)
            else:
                found.append(target)
    return sorted(found)


def translate_zip(zip_path, out_dir, translate_one, progress=None, cancel=None, log=None):
    """translate_one(chemin, dossier_sortie, progress) -> résultat (avec .outputs).
    Renvoie (chemin du zip de traductions ou None, [(nom, résultat ou exception)])."""
    progress = progress or (lambda f, m: None)
    log = log or (lambda m: None)
    stem = os.path.splitext(os.path.basename(zip_path))[0]
    tmp = tempfile.mkdtemp(prefix="pvtrad_zip_")
    results = []
    try:
        src_root, out_root = os.path.join(tmp, "source"), os.path.join(tmp, "traductions")
        files = extract_documents(zip_path, src_root, log=log)
        if not files:
            raise ValueError("Aucun PDF ni document Word (.docx) dans cette archive.")
        log(f"   {len(files)} document(s) dans l'archive")
        n = len(files)
        for i, f in enumerate(files):
            if cancel and cancel():
                raise InterruptedError("Annulé")
            rel = os.path.relpath(f, src_root)
            log(f"   > {rel}")
            sub_out = os.path.join(out_root, os.path.dirname(rel))

            def prog(frac, msg, i=i, rel=rel):
                progress((i + frac) / n, f"{os.path.basename(rel)} ({i + 1}/{n}) : {msg}")
            try:
                results.append((rel, translate_one(f, sub_out, prog)))
            except InterruptedError:
                raise
            except Exception as e:  # noqa: BLE001
                results.append((rel, e))
        produced = [os.path.join(d, x) for d, _, xs in os.walk(out_root) for x in xs] \
            if os.path.isdir(out_root) else []
        if not produced:
            return None, results
        os.makedirs(out_dir, exist_ok=True)
        out_zip = os.path.join(out_dir, f"{stem}_traductions.zip")
        k = 2
        while os.path.exists(out_zip):
            out_zip = os.path.join(out_dir, f"{stem}_traductions ({k}).zip")
            k += 1
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(produced):
                z.write(p, os.path.relpath(p, out_root))
        return out_zip, results
    finally:
        # les pièces décompressées ne doivent pas rester dans le dossier temporaire
        shutil.rmtree(tmp, ignore_errors=True)
