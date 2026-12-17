#!/usr/bin/env python3
# ============================================
#  Datei-Sortierer GUI
#  NEU:
#  - Drag & Drop (Ordner ins Fenster ziehen)
#  - Dark / Light Theme Umschalter
#  - Geplante Sortierung (Cronjob-Tab)
# ============================================

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import threading, os, re, sys, time
from pathlib import Path

from tempfile import TemporaryDirectory
from api import _find_bash, dispatch
from appinfo import VERSION, config_path
from desktop_features import DesktopFeatures

# ============================================
#  THEMES
# ============================================
THEMES = {
    "dark": {
        "bg": "#0d1723",
        "card": "#142130",
        "card2": "#1a2b3b",
        "nav": "#112030",
        "tab_aktiv": "#204452",
        "akzent": "#13766f",
        "akzent2": "#305881",
        "start": "#08766c",
        "gruen": "#65dcc1",
        "gelb": "#f2c677",
        "rot": "#ff888c",
        "text": "#f1f6fa",
        "text_dim": "#a5b9ca",
        "border": "#2b4154",
        "tabelle_hd": "#203346",
        "tabelle_z1": "#152332",
        "tabelle_z2": "#182939",
        "drop": "#172f3b",
        "drop_border": "#408e8c",
        "btn_text": "#ffffff",
        "scrollbar": "#384c60"
    },
    "light": {
        "bg": "#edf2f6",
        "card": "#ffffff",
        "card2": "#f3f7fa",
        "nav": "#e5edf3",
        "tab_aktiv": "#c6ebe6",
        "akzent": "#096e68",
        "akzent2": "#345c85",
        "start": "#067569",
        "gruen": "#076955",
        "gelb": "#885100",
        "rot": "#b92036",
        "text": "#152c40",
        "text_dim": "#496076",
        "border": "#cddbe4",
        "tabelle_hd": "#e8eff5",
        "tabelle_z1": "#fefefe",
        "tabelle_z2": "#f6f9fc",
        "drop": "#effaf8",
        "drop_border": "#68ada5",
        "btn_text": "#ffffff",
        "scrollbar": "#b3c5d2"
    }
}

FONT       = ("Segoe UI", 11)
FONT_BOLD  = ("Segoe UI", 11, "bold")
FONT_TITEL = ("Segoe UI", 20, "bold")
FONT_KLEIN = ("Segoe UI", 9)
FONT_TAB   = ("Segoe UI", 10, "bold")
FONT_BTN   = ("Segoe UI", 10, "bold")


# ============================================
#  DRAG & DROP HELPER
# ============================================
def setup_drag_drop(widget, callback):
    """Plattformübergreifendes Drag & Drop via tkinterdnd2 (optional)
       Fallback: Clipboard-basiert oder einfacher Klick-Dialog."""
    try:
        import tkinterdnd2 as dnd  # type: ignore
        widget.drop_target_register(dnd.DND_FILES)
        widget.dnd_bind("<<Drop>>", lambda e: callback(widget.tk.splitlist(e.data)[0]))
        return True
    except Exception:
        return False

