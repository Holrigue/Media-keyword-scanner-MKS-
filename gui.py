"""
Interface graphique pour le Scanner de mots-clés audio.
Lancement : double-clique sur launch_gui.bat  OU  python gui.py
"""
import os
import queue
import re
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    _Base = TkinterDnD.Tk
    HAS_DND = True
except ImportError:
    _Base = tk.Tk
    HAS_DND = False

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV_PYTHON = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
KEYWORDS_FILE = os.path.join(ROOT, "keywords.txt")
CONFIG_FILE   = os.path.join(ROOT, "config.yaml")
EXCEL_PATH    = os.path.join(ROOT, "extraits.xlsx")
AUDIO_EXTS    = {".mp3", ".m4a", ".wav", ".ogg", ".flac", ".aac"}


# ── Helpers fichiers ──────────────────────────────────────────────────────────

def load_keywords():
    if not os.path.exists(KEYWORDS_FILE):
        return []
    with open(KEYWORDS_FILE, encoding="utf-8") as f:
        return [l.rstrip("\n") for l in f if l.strip() and not l.strip().startswith("#")]


def save_keywords(keywords):
    header = (
        "# ============================================================\n"
        "#  TES MOTS-CLÉS À RECHERCHER  —  UN PAR LIGNE\n"
        "# ============================================================\n\n"
    )
    with open(KEYWORDS_FILE, "w", encoding="utf-8") as f:
        f.write(header)
        for kw in keywords:
            f.write(kw + "\n")


def get_audio_dir_from_config():
    """Lit source.audio_dir depuis config.yaml."""
    if not os.path.exists(CONFIG_FILE):
        return os.path.join(ROOT, "audios")
    with open(CONFIG_FILE, encoding="utf-8") as f:
        for line in f:
            m = re.match(r'\s*audio_dir:\s*["\']?([^"\'#\n]+)["\']?', line)
            if m:
                path = m.group(1).strip().strip("\"'")
                return path if os.path.isabs(path) else os.path.normpath(os.path.join(ROOT, path))
    return os.path.join(ROOT, "audios")


def set_audio_dir_in_config(new_dir: str):
    """Met à jour source.audio_dir dans config.yaml sans toucher aux commentaires."""
    if not os.path.exists(CONFIG_FILE):
        return
    rel = os.path.relpath(new_dir, ROOT).replace("\\", "/")
    with open(CONFIG_FILE, encoding="utf-8") as f:
        content = f.read()
    content = re.sub(
        r'(audio_dir:\s*)["\']?[^"\'#\n]+["\']?',
        f'audio_dir: "{rel}"',
        content,
    )
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        f.write(content)


def list_audio_files(audio_dir: str):
    if not os.path.isdir(audio_dir):
        return []
    files = []
    for dirpath, _, names in os.walk(audio_dir):
        for name in names:
            if os.path.splitext(name)[1].lower() in AUDIO_EXTS:
                files.append(name)
    return sorted(files)


def _short_path(path: str, max_len: int = 52) -> str:
    """Raccourcit un chemin long avec '…' pour l'affichage."""
    path = os.path.normpath(path)
    if len(path) <= max_len:
        return path
    parts = path.replace("\\", "/").split("/")
    tail = "/".join(parts[-2:])
    return "…/" + tail


# ── Application ───────────────────────────────────────────────────────────────

