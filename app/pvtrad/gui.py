"""Interface graphique (tkinter) du Traducteur PV.

Disposition « liste + aperçu » : documents à gauche (zone de dépôt, liste, actions sur le
document choisi), aperçu de la page à droite, sens et bouton Traduire en bas. Les options
spéciales sont rangées dans la fenêtre « Options ». Onglet « Texte libre » pour un texte collé.
"""

import base64
import os
import queue
import sys
import threading
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import CREDIT, LANG_LABEL, PAIRS, ROOT_DIR, __version__
from . import models
from .i18n import NL
from .textutils import detect_lang

DOC_TYPES = (".pdf", ".docx", ".zip")

# Glisser-déposer : extension tkdnd (paquet tkinterdnd2, fourni avec le programme). En cas
# d'absence ou d'échec de chargement, la fenêtre fonctionne normalement sans cette fonction.
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # noqa: BLE001
    DND_FILES = TkinterDnD = None

# PyMuPDF et l'OCR ne doivent pas travailler sur deux fils d'exécution à la fois : la traduction,
# l'analyse des documents ajoutés et l'aperçu se partagent ce verrou.
PDF_LOCK = threading.Lock()

# Couleurs
BG = "#E9ECF1"
PANEL = "#FFFFFF"
LINE = "#D6DAE1"
INK = "#1D2430"
MUTED = "#5B6575"
ACCENT = "#1F5FAD"
ACCENT_DARK = "#174A87"
NOTE_BG, NOTE_FG = "#EEF4FB", "#23466E"
WARN_BG, WARN_FG = "#FFF4D6", "#6B4B00"
OK_FG = "#1E7A46"
ERR_FG = "#B3261E"
FONT = ("Segoe UI", 10) if os.name == "nt" else ("TkDefaultFont", 10)
FONT_B = (FONT[0], 10, "bold")
FONT_S = (FONT[0], 9)

DIRECTIONS = [("nl-fr", "Néerlandais → français"),
              ("fr-nl", "Français → néerlandais"),
              ("auto", "Automatique (selon chaque document)")]
OUT_NEXT = "À côté de chaque document (dossier « traductions »)"
OUT_CHOOSE = "Dans un dossier choisi…"
SETTINGS = os.path.join(ROOT_DIR, "parametres.json")


def _load_settings():
    try:
        import json
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_settings(data):
    try:
        import json
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def _open_path(path):
    if path and os.path.exists(path):
        if os.name == "nt":
            os.startfile(path)  # noqa: S606
        else:
            messagebox.showinfo("Traducteur PV", path)


class Doc:
    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)
        self.kind = os.path.splitext(path)[1].lower()
        self.info = [("analyse…", {})]    # morceaux (texte, paramètres) traduits à l'affichage
        self.state = ("Prêt", {})
        self.tag = "ready"
        self.translation = None      # fichier traduit (ou zip des traductions)
        self.report = None
        self.out_dir = None
        self.flagged = 0
        self.pages = 0