# ============================================
#  HAUPT-APP
# ============================================
class ActivityLine(tk.Canvas):
    """A slim activity indicator, hidden while idle."""
    def __init__(self, parent, palette):
        super().__init__(parent, height=4, width=1, highlightthickness=0,
                         bg=palette()["bg"])
        self.palette = palette
        self.timer = None
        self.phase = 0

    def start(self, interval=24):
        self.stop()
        self.phase = 0
        self._tick()

    def _tick(self):
        width = max(1, self.winfo_width())
        x = int(width * (self.phase / 80 - .2))
        self.delete("all")
        self.create_rectangle(x, 0, x + width // 5, 4,
                              fill=self.palette()["gruen"], outline="")
        self.phase = (self.phase + 1) % 96
        self.timer = self.after(20, self._tick)

    def set_fraction(self, value):
        self.stop()
        self.create_rectangle(0, 0, self.winfo_width() * value, 4,
                              fill=self.palette()["gruen"], outline="")

    def stop(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None
        self.delete("all")


class DateiSortiererApp(DesktopFeatures):
    def __init__(self, root):
        self.root = root
        self.root.title(f"Datei-Sortierer v{VERSION}")
        self.root.geometry("1160x770")
        self.root.minsize(920, 640)
        self.root.resizable(True, True)

        # Zustand
        self.ordner_pfad     = tk.StringVar(value="")
        self.kopieren_var    = tk.BooleanVar(value=False)
        self.unterordner_var = tk.BooleanVar(value=False)
        self.notify_var      = tk.BooleanVar(value=False)
        self.bericht_var     = tk.BooleanVar(value=False)
        self._intelligent_laeuft = False
        self._theme_name     = "dark"
        self._aktiver_tab    = "sortieren"   # Fix 5: Tab-Tracking für Theme
        self._zerstoert      = False

        self._lock            = threading.Lock()
        self._laeuft          = False
        self._abbruch_pfad    = None
        self._schliessen      = False
        self._vorschau_laeuft = False
        self._vorschau_lock   = threading.Lock()
        self._log_zeilen      = 0   # Instanz-Variable (nicht Klassen-Variable!)
        self._last_kat_count  = {}  # für Theme-Wechsel: Statistiken neu rendern
        self._automation_status_data = {}
        self._intelligent_rows = []
        self._intelligent_plan_hash = None

        self.script_pfad = str(Path(__file__).with_name("datei_sortieren.sh"))
        self.bash_pfad = None if os.name == "nt" else _find_bash()

        self._F = dict(THEMES["dark"])   # aktives Theme
        self._alle_widgets = []           # für Theme-Neuanwendung
        self._checkbuttons = []           # für Checkbutton-Theme-Updates

        self._baue_ui()
        self._drop_setup()
        self.root.protocol("WM_DELETE_WINDOW", self._beenden)

    # ------------------------------------------
    #  PROPERTIES
    # ------------------------------------------
    @property
    def laeuft(self):
        with self._lock: return self._laeuft
    @laeuft.setter
    def laeuft(self, w):
        with self._lock: self._laeuft = w

    def F(self, key):
        return self._F.get(key, "#888888")

    # ------------------------------------------
    #  UI SICHER
    # ------------------------------------------
    def _ui(self, fn, *a, **kw):
        if not self._zerstoert:
            try: fn(*a, **kw)
            except tk.TclError: pass

    def _nach(self, fn, *a, **kw):
        if not self._zerstoert:
            self.root.after(0, lambda: self._ui(fn, *a, **kw))

    # ------------------------------------------
    #  THEME
    # ------------------------------------------
    def _theme_umschalten(self):
        previous = self._F
        self._theme_name = "light" if self._theme_name == "dark" else "dark"
        self._F = dict(THEMES[self._theme_name])
        colors = {value: self._F[key] for key, value in previous.items()}

        def refresh(widget):
            for key in ("background", "foreground", "activebackground",
                        "activeforeground", "highlightbackground", "selectcolor",
                        "insertbackground", "buttonbackground", "disabledforeground"):
                if key in widget.keys():
                    color = str(widget.cget(key)).lower()
                    if color in colors:
                        widget.configure(**{key: colors[color]})
            for child in widget.winfo_children():
                refresh(child)

        refresh(self.root)
        self.theme_btn.configure(text="Heller Modus" if self._theme_name == "dark" else "Dunkler Modus")
        self._tab_wechseln(self._aktiver_tab)
        for tag in ("gruen", "rot", "gelb", "dim", "header"):
            role = {"dim": "text_dim", "header": "gruen"}.get(tag, tag)
            self.verlauf_text.tag_config(tag, foreground=self._F[role])

    def _reg(self, widget, rolle="card"):
        """Widget für Theme-Updates registrieren."""
        self._alle_widgets.append((widget, rolle))
        return widget

    # ------------------------------------------
    #  DRAG & DROP
    # ------------------------------------------
    def _drop_setup(self):
        ok = setup_drag_drop(self.root, self._drop_empfangen)
        if ok:
            self._drop_label_aktualisieren("Ordner hier ablegen oder auswählen")
        else:
            self._drop_label_aktualisieren("Zum Auswählen eines Ordners hier klicken")

    def _drop_empfangen(self, pfad):
        if self.laeuft or self._vorschau_laeuft or self._intelligent_laeuft:
            return
        if os.path.isdir(pfad):
            self._tabelle_reset_leer()
            self.ordner_pfad.set(pfad)
            if hasattr(self, "automation_status_lbl"):
                self.automation_status_lbl.configure(text="Ordner gewählt · Status abrufen")
            self.cron_status.configure(text="")
            kurz = pfad if len(pfad) < 55 else "..." + pfad[-52:]
            self._drop_label_aktualisieren(f"📁  {kurz}")
            try:
                self.drop_zone.configure(highlightbackground=self._F["gruen"])
                self.drop_label.configure(fg=self._F["text"])
            except Exception: pass
            self.status_text.configure(
                text="✅  Ordner ausgewählt. Vorschau laden oder Sortieren starten.",
                fg=self._F["gruen"])
        else:
            messagebox.showwarning("Kein Ordner", f"'{pfad}' ist kein gültiger Ordner.")

    def _drop_label_aktualisieren(self, text):
        try: self.drop_label.configure(text=text)
        except Exception: pass

    # ------------------------------------------
    #  UI AUFBAUEN
    # ------------------------------------------
    def _baue_ui(self):
        F = self._F
        self.root.configure(bg=F["bg"])
        side = tk.Frame(self.root, bg=F["nav"], padx=12, pady=20)
        side.pack(side="left", fill="y")
        tk.Label(side, text="Datei-Sortierer", font=("Segoe UI", 15, "bold"),
                 bg=F["nav"], fg=F["text"]).pack(anchor="w", padx=8)
        tk.Button(side, text=f"v{VERSION}  ·  Updates", font=FONT_KLEIN, relief="flat", bd=0,
                  command=self._updates_dialog, cursor="hand2", bg=F["nav"], fg=F["gruen"],
                  activebackground=F["tab_aktiv"], activeforeground=F["text"]
                  ).pack(anchor="w", padx=8, pady=(0, 12))
        self.theme_btn = tk.Button(side, text="Heller Modus", font=FONT_TAB, width=17,
                                   bg=F["card2"], fg=F["text"], relief="flat", bd=0,
                                   cursor="hand2", pady=9, command=self._theme_umschalten)
        self.theme_btn.pack(side="bottom", fill="x")
        self.tab_buttons = {}
        pages = [("sortieren", "Sortieren"), ("verlauf", "Verlauf"),
                 ("statistiken", "Statistiken"), ("regeln", "Lernregeln"),
                 ("automation", "Automation"), ("cronjob", "Zeitplan"),
                 ("config", "Konfiguration")]
        for index, (key, title) in enumerate(pages, 1):
            if index in (1, 4):
                tk.Label(side, text="ARBEITSBEREICH" if index == 1 else "EINSTELLUNGEN",
                         font=("Segoe UI", 8, "bold"), bg=F["nav"],
                         fg=F["text_dim"]).pack(anchor="w", padx=9, pady=(15, 6))
            btn = tk.Button(side, text=title, anchor="w", font=FONT_TAB,
                            bg=F["nav"], fg=F["text_dim"], activebackground=F["tab_aktiv"],
                            activeforeground=F["text"], padx=13, pady=10, relief="flat",
                            bd=0, cursor="hand2", command=lambda k=key: self._tab_wechseln(k))
            btn.pack(fill="x", pady=2)
            self.tab_buttons[key] = btn
            self.root.bind(f"<Control-Key-{index}>", lambda e, k=key: self._tab_wechseln(k))
        self.root.bind("<Control-o>", lambda e: self._ordner_waehlen())
        self.root.bind("<F5>", lambda e: self._refresh_preview())
        main = tk.Frame(self.root, bg=F["bg"], padx=18, pady=12)
        main.pack(side="left", fill="both", expand=True)
        self._baue_statusbar(main)
        self.tab_inhalt = tk.Frame(main, bg=F["card"], padx=18, pady=14,
                                   highlightthickness=1, highlightbackground=F["border"])
        self.tab_inhalt.pack(fill="both", expand=True)
        for key, _ in pages:
            getattr(self, "_baue_tab_" + key)()
        self._tab_wechseln("sortieren")

    def _refresh_preview(self):
        if self._aktiver_tab == "sortieren" and not self.laeuft:
            self._vorschau_laden()

    def _tab_wechseln(self, key):
        self._aktiver_tab = key
        F = self._F
        for name, btn in self.tab_buttons.items():
            active = name == key
            btn.configure(bg=F["tab_aktiv" if active else "nav"],
                          fg=F["text" if active else "text_dim"])
            getattr(self, "frame_" + name).pack_forget()
        getattr(self, "frame_" + key).pack(fill="both", expand=True)
        if key == "regeln":
            self._lernregeln_laden()
        elif key == "config" and not self.config_text.get("1.0", "end-1c"):
            self._config_laden()

    def _baue_tab_regeln(self):
        F = self._F
        self.frame_regeln = tk.Frame(self.tab_inhalt, bg=F["card"])
        self._reg(self.frame_regeln, "card")
        header = tk.Frame(self.frame_regeln, bg=F["card"])
        header.pack(fill="x", pady=(10, 8))
        self._reg(header, "card")
        tk.Label(header, text="🧠  Lernregeln", font=FONT_TITEL,
                 bg=F["card"], fg=F["text"]).pack(side="left")
        tk.Button(header, text="↻ Aktualisieren", font=FONT_BOLD,
                  bg=F["akzent2"], fg=F["btn_text"], relief="flat",
                  command=self._lernregeln_laden).pack(side="right")
        tk.Label(self.frame_regeln,
                 text="Explizite Regeln haben Vorrang vor der normalen Klassifizierung. Deaktivierte Regeln bleiben gespeichert.",
                 font=FONT, bg=F["card"], fg=F["text_dim"], anchor="w",
                 wraplength=670, justify="left").pack(fill="x", pady=(0, 10))
        self.regeln_frame = tk.Frame(self.frame_regeln, bg=F["card2"])
        self.regeln_frame.pack(fill="both", expand=True)
        self._reg(self.regeln_frame, "card2")
        self.regeln_status = tk.Label(self.frame_regeln, text="Ordner auswählen und Aktualisieren klicken.",
                                      font=FONT_KLEIN, bg=F["card"], fg=F["text_dim"], anchor="w")
        self.regeln_status.pack(fill="x", pady=8)
        self._lernregeln_laden()

    def _lernregeln_laden(self):
        F = self._F
        for w in self.regeln_frame.winfo_children():
            w.destroy()
        pfad = self.ordner_pfad.get()
        if not pfad or not os.path.isdir(pfad):
            self.regeln_status.configure(text="Kein gültiger Zielordner ausgewählt.", fg=self._F["text_dim"])
            return
        try:
            payload = dispatch(["intelligent-rules", pfad])
            if not payload.get("success"):
                raise ValueError("; ".join(e.get("message", "Fehler") for e in payload.get("events", [])))
            rules = [e for e in payload.get("events", []) if e.get("event") == "learning-rule"]
            if not rules:
                tk.Label(self.regeln_frame, text="Noch keine Lernregeln gespeichert.",
                         font=FONT, bg=self._F["card2"], fg=F["text_dim"], pady=25).pack()
            for i, rule in enumerate(rules):
                self._lernregel_zeile(rule, i)
            self.regeln_status.configure(text=f"{len(rules)} Lernregel(n) geladen.", fg=F["gruen"])
        except Exception as exc:
            self.regeln_status.configure(text=f"❌ {exc}", fg=F["rot"])

    def _lernregel_zeile(self, rule, i):
        F = self._F
        bg = F["tabelle_z1"] if i % 2 == 0 else F["tabelle_z2"]
        row = tk.Frame(self.regeln_frame, bg=bg, highlightbackground=F["border"], highlightthickness=1)
        row.pack(fill="x", padx=6, pady=3)
        state = "🟢 Aktiv" if rule.get("enabled") else "⚪ Deaktiviert"
        label = f'{state}   {rule.get("source_label", rule.get("source"))}: {rule.get("pattern")}  →  {rule.get("category")}'
        tk.Label(row, text=label, font=FONT, bg=bg, fg=F["text"], anchor="w").pack(side="left", fill="x", expand=True, padx=10, pady=8)
        tk.Button(row, text="Aktivieren" if not rule.get("enabled") else "Deaktivieren",
                  font=FONT_KLEIN, bg=F["akzent2"], fg=F["btn_text"], relief="flat",
                  command=lambda rid=rule["id"], en=not rule.get("enabled"): self._lernregel_status(rid, en)).pack(side="left", padx=4)
        tk.Button(row, text="Löschen", font=FONT_KLEIN, bg=F["rot"], fg=F["btn_text"], relief="flat",
                  command=lambda rid=rule["id"]: self._lernregel_loeschen(rid)).pack(side="left", padx=8)

    def _lernregel_status(self, rule_id, enabled):
        pfad = self.ordner_pfad.get()
        try:
            payload = dispatch(["intelligent-rule-set", pfad, "--id", rule_id,
                                "--enabled", "true" if enabled else "false"])
            if not payload.get("success"):
                raise ValueError("; ".join(e.get("message", "Fehler") for e in payload.get("events", [])))
            self._lernregeln_laden()
            self._intelligent_vorschau()
        except Exception as exc:
            messagebox.showerror("Lernregel", str(exc))

    def _lernregel_loeschen(self, rule_id):
        pfad = self.ordner_pfad.get()
        if not messagebox.askyesno("Lernregel löschen", f"Regel '{rule_id}' wirklich löschen?"):
            return
        try:
            payload = dispatch(["intelligent-rule-remove", pfad, "--id", rule_id])
            if not payload.get("success"):
                raise ValueError("; ".join(e.get("message", "Fehler") for e in payload.get("events", [])))
            self._lernregeln_laden()
            self._intelligent_vorschau()
        except Exception as exc:
            messagebox.showerror("Lernregel", str(exc))

    # ------------------------------------------
    #  TAB: SORTIEREN
    # ------------------------------------------
    def _baue_tab_sortieren(self):
        F = self._F
        self.frame_sortieren = tk.Frame(self.tab_inhalt, bg=F["card"])
        self._reg(self.frame_sortieren, "card")

        head = tk.Frame(self.frame_sortieren, bg=F["card"])
        head.pack(fill="x", pady=(0, 6))
        tk.Label(head, text="Dateien sortieren", font=FONT_TITEL,
                 bg=F["card"], fg=F["text"]).pack(side="left")
        tk.Button(head, text="Ordner wählen   Ctrl+O", font=FONT_TAB,
                  bg=F["tab_aktiv"], fg=F["text"], relief="flat", bd=0,
                  padx=14, pady=8, cursor="hand2", command=self._ordner_waehlen).pack(side="right")
        # Drop-Zone
        self.drop_zone = tk.Frame(
            self.frame_sortieren, bg=F["drop"],
            highlightbackground=F["drop_border"],
            highlightthickness=1, cursor="hand2")
        self.drop_zone.pack(fill="x", pady=(8, 12))
        self.drop_label = tk.Label(
            self.drop_zone,
            text="Ordner hier ablegen oder auswählen",
            font=("Segoe UI", 13), bg=F["drop"], fg=F["text_dim"], pady=14)
        self.drop_label.pack(fill="x")
        self.drop_label.bind("<Configure>", lambda e: self.drop_label.configure(wraplength=max(100, e.width - 20)))
        for w in [self.drop_zone, self.drop_label]:
            w.bind("<Button-1>", lambda e: self._ordner_waehlen())
            w.bind("<Enter>",    lambda e: self._drop_hover(True))
            w.bind("<Leave>",    lambda e: self._drop_hover(False))

        # Optionen
        opt = tk.Frame(self.frame_sortieren, bg=F["card"])
        opt.pack(fill="x", pady=(0, 10))
        self._reg(opt, "card")
        self._checkbox(opt, "Kopieren", self.kopieren_var).pack(side="left", padx=(0,20))
        self._checkbox(opt, "Unterordner", self.unterordner_var).pack(side="left", padx=(0,20))
        self._checkbox(opt, "Benachrichtigen", self.notify_var).pack(side="left", padx=(0,20))
        self._checkbox(opt, "HTML-Bericht", self.bericht_var).pack(side="left")

        # Vorschau-Tabelle
        self._vorschau_lbl = tk.Label(self.frame_sortieren, text="Dateivorschau",
                 font=("Segoe UI", 11, "bold"),
                 bg=F["card"], fg=F["text_dim"])
        self._vorschau_lbl.pack(anchor="w", pady=(0, 4))

        tabelle_aussen = tk.Frame(self.frame_sortieren, bg=F["tabelle_hd"],
                                   highlightbackground=F["border"],
                                   highlightthickness=1)
        self.tabelle_aussen_rahmen = tabelle_aussen  # Theme-Update
        # Reserve the footer first so only the preview shrinks.

        self._tabellen_header = tk.Frame(tabelle_aussen, bg=F["tabelle_hd"])
        self._tabellen_header.pack(fill="x", padx=(0, 17))
        self._preview_header(False)

        c_rahmen = tk.Frame(tabelle_aussen, bg=F["tabelle_z1"])
        c_rahmen.pack(fill="both", expand=True)
        self.tabelle_canvas = tk.Canvas(c_rahmen, height=100, width=1, bg=F["tabelle_z1"],
                                         highlightthickness=0)
        scrollbar = tk.Scrollbar(c_rahmen, orient="vertical",
                                  command=self.tabelle_canvas.yview)
        self.tabelle_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.tabelle_canvas.pack(side="left", fill="both", expand=True)
        self.tabelle_frame = tk.Frame(self.tabelle_canvas, bg=F["tabelle_z1"])
        self._tabelle_win = self.tabelle_canvas.create_window(
            (0,0), window=self.tabelle_frame, anchor="nw")
        self.tabelle_frame.bind("<Configure>", self._tabelle_scroll)
        self.tabelle_canvas.bind("<Configure>", self._tabelle_breite)
        self._tabelle_reset_leer()

        self.status_text = tk.Label(
            self.frame_sortieren,
            text="Wähle einen Ordner aus, um zu beginnen.",
            font=FONT, bg=F["card"], fg=F["gruen"], pady=8, anchor="w")

        self.status_text.bind("<Configure>", lambda e: self.status_text.configure(wraplength=max(100, e.width - 10)))

        btn_leiste = tk.Frame(self.frame_sortieren, bg=F["card"])
        btn_leiste.pack(side="bottom", fill="x", pady=(4, 0))
        self.status_text.pack(side="bottom", fill="x")
        tabelle_aussen.pack(fill="both", expand=True)
        self._reg(btn_leiste, "card")

        self.vorschau_btn = tk.Button(
            btn_leiste, text="Vorschau",
            font=FONT_BTN, bg=F["akzent2"], fg=F["btn_text"],
            activebackground="#1a4a8a", activeforeground=F["btn_text"],
            relief="flat", cursor="hand2", pady=9,
            command=self._vorschau_laden)
        self.vorschau_btn.pack(side="left", fill="x", expand=True, padx=(0,6))
        self.intelligent_btn = tk.Button(
            btn_leiste, text="Analysieren",
            font=FONT_BTN, bg=F["nav"], fg=F["text"],
            activebackground="#075e57", activeforeground=F["btn_text"],
            relief="flat", cursor="hand2", pady=9,
            command=self._intelligent_vorschau)
        self.intelligent_btn.pack(side="left", fill="x", expand=True, padx=(0,6))
        self.intelligent_sort_btn = tk.Button(
            btn_leiste, text="Auswahl sortieren",
            font=FONT_BTN, bg=F["akzent2"], fg=F["btn_text"],
            activebackground="#075e57", activeforeground=F["btn_text"],
            relief="flat", cursor="hand2", pady=9,
            command=self._intelligent_sortieren)
        self.intelligent_sort_btn.configure(state="disabled", disabledforeground=F["text_dim"], bg=F["tab_aktiv"], fg=F["text"])
        self.intelligent_sort_btn.pack(side="left", fill="x", expand=True, padx=(0,6))

        self.start_btn = tk.Button(
            btn_leiste, text="Alle sortieren",
            font=FONT_BTN, bg=F["start"], fg=F["btn_text"],
            activebackground="#075e57", activeforeground=F["btn_text"],
            relief="flat", cursor="hand2", pady=9,
            command=self._sortieren_starten)
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0,6))

        self.reset_btn = tk.Button(
            btn_leiste, text="Zurücksetzen",
            font=FONT_BTN, bg=F["nav"], fg=F["text_dim"],
            activebackground=F["border"], activeforeground=F["text"],
            relief="flat", cursor="hand2", pady=9, width=12,
            command=self._reset)
        self.reset_btn.pack(side="left")

    def _tabelle_scroll(self, e=None):
        try: self.tabelle_canvas.configure(scrollregion=self.tabelle_canvas.bbox("all"))
        except tk.TclError: pass

    def _tabelle_breite(self, e):
        try: self.tabelle_canvas.itemconfig(self._tabelle_win, width=e.width)
        except tk.TclError: pass

    def _tabelle_leeren(self):
        try:
            self._intelligent_rows = []
            self._intelligent_plan_hash = None
            if hasattr(self, "intelligent_sort_btn"):
                self.intelligent_sort_btn.configure(state="disabled")
            self._preview_header(False)
            self.tabelle_canvas.yview_moveto(0)
            for w in self.tabelle_frame.winfo_children(): w.destroy()
        except tk.TclError: pass

    def _tabelle_reset_leer(self):
        self._tabelle_leeren()
        try:
            tk.Label(self.tabelle_frame,
                     text="Hier erscheinen Dateiname, Kategorie und Zielordner.",
                     font=FONT, bg=self._F["tabelle_z1"],
                     fg=self._F["text_dim"], pady=28).pack()
        except tk.TclError: pass

    def _preview_header(self, smart):
        F = self._F
        for child in self._tabellen_header.winfo_children():
            child.destroy()
        labels = ("Auswahl und Datei", "Kategorie", "Bewertung und Regel") if smart else ("Dateiname", "Kategorie", "Zielordner")
        self._columns(self._tabellen_header, labels, F["tabelle_hd"], FONT_BOLD)

    def _columns(self, frame, values, bg, font):
        for i, (value, weight) in enumerate(zip(values, (36, 23, 41))):
            frame.columnconfigure(i, weight=weight, uniform="files")
            label = tk.Label(frame, text=value, font=font, bg=bg, fg=self._F["text"],
                             width=1, anchor="w", justify="left", padx=10, pady=8)
            label.grid(row=0, column=i, sticky="ew")
            label.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(50, e.width - 22)))
            label.bind("<MouseWheel>", self._wheel)

    def _wheel(self, event):
        if self.tabelle_canvas.yview() != (0.0, 1.0):
            self.tabelle_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _tabelle_zeile(self, dateiname, kategorie, ziel, i):
        bg = self._F["tabelle_z2" if i % 2 else "tabelle_z1"]
        row = tk.Frame(self.tabelle_frame, bg=bg)
        row.pack(fill="x")
        folder = str(Path(ziel).parent)
        self._columns(row, (dateiname, kategorie, folder), bg, FONT)

    def _drop_hover(self, aktiv):
        F = self._F
        try:
            if aktiv:
                self.drop_zone.configure(highlightbackground=F["akzent"], bg=F["card2"])
                self.drop_label.configure(bg=F["card2"])
            else:
                farbe = F["gruen"] if self.ordner_pfad.get() else F["drop_border"]
                self.drop_zone.configure(highlightbackground=farbe, bg=F["drop"])
                self.drop_label.configure(bg=F["drop"])
        except tk.TclError: pass

    def _checkbox(self, parent, text, variable):
        F = self._F
        r = tk.Frame(parent, bg=F["card"])
        self._reg(r, "card")
        cb = tk.Checkbutton(r, text=text, variable=variable, font=FONT,
                             bg=F["card"], fg=F["text"], selectcolor=F["card2"],
                             activebackground=F["card"], activeforeground=F["text"],
                             cursor="hand2", relief="flat")
        cb.pack(side="left")
        self._checkbuttons.append(cb)  # für Theme-Updates
        return r

    def _buttons_sperren(self, sperren):
        F = self._F
        try:
            zustand = "disabled" if sperren else "normal"
            for attr in ["vorschau_btn","intelligent_btn","start_btn","reset_btn","undo_btn","log_btn","history_btn"]:
                btn = getattr(self, attr, None)
                if btn:
                    try: btn.configure(state=zustand)
                    except tk.TclError: pass
            self.intelligent_sort_btn.configure(state="normal" if not sperren and any(
                row["decision"] != "leave" for row in self._intelligent_rows) else "disabled")
            if sperren and self._abbruch_pfad:
                self.start_btn.configure(text="Abbrechen", command=self._abbrechen, state="normal", bg=F["rot"])
            elif sperren:
                self.start_btn.configure(text="⏳  Läuft...")
            else:
                self.start_btn.configure(text="Alle sortieren", command=self._sortieren_starten, bg=F["start"])
        except tk.TclError: pass

    # ------------------------------------------
    #  TAB: STATISTIKEN
    # ------------------------------------------
    def _baue_tab_statistiken(self):
        F = self._F
        self.frame_statistiken = tk.Frame(self.tab_inhalt, bg=F["card"])
        self._reg(self.frame_statistiken, "card")
        tk.Label(self.frame_statistiken, text="Statistiken",
                 font=FONT_TITEL, bg=F["card"], fg=F["text"], pady=16).pack()
        self.stats_frame = tk.Frame(self.frame_statistiken, bg=F["card"])
        self.stats_frame.pack(fill="both", expand=True, padx=16)
        self._reg(self.stats_frame, "card")
        tk.Label(self.stats_frame, text="Noch keine Sortierung.",
                 font=FONT, bg=F["card"], fg=F["text_dim"], pady=30).pack()

    def _zeige_statistiken(self, kat_count):
        self._last_kat_count = dict(kat_count)
        F = self._F
        try:
            for w in self.stats_frame.winfo_children(): w.destroy()
            gesamt = sum(kat_count.values())
            if not gesamt:
                tk.Label(self.stats_frame, text="Keine Dateien sortiert.",
                         font=FONT, bg=F["card"], fg=F["text_dim"], pady=20).pack()
                return
            tk.Label(self.stats_frame, text=f"Letzte Sortierung: {gesamt} Datei(en)",
                     font=FONT_BOLD, bg=F["card"], fg=F["gruen"], pady=8).pack(anchor="w")
            for kat, anz in sorted(kat_count.items(), key=lambda x: x[1], reverse=True):
                zeile = tk.Frame(self.stats_frame, bg=F["card2"],
                                  highlightbackground=F["border"], highlightthickness=1)
                zeile.pack(fill="x", pady=2)
                tk.Label(zeile, text=f"  {kat}", font=FONT, bg=F["card2"],
                         fg=F["text"], width=22, anchor="w", pady=7).pack(side="left")
                breite = max(20, int(anz / gesamt * 260))
                tk.Frame(zeile, bg=F["akzent"], width=breite, height=16).pack(
                    side="left", padx=8, pady=8)
                tk.Label(zeile, text=f"{anz}x", font=FONT_BOLD,
                         bg=F["card2"], fg=F["gruen"]).pack(side="left")
        except tk.TclError: pass

    # ------------------------------------------
    #  TAB: VERLAUF
    # ------------------------------------------
    def _baue_tab_verlauf(self):
        F = self._F
        self.frame_verlauf = tk.Frame(self.tab_inhalt, bg=F["card"])
        self._reg(self.frame_verlauf, "card")

        header = tk.Frame(self.frame_verlauf, bg=F["card"])
        header.pack(fill="x", pady=(10, 8))
        self._reg(header, "card")
        tk.Label(header, text="Verlauf",
                 font=FONT_TITEL, bg=F["card"], fg=F["text"]).pack(side="left")

        btn_gruppe = tk.Frame(header, bg=F["card"])
        btn_gruppe.pack(side="right")
        self._reg(btn_gruppe, "card")

        self.undo_btn = tk.Button(
            btn_gruppe, text="↩ Rückgängig", font=FONT_BOLD,
            bg=F["akzent"], fg=F["btn_text"],
            activebackground="#4a2a9a", activeforeground=F["btn_text"],
            relief="flat", cursor="hand2", padx=14, pady=7,
            command=self._undo)
        self.undo_btn.pack(side="left", padx=(0,5))

        self.log_btn = tk.Button(
            btn_gruppe, text="📋 Log", font=FONT_BOLD,
            bg=F["nav"], fg=F["text_dim"],
            activebackground=F["gruen"], activeforeground=F["btn_text"],
            relief="flat", cursor="hand2", padx=14, pady=7,
            command=self._zeige_log)
        self.log_btn.pack(side="left", padx=(0,5))

        self.verlauf_leeren_btn = tk.Button(
            btn_gruppe, text="✕ Leeren", font=FONT_BOLD,
            bg=F["nav"], fg=F["text_dim"],
            activebackground=F["rot"], activeforeground=F["btn_text"],
            relief="flat", cursor="hand2", padx=14, pady=7,
            command=self._verlauf_leeren)
        self.verlauf_leeren_btn.pack(side="left")
        self.history_btn = tk.Button(
            self.frame_verlauf, text="Sortierverlauf öffnen und mehrere Läufe zurücknehmen",
            font=FONT_BOLD, anchor="w", padx=12, pady=9, relief="flat", cursor="hand2",
            bg=F["tab_aktiv"], fg=F["text"], command=self._verlauf_auswahl)
        self.history_btn.pack(fill="x", pady=(0, 8))

        self.verlauf_text = tk.Text(
            self.frame_verlauf, font=("Courier New", 10),
            bg=F["card2"], fg=F["text"], relief="flat", bd=8,
            state="disabled", wrap="word", cursor="arrow",
            highlightbackground=F["border"], highlightthickness=1)
        sb = tk.Scrollbar(self.frame_verlauf, command=self.verlauf_text.yview)
        self.verlauf_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.verlauf_text.pack(side="left", fill="both", expand=True)

        for tag, farbe in [("gruen", F["gruen"]), ("gelb", F["gelb"]),
                           ("rot", F["rot"]), ("dim", F["text_dim"]),
                           ("header", F["gruen"])]:
            self.verlauf_text.tag_config(tag, foreground=farbe)

        self._verlauf_schreiben(f"── Datei-Sortierer GUI v{VERSION} bereit ──\n", "header")
        self._verlauf_schreiben("Warte auf Aktion...\n\n", "dim")

    _LOG_MAX_ZEILEN = 2000

    def _verlauf_schreiben(self, text, tag=None):
        try:
            self.verlauf_text.configure(state="normal")
            if tag: self.verlauf_text.insert("end", text, tag)
            else:   self.verlauf_text.insert("end", text)
            self._log_zeilen += text.count("\n")
            if self._log_zeilen > self._LOG_MAX_ZEILEN:
                zu_loeschen = self._log_zeilen - self._LOG_MAX_ZEILEN
                self.verlauf_text.delete("1.0", f"{zu_loeschen + 1}.0")
                self._log_zeilen = self._LOG_MAX_ZEILEN
            self.verlauf_text.see("end")
            self.verlauf_text.configure(state="disabled")
        except tk.TclError: pass

    def _verlauf_leeren(self):
        try:
            self.verlauf_text.configure(state="normal")
            self.verlauf_text.delete("1.0", "end")
            self.verlauf_text.configure(state="disabled")
            self._log_zeilen = 0
            self._verlauf_schreiben("── Verlauf geleert ──\n", "dim")
        except tk.TclError: pass

    # ------------------------------------------
    #  TAB: KONFIGURATION
    # ------------------------------------------
    def _baue_tab_config(self):
        F = self._F
        self.frame_config = tk.Frame(self.tab_inhalt, bg=F["card"])
        self._reg(self.frame_config, "card")
        tk.Label(self.frame_config, text="⚙  Konfiguration", font=FONT_TITEL,
                 bg=F["card"], fg=F["text"], pady=12).pack()
        tk.Label(self.frame_config,
                 text="Sortierregeln bearbeiten – Speichern wird vor dem Schreiben automatisch validiert.",
                 font=FONT, bg=F["card"], fg=F["text_dim"]).pack(pady=(0,10))
        self.config_text = tk.Text(self.frame_config, font=("Consolas", 10),
                                   bg=F["nav"], fg=F["text"], insertbackground=F["text"],
                                   relief="flat", wrap="none", height=20)
        self.config_text.pack(fill="both", expand=True, padx=20, pady=(0,10))
        self._reg(self.config_text, "nav")
        buttons = tk.Frame(self.frame_config, bg=F["card"])
        buttons.pack(fill="x", padx=20, pady=(0,10)); self._reg(buttons, "card")
        tk.Button(buttons, text="↻  Laden", font=FONT_BTN, bg=F["akzent2"], fg=F["btn_text"],
                  relief="flat", command=self._config_laden).pack(side="left", fill="x", expand=True, padx=(0,6))
        tk.Button(buttons, text="✓  Validieren", font=FONT_BTN, bg=F["gelb"], fg=F["btn_text"],
                  relief="flat", command=self._config_validieren).pack(side="left", fill="x", expand=True, padx=6)
        tk.Button(buttons, text="💾  Speichern", font=FONT_BTN, bg=F["gruen"], fg=F["btn_text"],
                  relief="flat", command=self._config_speichern).pack(side="left", fill="x", expand=True, padx=(6,0))
        self.config_status = tk.Label(self.frame_config, text="", font=FONT_KLEIN,
                                      bg=F["card"], fg=F["text_dim"])
        self.config_status.pack(anchor="w", padx=20, pady=(0,8))

    def _config_datei(self):
        return str(config_path())

    def _config_api(self, args):
        payload = dispatch(args)
        return payload["exit_code"], payload

    def _config_laden(self):
        try:
            code, payload = self._config_api(["config", self._config_datei()])
            if code != 0 or not payload.get("success"):
                msg = "; ".join(e.get("message","Fehler") for e in payload.get("events", []))
                raise ValueError(msg)
            # Keep comments, blank lines and the original final newline.
            content = Path(self._config_datei()).read_text(encoding="utf-8")
            self.config_text.delete("1.0", "end")
            self.config_text.insert("1.0", content)
            self.config_status.configure(text=f"✓ {len(payload.get('events', []))} Kategorien geladen.", fg=self._F["gruen"])
        except Exception as exc:
            self.config_status.configure(text=f"❌ {exc}", fg=self._F["rot"])

    def _config_validieren(self):
        content = self.config_text.get("1.0", "end-1c")
        try:
            import tempfile
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as tmp:
                tmp.write(content); temp = tmp.name
            try:
                code, payload = self._config_api(["config", temp])
            finally:
                os.unlink(temp)
            if code != 0 or not payload.get("success"):
                msg = "; ".join(e.get("message","Fehler") for e in payload.get("events", []))
                self.config_status.configure(text=f"❌ {msg}", fg=self._F["rot"]); return False
            self.config_status.configure(text=f"✓ Konfiguration gültig: {len(payload.get('events', []))} Kategorien.", fg=self._F["gruen"])
            return True
        except Exception as exc:
            self.config_status.configure(text=f"❌ {exc}", fg=self._F["rot"]); return False

    def _config_speichern(self):
        content = self.config_text.get("1.0", "end-1c")
        if not self._config_validieren(): return
        if not messagebox.askyesno("Konfiguration speichern", "Die aktuelle Konfiguration speichern?"):
            return
        try:
            code, payload = self._config_api(["config-save", self._config_datei(), "--content", content])
            if code != 0 or not payload.get("success"):
                msg = "; ".join(e.get("message","Fehler") for e in payload.get("events", []))
                raise ValueError(msg)
            self.config_status.configure(text="✓ Konfiguration atomar gespeichert.", fg=self._F["gruen"])
        except Exception as exc:
            self.config_status.configure(text=f"❌ {exc}", fg=self._F["rot"])

    # ------------------------------------------
    #  TAB: AUTOMATION
    # ------------------------------------------
    def _baue_tab_automation(self):
        F = self._F
        self.frame_automation = tk.Frame(self.tab_inhalt, bg=F["card"])
        self._reg(self.frame_automation, "card")

        if os.name != "nt" and not Path("/proc/self/cmdline").is_file():
            tk.Label(self.frame_automation, text="Ordner überwachen", font=FONT_TITEL,
                     bg=F["card"], fg=F["text"]).pack(anchor="w", pady=12)
            tk.Label(self.frame_automation, font=FONT, bg=F["card"], fg=F["text"],
                     justify="left", wraplength=570,
                     text="Die Hintergrundsteuerung benötigt Linux mit /proc.\n\n"
                          "Starte die Überwachung im Projektordner in Bash oder Git Bash.\n"
                          'bash datei_sortieren.sh "/Pfad/zum/Ordner" --watch\n\n'
                          "Mit Strg+C beendest du die Überwachung.").pack(anchor="w")
            return

        tk.Label(self.frame_automation, text="Ordner überwachen",
                 font=FONT_TITEL, bg=F["card"], fg=F["text"]).pack(anchor="w", pady=(10, 4))
        tk.Label(self.frame_automation,
                 text="Neue und geänderte Dateien automatisch sortieren. Der Ordner wird unter Sortieren gewählt.",
                 wraplength=600, justify="left", font=FONT, bg=F["card"], fg=F["text_dim"]).pack(anchor="w", pady=(0, 10))

        self.automation_status_lbl = tk.Label(
            self.frame_automation, text="Status: unbekannt",
            font=FONT_BOLD, bg=F["card2"], fg=F["text"], anchor="w", padx=14, pady=10, wraplength=550)
        self.automation_status_lbl.pack(fill="x", pady=(0, 10))

        options = tk.Frame(self.frame_automation, bg=F["card2"],
                           highlightbackground=F["border"], highlightthickness=1)
        options.pack(fill="x", pady=(0, 10))
        self._reg(options, "card2")

        self.automation_interval_var = tk.StringVar(value="10")
        self.automation_profile_var = tk.StringVar(value="")
        self.automation_config_var = tk.StringVar(value="")
        self.automation_ignore_var = tk.StringVar(value="")

        def add_option_row(label, variable, browse=False, spin=False):
            row = tk.Frame(options, bg=F["card2"])
            row.pack(fill="x", padx=14, pady=6)
            self._reg(row, "card2")
            tk.Label(row, text=label, font=FONT_BOLD, bg=F["card2"],
                     fg=F["text"], width=18, anchor="w").pack(side="left")
            if spin:
                widget = tk.Spinbox(row, from_=1, to=86400, textvariable=variable,
                                    width=10, font=FONT, bg=F["nav"], fg=F["text"],
                                    buttonbackground=F["card2"], relief="flat")
            else:
                widget = tk.Entry(row, textvariable=variable, font=FONT,
                                  bg=F["nav"], fg=F["text"], insertbackground=F["text"],
                                  relief="flat")
            widget.pack(side="left", fill="x", expand=True, padx=(0, 6))
            if browse:
                tk.Button(row, text="…", font=FONT_BTN, bg=F["akzent2"], fg=F["btn_text"],
                          relief="flat", command=lambda v=variable: self._automation_browse(v)
                          ).pack(side="right")

        add_option_row("Intervall (Sek.):", self.automation_interval_var, spin=True)
        add_option_row("Profil (optional):", self.automation_profile_var)
        add_option_row("Config-Datei:", self.automation_config_var, browse=True)
        add_option_row("Ignore-Datei:", self.automation_ignore_var, browse=True)

        controls = tk.Frame(self.frame_automation, bg=F["card"])
        controls.pack(fill="x", pady=4)
        self._reg(controls, "card")

        for text, command in [
            ("▶  Start", lambda: self._automation_action("automation-start")),
            ("⏸  Pause", lambda: self._automation_action("automation-pause")),
            ("▶  Fortsetzen", lambda: self._automation_action("automation-resume")),
            ("■  Stop", lambda: self._automation_action("automation-stop")),
            ("↻  Status", lambda: self._automation_status()),
        ]:
            tk.Button(controls, text=text, font=FONT_BTN, bg=F["akzent2"],
                      fg=F["btn_text"], relief="flat", cursor="hand2",
                      padx=10, pady=10, command=command).pack(side="left", padx=(0, 6))

        self.automation_hint = tk.Label(
            self.frame_automation,
            text=("Windows prüft zweimal auf unveränderte Größe und Zeit. Die Überwachung läuft auch nach dem Schließen bis zum Abmelden."
                  if os.name == "nt" else "Intervall von 1 bis 86400 Sekunden. Profil und Konfigurationsdateien sind optional."),
            wraplength=540, justify="left",
            font=FONT_KLEIN, bg=F["card"], fg=F["text_dim"], anchor="w")
        self.automation_hint.pack(fill="x", pady=(10, 0))

    def _automation_browse(self, variable):
        path = filedialog.askopenfilename(title="Datei für Automation auswählen")
        if path:
            variable.set(path)

    def _automation_status(self):
        if not self.ordner_pfad.get() or not os.path.isdir(self.ordner_pfad.get()):
            hint = "Bitte zuerst unter Sortieren einen Ordner auswählen."
            self.automation_status_lbl.configure(text=hint)
            if os.name == "nt":
                self.cron_status.configure(text=hint)
            return
        self._api_aktion(["automation-status", self.ordner_pfad.get()], "AUTOMATION STATUS")

    def _automation_action(self, action, daily=None):
        if not self.ordner_pfad.get() or not os.path.isdir(self.ordner_pfad.get()):
            messagebox.showwarning("Kein Ordner", "Bitte zuerst einen Ordner auswählen.")
            return
        if action == "automation-start":
            try:
                interval = 10 if daily else int(self.automation_interval_var.get())
                if interval < 1 or interval > 86400:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Ungültiges Intervall", "Das Intervall muss zwischen 1 und 86400 Sekunden liegen.")
                return
            args = [action, self.ordner_pfad.get(), "--interval", str(interval)]
            if daily:
                args.extend(["--daily", daily])
            if os.name == "nt":
                operation = "kopiert" if self.kopieren_var.get() else "verschoben"
                when = f"Täglich um {daily} Uhr" if daily else "Bei neuen oder geänderten Dateien"
                if not messagebox.askyesno("Automation starten",
                        f"{when} werden Dateien automatisch {operation}.\n\n{args[1]}\n\n"
                        "Die Automation läuft auch bei geschlossenem Fenster bis zur Abmeldung. Fortfahren?"):
                    return
            if self.unterordner_var.get(): args.append("--recursive")
            if self.kopieren_var.get(): args.append("--copy")
            if self.notify_var.get(): args.append("--notify")
            if self.automation_profile_var.get().strip():
                args.extend(["--profile", self.automation_profile_var.get().strip()])
            if self.automation_config_var.get().strip():
                args.extend(["--config", self.automation_config_var.get().strip()])
            if self.automation_ignore_var.get().strip():
                args.extend(["--ignore", self.automation_ignore_var.get().strip()])
            self._api_aktion(args, "AUTOMATION START")
        else:
            self._api_aktion([action, self.ordner_pfad.get()], f"AUTOMATION {action.split('-')[-1].upper()}")

    # ------------------------------------------
    #  TAB: CRONJOB (Geplante Sortierung)
    # ------------------------------------------
    def _baue_tab_cronjob(self):
        F = self._F
        self.frame_cronjob = tk.Frame(self.tab_inhalt, bg=F["card"])
        self._reg(self.frame_cronjob, "card")

        tk.Label(self.frame_cronjob, text="⏰  Geplante Sortierung",
                 font=FONT_TITEL, bg=F["card"], fg=F["text"], pady=16).pack()
        tk.Label(self.frame_cronjob,
                 text="Dateien im gewählten Ordner täglich zur gleichen Uhrzeit sortieren.",
                 font=FONT, bg=F["card"], fg=F["text_dim"]).pack(pady=(0,20))

        # Uhrzeit-Auswahl
        uhrzeit_rahmen = tk.Frame(self.frame_cronjob, bg=F["card2"],
                                   highlightbackground=F["border"],
                                   highlightthickness=1)
        uhrzeit_rahmen.pack(fill="x", padx=40, pady=(0,16))
        self._reg(uhrzeit_rahmen, "card2")

        zeile1 = tk.Frame(uhrzeit_rahmen, bg=F["card2"], pady=20, padx=24)
        zeile1.pack(fill="x")
        self._reg(zeile1, "card2")
        tk.Label(zeile1, text="🕐  Uhrzeit:", font=FONT_BOLD,
                 bg=F["card2"], fg=F["text"], width=14, anchor="w").pack(side="left")

        self.cron_stunde = tk.StringVar(value="20")
        self.cron_minute = tk.StringVar(value="00")

        self.stunden_spin = tk.Spinbox(zeile1, from_=0, to=23,
                                   textvariable=self.cron_stunde,
                                   format="%02.0f", width=4, font=FONT_BOLD,
                                   bg=F["nav"], fg=F["text"], relief="flat",
                                   buttonbackground=F["nav"],
                                   insertbackground=F["text"])
        self.stunden_spin.pack(side="left", padx=(0,4))
        tk.Label(zeile1, text=":", font=FONT_BOLD,
                 bg=F["card2"], fg=F["text"]).pack(side="left")
        self.minuten_spin = tk.Spinbox(zeile1, from_=0, to=59,
                                   textvariable=self.cron_minute,
                                   format="%02.0f", width=4, font=FONT_BOLD,
                                   bg=F["nav"], fg=F["text"], relief="flat",
                                   buttonbackground=F["nav"],
                                   insertbackground=F["text"])
        self.minuten_spin.pack(side="left", padx=(4,12))
        tk.Label(zeile1, text="Uhr  (täglich)", font=FONT,
                 bg=F["card2"], fg=F["text_dim"]).pack(side="left")

        zeile2 = tk.Frame(uhrzeit_rahmen, bg=F["card2"], pady=8, padx=24)
        zeile2.pack(fill="x")
        self._reg(zeile2, "card2")
        tk.Label(zeile2, text="📁  Ordner:", font=FONT_BOLD,
                 bg=F["card2"], fg=F["text"], width=14, anchor="w").pack(side="left")
        tk.Label(zeile2, textvariable=self.ordner_pfad, anchor="w", justify="left", wraplength=320,
                 font=FONT, bg=F["card2"], fg=F["text_dim"]).pack(side="left", fill="x", expand=True)

        # Buttons
        cron_btns = tk.Frame(self.frame_cronjob, bg=F["card"])
        cron_btns.pack(fill="x", padx=40, pady=(0,16))
        self._reg(cron_btns, "card")

        tk.Button(cron_btns, text="Zeitplan starten",
                  font=FONT_BTN, bg=F["gruen"], fg=F["btn_text"],
                  activebackground="#1e8449", activeforeground=F["btn_text"],
                  relief="flat", cursor="hand2", pady=9,
                  command=self._cronjob_einrichten).pack(side="left", fill="x", expand=True, padx=(0,8))

        tk.Button(cron_btns, text="Status" if os.name == "nt" else "Alle anzeigen",
                  font=FONT_BTN, bg=F["akzent2"], fg=F["btn_text"],
                  activebackground="#1a4a8a", activeforeground=F["btn_text"],
                  relief="flat", cursor="hand2", pady=9,
                  command=self._cronjob_liste).pack(side="left", fill="x", expand=True, padx=(0,8))

        tk.Button(cron_btns, text="Beenden" if os.name == "nt" else "Alle entfernen",
                  font=FONT_BTN, bg=F["rot"], fg=F["btn_text"],
                  activebackground="#075e57", activeforeground=F["btn_text"],
                  relief="flat", cursor="hand2", pady=9,
                  command=self._cronjob_entfernen).pack(side="left", fill="x", expand=True)

        # Status-Feld
        self.cron_status = tk.Label(
            self.frame_cronjob, text="",
            font=FONT, bg=F["card"], fg=F["text_dim"],
            wraplength=600, justify="left", pady=10)
        self.cron_status.pack(fill="x", padx=40)
        self._reg(self.cron_status, "card")

        # Info-Box
        info = tk.Frame(self.frame_cronjob, bg=F["card2"],
                         highlightbackground=F["border"],
                         highlightthickness=1)
        info.pack(fill="x", padx=40, pady=(8,0))
        self._reg(info, "card2")
        tk.Label(info, text="ℹ️  Hinweise",
                 font=FONT_BOLD, bg=F["card2"], fg=F["akzent"],
                 anchor="w", padx=16, pady=8).pack(fill="x")
        hinweise = (
            "• Pro Ordner ist eine Automation möglich.\n"
            "• Windows führt den Zeitplan während der aktuellen Anmeldung aus.\n"
            "• Wähle den Ordner unter Sortieren. Das Fenster darf geschlossen sein."
            if os.name == "nt" else
            "• Der Ordner muss vorher im Sortieren-Tab ausgewählt sein.\n"
            "• Bereits eingerichtete Sortierungen bleiben beim Hinzufügen erhalten.\n"
            "• 'Alle entfernen' löscht nur von diesem Tool erstellte Cronjobs."
        )
        tk.Label(info, text=hinweise, font=FONT, bg=F["card2"], wraplength=515,
                 fg=F["text_dim"], anchor="w", justify="left",
                 padx=16, pady=10).pack(fill="x")

    def _cronjob_einrichten(self):
        ordner = self.ordner_pfad.get()
        if not ordner or not os.path.isdir(ordner):
            messagebox.showwarning("Kein Ordner",
                "Bitte zuerst einen Ordner im 'Sortieren'-Tab auswählen.")
            return
        if not self._vorbedingungen_pruefen(): return
        try:
            stunde = int(self.cron_stunde.get())
            minute = int(self.cron_minute.get())
            if not (0 <= stunde <= 23 and 0 <= minute <= 59):
                raise ValueError
        except ValueError:
            messagebox.showerror("Ungültige Zeit", "Bitte gültige Uhrzeit eingeben (00:00–23:59).")
            return
        uhrzeit = f"{stunde:02d}:{minute:02d}"
        if os.name == "nt":
            self._automation_action("automation-start", daily=uhrzeit)
            return
        self._api_aktion(["cronjob", ordner, uhrzeit], "CRONJOB",
                             callback=lambda: self._nach(
                                 self.cron_status.configure,
                                 text=f"✅  Cronjob eingerichtet: täglich um {uhrzeit} Uhr für {ordner}",
                                 fg=self._F["gruen"]))

    def _cronjob_liste(self):
        if os.name == "nt":
            self._automation_status()
            return
        if not self._vorbedingungen_pruefen(): return
        self._api_aktion(["cronjob-list"], "CRONJOB-LISTE")
        self._tab_wechseln("verlauf")

    def _cronjob_entfernen(self):
        if os.name == "nt":
            if messagebox.askyesno("Automation beenden", "Automation für den ausgewählten Ordner beenden?"):
                self._automation_action("automation-stop")
            return
        if not self._vorbedingungen_pruefen(): return
        if not messagebox.askyesno("Cronjobs entfernen",
                                    "Alle geplanten Sortierungen entfernen?"):
            return
        self._api_aktion(["cronjob-remove"], "CRONJOB-REMOVE",
                             callback=lambda: self._nach(
                                 self.cron_status.configure,
                                 text="🗑  Alle geplanten Sortierungen entfernt.",
                                 fg=self._F["gelb"]))

    # ------------------------------------------
    #  STATUSBAR
    # ------------------------------------------
    def _baue_statusbar(self, parent):
        F = self._F
        bar = tk.Frame(parent, bg=F["bg"], pady=8)
        bar.pack(side="bottom", fill="x")
        self._reg(bar, "bg")
        self.status_unten = tk.Label(
            bar, text="Bereit",
            font=FONT_KLEIN, bg=F["bg"], fg=F["text_dim"])
        self.activity = ActivityLine(bar, lambda: self._F)
        self.activity.pack(side="top", fill="x", pady=(0, 4))
        self.status_unten.pack(side="left")
        self._reg(self.status_unten, "bg")
        bash_ok = os.name == "nt" or self.bash_pfad is not None
        engine_name = "Windows · nativ" if os.name == "nt" else "Bash bereit" if bash_ok else "Bash fehlt"
        self._bash_status_lbl = tk.Label(bar, text=engine_name,
                 font=FONT_KLEIN, bg=F["bg"],
                 fg=F["gruen"] if bash_ok else F["rot"], padx=8)
        self._bash_status_lbl.pack(side="right")
        tk.Label(bar, text="F5   Vorschau",
                 font=FONT_KLEIN, bg=F["bg"], fg=F["text_dim"], padx=8).pack(side="right")

    # ------------------------------------------
    #  AKTIONEN
    # ------------------------------------------
    def _ordner_waehlen(self):
        if self.laeuft: return
        try:
            pfad = filedialog.askdirectory(
                title="Ordner wählen",
                initialdir=self.ordner_pfad.get() or str(Path.home()))
            if pfad:
                self._drop_empfangen(pfad)
        except tk.TclError: pass

    def _vorschau_laden(self):
        """Erzeugt die Vorschau ueber dieselbe Engine wie die echte Sortierung.

        Damit bleiben GUI und Bash-Engine bei Kategorien, Config und Sonderfaellen
        synchron. --dry-run veraendert keine Dateien.
        """
        if not self.ordner_pfad.get():
            self._ordner_waehlen(); return
        if self.laeuft: return
        with self._vorschau_lock:
            if self._vorschau_laeuft or self._intelligent_laeuft: return
            self._vorschau_laeuft = True

        pfad = self.ordner_pfad.get()
        if not os.path.isdir(pfad):
            with self._vorschau_lock: self._vorschau_laeuft = False
            messagebox.showerror("Fehler", f"Ordner nicht gefunden:\n{pfad}"); return

        self.status_text.configure(text="🔍  Lade Vorschau...", fg=self._F["gelb"])
        self.vorschau_btn.configure(state="disabled")
        self._tabelle_leeren()
        recursive = self.unterordner_var.get()

        def _t():
            zeilen, fehler = [], None
            try:
                args = ["preview", pfad]
                if recursive:
                    args.append("--recursive")
                payload = dispatch(args)
                for event in payload.get("events", []):
                    if event.get("event") != "preview":
                        continue
                    source = event.get("source", "")
                    destination = event.get("destination", "")
                    name = Path(source).name
                    category = event.get("category", "Sonstiges")
                    if name:
                        zeilen.append((name, category, destination))
                if not payload.get("success", False):
                    fehler = next((e["message"] for e in payload["events"] if e.get("message")), "Vorschau fehlgeschlagen.")
            except Exception as e:
                fehler = f"❌  Vorschau fehlgeschlagen: {e}"

            def _upd():
                with self._vorschau_lock:
                    self._vorschau_laeuft = False
                if self._zerstoert or self.ordner_pfad.get() != pfad:
                    return
                try:
                    self._tabelle_leeren()
                    if fehler:
                        tk.Label(self.tabelle_frame, text=fehler, font=FONT,
                                 bg=self._F["tabelle_z1"], fg=self._F["rot"], pady=20).pack()
                        self.status_text.configure(text=fehler, fg=self._F["rot"])
                    elif not zeilen:
                        tk.Label(self.tabelle_frame, text="Keine sortierbaren Dateien.",
                                 font=FONT, bg=self._F["tabelle_z1"],
                                 fg=self._F["text_dim"], pady=20).pack()
                        self.status_text.configure(text="ℹ️  Keine sortierbaren Dateien.", fg=self._F["text_dim"])
                    else:
                        for i, (d, k, z) in enumerate(zeilen):
                            self._tabelle_zeile(d, k, z, i)
                        self.status_text.configure(
                            text=f"✅  {len(zeilen)} Datei(en) – Vorschau aus Sortier-Engine.", fg=self._F["gruen"])
                    self.vorschau_btn.configure(state="normal")
                except tk.TclError: pass
            self._nach(_upd)
        threading.Thread(target=_t, daemon=True).start()

    def _intelligent_vorschau(self):
        """Zeigt deterministische Klassifizierungsvorschlaege ueber die JSON API."""
        if not self.ordner_pfad.get():
            self._ordner_waehlen()
            return
        if self.laeuft or self._intelligent_laeuft or self._vorschau_laeuft:
            return
        pfad = self.ordner_pfad.get()
        if not os.path.isdir(pfad):
            messagebox.showerror("Fehler", f"Ordner nicht gefunden:\n{pfad}")
            return
        self._intelligent_plan_hash = None
        self._intelligent_laeuft = True
        self.intelligent_btn.configure(state="disabled")
        self.status_text.configure(text="🧠  Analysiere Dateien intelligent...", fg=self._F["gelb"])
        self._tabelle_leeren()
        recursive = self.unterordner_var.get()

        def _t():
            rows, error, plan_hash = [], None, None
            try:
                args = ["intelligent-preview", pfad]
                if recursive:
                    args.append("--recursive")
                payload = dispatch(args)
                for event in payload.get("events", []):
                    if event.get("event") == "intelligent-plan":
                        plan_hash = event.get("plan_hash")
                        continue
                    if event.get("event") != "intelligent":
                        continue
                    source = event.get("source", "")
                    confidence = float(event.get("confidence", 0.0))
                    decision = event.get("decision", "leave")
                    band = event.get("confidence_band", "low")
                    decision_label = {
                        "auto": "🟢 Sicher",
                        "review": "🟡 Prüfen",
                        "leave": "🔴 Nicht automatisch",
                    }.get(decision, f"⚪ {band}")
                    rows.append({
                        "source": source,
                        "name": Path(source).name,
                        "category": event.get("category", "Sonstiges"),
                        "confidence": f"{confidence:.0%}",
                        "decision": decision,
                        "label": decision_label,
                        "reason": event.get("reason", ""),
                        "signal": event.get("signal", ""),
                        "selected": decision == "auto",
                    })
                if not payload.get("success", False):
                    error = next((e.get("message", "Intelligent Preview fehlgeschlagen.")
                                  for e in payload.get("events", [])
                                  if e.get("event") == "error"),
                                 "Intelligent Preview fehlgeschlagen.")
            except Exception as exc:
                error = f"❌ Intelligent Preview fehlgeschlagen: {exc}"

            def _upd():
                self._intelligent_laeuft = False
                if self._zerstoert or self.ordner_pfad.get() != pfad:
                    return
                try:
                    self._tabelle_leeren()
                    if error:
                        tk.Label(self.tabelle_frame, text=error, font=FONT,
                                 bg=self._F["tabelle_z1"], fg=self._F["rot"], pady=20).pack()
                        self.status_text.configure(text=error, fg=self._F["rot"])
                    elif not rows:
                        tk.Label(self.tabelle_frame, text="Keine analysierbaren Dateien.",
                                 font=FONT, bg=self._F["tabelle_z1"],
                                 fg=self._F["text_dim"], pady=20).pack()
                        self.status_text.configure(text="ℹ️  Keine analysierbaren Dateien.", fg=self._F["text_dim"])
                    else:
                        self._preview_header(True)
                        self._intelligent_rows = rows
                        self._intelligent_plan_hash = plan_hash
                        if any(row["decision"] != "leave" for row in rows):
                            self.intelligent_sort_btn.configure(state="normal")
                        for i, row in enumerate(rows):
                            self._intelligent_zeile(row, i)
                        auto_count = sum(1 for r in rows if r["decision"] == "auto")
                        review_count = sum(1 for r in rows if r["decision"] == "review")
                        leave_count = sum(1 for r in rows if r["decision"] == "leave")
                        self.status_text.configure(
                            text=f"🧠  {len(rows)} analysiert – 🟢 {auto_count} vorgewählt · 🟡 {review_count} optional · 🔴 {leave_count} gesperrt.",
                            fg=self._F["gruen"])
                    self.intelligent_btn.configure(state="normal")
                except tk.TclError:
                    pass
            self._nach(_upd)

        threading.Thread(target=_t, daemon=True).start()

    def _intelligent_sortieren(self):
        """Führt nach expliziter Bestätigung nur sichere Intelligent-Proposals aus."""
        pfad = self.ordner_pfad.get()
        if not pfad:
            self._ordner_waehlen()
            return
        if self.laeuft or self._intelligent_laeuft or self._vorschau_laeuft:
            return
        if not os.path.isdir(pfad):
            messagebox.showerror("Fehler", f"Ordner nicht gefunden:\n{pfad}")
            return
        if not self._intelligent_plan_hash:
            messagebox.showwarning("Analyse fehlt", "Bitte zuerst die Analyse aktualisieren.")
            return
        selected = [row["source"] for row in self._intelligent_rows if row.get("selected")]
        if not selected:
            messagebox.showinfo("Keine Auswahl", "Bitte mindestens einen 🟢 oder 🟡 Vorschlag auswählen.")
            return
        review_selected = any(row["selected"] and row["decision"] == "review" for row in self._intelligent_rows)
        review_text = " 🟡 Prüfvorschläge sind ebenfalls ausgewählt." if review_selected else ""
        action = "kopiert" if self.kopieren_var.get() else "verschoben"
        if not messagebox.askyesno(
                "Intelligent sortieren",
                f"{len(selected)} Datei(en) werden {action}.{review_text}\n\n"
                "Die Vorschläge werden vor der Ausführung erneut validiert.\n"
                "Möchtest du die Auswahl ausdrücklich bestätigen?"):
            return
        args = ["intelligent-sort", pfad, "--confirm", "--plan-hash", self._intelligent_plan_hash]
        if self.kopieren_var.get():
            args.append("--copy")
        if self.bericht_var.get():
            args.append("--report")
        if self.notify_var.get():
            args.append("--notify")
        if self.unterordner_var.get():
            args.append("--recursive")
        if review_selected:
            args.append("--include-review")
        for source in selected:
            args.extend(["--select", source])
        self._api_aktion(args, "INTELLIGENT SORTIEREN", callback=self._intelligent_vorschau)

    def _learning_rule_uebernehmen(self, row):
        """Übernimmt eine bestätigte Korrektur als explizite lokale Lernregel."""
        pfad = self.ordner_pfad.get()
        if not pfad:
            return
        signal = row.get("signal", "")
        if signal == "extension":
            source = "extension"
            pattern = Path(row["name"]).suffix.lower().lstrip(".")
        elif signal == "mime":
            source = "mime"
            match = re.search(r"MIME type ([^ ]+)", row.get("reason", ""))
            pattern = match.group(1) if match else ""
        else:
            source = "filename_token"
            tokens = re.findall(r"[A-Za-z0-9]+", Path(row["name"]).stem.lower())
            pattern = tokens[0] if tokens else ""
        if not pattern:
            messagebox.showerror("Lernregel", "Für diese Klassifizierung konnte kein eindeutiges Muster ermittelt werden.")
            return
        category = simpledialog.askstring(
            "Lernregel übernehmen",
            f"Welche Kategorie soll künftig für {source} '{pattern}' verwendet werden?",
            initialvalue=row.get("category", "Sonstiges"))
        if not category:
            return
        category = category.strip()
        if not category:
            return
        args = [
            "intelligent-rule-add", pfad,
            "--source", source, "--pattern", pattern, "--category", category,
        ]
        try:
            payload = dispatch(args)
            if not payload.get("success"):
                msg = "; ".join(e.get("message", "Lernregel fehlgeschlagen.") for e in payload.get("events", []))
                messagebox.showerror("Lernregel", msg)
                return
            messagebox.showinfo(
                "Lernregel gespeichert",
                f"Regel gespeichert: {source} '{pattern}' → {category}\n\n"
                "Die Regel wird bei künftigen Intelligent-Previews zuerst angewendet.")
            self._intelligent_vorschau()
        except Exception as exc:
            messagebox.showerror("Lernregel", f"Lernregel fehlgeschlagen: {exc}")

    def _intelligent_zeile(self, row, i):
        F = self._F
        try:
            bg = F["tabelle_z1"] if i % 2 == 0 else F["tabelle_z2"]
            zeile = tk.Frame(self.tabelle_frame, bg=bg)
            zeile.pack(fill="x")
            decision = row["decision"]
            var = tk.BooleanVar(value=row["selected"])
            row["var"] = var
            if decision == "leave":
                cb = tk.Checkbutton(zeile, text="", variable=var, state="disabled",
                                    bg=bg, fg=F["text"], selectcolor=F["card2"])
            else:
                cb = tk.Checkbutton(
                    zeile, text="", variable=var,
                    command=lambda r=row: r.__setitem__("selected", bool(r["var"].get())),
                    bg=bg, fg=F["text"], selectcolor=F["card2"],
                    activebackground=bg, activeforeground=F["text"], width=2)
            for col, weight in enumerate((36, 23, 41)):
                zeile.columnconfigure(col, weight=weight, uniform="files")
            cb.configure(text=row["name"], font=FONT, anchor="w", justify="left", width=1)
            cb.grid(row=0, column=0, sticky="ew", padx=6, pady=6)
            category = tk.Label(zeile, text=row["category"], bg=bg, fg=F["text"],
                                font=FONT, width=1, anchor="w", justify="left")
            category.grid(row=0, column=1, sticky="ew", padx=10)
            detail = tk.Label(zeile, text=f'{row["confidence"]} · {row["label"]}', bg=bg,
                              fg=F["text"], font=FONT_TAB, width=1, anchor="w")
            detail.grid(row=0, column=2, sticky="ew", padx=10)
            reason = tk.Label(zeile, text=row["reason"], bg=bg, fg=F["text_dim"],
                              font=FONT_KLEIN, width=1, anchor="w", justify="left")
            reason.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 8))
            for cell in (cb, category, detail, reason):
                cell.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(40, e.width - 30)))
                cell.bind("<MouseWheel>", self._wheel)
            if decision != "leave":
                tk.Button(zeile, text="Als Regel übernehmen", font=FONT_KLEIN,
                          bg=F["akzent2"], fg=F["btn_text"], relief="flat",
                          command=lambda r=row: self._learning_rule_uebernehmen(r)
                          ).grid(row=1, column=2, sticky="w", padx=10, pady=(0, 8))

        except tk.TclError:
            pass

    def _sortieren_starten(self):
        if not self.ordner_pfad.get():
            self._ordner_waehlen(); return
        if self.laeuft or self._vorschau_laeuft or self._intelligent_laeuft: return
        if not self._vorbedingungen_pruefen(): return
        pfad = self.ordner_pfad.get()
        if not os.path.isdir(pfad):
            messagebox.showerror("Fehler", f"Ordner nicht gefunden:\n{pfad}"); return
        if not messagebox.askyesno("Sortieren starten",
                                    f"Dateien sortieren in:\n\n{pfad}"): return

        args = ["sort", pfad]
        if self.kopieren_var.get():    args.append("--copy")
        if self.unterordner_var.get(): args.append("--recursive")
        if self.notify_var.get():      args.append("--notify")
        if self.bericht_var.get():     args.append("--report")
        self._api_aktion(args, "SORTIERUNG", callback=self._vorschau_laden)

    def _abbrechen(self):
        if self.laeuft and self._abbruch_pfad:
            try:
                self._abbruch_pfad.touch()
                self.start_btn.configure(text="Stoppe …", state="disabled")
                self.status_unten.configure(text="Abbruch nach der aktuellen Datei …")
            except OSError as exc:
                messagebox.showerror("Abbruch fehlgeschlagen", str(exc))

    def _reset(self):
        if self.laeuft or self._vorschau_laeuft or self._intelligent_laeuft: return
        try:
            self.ordner_pfad.set("")
            self.drop_label.configure(
                text="Ordner hier ablegen oder auswählen", fg=self._F["text_dim"])
            self.drop_zone.configure(
                highlightbackground=self._F["drop_border"], bg=self._F["drop"])
            self.drop_label.configure(bg=self._F["drop"])
            self._tabelle_reset_leer()
            self.status_text.configure(
                text="Wähle einen Ordner aus, um zu beginnen.", fg=self._F["gruen"])
            self.kopieren_var.set(False)
            self.unterordner_var.set(False)
            self.notify_var.set(False)
            self.bericht_var.set(False)
        except tk.TclError: pass

    def _undo(self):
        if not self.ordner_pfad.get() or not os.path.isdir(self.ordner_pfad.get()):
            messagebox.showwarning("Kein Ordner", "Bitte zuerst Ordner auswählen."); return
        if self.laeuft: return
        if not self._vorbedingungen_pruefen(): return
        if messagebox.askyesno("Rückgängig", "Letzte Sortierung rückgängig machen?"):
            self._api_aktion(["undo", self.ordner_pfad.get()], "UNDO", callback=self._vorschau_laden)

    def _zeige_log(self):
        if not self.ordner_pfad.get() or not os.path.isdir(self.ordner_pfad.get()):
            messagebox.showwarning("Kein Ordner", "Bitte zuerst Ordner auswählen."); return
        if self.laeuft: return
        if not self._vorbedingungen_pruefen(): return
        self._api_aktion(["log", self.ordner_pfad.get()], "LOG")

    def _api_aktion(self, args, label, callback=None):
        if self.laeuft: return
        temp = None
        if args[0] in {"sort", "intelligent-sort"}:
            try:
                temp = TemporaryDirectory(prefix=".sortieren-")
            except OSError as exc:
                messagebox.showerror("Temporärer Ordner fehlt", str(exc))
                return
            self._abbruch_pfad = Path(temp.name) / "stop"
        self.laeuft = True
        self._buttons_sperren(True)
        self.activity.start()
        self.status_unten.configure(text=f"{label} läuft …")
        self._nach(self._verlauf_schreiben, f"\n── {label} (JSON API) ──\n", "header")

        def _t():
            returncode = -1
            payload = None
            try:
                started = time.monotonic()
                last = 0

                def progress(done, total):
                    nonlocal last
                    now = time.monotonic()
                    if done == total or now - last >= .10:
                        self._nach(self._fortschritt, done, total, now - started)
                        last = now

                payload = dispatch(args, progress=progress, stop=self._abbruch_pfad)
                returncode = payload["exit_code"]
                for event in payload.get("events", []):
                    event_type = event.get("event", "event")
                    source = event.get("source", "")
                    destination = event.get("destination", "")
                    message = event.get("message", "")
                    if destination and source:
                        if event_type == "undo":
                            source, destination = destination, source
                        line = f"{source} → {destination}"
                        if message:
                            line += f" · {message}"
                    elif message:
                        line = message
                    else:
                        line = event_type
                    status = event.get("status", "")
                    tag = ("rot" if status in {"error", "conflict"} or event_type == "error"
                           else "gruen" if status in {"ok", "success"} else None)
                    self._nach(self._verlauf_schreiben, f"  {line}\n", tag)
                    if event_type == "automation" and hasattr(self, "automation_status_lbl"):
                        status_value = event.get("status", "unknown")
                        state_text = {"running": "Aktiv", "paused": "Pausiert", "stopped": "Beendet",
                                      "error": "Fehler"}.get(status_value, status_value)
                        if message:
                            state_text += " · " + message
                        if "processed" in event:
                            state_text += f" · {event['processed']} verarbeitet"
                        self._nach(self.automation_status_lbl.configure, text=state_text)
                        if os.name == "nt":
                            self._nach(self.cron_status.configure, text=state_text)
                if not payload.get("success", False) and payload.get("exit_code") != 130:
                    error = next((e["message"] for e in payload.get("events", [])
                                  if e.get("message") and e.get("status") not in {"ok", "success"}), "API-Fehler")
                    self._nach(self._verlauf_schreiben, f"❌ {error}\n", "rot")
            except Exception as e:
                self._nach(self._verlauf_schreiben, f"❌ API-Fehler: {e}\n", "rot")
            finally:
                def finish():
                    self._abbruch_pfad = None
                    if temp is not None:
                        temp.cleanup()
                    self.laeuft = False
                    self.activity.stop()
                    self._buttons_sperren(False)
                    ok = bool(returncode == 0 and payload and payload.get("success"))
                    cancelled = (payload or {}).get("exit_code") == 130
                    result = "abgebrochen" if cancelled else "abgeschlossen" if ok else "fehlgeschlagen"
                    counts = {}
                    for event in (payload or {}).get("events", []):
                        if event.get("event") == "move" and event.get("status") == "ok":
                            category = event.get("category") or "Sonstiges"
                            counts[category] = counts.get(category, 0) + 1
                    detail = ""
                    if args[0] in {"sort", "intelligent-sort"}:
                        self._zeige_statistiken(counts)
                        detail = f" · {sum(counts.values())} Datei(en) verarbeitet"
                    if not ok and not cancelled:
                        detail = " · Details im Verlauf"
                    self.status_unten.configure(text=f"{label} {result}{detail}")
                    tag = "gelb" if cancelled else "gruen" if ok else "rot"
                    self._verlauf_schreiben(f"{label} {result}{detail}\n", tag)
                    if self._schliessen is True:
                        self._beenden()
                    elif (ok or cancelled) and callback:
                        callback()
                self._nach(finish)

        threading.Thread(target=_t, daemon=True).start()

    def _vorbedingungen_pruefen(self):
        if os.name == "nt":
            return True
        if not self.bash_pfad:
            messagebox.showerror("Bash nicht gefunden",
                "Git Bash nicht gefunden!\nhttps://git-scm.com/download/win"); return False
        if not os.path.exists(self.script_pfad):
            messagebox.showerror("Script nicht gefunden",
                f"datei_sortieren.sh fehlt!\n{self.script_pfad}"); return False
        return True

    def _beenden(self):
        if self.laeuft:
            if self._abbruch_pfad:
                if messagebox.askyesno("Beenden", "Nach der aktuellen Datei abbrechen und das Fenster schließen?"):
                    self._schliessen = True
                    self._abbrechen()
            else:
                messagebox.showinfo("Aktion läuft", "Bitte warte, bis die laufende Aktion abgeschlossen ist.")
            return
        self._zerstoert = True
        self.root.destroy()


# ============================================
#  START
# ============================================
if __name__ == "__main__":
    if sys.argv[1:2] == ["--watch-worker"]:
        from windows_watch import worker
        sys.exit(worker(*sys.argv[2:]))
    if sys.argv[1:] == ["--self-test"]:
        try:
            from smoke import verify_installation
            verify_installation(DateiSortiererApp)
        except Exception:
            import tempfile
            import traceback
            with tempfile.NamedTemporaryFile(mode="w", prefix="sortierer-test-", suffix=".log",
                                             encoding="utf-8", delete=False) as log:
                traceback.print_exc(file=log)
            if sys.stderr:
                traceback.print_exc()
            sys.exit(1)
        sys.exit(0)
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except (ImportError, RuntimeError, tk.TclError):
        root = tk.Tk()

    try: root.iconbitmap("icon.ico")
    except Exception: pass

    app = DateiSortiererApp(root)
    root.after(1600, app._check_update)
    root.mainloop()
