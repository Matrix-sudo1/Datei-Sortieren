# 📦 Datei-Sortierer installieren

Die Anleitung gilt für den Quellcode. Du benötigst Python ab 3.9 mit Tkinter und Bash ab 4.4. Unter Windows ist Git Bash in Git for Windows enthalten.

## 1. Version auswählen

Den Stand des Hauptzweigs findest du auf der [Projektseite](https://github.com/Matrix-sudo1/Datei-Sortieren). Unter [Releases](https://github.com/Matrix-sudo1/Datei-Sortieren/releases) findest du separat veröffentlichte Versionen, die älter sein können.

## 2. ZIP-Datei herunterladen

Lade [main als ZIP-Datei](https://github.com/Matrix-sudo1/Datei-Sortieren/archive/refs/heads/main.zip) herunter. Die Datei liegt normalerweise im Ordner **Downloads**.


---

## 📂 3. ZIP-Datei entpacken

1. Öffne den Downloads-Ordner.
2. Rechtsklick auf die ZIP-Datei.
3. **Alle extrahieren…** auswählen.
4. Einen gut erreichbaren Ordner auswählen, z. B. den Desktop.

Danach befindet sich der Projektordner auf deinem Rechner.

---

## 🪟 4. Windows vorbereiten

Für die Windows-Nutzung werden benötigt:

### Python 3

Python herunterladen:

**https://www.python.org/downloads/**

Bei der Windows-Installation unbedingt:

**☑ Add Python to PATH**

aktivieren.

### Git Bash

Git for Windows herunterladen:

**https://git-scm.com/download/win**

Git Bash wird benötigt, weil die eigentliche Sortierengine ein **Bash-Skript** ist.

---

## 💻 5. Git Bash im Projektordner öffnen

Öffne den entpackten Ordner mit der Datei `gui.py`. Klicke mit der rechten Maustaste in den Ordner und wähle **Git Bash Here**. Bei manchen Windows-Versionen steht dieser Eintrag unter **Weitere Optionen anzeigen**.

---

## 🔎 6. Python überprüfen

Im Terminal:

~~~~bash
python --version
~~~~

Es sollte eine Python-3-Version angezeigt werden, zum Beispiel:

~~~~text
Python 3.12.x
~~~~

Falls **python** nicht gefunden wird, prüfe alternativ:

~~~~bash
python3 --version
~~~~

---

## 🧩 7. Abhängigkeiten

Für den normalen Betrieb genügen die Python-Standardbibliothek und Bash.

Die GUI verwendet Tkinter, das bei einer normalen Windows-Python-Installation üblicherweise enthalten ist.

**Optional:** tkinterdnd2 kann für natives Drag & Drop installiert werden:

~~~~bash
python -m pip install tkinterdnd2
~~~~

Wenn du Drag & Drop nicht benötigst, kannst du diesen Schritt überspringen.

---

## ▶️ 8. GUI starten

Im Projektordner:

~~~~bash
python gui.py
~~~~

Falls dein System **python3** verwendet:

~~~~bash
python3 gui.py
~~~~

Jetzt sollte sich die grafische Oberfläche des **Datei-Sortierers** öffnen.

---

## 📁 9. Ersten Ordner auswählen

In der GUI:

1. Zielordner auswählen.
2. Vorschau/Analyse starten.
3. Ergebnisse kontrollieren.
4. Beim intelligenten Sortieren die vorgeschlagenen Aktionen prüfen.
5. Erst danach die Sortierung bestätigen.

### 🛡️ Wichtig

Der Datei-Sortierer besitzt ein **Confirmation Gate**.

Die intelligente Sortierung soll nicht einfach blind Dateien verschieben. Vorschläge werden zunächst bewertet und angezeigt. Dadurch kannst du die Entscheidung vor der tatsächlichen Dateioperation kontrollieren.

---

## 🧪 10. Erste CLI-Vorschau

Wer lieber über die Kommandozeile arbeitet, kann zunächst einen sicheren Dry-Run durchführen:

~~~~bash
bash datei_sortieren.sh ~/Downloads --dry-run
~~~~

Dabei werden keine Dateien tatsächlich verschoben.

Eine normale Sortierung kann anschließend beispielsweise so gestartet werden:

~~~~bash
bash datei_sortieren.sh ~/Downloads
~~~~

---

## 🧠 11. Intelligent Sorting

Für eine intelligente Vorschau:

~~~~bash
python api.py intelligent-preview ~/Downloads
~~~~

Mit Unterordnern:

~~~~bash
python api.py intelligent-preview ~/Downloads --recursive
~~~~

Intelligente Vorschläge enthalten unter anderem:

- Kategorie
- Confidence
- Begründung
- Signalquelle

Die Bash-Sortierengine bleibt die alleinige Instanz für tatsächliche Dateioperationen.

---

## 📊 12. Reports

Intelligente Sortierungen können einen strukturierten Bericht unter:

~~~~text
.datei-sortierer/intelligent-report.json
~~~~

erzeugen.

Dieser Bericht enthält unter anderem:

- Plan-Hash
- Zeitstempel
- Klassifizierungen
- Auswahl
- Ergebnis der Sortierengine

---

## 🧠 13. Lernregeln

Bestätigte Korrekturen können als lokale Lernregeln gespeichert werden.

Die Regeln liegen unter:

~~~~text
.datei-sortierer/learning-rules.json
~~~~

Beispiel:

~~~~bash
python api.py intelligent-rules ~/Downloads
~~~~

---

## 🔐 14. Sicherheit

Vor dem ersten Einsatz kannst du folgende Funktionen mit Testdateien prüfen.

- Dry-Run / Vorschau
- Confirmation Gate
- erneute Validierung vor Dateioperationen
- Symlink-Schutz
- Undo-Journal
- deterministische Klassifizierung
- Plan-Hash für intelligente Sortierung
- gehärtete Automation-PID-Prüfung
- Regressionstests

**Trotzdem gilt:** Bei wichtigen Dateien immer zuerst eine Vorschau durchführen und ein Backup behalten.

---

## ❓ 15. Häufige Probleme

### **python: command not found**

Python ist nicht korrekt installiert oder nicht im PATH.

Prüfen:

~~~~bash
python --version
python3 --version
~~~~

---

### **bash: ./datei_sortieren.sh: Permission denied**

Unter Linux/macOS:

~~~~bash
chmod +x datei_sortieren.sh
~~~~

Danach:

~~~~bash
bash datei_sortieren.sh ~/Downloads --dry-run
~~~~

---

### **GUI startet nicht**

Zuerst Python prüfen:

~~~~bash
python --version
~~~~

Danach:

~~~~bash
python gui.py
~~~~

Unter Linux kann zusätzlich das Tkinter-Systempaket benötigt werden.

---

### **Drag & Drop funktioniert nicht**

Drag & Drop ist optional.

Installiere bei Bedarf:

~~~~bash
python -m pip install tkinterdnd2
~~~~

Die GUI kann auch ohne diese Erweiterung verwendet werden.

---

## 🆘 Hilfe

Wenn ein Problem auftritt, öffne ein GitHub Issue:

**https://github.com/Matrix-sudo1/Datei-Sortieren/issues**

Füge möglichst hinzu:

- Betriebssystem
- Python-Version
- verwendeten Befehl
- vollständige Fehlermeldung
- relevanten Screenshot

---

## ✅ Installation abgeschlossen

Sobald du einen Ordner in der Oberfläche öffnen und die Vorschau laden kannst, ist der **Datei-Sortierer** einsatzbereit.