class App(tk.Tk):
    def __init__(self, files=()):
        super().__init__()
        self.settings = _load_settings()
        self.lang = self.settings.get("langue", "fr") if self.settings.get("langue") in ("fr", "nl") else "fr"
        self.ui_lang = tk.StringVar(value=self.lang)
        self.title(self.t("Traducteur PV — français ⇄ néerlandais"))
        self.geometry("1040x720")
        self.minsize(900, 600)
        self.configure(bg=BG)
        self.q = queue.Queue()
        self.worker = None
        self.cancel_flag = False
        self.translators = {}
        self.tr_lock = threading.Lock()
        self.docs: dict[str, Doc] = {}
        self.log_lines = []
        self.log_win = None
        self.opt_win = None
        self.preview_page = 0
        self.preview_side = "original"
        self.preview_img = None
        self.out_dir_choice = ""           # vide : à côté de chaque document
        self.dnd_ok = False

        self.direction = tk.StringVar(value="nl-fr")     # par défaut : néerlandais -> français
        self.bilingual = tk.BooleanVar(value=False)
        self.highlight = tk.BooleanVar(value=False)
        self.force_ocr = tk.BooleanVar(value=False)

        self._style()
        self._build()
        self._enable_drop()
        self._set_out_label()
        for f in files:
            self._add_file(f)
        self._refresh_models()
        self._refresh_list_state()
        self.after(100, self._poll)
        if not all(models.is_installed(p) for p in PAIRS) or not models.ocr_ext_installed():
            self.after(600, self._first_run_models)

    # ------------------------------------------------------------------ langue de l'interface
    def t(self, text, **kw):
        out = NL.get(text, text) if self.lang == "nl" else text
        return out.format(**kw) if kw else out

    def _lang_word(self, code):
        return self.t(LANG_LABEL[code])

    def _set_lang(self):
        new = self.ui_lang.get()
        if new == self.lang:
            return
        self.lang = new
        self.settings["langue"] = new
        _save_settings(self.settings)
        # reconstruction de la fenêtre (la liste et les options sont conservées)
        if self.opt_win is not None and self.opt_win.winfo_exists():
            self.opt_win.destroy()
        busy = bool(self.worker and self.worker.is_alive())
        self._view_val = self.view.get()
        self._t_dir_val = self.t_dir.get()
        sel = self.tree.selection()
        src, tgt = self.t_src.get("1.0", "end-1c"), self.t_tgt.get("1.0", "end-1c")
        for w in self.winfo_children():
            if not isinstance(w, tk.Toplevel):
                w.destroy()
        self.title(self.t("Traducteur PV — français ⇄ néerlandais"))
        self._build()
        self._enable_drop()
        for d in self.docs.values():
            self.tree.insert("", "end", iid=d.path, text="  " + d.name,
                             values=(self._info_text(d), self._state_text(d)), tags=(d.tag,))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
        self.t_src.insert("1.0", src)
        self.t_tgt.insert("1.0", tgt)
        if self.view.get() == "text":
            self._switch_view()
        self.dir_combo.current([k for k, _ in DIRECTIONS].index(self.direction.get()))
        self._set_out_label()
        self._refresh_models()
        self._refresh_list_state()
        if busy:
            self._busy(True)
        self._on_select()

    def _info_text(self, d):
        return " · ".join(self.t(txt, **kw) for txt, kw in d.info)

    def _state_text(self, d):
        txt, kw = d.state
        return self.t(txt, **kw)

    def _set_out_label(self):
        self.out_label.config(text=self.t("Traductions enregistrées dans {path}", path=self.out_dir_choice)
                              if self.out_dir_choice else self.t("Traductions enregistrées à côté de chaque document"))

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
            messagebox.showwarning("Traducteur PV", self.t("Les modèles de traduction ne sont pas installés.\n"
                                                           "Ouvrez « Options » puis « Installer les modèles »."))
            return False
        return True

    def _log(self, msg):
        self.log_lines.append(msg)
        if self.log_win is not None and self.log_win.winfo_exists():
            self.log_text.config(state="normal")
            self.log_text.insert("end", msg + "\n")
            self.log_text.see("end")
            self.log_text.config(state="disabled")

    # ------------------------------------------------------------------ style
    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("vista" if os.name == "nt" else "clam")
        except tk.TclError:
            pass
        st.configure(".", font=FONT)
        st.configure("Panel.TCheckbutton", background=PANEL)
        st.configure("Panel.TLabel", background=PANEL)
        st.configure("Hidden.TNotebook", borderwidth=0, background=BG)
        st.layout("Hidden.TNotebook.Tab", [])
        st.configure("Docs.Treeview", rowheight=44, font=FONT, background=PANEL, fieldbackground=PANEL)
        st.configure("Docs.Treeview.Heading", font=FONT_S)
        st.map("Docs.Treeview", background=[("selected", "#DCE8F7")], foreground=[("selected", INK)])
        st.configure("Seg.Toolbutton", padding=(16, 6), font=FONT)
        st.configure("Pill.Toolbutton", padding=(9, 6), font=FONT_B)
        st.configure("Sec.TButton", padding=(10, 4))
        st.configure("Nav.TButton", padding=(0, 0), font=(FONT[0], 12, "bold"), width=3)
        # liste sans le cadre noir du thème Windows
        st.layout("Docs.Treeview", [("Docs.Treeview.treearea", {"sticky": "nswe"})])

    def _link(self, parent, text, cmd, bg=PANEL, fg=ACCENT, font=FONT):
        b = tk.Label(parent, text=text, fg=fg, bg=bg, font=font, cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        return b

    def _button(self, parent, text, cmd, primary=False):
        if primary:
            return tk.Button(parent, text=text, command=cmd, bg=ACCENT, fg="white", activebackground=ACCENT_DARK,
                             activeforeground="white", relief="flat", font=(FONT[0], 11, "bold"),
                             padx=22, pady=8, cursor="hand2", bd=0)
        return ttk.Button(parent, text=text, command=cmd, style="Sec.TButton", cursor="hand2")

    # ------------------------------------------------------------------ fenêtre
    def _build(self):
        self.notice = tk.Label(self, text="  " + self.t("Tout est traité sur ce PC : aucun document n'est envoyé sur Internet. "
                                          "Traduction non officielle, à relire."),
                 bg=NOTE_BG, fg=NOTE_FG, anchor="w", font=FONT, pady=6)
        self.notice.pack(fill="x")

        foot = tk.Frame(self, bg=BG)
        foot.pack(side="bottom", fill="x")
        self.status = tk.Label(foot, text=self.t("Prêt"), bg=BG, fg=MUTED, font=FONT_S, anchor="w")
        self.status.pack(side="left", padx=14, pady=3)
        tk.Label(foot, text=f"Traducteur PV {__version__} · " + self.t(CREDIT), bg=BG, fg=MUTED,
                 font=FONT_S).pack(side="right", padx=14, pady=3)

        # bandeau « modèles absents » (affiché seulement si nécessaire)
        self.models_bar = tk.Frame(self, bg=WARN_BG)
        tk.Label(self.models_bar, text="  " + self.t("Les modèles de traduction ne sont pas encore installés."),
                 bg=WARN_BG, fg=WARN_FG, font=FONT).pack(side="left", pady=6)
        self._button(self.models_bar, self.t("Installer les modèles"), self._install_models).pack(side="right", padx=10, pady=4)

        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=16, pady=(10, 0))
        self.view = tk.StringVar(value=getattr(self, "_view_val", "docs"))
        seg = tk.Frame(head, bg="#DCE1E8", padx=3, pady=3)
        seg.pack(side="left")
        for val, label in (("docs", "Documents"), ("text", "Texte libre")):
            ttk.Radiobutton(seg, text=self.t(label), value=val, variable=self.view, style="Seg.Toolbutton",
                            command=self._switch_view).pack(side="left")
        # pastille de langue du programme : FR | NL
        pill = tk.Frame(head, bg="#DCE1E8", padx=3, pady=3)
        pill.pack(side="right")
        for code in ("fr", "nl"):
            ttk.Radiobutton(pill, text=code.upper(), value=code, variable=self.ui_lang, style="Pill.Toolbutton",
                            command=self._set_lang).pack(side="left")
        self._button(head, self.t("Aide"), self._help).pack(side="right", padx=8)
        self._button(head, self.t("Options"), self._open_options).pack(side="right")

        self.nb = ttk.Notebook(self, style="Hidden.TNotebook")
        self.nb.pack(fill="both", expand=True)
        self.tab_docs = tk.Frame(self.nb, bg=BG)
        self.tab_text = tk.Frame(self.nb, bg=BG)
        self.nb.add(self.tab_docs)
        self.nb.add(self.tab_text)
        self._build_docs(self.tab_docs)
        self._build_text(self.tab_text)

    def _switch_view(self):
        self.nb.select(self.tab_docs if self.view.get() == "docs" else self.tab_text)

    # ------------------------------------------------------------------ onglet documents
    def _build_docs(self, root):
        bottom = tk.Frame(root, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        bottom.pack(side="bottom", fill="x")
        inner = tk.Frame(bottom, bg=PANEL)
        inner.pack(fill="x", padx=16, pady=10)
        tk.Label(inner, text=self.t("Sens de traduction"), bg=PANEL, fg=INK, font=FONT).pack(side="left")
        self.dir_combo = ttk.Combobox(inner, state="readonly", width=40, values=[self.t(lbl) for _, lbl in DIRECTIONS])
        self.dir_combo.current([k for k, _ in DIRECTIONS].index(self.direction.get()))
        self.dir_combo.bind("<<ComboboxSelected>>",
                            lambda e: self.direction.set(DIRECTIONS[self.dir_combo.current()][0]))
        self.dir_combo.pack(side="left", padx=10)
        self.out_label = tk.Label(inner, text="",
                                  bg=PANEL, fg=MUTED, font=FONT_S)
        self.out_label.pack(side="left", padx=6)
        self.go_btn = self._button(inner, self.t("Traduire"), self._start_or_stop, primary=True)
        self.go_btn.pack(side="right")
        self.progress = ttk.Progressbar(bottom, mode="determinate", maximum=1000)

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=16, pady=10)

        # --- aperçu (droite)
        prev = tk.Frame(body, bg=PANEL, highlightbackground=LINE, highlightthickness=1, width=340)
        prev.pack(side="right", fill="y", padx=(14, 0))
        prev.pack_propagate(False)
        ph = tk.Frame(prev, bg=PANEL)
        ph.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(ph, text=self.t("Aperçu"), bg=PANEL, fg=INK, font=FONT_B).pack(side="left")
        nav = self.nav = tk.Frame(ph, bg=PANEL)
        nav.pack(side="right")
        self.prev_btn = ttk.Button(nav, text="‹", style="Nav.TButton", command=lambda: self._turn(-1))
        self.prev_btn.pack(side="left")
        self.page_label = tk.Label(nav, text="", bg=PANEL, fg=INK, font=FONT, width=11)
        self.page_label.pack(side="left")
        self.next_btn = ttk.Button(nav, text="›", style="Nav.TButton", command=lambda: self._turn(1))
        self.next_btn.pack(side="left")
        self.side = tk.StringVar(value="original")
        self.side_bar = tk.Frame(prev, bg=PANEL)
        for val, label in (("original", "Original"), ("traduction", "Traduction")):
            ttk.Radiobutton(self.side_bar, text=self.t(label), value=val, variable=self.side, style="Seg.Toolbutton",
                            command=self._show_preview).pack(side="left")
        self.canvas = tk.Canvas(prev, bg="#EEF0F3", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=12)
        self.prev_text = tk.Text(prev, wrap="word", font=FONT_S, bg="#F7F8FA", relief="flat",
                                 state="disabled", padx=10, pady=8)
        self.caption = tk.Label(prev, text="", bg=PANEL, fg="#3C4655", font=FONT_S, justify="left",
                                anchor="w", wraplength=310)
        self.caption.pack(fill="x", padx=12, pady=10)
        self.canvas.bind("<Configure>", lambda e: self._show_preview())

        # --- documents (gauche)
        left = tk.Frame(body, bg=BG)
        left.pack(side="left", fill="both", expand=True)
        self.drop = tk.Canvas(left, height=74, bg="#F6F9FD", highlightthickness=0, cursor="hand2")
        self.drop.pack(fill="x")
        self.drop.bind("<Configure>", self._draw_drop)
        self.drop.bind("<Button-1>", lambda e: self._browse())
        self.drop_title = self.t("Glissez ici vos PDF, documents Word ou archives .zip")
        self.browse_btn = self._button(self.drop, self.t("Parcourir…"), self._browse)
        self.dir_btn = self._link(self.drop, self.t("ou un dossier…"), self._browse_dir, bg="#F6F9FD")

        panel = tk.Frame(left, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        panel.pack(fill="both", expand=True, pady=(10, 0))
        top = tk.Frame(panel, bg=PANEL)
        top.pack(fill="x", padx=12, pady=8)
        self.count_label = tk.Label(top, text="", bg=PANEL, fg=MUTED, font=FONT)
        self.count_label.pack(side="left")
        self._link(top, self.t("Tout retirer"), self._clear).pack(side="right")
        self._link(top, self.t("Retirer"), self._remove).pack(side="right", padx=12)

        tree_box = tk.Frame(panel, bg=PANEL)
        tree_box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tree_box, style="Docs.Treeview", columns=("info", "etat"),
                                 show="tree", selectmode="extended")
        self.tree.column("#0", width=230, stretch=True)
        self.tree.column("info", width=240, stretch=True)
        self.tree.column("etat", width=170, stretch=False, anchor="e")
        sb = ttk.Scrollbar(tree_box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("done", foreground=OK_FG)
        self.tree.tag_configure("warn", foreground=WARN_FG)
        self.tree.tag_configure("error", foreground=ERR_FG)
        self.tree.tag_configure("running", foreground=ACCENT)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._on_select())
        self.tree.bind("<Delete>", lambda e: self._remove())
        self.tree.bind("<Double-1>", lambda e: self._open_selected())
        self.empty = tk.Label(tree_box, text=self.t("Aucun document pour l'instant.\n"
                                                    "Glissez-les dans la fenêtre ou cliquez sur « Parcourir… »."),
                              bg=PANEL, fg=MUTED, font=FONT)

        # actions sur le document choisi (une fois traduit)
        self.actions = tk.Frame(panel, bg="#F0F7F2")
        self.act_msg = tk.Label(self.actions, text="", bg="#F0F7F2", fg="#2F5B3E", font=FONT, anchor="w",
                                justify="left", wraplength=520)
        self.act_msg.pack(fill="x", padx=12, pady=(8, 4))
        row = tk.Frame(self.actions, bg="#F0F7F2")
        row.pack(fill="x", padx=12, pady=(0, 10))
        self.open_tr_btn = self._button(row, self.t("Ouvrir la traduction"), self._open_selected)
        self.open_tr_btn.pack(side="left")
        self.report_btn = self._button(row, self.t("Voir le rapport"), self._open_report)
        self.report_btn.pack(side="left", padx=8)
        self._button(row, self.t("Ouvrir le dossier"), self._open_folder).pack(side="left")

        bottom_links = self.bottom_links = tk.Frame(panel, bg=PANEL)
        bottom_links.pack(side="bottom", fill="x", padx=12, pady=6)
        self._link(bottom_links, self.t("Afficher le journal détaillé"), self._show_log).pack(side="left")

    def _draw_drop(self, event=None):
        c = self.drop
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        c.create_rectangle(2, 2, w - 3, h - 3, outline="#9FB3CC", width=2, dash=(6, 4))
        c.create_text(20, h / 2 - 9, anchor="w", text=self.drop_title, fill=INK, font=FONT_B)
        c.create_text(20, h / 2 + 11, anchor="w",
                      text=self.t("(un dossier entier aussi)") if self.dnd_ok else
                      self.t("Utilisez « Parcourir… » pour ajouter des fichiers"), fill=MUTED, font=FONT_S)
        c.create_window(w - 16, h / 2, anchor="e", window=self.browse_btn)
        c.create_window(w - 28 - self.browse_btn.winfo_reqwidth(), h / 2, anchor="e", window=self.dir_btn)

    # ------------------------------------------------------------------ onglet texte libre
    def _build_text(self, root):
        bar = tk.Frame(root, bg=BG)
        bar.pack(fill="x", padx=16, pady=(12, 6))
        self.t_dir = tk.StringVar(value=getattr(self, "_t_dir_val", "nl-fr"))
        tk.Label(bar, text=self.t("Sens :"), bg=BG, fg=INK, font=FONT).pack(side="left")
        for v, lbl in [("nl-fr", "Néerlandais → français"), ("fr-nl", "Français → néerlandais"),
                       ("auto", "Automatique")]:
            ttk.Radiobutton(bar, text=self.t(lbl), value=v, variable=self.t_dir, style="Seg.Toolbutton").pack(side="left", padx=2)
        self._button(bar, self.t("⇄ Inverser"), self._swap).pack(side="left", padx=12)
        self.t_info = tk.Label(bar, text="", bg=BG, fg=MUTED, font=FONT_S)
        self.t_info.pack(side="right")

        bot = tk.Frame(root, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        bot.pack(side="bottom", fill="x")
        bi = tk.Frame(bot, bg=PANEL)
        bi.pack(fill="x", padx=16, pady=10)
        self._button(bi, self.t("Effacer"), lambda: (self.t_src.delete("1.0", "end"),
                                             self.t_tgt.delete("1.0", "end"))).pack(side="left")
        self._button(bi, self.t("Copier la traduction"), self._copy).pack(side="left", padx=8)
        self.t_go = self._button(bi, self.t("Traduire  (Ctrl+Entrée)"), self._translate_text, primary=True)
        self.t_go.pack(side="right")

        panes = tk.Frame(root, bg=BG)
        panes.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        panes.columnconfigure(0, weight=1, uniform="p")
        panes.columnconfigure(1, weight=1, uniform="p")
        panes.rowconfigure(1, weight=1)
        self.src_label = tk.Label(panes, text=self.t("Texte à traduire"), bg=BG, fg=INK, font=FONT_B, anchor="w")
        self.src_label.grid(row=0, column=0, sticky="w")
        self.tgt_label = tk.Label(panes, text=self.t("Traduction"), bg=BG, fg=INK, font=FONT_B, anchor="w")
        self.tgt_label.grid(row=0, column=1, sticky="w", padx=(12, 0))
        self.t_src = tk.Text(panes, wrap="word", undo=True, font=FONT, relief="solid", bd=1, padx=8, pady=6)
        self.t_src.grid(row=1, column=0, sticky="nsew")
        self.t_tgt = tk.Text(panes, wrap="word", font=FONT, background="#F7F8FA", relief="solid", bd=1,
                             padx=8, pady=6)
        self.t_tgt.grid(row=1, column=1, sticky="nsew", padx=(12, 0))
        self.t_tgt.tag_configure("warn", background="#FFF0A0")
        self.t_src.bind("<Control-Return>", lambda e: (self._translate_text(), "break")[1])
        self.t_tgt.bind("<Control-Return>", lambda e: (self._translate_text(), "break")[1])

    # ------------------------------------------------------------------ texte libre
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
        self.t_info.config(text=self.t("Traduction copiée."))

    def _translate_text(self):
        text = self.t_src.get("1.0", "end-1c")
        if not text.strip():
            return
        pair = self.t_dir.get()
        if pair == "auto":
            lang = detect_lang(text)
            if lang is None:
                lang = "nl" if any(w in text.lower().split() for w in ("de", "het", "en", "van")) else "fr"
            pair = "fr-nl" if lang == "fr" else "nl-fr"
        if not self._engine_ready((pair,)):
            return
        self.t_go.config(state="disabled")
        s, t = pair.split("-")
        self.t_info.config(text=self.t("Traduction {s} → {t} en cours…", s=self._lang_word(s), t=self._lang_word(t)))

        def job():
            try:
                from .textutils import check_translation
                tr = self.get_translator(pair)
                lines = text.split("\n")
                todo = [line for line in lines if line.strip()]
                outs = iter(tr.translate_paragraphs(todo))
                result, warns = [], 0
                for line in lines:
                    if line.strip():
                        o = next(outs)
                        iss = check_translation(line, o)
                        warns += bool(iss)
                        result.append((o, bool(iss)))
                    else:
                        result.append((line, False))
                self.q.put(("text_done", (pair, result, warns)))
            except Exception as e:  # noqa: BLE001
                self.q.put(("text_err", str(e)))

        threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------------------ glisser-déposer
    def _enable_drop(self):
        """Fichiers, dossiers ou zip déposés sur la fenêtre -> ajoutés à la liste."""
        self.dnd_ok = False
        if TkinterDnD is not None:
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
            except Exception:  # noqa: BLE001
                self.dnd_ok = False
        if not self.dnd_ok:
            self.drop_title = self.t("Ajoutez vos PDF, documents Word ou archives .zip")
        self._draw_drop()

    def _on_drop(self, event):
        try:
            paths = self.tk.splitlist(event.data)
        except Exception:  # noqa: BLE001
            paths = [event.data]
        self.view.set("docs")
        self._switch_view()
        for p in paths:
            if os.path.exists(p):
                self._add_file(p)
        return getattr(event, "action", "copy")

    # ------------------------------------------------------------------ liste de documents
    def _add_file(self, path):
        path = os.path.abspath(path)
        if os.path.isdir(path):
            for name in sorted(os.listdir(path)):
                if name.lower().endswith(DOC_TYPES) and not name.startswith("~$"):
                    self._add_file(os.path.join(path, name))
            return
        if path.lower().endswith(".doc"):
            messagebox.showinfo("Traducteur PV", self.t("Ancien format Word (.doc) non pris en charge : "
                                                        "ouvrez-le dans Word et enregistrez-le en .docx."))
            return
        if not path.lower().endswith(DOC_TYPES) or path in self.docs:
            return
        d = Doc(path)
        self.docs[path] = d
        self.tree.insert("", "end", iid=path, text="  " + d.name,
                         values=(self._info_text(d), self._state_text(d)), tags=(d.tag,))
        self._refresh_list_state()
        if len(self.docs) == 1:
            self.tree.selection_set(path)
        threading.Thread(target=self._analyse, args=(d,), daemon=True).start()

    def _analyse(self, d):
        """Résumé affiché à côté du nom : pages, langue reconnue, pages scannées."""
        try:
            with PDF_LOCK:
                if d.kind == ".pdf":
                    import pymupdf as fitz
                    from .pdfproc import page_is_scan
                    doc = fitz.open(d.path)
                    d.pages = len(doc)
                    sample, scans = [], 0
                    for i, page in enumerate(doc):
                        if i < 40 and page_is_scan(page):
                            scans += 1
                        if i < 6:
                            sample.append(page.get_text())
                    doc.close()
                    lang = detect_lang(" ".join(sample))
                    info = [("{n} pages" if d.pages > 1 else "{n} page", {"n": d.pages})]
                    info.append((self._lang_text(lang), {}) if lang else
                                (("langue reconnue à la traduction" if scans else "langue non reconnue"), {}))
                    if scans:
                        info.append(("{n} pages scannées" if scans > 1 else "{n} page scannée", {"n": scans}))
                elif d.kind == ".docx":
                    import docx
                    text = " ".join(p.text for p in docx.Document(d.path).paragraphs[:200])
                    lang = detect_lang(text)
                    info = [("Word", {}), (self._lang_text(lang) if lang else "langue non reconnue", {})]
                else:
                    from .archive import list_documents
                    names = list_documents(d.path)
                    pdf = sum(1 for n in names if n.lower().endswith(".pdf"))
                    info = [("Archive · {n} document(s) ({p} PDF, {w} Word)",
                             {"n": len(names), "p": pdf, "w": len(names) - pdf})]
        except Exception as e:  # noqa: BLE001
            info = [("illisible : {e}", {"e": e})]
        self.q.put(("info", (d.path, info)))

    @staticmethod
    def _lang_text(lang):
        return "néerlandais → français" if lang == "nl" else "français → néerlandais"

    def _refresh_list_state(self):
        n = len(self.docs)
        self.count_label.config(text=(self.t("Aucun document") if n == 0 else
                                      self.t("{n} documents à traduire", n=n) if n > 1 else
                                      self.t("1 document à traduire")))
        if n == 0:
            self.empty.place(relx=0.5, rely=0.45, anchor="center")
        else:
            self.empty.place_forget()
        if not (self.worker and self.worker.is_alive()):
            self.go_btn.config(text=self.t("Traduire le document") if n == 1 else
                               (self.t("Traduire les {n} documents", n=n) if n else self.t("Traduire")))

    def _update_row(self, d):
        if self.tree.exists(d.path):
            self.tree.item(d.path, values=(self._info_text(d), self._state_text(d)), tags=(d.tag,))
        if self._selected() is d:
            self._on_select()

    def _selected(self):
        sel = self.tree.selection()
        return self.docs.get(sel[0]) if sel else None

    def _remove(self):
        if self.worker and self.worker.is_alive():
            return
        for iid in self.tree.selection():
            self.tree.delete(iid)
            self.docs.pop(iid, None)
        self._refresh_list_state()
        self._on_select()

    def _clear(self):
        if self.worker and self.worker.is_alive():
            return
        self.tree.delete(*self.tree.get_children())
        self.docs.clear()
        self._refresh_list_state()
        self._on_select()

    def _browse(self):
        for f in filedialog.askopenfilenames(title=self.t("Choisir des documents"),
                                             filetypes=[(self.t("PDF, Word et zip"), "*.pdf *.docx *.zip"),
                                                        ("PDF", "*.pdf"), ("Word", "*.docx"),
                                                        (self.t("Archive zip"), "*.zip")]):
            self._add_file(f)

    def _browse_dir(self):
        d = filedialog.askdirectory(title=self.t("Choisir un dossier contenant des PDF, des .docx ou des .zip"))
        if d:
            self._add_file(d)

    def _on_select(self):
        d = self._selected()
        if d and d.translation:
            msg = self.t("Traduit — {name}", name=os.path.basename(d.translation))
            if d.flagged:
                msg += "\n" + self.t("{k} passage(s) à relire, détaillés dans le rapport.", k=d.flagged)
            self.act_msg.config(text=msg)
            self.report_btn.config(state="normal" if d.report else "disabled")
            self.open_tr_btn.config(text=self.t("Ouvrir le zip des traductions") if d.kind == ".zip"
                                    else self.t("Ouvrir la traduction"))
            self.actions.pack(side="bottom", fill="x", after=self.bottom_links)
        else:
            self.actions.pack_forget()
        can_side = bool(d and d.kind == ".pdf" and d.translation and d.translation.lower().endswith(".pdf"))
        if can_side:
            self.side_bar.pack(after=self.canvas.master.winfo_children()[0], anchor="w", padx=12, pady=(0, 6))
        else:
            self.side_bar.pack_forget()
            self.side.set("original")
        if d is not getattr(self, "_prev_doc", None):
            self.preview_page = 0
            self._prev_doc = d
        self._show_preview()

    def _open_selected(self):
        d = self._selected()
        if d and d.translation:
            _open_path(d.translation)
        elif d:
            _open_path(d.path)

    def _open_report(self):
        d = self._selected()
        if d and d.report:
            _open_path(d.report)

    def _open_folder(self):
        d = self._selected()
        if d and d.out_dir:
            _open_path(d.out_dir)

    # ------------------------------------------------------------------ aperçu
    def _turn(self, step):
        self.preview_page += step
        self._show_preview()

    def _preview_text(self, text):
        self.canvas.pack_forget()
        self.prev_text.pack(fill="both", expand=True, padx=12, before=self.caption)
        self.prev_text.config(state="normal")
        self.prev_text.delete("1.0", "end")
        self.prev_text.insert("1.0", text)
        self.prev_text.config(state="disabled")

    def _show_preview(self):
        d = self._selected()
        self.canvas.delete("all")
        self.caption.config(text="")
        if d is None or d.kind != ".pdf":
            self.nav.pack_forget()
        else:
            self.nav.pack(side="right")
        if d is None:
            self.page_label.config(text="")
            self.prev_text.pack_forget()
            self.canvas.pack(fill="both", expand=True, padx=12, before=self.caption)
            self.canvas.create_text(self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2,
                                    text=self.t("Choisissez un document\npour voir sa première page."),
                                    fill=MUTED, font=FONT, justify="center")
            return
        if d.kind == ".zip":
            self.page_label.config(text="")
            try:
                from .archive import list_documents
                names = list_documents(d.path)
                self._preview_text(self.t("Contenu de l'archive :") + "\n\n" + "\n".join("• " + n for n in names))
            except Exception as e:  # noqa: BLE001
                self._preview_text(self.t("Archive illisible : {e}", e=e))
            return
        if d.kind == ".docx":
            self.page_label.config(text="")
            path = d.translation if (self.side.get() == "traduction" and d.translation) else d.path
            try:
                import docx
                paras = [p.text for p in docx.Document(path).paragraphs if p.text.strip()][:60]
                self._preview_text("\n\n".join(paras) or self.t("(document vide)"))
            except Exception as e:  # noqa: BLE001
                self._preview_text(self.t("Aperçu impossible : {e}", e=e))
            self.caption.config(text=self.t("Aperçu du texte ; la mise en forme Word est conservée à la traduction."))
            return
        # PDF : rendu de la page
        self.prev_text.pack_forget()
        self.canvas.pack(fill="both", expand=True, padx=12, before=self.caption)
        if not PDF_LOCK.acquire(blocking=False):
            self.canvas.create_text(self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2,
                                    text=self.t("Aperçu disponible\nà la fin du traitement en cours."),
                                    fill=MUTED, font=FONT, justify="center")
            self.after(1500, self._retry_preview, d)
            return
        try:
            import pymupdf as fitz
            from .pdfproc import has_text_layer, page_is_scan
            path = d.translation if (self.side.get() == "traduction" and d.translation) else d.path
            doc = fitz.open(path)
            n = len(doc)
            self.preview_page = max(0, min(self.preview_page, n - 1))
            page = doc[self.preview_page]
            cw, ch = max(self.canvas.winfo_width(), 50) - 16, max(self.canvas.winfo_height(), 50) - 16
            zoom = min(cw / page.rect.width, ch / page.rect.height)
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            self.preview_img = tk.PhotoImage(data=base64.b64encode(pix.tobytes("png")))
            self.canvas.create_image(self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2,
                                     image=self.preview_img)
            self.page_label.config(text=self.t("Page {p} / {n}", p=self.preview_page + 1, n=n))
            self.prev_btn.config(state="normal" if self.preview_page > 0 else "disabled")
            self.next_btn.config(state="normal" if self.preview_page < n - 1 else "disabled")
            if path == d.path:
                if page_is_scan(page):
                    cap = ("Page scannée avec texte déjà reconnu : ce texte sera réutilisé."
                           if has_text_layer(page) and not self.force_ocr.get() else
                           "Page scannée : le texte sera lu par reconnaissance du texte scanné (OCR).")
                elif not page.get_text().strip():
                    cap = "Page sans texte : laissée telle quelle."
                else:
                    cap = "Page en texte : traduite directement."
            else:
                cap = ("Traduction. Les passages à relire sont surlignés en jaune."
                       if self.highlight.get() else "Traduction.")
            self.caption.config(text=self.t(cap))
            doc.close()
        except Exception as e:  # noqa: BLE001
            self.canvas.create_text(self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2,
                                    text=self.t("Aperçu impossible : {e}", e=e), fill=ERR_FG, font=FONT_S, justify="center")
        finally:
            PDF_LOCK.release()

    def _retry_preview(self, d):
        if self._selected() is d:
            self._show_preview()

    # ------------------------------------------------------------------ fenêtres annexes
    def _open_options(self):
        if self.opt_win is not None and self.opt_win.winfo_exists():
            self.opt_win.lift()
            return
        w = self.opt_win = tk.Toplevel(self, bg=PANEL)
        w.title(self.t("Options"))
        w.transient(self)
        w.resizable(False, False)
        if os.name == "nt":
            try:
                w.attributes("-toolwindow", True)
            except tk.TclError:
                pass
        box = tk.Frame(w, bg=PANEL)
        box.pack(fill="both", expand=True, padx=18, pady=14)
        tk.Label(box, text=self.t("Options avancées"), bg=PANEL, fg=INK, font=(FONT[0], 11, "bold")).pack(anchor="w", pady=(0, 8))
        for var, title, expl in (
                (self.highlight, "Surligner en jaune les passages à relire",
                 "Dates, nombres ou négations à vérifier (ils figurent toujours dans le rapport)"),
                (self.bilingual, "Créer aussi une version bilingue",
                 "Original et traduction côte à côte (PDF)"),
                (self.force_ocr, "Relire toutes les pages scannées",
                 "Refaire la reconnaissance du texte scanné (OCR), même si le PDF contient déjà un texte reconnu")):
            ttk.Checkbutton(box, text=self.t(title), variable=var, style="Panel.TCheckbutton",
                            command=self._show_preview).pack(anchor="w", pady=(6, 0))
            tk.Label(box, text=self.t(expl), bg=PANEL, fg=MUTED, font=FONT_S, wraplength=380,
                     justify="left").pack(anchor="w", padx=(22, 0))
        ttk.Separator(box).pack(fill="x", pady=12)
        tk.Label(box, text=self.t("Enregistrer les traductions"), bg=PANEL, fg=INK, font=FONT).pack(anchor="w")
        out_next, out_choose = self.t(OUT_NEXT), self.t(OUT_CHOOSE)
        out = ttk.Combobox(box, state="readonly", width=48, values=[out_next, out_choose])
        out.set(out_choose if self.out_dir_choice else out_next)
        out.pack(anchor="w", pady=4)
        out_path = tk.Label(box, text=self.out_dir_choice, bg=PANEL, fg=MUTED, font=FONT_S, wraplength=380,
                            justify="left")
        out_path.pack(anchor="w")

        def on_out(_e=None):
            if out.get() == out_choose:
                d = filedialog.askdirectory(parent=w, title=self.t("Dossier où enregistrer les traductions"))
                if d:
                    self.out_dir_choice = d
                elif not self.out_dir_choice:
                    out.set(out_next)
            else:
                self.out_dir_choice = ""
            out_path.config(text=self.out_dir_choice)
            self._set_out_label()
        out.bind("<<ComboboxSelected>>", on_out)
        ttk.Separator(box).pack(fill="x", pady=12)
        mrow = tk.Frame(box, bg=PANEL)
        mrow.pack(fill="x")
        ok = all(models.is_installed(p) for p in PAIRS)
        tk.Label(mrow, text=self.t("Modèles de traduction : installés" if ok else "Modèles de traduction : à installer"),
                 bg=PANEL, fg=OK_FG if ok else WARN_FG, font=FONT).pack(side="left")
        ocr_ok = models.ocr_ext_installed()
        orow = tk.Frame(box, bg=PANEL)
        orow.pack(fill="x", pady=(6, 0))
        tk.Label(orow, text=self.t("OCR précis (scans difficiles) : installé" if ocr_ok else
                                   "OCR précis (scans difficiles) : non installé"),
                 bg=PANEL, fg=OK_FG if ocr_ok else WARN_FG, font=FONT).pack(side="left")
        if ok and not ocr_ok:
            self._button(orow, self.t("Installer"), lambda: (w.destroy(), self._install_models())).pack(side="right")
        if not ok:
            self._button(mrow, self.t("Installer les modèles"), lambda: (w.destroy(), self._install_models())).pack(side="right")
        ttk.Separator(box).pack(fill="x", pady=12)
        lrow = tk.Frame(box, bg=PANEL)
        lrow.pack(fill="x")
        tk.Label(lrow, text=self.t("Langue du programme"), bg=PANEL, fg=INK, font=FONT).pack(side="left")
        pill = tk.Frame(lrow, bg="#DCE1E8", padx=3, pady=3)
        pill.pack(side="right")
        for code, label in (("fr", "Français"), ("nl", "Nederlands")):
            ttk.Radiobutton(pill, text=label, value=code, variable=self.ui_lang, style="Seg.Toolbutton",
                            command=self._set_lang).pack(side="left")
        self._button(box, self.t("Fermer"), w.destroy).pack(anchor="e", pady=(14, 0))
        w.bind("<Escape>", lambda e: w.destroy())
        w.update_idletasks()
        x = self.winfo_rootx() + self.winfo_width() - w.winfo_width() - 40
        y = self.winfo_rooty() + 80
        w.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _help(self):
        path = os.path.join(ROOT_DIR, "LISEZMOI.txt")
        if os.path.exists(path):
            _open_path(path)
        else:
            messagebox.showinfo(self.t("Aide"), self.t("1. Ajoutez des documents (glisser-déposer ou « Parcourir… »).\n"
                                                       "2. Cliquez sur « Traduire ».\n"
                                                       "3. Ouvrez la traduction et relisez les passages signalés dans le rapport."))

    def _show_log(self):
        if self.log_win is not None and self.log_win.winfo_exists():
            self.log_win.lift()
            return
        w = self.log_win = tk.Toplevel(self)
        w.title(self.t("Journal détaillé"))
        w.geometry("720x400")
        self.log_text = tk.Text(w, wrap="word", font=("Consolas", 9))
        self.log_text.pack(fill="both", expand=True)
        self.log_text.insert("1.0", "\n".join(self.log_lines) + ("\n" if self.log_lines else ""))
        self.log_text.config(state="disabled")

    # ------------------------------------------------------------------ modèles
    def _refresh_models(self):
        if all(models.is_installed(p) for p in PAIRS):
            self.models_bar.pack_forget()
        else:
            self.models_bar.pack(fill="x", after=self.notice)

    def _first_run_models(self):
        """Premier démarrage : proposer le téléchargement unique des modèles de traduction."""
        need_tr = not all(models.is_installed(p) for p in PAIRS)
        msg = (self.t("Premier démarrage : les modèles de traduction et l'OCR précis doivent être téléchargés "
                      "une seule fois (quelques centaines de Mo, quelques minutes).\n\n"
                      "Source : signor.be, à défaut les serveurs d'origine (Université d'Helsinki, GitHub). "
                      "Seuls ces fichiers sont téléchargés ; aucun document n'est envoyé.\n\n"
                      "Télécharger maintenant ?") if need_tr else
               self.t("L'OCR précis (relecture des scans difficiles, environ 200 Mo) n'est pas encore "
                      "installé. Sans lui, les scans sont lus par l'OCR rapide seul.\n\n"
                      "Le télécharger maintenant ? (une seule fois ; aucun document n'est envoyé)"))
        if not messagebox.askyesno("Traducteur PV", msg):
            return
        self._install_models()

    def _install_models(self):
        if self.worker and self.worker.is_alive():
            return
        self.installing = True
        self.go_btn.config(state="disabled")
        self.status.config(text=self.t("Téléchargement des modèles de traduction…"))
        self.progress.config(mode="indeterminate")
        self.progress.pack(fill="x", side="top")
        self.progress.start(15)
        self.dl_state = {}
        models.PROGRESS_HOOK = lambda label, done, total: self.q.put(("dl", (label, done, total)))

        def job():
            ok = False
            try:
                ok = models.install(log=lambda m: self.q.put(("log", m)))
                self.q.put(("log", "Installation terminée." if ok else "Installation incomplète."))
            except Exception:  # noqa: BLE001
                self.q.put(("log", traceback.format_exc()))
            self.q.put(("install_done", ok))

        self.worker = threading.Thread(target=job, daemon=True)
        self.worker.start()

    def _show_download(self, label, done, total):
        """Barre d'état : Mo reçus / total, Mo restants, débit et temps restant estimé."""
        import time
        now = time.time()
        st = self.dl_state
        if st.get("label") != label or done < st.get("done", 0):
            st.clear()
            st.update(label=label, t0=now, d0=done)
        st["done"] = done
        mb = lambda b: f"{b / 1e6:.0f}"  # noqa: E731
        elapsed = now - st["t0"]
        speed = (done - st["d0"]) / elapsed if elapsed > 1 else 0
        what = self.t(label) if label else self.t("modèles")
        if total > 0:
            if self.progress.cget("mode") != "determinate":
                self.progress.stop()
                self.progress.config(mode="determinate")
            self.progress.config(value=int(done / total * 1000))
            rest = max(0, total - done)
            txt = self.t("Téléchargement — {what} : {done} Mo sur {total} Mo ({pct} %) · reste {rest} Mo",
                         what=what, done=mb(done), total=mb(total), pct=int(done * 100 / total), rest=mb(rest))
            if speed > 0 and rest > 0:
                eta = int(rest / speed)
                txt += self.t(" · {speed} Mo/s · environ {eta}", speed=f"{speed / 1e6:.1f}".replace(".", ","),
                              eta=(f"{eta // 60} min {eta % 60:02d} s" if eta >= 60 else f"{eta} s"))
        else:
            txt = self.t("Téléchargement — {what} : {done} Mo reçus", what=what, done=mb(done))
        self.status.config(text=txt)

    # ------------------------------------------------------------------ fin de traduction
    def _done_dialog(self, docs):
        """Petite fenêtre à la fin : ouvrir le dossier des traductions (ou la traduction)."""
        ok = [d for d in docs if d.tag in ("done", "warn") and d.translation]
        if not ok:
            return
        w = tk.Toplevel(self, bg=PANEL)
        w.title("Traducteur PV")
        w.transient(self)
        w.resizable(False, False)
        box = tk.Frame(w, bg=PANEL)
        box.pack(fill="both", expand=True, padx=22, pady=18)
        tk.Label(box, text=self.t("Traduction terminée"), bg=PANEL, fg=OK_FG,
                 font=(FONT[0], 12, "bold")).pack(anchor="w")
        n = len(ok)
        msg = (self.t("1 document traduit : {name}", name=os.path.basename(ok[0].translation)) if n == 1
               else self.t("{n} documents traduits.", n=n))
        flagged = sum(d.flagged for d in ok)
        if flagged:
            msg += "\n" + self.t("{k} passage(s) à relire, détaillés dans le rapport.", k=flagged)
        bad = sum(1 for d in docs if d.tag == "error")
        if bad:
            msg += "\n" + self.t("{n} document(s) en erreur (voir le journal).", n=bad)
        tk.Label(box, text=msg, bg=PANEL, fg=INK, font=FONT, justify="left", wraplength=420).pack(anchor="w", pady=(6, 14))
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill="x")
        folders = list(dict.fromkeys(d.out_dir for d in ok if d.out_dir))

        def open_folder():
            for f in folders[:3]:
                _open_path(f)
            w.destroy()
        btn = self._button(row, self.t("Ouvrir le dossier"), open_folder, primary=True)
        btn.pack(side="left")
        if n == 1:
            self._button(row, self.t("Ouvrir la traduction"),
                         lambda: (_open_path(ok[0].translation), w.destroy())).pack(side="left", padx=8)
        self._button(row, self.t("Fermer"), w.destroy).pack(side="right")
        w.bind("<Escape>", lambda e: w.destroy())
        w.bind("<Return>", lambda e: open_folder())
        w.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - w.winfo_width()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - w.winfo_height()) // 3
        w.geometry(f"+{max(0, x)}+{max(0, y)}")
        w.lift()
        w.focus_force()
        btn.focus_set()

    # ------------------------------------------------------------------ traduction
    def _start_or_stop(self):
        if self.worker and self.worker.is_alive():
            self.cancel_flag = True
            self.status.config(text=self.t("Arrêt demandé : fin du passage en cours…"))
            self.go_btn.config(state="disabled")
            return
        self._start()

    def _busy(self, busy):
        if busy:
            self.go_btn.config(text=self.t("Arrêter"), bg="#5B6575", activebackground="#465060", state="normal")
            self.progress.pack(fill="x", side="top")
        else:
            self.go_btn.config(bg=ACCENT, activebackground=ACCENT_DARK, state="normal")
            self.progress.pack_forget()
            self._refresh_list_state()
            self._refresh_models()

    def _start(self):
        todo = [self.docs[i] for i in self.tree.get_children() if self.docs[i].tag not in ("done", "warn")]
        if not self.docs:
            messagebox.showwarning("Traducteur PV", self.t("Ajoutez d'abord un ou plusieurs documents."))
            return
        if not todo:
            if not messagebox.askyesno("Traducteur PV", self.t("Tous les documents sont déjà traduits. "
                                                                "Les traduire à nouveau ?")):
                return
            todo = [self.docs[i] for i in self.tree.get_children()]
        direction = self.direction.get()
        needed = PAIRS if direction == "auto" else (direction,)
        if not self._engine_ready(needed):
            return
        self.cancel_flag = False
        self.run_docs = todo
        for d in todo:
            d.state, d.tag = ("En attente", {}), "ready"
            self._update_row(d)
        self._busy(True)
        out_choice = self.out_dir_choice
        bil, hl, focr = self.bilingual.get(), self.highlight.get(), self.force_ocr.get()
        make = self.get_translator
        put = self.q.put

        def translate_one(f, out_dir, prog):
            from .docxproc import translate_docx
            from .pdfproc import translate_pdf
            with PDF_LOCK:
                if f.lower().endswith(".docx"):
                    res = translate_docx(f, out_dir, make, direction=direction, highlight=hl, progress=prog,
                                         cancel=lambda: self.cancel_flag)
                    msg = (f"   {res.direction.upper()} - {res.units} paragraphe(s), {res.seconds:.0f} s, "
                           f"{len(res.flagged)} passage(s) à relire")
                else:
                    res = translate_pdf(f, out_dir, make, direction=direction, bilingual=bil, highlight=hl,
                                        progress=prog, cancel=lambda: self.cancel_flag, force_ocr=focr)
                    msg = (f"   {res.direction.upper()} - {res.pages} page(s), {res.seconds:.0f} s, "
                           f"{len(res.flagged)} passage(s) à relire")
                    if res.layer_pages:
                        msg += f", texte reconnu existant réutilisé sur {len(res.layer_pages)} page(s)"
                    if res.same_lang_pages:
                        msg += f", {len(res.same_lang_pages)} page(s) déjà dans la langue cible"
                    if res.scan_pages:
                        msg += f", {len(res.scan_pages)} page(s) scannée(s) non traduite(s)"
            put(("log", msg))
            for o in res.outputs:
                put(("log", "   -> " + o))
            return res

        def log_error(f):
            with open(os.path.join(ROOT_DIR, "erreurs.log"), "a", encoding="utf-8") as lf:
                lf.write(f"\n--- {f}\n{traceback.format_exc()}")

        def job():
            from .archive import translate_zip
            n = len(todo)
            for i, d in enumerate(todo):
                if self.cancel_flag:
                    break
                out_dir = out_choice or os.path.join(os.path.dirname(d.path), "traductions")
                put(("log", f"> {d.name}"))
                put(("doc", (d.path, ("En cours…", {}), "running", None)))

                def prog(frac, msg, i=i, d=d):
                    put(("progress", ((i + frac) / n, ("Document {i} sur {n} — {name} : {msg}",
                                                       {"i": i + 1, "n": n, "name": d.name, "msg": msg}))))
                    put(("doc", (d.path, ("En cours — {p} %", {"p": int(frac * 100)}), "running", None)))
                try:
                    if d.kind == ".zip":
                        def one(path, sub_out, p):
                            try:
                                return translate_one(path, sub_out, p)
                            except InterruptedError:
                                raise
                            except Exception as e:  # noqa: BLE001
                                put(("log", f"   ERREUR : {e}"))
                                log_error(path)
                                raise
                        out_zip, results = translate_zip(d.path, out_dir, one, progress=prog,
                                                         cancel=lambda: self.cancel_flag,
                                                         log=lambda m: put(("log", m)))
                        bad = sum(1 for _, r in results if isinstance(r, Exception))
                        flagged = sum(len(r.flagged) for _, r in results if not isinstance(r, Exception))
                        state = (("{ok} traduit(s), {bad} en erreur" if bad else "{ok} traduit(s)"),
                                 {"ok": len(results) - bad, "bad": bad})
                        put(("doc", (d.path, state, "warn" if bad else "done",
                                     {"translation": out_zip, "report": None, "out_dir": out_dir,
                                      "flagged": flagged})))
                    else:
                        res = translate_one(d.path, out_dir, prog)
                        tr = next((o for o in res.outputs if not o.endswith("_rapport.txt")
                                   and "_bilingue" not in o), None)
                        rep = next((o for o in res.outputs if o.endswith("_rapport.txt")), None)
                        k = len(res.flagged)
                        put(("doc", (d.path, ("Traduit — {k} à relire", {"k": k}) if k else ("Traduit", {}),
                                     "warn" if k else "done",
                                     {"translation": tr, "report": rep, "out_dir": out_dir, "flagged": k})))
                except InterruptedError:
                    put(("log", "   arrêté."))
                    put(("doc", (d.path, ("Arrêté", {}), "ready", None)))
                    break
                except Exception as e:  # noqa: BLE001
                    put(("log", f"   ERREUR : {e}"))
                    put(("doc", (d.path, ("Erreur (voir le journal)", {}), "error", None)))
                    log_error(d.path)
            put(("done", None))

        self.worker = threading.Thread(target=job, daemon=True)
        self.worker.start()

    # ------------------------------------------------------------------ messages des tâches
    def _poll(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "log":
                    self._log(data)
                    if getattr(self, "installing", False) and data.strip():
                        self.status.config(text=data.strip()[:140])
                elif kind == "info":
                    path, info = data
                    d = self.docs.get(path)
                    if d:
                        d.info = info
                        self._update_row(d)
                elif kind == "doc":
                    path, state, tag, extra = data
                    d = self.docs.get(path)
                    if d:
                        d.state, d.tag = state, tag
                        if extra:
                            d.translation, d.report = extra["translation"], extra["report"]
                            d.out_dir, d.flagged = extra["out_dir"], extra["flagged"]
                        self._update_row(d)
                elif kind == "progress":
                    frac, (msg, kw) = data
                    self.progress.config(value=int(frac * 1000))
                    self.status.config(text=self.t(msg, **kw))
                elif kind == "done":
                    self._busy(False)
                    done = sum(1 for d in self.docs.values() if d.tag in ("done", "warn"))
                    self.status.config(text=self.t("Terminé : {n} document(s) traduit(s). "
                                                   "Choisissez un document pour ouvrir sa traduction.", n=done))
                    self._on_select()
                    self._done_dialog(getattr(self, "run_docs", []))
                elif kind == "dl":
                    self._show_download(*data)
                elif kind == "install_done":
                    models.PROGRESS_HOOK = None
                    self.installing = False
                    self.progress.stop()
                    self.progress.config(mode="determinate", value=0)
                    self._busy(False)
                    if data:
                        self.status.config(text=self.t("Modèles installés : prêt à traduire."))
                    else:
                        self.status.config(text=self.t("Prêt"))
                        messagebox.showwarning(
                            "Traducteur PV",
                            self.t("Les modèles n'ont pas pu être téléchargés (pas d'accès Internet ou proxy).\n\n"
                                   "Solution : lancer le programme une fois sur un PC connecté à Internet, puis "
                                   "copier le dossier « modeles » sur ce PC. Le détail est dans le journal."))
                        self._show_log()
                elif kind == "text_done":
                    pair, result, warns = data
                    self.t_tgt.delete("1.0", "end")
                    for j, (line, warn) in enumerate(result):
                        self.t_tgt.insert("end", line, ("warn",) if warn else ())
                        if j < len(result) - 1:
                            self.t_tgt.insert("end", "\n")
                    s, t = pair.split("-")
                    self.src_label.config(text=self.t("Texte à traduire ({lang})", lang=self._lang_word(s)))
                    self.tgt_label.config(text=self.t("Traduction ({lang})", lang=self._lang_word(t)))
                    self.t_info.config(text=(self.t("{w} ligne(s) surlignée(s) à relire", w=warns) if warns
                                             else self.t("Traduction terminée.")))
                    self.t_go.config(state="normal")
                elif kind == "text_err":
                    self.t_info.config(text=self.t("Erreur : {e}", e=data))
                    self.t_go.config(state="normal")
        except queue.Empty:
            pass
        self.after(100, self._poll)


def main():
    files = [a for a in sys.argv[1:] if os.path.exists(a)]
    try:
        App(files).mainloop()
    except Exception:  # noqa: BLE001
        # lancé par pythonw : sans ceci, une erreur au démarrage ne laisse aucune trace
        err = traceback.format_exc()
        try:
            with open(os.path.join(ROOT_DIR, "erreurs.log"), "a", encoding="utf-8") as f:
                f.write("\n--- démarrage de l'interface\n" + err)
        except OSError:
            pass
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror("Traducteur PV", "L'interface n'a pas pu démarrer.\n"
                                 "Le détail est dans erreurs.log (dossier du programme) :\n\n" + err[-800:])
            r.destroy()
        except Exception:  # noqa: BLE001
            pass
        raise


if __name__ == "__main__":
    main()
