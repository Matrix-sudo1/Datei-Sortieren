"""History selection, progress and optional release notifications for Tk."""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import messagebox
import webbrowser

from appinfo import VERSION, FROZEN
from api import dispatch
import updates


def progress_text(done, total, elapsed):
    percent = int(done * 100 / total) if total else 100
    label = f"{percent} %  ·  {done} von {total} Dateien"
    if 0 < done < total and elapsed >= .2:
        seconds = max(1, round(elapsed * (total - done) / done))
        minutes, seconds = divmod(seconds, 60)
        label += f"  ·  noch ca. {minutes}:{seconds:02d} min"
    return label


class DesktopFeatures:
    def _fortschritt(self, done, total, elapsed):
        if self.laeuft:
            self.activity.set_fraction(done / total if total else 1)
            self.status_unten.configure(text=progress_text(done, total, elapsed))

    def _verlauf_auswahl(self):
        folder = self.ordner_pfad.get()
        if self.laeuft:
            return
        if not folder:
            messagebox.showinfo("Verlauf", "Wähle zuerst unter Sortieren einen Ordner aus.")
            return
        data = dispatch(["history", folder])
        if not data["success"]:
            messagebox.showerror("Verlauf", data["events"][0]["message"])
            return
        items = data["events"]
        if not items:
            messagebox.showinfo("Verlauf", "Für diesen Ordner sind keine Verschiebungen gespeichert.")
            return
        colors = self._F
        win = tk.Toplevel(self.root, bg=colors["card"], padx=22, pady=20)
        win.title("Sortierverlauf")
        win.transient(self.root)
        win.grab_set()
        win.bind("<Escape>", lambda event: win.destroy())
        tk.Label(win, text="Bis zu welchem Lauf zurückgehen?", font=("Segoe UI", 15, "bold"),
                 bg=colors["card"], fg=colors["text"]).pack(anchor="w")
        tk.Label(win, text=folder, wraplength=560, justify="left", bg=colors["card"],
                 fg=colors["text_dim"]).pack(anchor="w", pady=(5, 14))
        box = tk.Listbox(win, height=min(len(items), 11), width=72, font=("Segoe UI", 11),
                         activestyle="none", bg=colors["nav"], fg=colors["text"], bd=0,
                         selectbackground=colors["akzent"], selectforeground="white",
                         highlightthickness=0, exportselection=False)
        box.pack(fill="both", expand=True)
        for index, row in enumerate(items, 1):
            note = " · offen" if row["pending"] else ""
            names = ", ".join(row["sample"]).replace("\n", " ")[:36]
            box.insert("end", f"  {index}.   {row['date']}   ·   {row['count']} Datei(en){note}    {names}")
        info = tk.Label(win, bg=colors["card"], fg=colors["text"], font=("Segoe UI", 10))
        info.pack(anchor="w", pady=12)

        def refresh(event=None):
            if box.curselection():
                count = box.curselection()[0] + 1
                files = sum(row["count"] for row in items[:count])
                info.configure(text=f"Auswahl inklusive neuerer Läufe · {count} Läufe · {files} Verschiebungen")

        def confirm():
            if not box.curselection():
                return
            index = box.curselection()[0]
            if messagebox.askyesno("Wiederherstellen", info.cget("text") +
                                   "\n\nVorhandene Dateien bleiben erhalten. Bei einem Konflikt "
                                   "stoppt die Wiederherstellung vor dem nächsten Lauf.\n\nFortfahren?", parent=win):
                win.destroy()
                self._api_aktion(["undo", folder, "--through", items[index]["id"]],
                                 "WIEDERHERSTELLUNG", callback=self._vorschau_laden)

        box.bind("<<ListboxSelect>>", refresh)
        box.selection_set(0)
        box.focus_set()
        refresh()
        tk.Button(win, text="Wiederherstellen", command=confirm, bg=colors["akzent"],
                  fg="white", padx=12, pady=7, relief="flat").pack(side="right")
        tk.Button(win, text="Schließen", command=win.destroy, padx=12, pady=7,
                  relief="flat").pack(side="right", padx=10)

    def _updates_dialog(self):
        win = tk.Toplevel(self.root, padx=22, pady=20)
        win.title("Updates")
        win.transient(self.root)
        tk.Label(win, text=f"Datei-Sortierer {VERSION}", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        value = tk.BooleanVar(win, updates.preferences().get("automatic", True))

        def save():
            try:
                updates.set_automatic(value.get())
            except OSError as exc:
                messagebox.showerror("Updates", str(exc), parent=win)

        tk.Checkbutton(win, text="Beim Start täglich nach Updates auf GitHub suchen",
                       variable=value, command=save).pack(anchor="w", pady=12)
        tk.Label(win, text="Downloads und Installation starten erst nach deiner Bestätigung.").pack()
        tk.Button(win, text="Jetzt prüfen", command=lambda: (win.destroy(), self._check_update(True)),
                  padx=12, pady=6).pack(anchor="e", pady=(14, 0))

    def _check_update(self, manual=False):
        if getattr(self, "_checking", False):
            return
        self._checking = True

        def check():
            try:
                release = updates.check(manual)
                self._nach(self._update_result, manual, release, None)
            except Exception as exc:
                self._nach(self._update_result, manual, None, str(exc))

        threading.Thread(target=check, daemon=True).start()

    def _update_result(self, manual, release, error):
        self._checking = False
        if error:
            if manual:
                messagebox.showwarning("GitHub nicht erreichbar", error)
        elif not release:
            if manual:
                messagebox.showinfo("Updates", "Es ist keine neuere stabile Version verfügbar.")
        elif not FROZEN or "digest" not in release:
            if messagebox.askyesno("Update verfügbar", f"{release['tag']} ist verfügbar. Auf GitHub öffnen?"):
                webbrowser.open(release["page"])
        elif messagebox.askyesno("Update verfügbar",
                                 f"Version {release['tag']} von GitHub herunterladen und prüfen?"):
            def fetch():
                try:
                    path = updates.download(release)
                    self._nach(self._install_update, path)
                except Exception as exc:
                    self._nach(messagebox.showerror, "Update fehlgeschlagen", str(exc))
            threading.Thread(target=fetch, daemon=True).start()

    def _install_update(self, path):
        if self.laeuft:
            messagebox.showinfo("Update bereit", f"Nach dem aktuellen Vorgang öffnen\n{path}")
        elif messagebox.askyesno("Update geprüft",
                                 "Setup starten und diese Version schließen? Beende vorher laufende Automationen."):
            try:
                os.startfile(str(path))
                self._beenden()
            except OSError as exc:
                messagebox.showerror("Update", str(exc))
