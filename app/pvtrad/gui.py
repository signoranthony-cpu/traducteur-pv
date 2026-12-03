"""Interface graphique (tkinter) du Traducteur PV : onglets Documents et Texte."""

import os
import queue
import sys
import threading
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import CREDIT, PAIRS, ROOT_DIR, __version__
from . import models
from .textutils import detect_lang

DOC_TYPES = (".pdf", ".docx", ".zip")

# Glisser-déposer : extension tkdnd (paquet tkinterdnd2, fourni avec le programme). En cas
# d'absence ou d'échec de chargement, la fenêtre fonctionne normalement sans cette fonction.
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # noqa: BLE001
    DND_FILES = TkinterDnD = None


class App(tk.Tk):
    def __init__(self, files=()):
        super().__init__()
        self.title(f"Traducteur PV - FR <> NL (version test {__version__})")
        self.geometry("860x680")
        self.minsize(720, 560)
        self.q = queue.Queue()
        self.worker = None
        self.cancel_flag = False
        self.translators = {}
        self.tr_lock = threading.Lock()
        self.last_out_dir = None

        self._build()
        self._enable_drop()
        for f in files:
            self._add_file(f)
        self._refresh_models()
        self.after(100, self._poll)

    # ------------------------------------------------------------------ outils
    def get_translator(self, pair):
        from .engine import SegmentTranslator
        with self.tr_lock:
            if pair not in self.translators:
                self.translators[pair] = SegmentTranslator(pair)
            return self.translators[pair]

    def _engine_ready(self, pairs):
        missing = [p for p in pairs if not models.is_installed(p)]
        if missing and len(missing) == len(pairs):
            messagebox.showwarning("Traducteur PV", "Modèle manquant : " + ", ".join(m.upper() for m in missing)
                                   + "\nCliquez sur « Installer les modèles ».")
            return False
        return True

    # ------------------------------------------------------------------ UI
    def _build(self):
        style = ttk.Style(self)
        try:
            style.theme_use("vista" if os.name == "nt" else "clam")
        except tk.TclError:
            pass
        tk.Label(self, text="Traduction automatique locale - aucun texte ne quitte ce PC. "
                            "Résultat non officiel, à vérifier.",
                 bg="#fff4d6", fg="#6b4b00", anchor="w", padx=8, pady=4).pack(fill="x")

        mod = ttk.Frame(self)
        mod.pack(fill="x", padx=8, pady=(4, 0))
        self.models_label = ttk.Label(mod, text="")
        self.models_label.pack(side="left")
        self.install_btn = ttk.Button(mod, text="Installer les modèles", command=self._install_models)
        self.install_btn.pack(side="right")

        ttk.Label(self, text=f"Traducteur PV {__version__} - {CREDIT}", foreground="#777",
                  font=("Segoe UI", 8) if os.name == "nt" else None).pack(side="bottom", anchor="e", padx=10, pady=(0, 4))

        nb = self.nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=6)
        self.tab_docs = ttk.Frame(nb)
        self.tab_text = ttk.Frame(nb)
        nb.add(self.tab_docs, text="  Documents (PDF, Word)  ")
        nb.add(self.tab_text, text="  Texte  ")
        self._build_docs(self.tab_docs)
        self._build_text(self.tab_text)

    def _build_docs(self, root):
        pad = dict(padx=8, pady=4)
        files = ttk.LabelFrame(root, text="Documents à traduire (PDF, Word .docx, ou archive .zip)")
        files.pack(fill="both", expand=True, **pad)
        self.listbox = tk.Listbox(files, selectmode="extended", height=7)
        self.listbox.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=6)
        sb = ttk.Scrollbar(files, orient="vertical", command=self.listbox.yview)
        sb.pack(side="left", fill="y", pady=6)
        self.listbox.config(yscrollcommand=sb.set)
        btns = ttk.Frame(files)
        btns.pack(side="left", fill="y", padx=6, pady=6)
        ttk.Button(btns, text="Ajouter des fichiers...", command=self._browse).pack(fill="x", pady=2)
        ttk.Button(btns, text="Ajouter un dossier...", command=self._browse_dir).pack(fill="x", pady=2)
        ttk.Button(btns, text="Retirer", command=self._remove).pack(fill="x", pady=2)
        ttk.Button(btns, text="Vider", command=lambda: self.listbox.delete(0, "end")).pack(fill="x", pady=2)
        self.drop_hint = ttk.Label(root, text="", foreground="#777")
        self.drop_hint.pack(anchor="w", padx=14)

        opts = ttk.LabelFrame(root, text="Options")
        opts.pack(fill="x", **pad)
        self.direction = tk.StringVar(value="auto")
        ttk.Label(opts, text="Sens :").grid(row=0, column=0, sticky="w", padx=6, pady=3)
        for i, (v, lbl) in enumerate([("auto", "Détection automatique"), ("fr-nl", "Français -> Néerlandais"),
                                      ("nl-fr", "Néerlandais -> Français")]):
            ttk.Radiobutton(opts, text=lbl, value=v, variable=self.direction).grid(row=0, column=1 + i, sticky="w", padx=6)
        self.bilingual = tk.BooleanVar(value=False)
        self.highlight = tk.BooleanVar(value=False)
        self.force_ocr = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Créer aussi une version bilingue (PDF, côte à côte)",
                        variable=self.bilingual).grid(row=1, column=1, columnspan=2, sticky="w", padx=6, pady=2)
        ttk.Checkbutton(opts, text="Surligner les passages à vérifier",
                        variable=self.highlight).grid(row=1, column=3, sticky="w", padx=6, pady=2)
        ttk.Checkbutton(opts, text="Refaire l'OCR même si le PDF scanné contient déjà du texte",
                        variable=self.force_ocr).grid(row=2, column=1, columnspan=3, sticky="w", padx=6, pady=2)
        self.out_mode = tk.StringVar(value="")
        ttk.Label(opts, text="Sortie :").grid(row=3, column=0, sticky="w", padx=6, pady=3)
        self.out_label = ttk.Label(opts, text="sous-dossier « traductions » à côté de chaque fichier",
                                   foreground="#555")
        self.out_label.grid(row=3, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Button(opts, text="Choisir un dossier...", command=self._choose_out).grid(row=3, column=3, sticky="w", padx=6)

        run = ttk.Frame(root)
        run.pack(fill="x", **pad)
        self.go_btn = ttk.Button(run, text="Traduire", command=self._start)
        self.go_btn.pack(side="left")
        self.cancel_btn = ttk.Button(run, text="Annuler", command=self._cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=6)
        self.open_btn = ttk.Button(run, text="Ouvrir le dossier des traductions", command=self._open_out,
                                   state="disabled")
        self.open_btn.pack(side="right")
        self.progress = ttk.Progressbar(root, mode="determinate", maximum=1000)
        self.progress.pack(fill="x", padx=8)
        self.status = ttk.Label(root, text="Prêt.")
        self.status.pack(fill="x", padx=8)
        logf = ttk.LabelFrame(root, text="Journal")
        logf.pack(fill="both", expand=True, **pad)
        self.log = tk.Text(logf, height=7, wrap="word", state="disabled", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, padx=6, pady=6)

    def _build_text(self, root):
        bar = ttk.Frame(root)
        bar.pack(fill="x", padx=8, pady=(8, 4))
        self.t_dir = tk.StringVar(value="auto")
        ttk.Label(bar, text="Sens :").pack(side="left")
        for v, lbl in [("auto", "Automatique"), ("fr-nl", "FR -> NL"), ("nl-fr", "NL -> FR")]:
            ttk.Radiobutton(bar, text=lbl, value=v, variable=self.t_dir).pack(side="left", padx=6)
        ttk.Button(bar, text="Inverser", command=self._swap).pack(side="left", padx=10)
        self.t_info = ttk.Label(bar, text="", foreground="#555")
        self.t_info.pack(side="right")

        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=8, pady=4)
        left, right = ttk.Frame(panes), ttk.Frame(panes)
        panes.add(left, weight=1)
        panes.add(right, weight=1)
        self.src_label = ttk.Label(left, text="Texte à traduire")
        self.src_label.pack(anchor="w")
        self.t_src = tk.Text(left, wrap="word", undo=True, font=("Segoe UI", 10) if os.name == "nt" else None)
        self.t_src.pack(fill="both", expand=True)
        self.tgt_label = ttk.Label(right, text="Traduction")
        self.tgt_label.pack(anchor="w")
        self.t_tgt = tk.Text(right, wrap="word", font=("Segoe UI", 10) if os.name == "nt" else None,
                             background="#f7f7f7")
        self.t_tgt.pack(fill="both", expand=True)
        self.t_tgt.tag_configure("warn", background="#fff0a0")

        bot = ttk.Frame(root)
        bot.pack(fill="x", padx=8, pady=6)
        self.t_go = ttk.Button(bot, text="Traduire  (Ctrl+Entrée)", command=self._translate_text)
        self.t_go.pack(side="left")
        ttk.Button(bot, text="Effacer", command=lambda: (self.t_src.delete("1.0", "end"),
                                                          self.t_tgt.delete("1.0", "end"))).pack(side="left", padx=6)
        ttk.Button(bot, text="Copier la traduction", command=self._copy).pack(side="right")
        self.t_src.bind("<Control-Return>", lambda e: (self._translate_text(), "break")[1])
        self.t_tgt.bind("<Control-Return>", lambda e: (self._translate_text(), "break")[1])

    # ------------------------------------------------------------- texte libre
    def _swap(self):
        cur = self.t_dir.get()
        tgt = self.t_tgt.get("1.0", "end-1c")
        if tgt.strip():
            self.t_src.delete("1.0", "end")
            self.t_src.insert("1.0", tgt)
            self.t_tgt.delete("1.0", "end")
        self.t_dir.set({"fr-nl": "nl-fr", "nl-fr": "fr-nl"}.get(cur, "auto"))

    def _copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.t_tgt.get("1.0", "end-1c"))
        self.t_info.config(text="Traduction copiée.")

    def _translate_text(self):
        text = self.t_src.get("1.0", "end-1c")
        if not text.strip():
            return
        pair = self.t_dir.get()
        if pair == "auto":
            lang = detect_lang(text)
            if lang is None:
                # peu de mots : on regarde quel modèle « reconnaît » le mieux… à défaut NL -> FR
                lang = "nl" if any(w in text.lower().split() for w in ("de", "het", "en", "van")) else "fr"
            pair = "fr-nl" if lang == "fr" else "nl-fr"
        if not self._engine_ready((pair,)):
            return
        self.t_go.config(state="disabled")
        self.t_info.config(text=f"Traduction {pair.upper()} en cours...")

        def job():
            try:
                from .textutils import check_translation
                tr = self.get_translator(pair)
                lines = text.split("\n")
                todo = [l for l in lines if l.strip()]
                outs = iter(tr.translate_paragraphs(todo))
                result, warns = [], 0
                for l in lines:
                    if l.strip():
                        o = next(outs)
                        iss = check_translation(l, o)
                        warns += bool(iss)
                        result.append((o, bool(iss)))
                    else:
                        result.append((l, False))
                self.q.put(("text_done", (pair, result, warns)))
            except Exception as e:  # noqa: BLE001
                self.q.put(("text_err", str(e)))

        threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------------- glisser-déposer
    def _enable_drop(self):
        """Fichiers, dossiers ou zip déposés sur la fenêtre -> ajoutés à la liste."""
        self.dnd_ok = False
        if TkinterDnD is None:
            return
        try:
            TkinterDnD._require(self)

            def register(w):
                # la fenêtre principale (tk.Tk) n'est pas une cible : on inscrit tous ses widgets
                if isinstance(w, tk.BaseWidget):
                    try:
                        w.drop_target_register(DND_FILES)
                        w.dnd_bind("<<Drop>>", self._on_drop)
                    except Exception:  # noqa: BLE001
                        pass
                for child in w.winfo_children():
                    register(child)
            register(self)
            self.dnd_ok = True
            self.drop_hint.config(text="Glissez ici des PDF, des documents Word, des dossiers ou des .zip")
        except Exception:  # noqa: BLE001
            self.dnd_ok = False

    def _on_drop(self, event):
        try:
            paths = self.tk.splitlist(event.data)
        except Exception:  # noqa: BLE001
            paths = [event.data]
        self.nb.select(self.tab_docs)
        for p in paths:
            if os.path.exists(p):
                self._add_file(p)
        return getattr(event, "action", "copy")

    # ------------------------------------------------------------- documents
    def _add_file(self, path):
        path = os.path.abspath(path)
        if os.path.isdir(path):
            for name in sorted(os.listdir(path)):
                if name.lower().endswith(DOC_TYPES) and not name.startswith("~$"):
                    self._add_file(os.path.join(path, name))
            return
        if path.lower().endswith(DOC_TYPES) and path not in self.listbox.get(0, "end"):
            self.listbox.insert("end", path)
        elif path.lower().endswith(".doc"):
            messagebox.showinfo("Traducteur PV", "Ancien format Word (.doc) non pris en charge : "
                                "ouvrez-le dans Word et enregistrez-le en .docx.")

    def _browse(self):
        for f in filedialog.askopenfilenames(title="Choisir des documents",
                                             filetypes=[("PDF, Word et zip", "*.pdf *.docx *.zip"), ("PDF", "*.pdf"),
                                                        ("Word", "*.docx"), ("Archive zip", "*.zip")]):
            self._add_file(f)

    def _browse_dir(self):
        d = filedialog.askdirectory(title="Choisir un dossier contenant des PDF ou des .docx")
        if d:
            self._add_file(d)

    def _remove(self):
        for i in reversed(self.listbox.curselection()):
            self.listbox.delete(i)

    def _choose_out(self):
        d = filedialog.askdirectory(title="Dossier de sortie")
        if d:
            self.out_mode.set(d)
            self.out_label.config(text=d)

    def _open_out(self):
        if self.last_out_dir and os.path.isdir(self.last_out_dir):
            if os.name == "nt":
                os.startfile(self.last_out_dir)  # noqa: S606
            else:
                messagebox.showinfo("Dossier", self.last_out_dir)

    def _refresh_models(self):
        parts = [f"{p.upper()} : {'installé' if models.is_installed(p) else 'ABSENT'}" for p in PAIRS]
        self.models_label.config(text="Modèles   " + "    ".join(parts))
        all_ok = all(models.is_installed(p) for p in PAIRS)
        self.install_btn.config(state="disabled" if all_ok else "normal")

    def _write(self, msg):
        self.log.config(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def _busy(self, busy):
        self.go_btn.config(state="disabled" if busy else "normal")
        self.cancel_btn.config(state="normal" if busy else "disabled")
        if busy:
            self.install_btn.config(state="disabled")
        else:
            self._refresh_models()

    def _install_models(self):
        if self.worker and self.worker.is_alive():
            return
        self._busy(True)
        self.progress.config(mode="indeterminate")
        self.progress.start(15)
        self.status.config(text="Installation des modèles...")

        def job():
            try:
                ok = models.install(log=lambda m: self.q.put(("log", m)))
                self.q.put(("log", "Installation terminée." if ok else "Installation incomplète."))
            except Exception:  # noqa: BLE001
                self.q.put(("log", traceback.format_exc()))
            self.q.put(("install_done", None))

        self.worker = threading.Thread(target=job, daemon=True)
        self.worker.start()

    def _cancel(self):
        self.cancel_flag = True
        self.status.config(text="Annulation demandée...")

    def _start(self):
        files = list(self.listbox.get(0, "end"))
        if not files:
            messagebox.showwarning("Traducteur PV", "Ajoutez d'abord un ou plusieurs documents.")
            return
        direction = self.direction.get()
        needed = PAIRS if direction == "auto" else (direction,)
        if not self._engine_ready(needed):
            return
        self.cancel_flag = False
        self._busy(True)
        out_choice = self.out_mode.get()
        bil, hl, focr = self.bilingual.get(), self.highlight.get(), self.force_ocr.get()
        make = self.get_translator

        def translate_one(f, out_dir, prog):
            from .docxproc import translate_docx
            from .pdfproc import translate_pdf
            if f.lower().endswith(".docx"):
                res = translate_docx(f, out_dir, make, direction=direction,
                                     highlight=hl, progress=prog, cancel=lambda: self.cancel_flag)
                msg = (f"   {res.direction.upper()} - {res.units} paragraphe(s) traduit(s), "
                       f"{res.seconds:.0f} s, {len(res.flagged)} passage(s) à vérifier")
            else:
                res = translate_pdf(f, out_dir, make, direction=direction, bilingual=bil,
                                    highlight=hl, progress=prog, cancel=lambda: self.cancel_flag,
                                    force_ocr=focr)
                msg = (f"   {res.direction.upper()} - {res.pages} page(s), {res.seconds:.0f} s, "
                       f"{len(res.flagged)} passage(s) à vérifier")
                if res.layer_pages:
                    msg += f", texte OCR existant réutilisé sur {len(res.layer_pages)} page(s)"
                if res.same_lang_pages:
                    msg += f", {len(res.same_lang_pages)} page(s) déjà dans la langue cible"
                if res.scan_pages:
                    msg += f", {len(res.scan_pages)} page(s) scannée(s) non traduite(s)"
            self.q.put(("log", msg))
            for o in res.outputs:
                self.q.put(("log", "   -> " + os.path.basename(o)))
            return res

        def log_error(f):
            with open(os.path.join(ROOT_DIR, "erreurs.log"), "a", encoding="utf-8") as lf:
                lf.write(f"\n--- {f}\n{traceback.format_exc()}")

        def job():
            from .archive import translate_zip
            n = len(files)
            for i, f in enumerate(files):
                if self.cancel_flag:
                    break
                out_dir = out_choice or os.path.join(os.path.dirname(f), "traductions")
                self.q.put(("log", f"> {os.path.basename(f)}"))

                def prog(frac, msg, i=i):
                    self.q.put(("progress", ((i + frac) / n, f"[{i + 1}/{n}] {msg}")))
                try:
                    if f.lower().endswith(".zip"):
                        def one(path, sub_out, p):
                            try:
                                return translate_one(path, sub_out, p)
                            except InterruptedError:
                                raise
                            except Exception as e:  # noqa: BLE001
                                self.q.put(("log", f"   ERREUR : {e}"))
                                log_error(path)
                                raise
                        out_zip, results = translate_zip(f, out_dir, one, progress=prog,
                                                         cancel=lambda: self.cancel_flag,
                                                         log=lambda m: self.q.put(("log", m)))
                        bad = sum(1 for _, r in results if isinstance(r, Exception))
                        if out_zip:
                            self.q.put(("log", f"   -> {os.path.basename(out_zip)} "
                                               f"({len(results) - bad} document(s) traduit(s)"
                                               + (f", {bad} en erreur" if bad else "") + ")"))
                    else:
                        translate_one(f, out_dir, prog)
                    self.last_out_dir = out_dir
                except InterruptedError:
                    self.q.put(("log", "   annulé."))
                    break
                except Exception as e:  # noqa: BLE001
                    self.q.put(("log", f"   ERREUR : {e}"))
                    log_error(f)
            self.q.put(("done", None))

        self.worker = threading.Thread(target=job, daemon=True)
        self.worker.start()

    def _poll(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "log":
                    self._write(data)
                elif kind == "progress":
                    frac, msg = data
                    self.progress.config(mode="determinate", value=int(frac * 1000))
                    self.status.config(text=msg)
                elif kind == "done":
                    self._busy(False)
                    self.progress.config(value=1000)
                    self.status.config(text="Terminé.")
                    if self.last_out_dir:
                        self.open_btn.config(state="normal")
                elif kind == "install_done":
                    self.progress.stop()
                    self.progress.config(mode="determinate", value=0)
                    self._busy(False)
                    self.status.config(text="Prêt.")
                elif kind == "text_done":
                    pair, result, warns = data
                    self.t_tgt.delete("1.0", "end")
                    for j, (line, warn) in enumerate(result):
                        self.t_tgt.insert("end", line, ("warn",) if warn else ())
                        if j < len(result) - 1:
                            self.t_tgt.insert("end", "\n")
                    s, t = pair.split("-")
                    self.src_label.config(text=f"Texte à traduire ({s.upper()})")
                    self.tgt_label.config(text=f"Traduction ({t.upper()})")
                    self.t_info.config(text=(f"{warns} ligne(s) surlignée(s) à vérifier" if warns
                                             else "Traduction terminée."))
                    self.t_go.config(state="normal")
                elif kind == "text_err":
                    self.t_info.config(text="Erreur : " + data)
                    self.t_go.config(state="normal")
        except queue.Empty:
            pass
        self.after(100, self._poll)


def main():
    files = [a for a in sys.argv[1:] if os.path.exists(a)]
    App(files).mainloop()


if __name__ == "__main__":
    main()