class App(_Base):
    BG      = "#1e1e2e"
    BG2     = "#181825"
    SURFACE = "#313244"
    TEXT    = "#cdd6f4"
    SUBTEXT = "#a6adc8"
    BLUE    = "#89b4fa"
    GREEN   = "#a6e3a1"
    RED     = "#f38ba8"
    YELLOW  = "#f9e2af"
    MAUVE   = "#cba6f7"
    TEAL    = "#89dceb"
    PEACH   = "#fab387"

    def __init__(self):
        super().__init__()
        self.title("Scanner de mots-clés audio")
        self.geometry("960x700")
        self.minsize(800, 600)
        self.configure(bg=self.BG)
        icon_path = os.path.join(ROOT, "icon.ico")
        if os.path.exists(icon_path):
            self.iconbitmap(icon_path)
        self._audio_dir: str = get_audio_dir_from_config()
        self._log_queue: queue.Queue = queue.Queue()
        self._process = None
        self._build_ui()
        self._refresh_files()
        self._poll_log()

    # ── Construction de l'UI ──────────────────────────────────────────────────

    def _build_ui(self):
        self._apply_style()

        # En-tête
        hdr = tk.Frame(self, bg=self.BG2, pady=10)
        hdr.pack(fill="x")
        tk.Label(hdr, text="  Scanner de mots-clés audio",
                 bg=self.BG2, fg=self.BLUE,
                 font=("Segoe UI", 15, "bold")).pack(side="left")
        tk.Label(hdr, text="100 % local · GPU NVIDIA · Whisper large-v3",
                 bg=self.BG2, fg=self.SUBTEXT,
                 font=("Segoe UI", 9)).pack(side="right", padx=14)

        # Panneau central (mots-clés | fichiers)
        mid = tk.Frame(self, bg=self.BG)
        mid.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        mid.columnconfigure(0, weight=1)
        mid.columnconfigure(1, weight=1)
        mid.rowconfigure(0, weight=1)

        self._build_keywords_panel(mid)
        self._build_files_panel(mid)
        self._build_actions()
        self._build_log()

        self._status_var = tk.StringVar(value="Prêt.")
        tk.Label(self, textvariable=self._status_var,
                 bg=self.BG2, fg=self.SUBTEXT,
                 font=("Segoe UI", 9), anchor="w", padx=10
                 ).pack(fill="x", side="bottom")

    def _apply_style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TFrame",     background=self.BG)
        s.configure("TLabel",     background=self.BG, foreground=self.TEXT)
        s.configure("TScrollbar", background=self.SURFACE,
                    troughcolor=self.BG2, arrowcolor=self.SUBTEXT)

    def _listbox(self, parent):
        frame = tk.Frame(parent, bg=self.SURFACE, bd=0)
        lb = tk.Listbox(frame, bg=self.SURFACE, fg=self.TEXT,
                        selectbackground=self.BLUE, selectforeground=self.BG2,
                        font=("Segoe UI", 10), bd=0, highlightthickness=0,
                        activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(frame, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        lb.pack(side="left", fill="both", expand=True)
        return frame, lb

    def _btn(self, parent, text, command, bg, fg=None, side="left", padx=4):
        fg = fg or self.BG2
        b = tk.Button(parent, text=text, command=command,
                      bg=bg, fg=fg, font=("Segoe UI", 10, "bold"),
                      relief="flat", padx=12, pady=6, cursor="hand2",
                      activebackground=bg, activeforeground=fg)
        b.pack(side=side, padx=padx, pady=4)
        return b

    def _section(self, parent, title, col):
        lf = tk.LabelFrame(parent, text=f"  {title}  ",
                           bg=self.BG, fg=self.BLUE,
                           font=("Segoe UI", 10, "bold"),
                           bd=1, relief="groove",
                           labelanchor="nw", padx=8, pady=8)
        lf.grid(row=0, column=col,
                padx=(0, 5) if col == 0 else (5, 0),
                pady=4, sticky="nsew")
        return lf

    # ── Panneau mots-clés ─────────────────────────────────────────────────────

    def _build_keywords_panel(self, parent):
        sec = self._section(parent, "Mots-clés  (keywords.txt)", 0)
        lb_frame, self._kw_lb = self._listbox(sec)
        lb_frame.pack(fill="both", expand=True)
        self._reload_keywords()

        row = tk.Frame(sec, bg=self.BG)
        row.pack(fill="x", pady=(6, 0))
        self._kw_entry = tk.Entry(row, bg=self.SURFACE, fg=self.TEXT,
                                   insertbackground=self.TEXT,
                                   font=("Segoe UI", 10), relief="flat", bd=4)
        self._kw_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._kw_entry.bind("<Return>", lambda _: self._add_keyword())
        self._btn(row, "+ Ajouter", self._add_keyword, self.GREEN)
        self._btn(row, "− Retirer", self._remove_keyword, self.RED)

    # ── Panneau fichiers ──────────────────────────────────────────────────────

    def _build_files_panel(self, parent):
        self._files_section = self._section(parent, "Fichiers audio", 1)

        # Ligne dossier : bouton choisir + chemin actuel
        dir_row = tk.Frame(self._files_section, bg=self.BG)
        dir_row.pack(fill="x", pady=(0, 6))

        self._btn(dir_row, "Choisir un dossier", self._choose_folder,
                  self.BLUE, side="left", padx=(0, 8))

        self._dir_label = tk.Label(
            dir_row, text=_short_path(self._audio_dir),
            bg=self.BG, fg=self.SUBTEXT,
            font=("Segoe UI", 9), anchor="w")
        self._dir_label.pack(side="left", fill="x", expand=True)

        # Zone de liste (drop target)
        lb_outer = tk.Frame(self._files_section, bg=self.SURFACE,
                            highlightthickness=1,
                            highlightbackground=self.SURFACE)
        lb_outer.pack(fill="both", expand=True)

        lb_frame, self._files_lb = self._listbox(lb_outer)
        lb_frame.pack(fill="both", expand=True)

        # Indication de glisser-déposer (cachée si fichiers présents)
        self._drop_hint = tk.Label(
            lb_outer,
            text="↓  Glisse un dossier ou des fichiers MP3 ici",
            bg=self.SURFACE, fg="#585b70",
            font=("Segoe UI", 10, "italic"))

        # Activer le drag & drop si disponible
        if HAS_DND:
            for widget in (lb_outer, self._files_lb, self._drop_hint):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>",      self._on_drop)
                widget.dnd_bind("<<DragEnter>>", self._on_drag_enter)
                widget.dnd_bind("<<DragLeave>>", self._on_drag_leave)

        # Ligne bas : compteur + boutons
        row = tk.Frame(self._files_section, bg=self.BG)
        row.pack(fill="x", pady=(6, 0))
        self._files_count = tk.Label(row, text="", bg=self.BG,
                                      fg=self.SUBTEXT, font=("Segoe UI", 9))
        self._files_count.pack(side="left")
        self._btn(row, "Actualiser", self._refresh_files,
                  self.SURFACE, fg=self.TEXT, side="right", padx=(4, 0))
        self._btn(row, "Ouvrir le dossier", self._open_audio_dir,
                  self.PEACH, side="right", padx=4)

    # ── Drag & drop ───────────────────────────────────────────────────────────

    def _on_drag_enter(self, event):
        """Surbrillance de la zone quand on survole avec un fichier."""
        self._files_lb.master.configure(highlightbackground=self.BLUE)

    def _on_drag_leave(self, event):
        self._files_lb.master.configure(highlightbackground=self.SURFACE)

    def _on_drop(self, event):
        self._files_lb.master.configure(highlightbackground=self.SURFACE)
        paths = self.tk.splitlist(event.data)
        if not paths:
            return
        first = paths[0]
        folder = first if os.path.isdir(first) else os.path.dirname(first)
        self._change_audio_dir(folder)

    # ── Sélection de dossier ──────────────────────────────────────────────────

    def _choose_folder(self):
        folder = filedialog.askdirectory(
            title="Choisir le dossier contenant les fichiers audio",
            initialdir=self._audio_dir,
        )
        if folder:
            self._change_audio_dir(folder)

    def _change_audio_dir(self, new_dir: str):
        new_dir = os.path.normpath(new_dir)
        self._audio_dir = new_dir
        set_audio_dir_in_config(new_dir)
        self._dir_label.configure(text=_short_path(new_dir))
        self._files_section.configure(
            text=f"  Fichiers audio — {os.path.basename(new_dir)}  ")
        self._refresh_files()
        self._log(f"Dossier audio : {new_dir}\n", "info")

    # ── Boutons d'action ──────────────────────────────────────────────────────

    def _build_actions(self):
        bar = tk.Frame(self, bg=self.BG2)
        bar.pack(fill="x", padx=10, pady=(6, 0))
        for text, cmd, color in [
            ("Lister",              self._cmd_list,     self.TEAL),
            ("Tester (2 fichiers)", self._cmd_test,     self.YELLOW),
            ("Scanner tout",        self._cmd_scan_all, self.GREEN),
            ("Rescan mots-clés",    self._cmd_rescan,   self.MAUVE),
            ("Générer Excel",       self._cmd_report,   self.PEACH),
            ("Ouvrir Excel",        self._open_excel,   self.RED),
        ]:
            self._btn(bar, text, cmd, color)

        self._stop_btn = tk.Button(
            bar, text="Arrêter", command=self._stop_process,
            bg=self.SURFACE, fg=self.SUBTEXT, font=("Segoe UI", 10),
            relief="flat", padx=12, pady=6, cursor="hand2",
            activebackground=self.SURFACE, state="disabled")
        self._stop_btn.pack(side="right", padx=4, pady=4)

    # ── Journal ───────────────────────────────────────────────────────────────

    def _build_log(self):
        lf = tk.LabelFrame(self, text="  Journal  ",
                           bg=self.BG, fg=self.BLUE,
                           font=("Segoe UI", 10, "bold"),
                           bd=1, relief="groove", padx=8, pady=6)
        lf.pack(fill="both", expand=True, padx=10, pady=(6, 4))
        self._log_text = tk.Text(
            lf, bg="#11111b", fg=self.TEXT, font=("Consolas", 10),
            bd=0, highlightthickness=0, state="disabled", wrap="word")
        sb = ttk.Scrollbar(lf, orient="vertical", command=self._log_text.yview)
        self._log_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._log_text.pack(side="left", fill="both", expand=True)
        self._log_text.tag_configure("ok",   foreground=self.GREEN)
        self._log_text.tag_configure("err",  foreground=self.RED)
        self._log_text.tag_configure("info", foreground=self.BLUE)
        self._log_text.tag_configure("warn", foreground=self.YELLOW)

    # ── Mots-clés ─────────────────────────────────────────────────────────────

    def _reload_keywords(self):
        self._kw_lb.delete(0, "end")
        for kw in load_keywords():
            self._kw_lb.insert("end", kw)

    def _add_keyword(self):
        kw = self._kw_entry.get().strip()
        if not kw:
            return
        existing = load_keywords()
        if kw.lower() not in [k.lower() for k in existing]:
            save_keywords(existing + [kw])
            self._reload_keywords()
            self._log(f"Mot-clé ajouté : « {kw} »\n", "ok")
        self._kw_entry.delete(0, "end")

    def _remove_keyword(self):
        sel = self._kw_lb.curselection()
        if not sel:
            return
        kw = self._kw_lb.get(sel[0])
        save_keywords([k for k in load_keywords() if k != kw])
        self._reload_keywords()
        self._log(f"Mot-clé retiré : « {kw} »\n", "warn")

    # ── Fichiers ──────────────────────────────────────────────────────────────

    def _refresh_files(self):
        self._files_lb.delete(0, "end")
        files = list_audio_files(self._audio_dir)
        for f in files:
            self._files_lb.insert("end", f)
        n = len(files)
        self._files_count.configure(
            text=f"{n} fichier{'s' if n != 1 else ''} trouvé{'s' if n != 1 else ''}")
        # Affiche/cache l'indice de glisser-déposer
        if n == 0 and HAS_DND:
            self._drop_hint.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self._drop_hint.place_forget()

    def _open_audio_dir(self):
        os.makedirs(self._audio_dir, exist_ok=True)
        os.startfile(self._audio_dir)

    # ── Commandes scanner ─────────────────────────────────────────────────────

    def _run_command(self, args: list, label: str):
        if self._process and self._process.poll() is None:
            messagebox.showwarning("En cours",
                                   "Un traitement est déjà en cours.\n"
                                   "Attends qu'il se termine ou clique Arrêter.")
            return
        self._log(f"\n{'─' * 58}\n  {label}\n{'─' * 58}\n", "info")
        self._status_var.set(f"En cours : {label}…")
        self._stop_btn.configure(state="normal")

        def runner():
            try:
                env = os.environ.copy()
                env["PYTHONUTF8"] = "1"
                env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
                env["TRANSFORMERS_NO_ADVISORY_WARNINGS"] = "1"
                # Ajoute les DLLs CUDA (cublas, cudnn, nvrtc) au PATH Windows
                nvidia_base = os.path.join(ROOT, ".venv", "Lib", "site-packages", "nvidia")
                cuda_dirs = [
                    os.path.join(nvidia_base, "cublas",     "bin"),
                    os.path.join(nvidia_base, "cudnn",      "bin"),
                    os.path.join(nvidia_base, "cuda_nvrtc", "bin"),
                ]
                extra = os.pathsep.join(d for d in cuda_dirs if os.path.isdir(d))
                if extra:
                    env["PATH"] = extra + os.pathsep + env.get("PATH", "")
                self._process = subprocess.Popen(
                    [VENV_PYTHON] + args,
                    cwd=ROOT,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                    env=env,
                )
                for line in self._process.stdout:
                    self._log_queue.put(("line", line))
                self._process.wait()
                rc = self._process.returncode
                tag = "ok" if rc == 0 else "err"
                msg = "Terminé avec succès." if rc == 0 else f"Erreur (code {rc})."
                self._log_queue.put(("done", (msg, tag, label)))
            except Exception as exc:
                self._log_queue.put(("done", (f"Erreur : {exc}", "err", label)))

        threading.Thread(target=runner, daemon=True).start()

    def _scanner_cmd(self, *args):
        """Construit la commande via run_scanner.py (charge les DLLs CUDA avant l'import)."""
        return ["run_scanner.py"] + list(args)

    def _cmd_list(self):
        self._run_command(self._scanner_cmd("list"), "Liste des fichiers")

    def _cmd_test(self):
        self._run_command(
            self._scanner_cmd("--episodes", "1-2", "scan"),
            "Test — 2 premiers fichiers")

    def _cmd_scan_all(self):
        n = len(list_audio_files(self._audio_dir))
        if not messagebox.askyesno(
                "Scanner tout",
                f"Lancer le scan complet sur {n} fichier(s) ?\n\n"
                "Ça peut prendre plusieurs heures selon la quantité d'audio.\n"
                "Les transcriptions déjà faites sont en cache (rapide)."):
            return
        self._run_command(self._scanner_cmd("scan"), "Scan complet")

    def _cmd_rescan(self):
        self._run_command(
            self._scanner_cmd("rescan-keywords"),
            "Rescan des mots-clés (cache uniquement)")

    def _cmd_report(self):
        self._run_command(self._scanner_cmd("report"),
                          "Génération du rapport Excel")

    def _open_excel(self):
        if os.path.exists(EXCEL_PATH):
            os.startfile(EXCEL_PATH)
        else:
            messagebox.showinfo("Fichier introuvable",
                                "extraits.xlsx n'existe pas encore.\n"
                                "Lance d'abord un scan ou clique « Générer Excel ».")

    def _stop_process(self):
        if self._process and self._process.poll() is None:
            self._process.terminate()
            self._log("\nTraitement interrompu.\n", "warn")

    # ── Journal temps réel ────────────────────────────────────────────────────

    def _log(self, msg: str, tag: str = ""):
        self._log_text.configure(state="normal")
        self._log_text.insert("end", msg, tag if tag else ())
        self._log_text.see("end")
        self._log_text.configure(state="disabled")

    def _poll_log(self):
        try:
            while True:
                kind, data = self._log_queue.get_nowait()
                if kind == "line":
                    line = data
                    if any(c in line for c in ("✓", "Rapport", "succès", "terminé")):
                        tag = "ok"
                    elif any(c in line for c in ("✗", "ERREUR", "Error", "Traceback")):
                        tag = "err"
                    elif any(c in line for c in ("→", "transcription", "épisode", "cache")):
                        tag = "info"
                    else:
                        tag = ""
                    self._log(line, tag)
                elif kind == "done":
                    msg, tag, _ = data
                    self._log(f"\n{msg}\n", tag)
                    self._status_var.set(msg)
                    self._stop_btn.configure(state="disabled")
                    self._refresh_files()
        except queue.Empty:
            pass
        self.after(100, self._poll_log)


if __name__ == "__main__":
    app = App()
    app.mainloop()
