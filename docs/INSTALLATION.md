# Datei-Sortierer 9.3.0 installieren

## Windows 10 und 11 (x64)

1. Öffne auf [GitHub Actions](https://github.com/Matrix-sudo1/Datei-Sortieren/actions) den erfolgreichen Testlauf des gewünschten Stands. Melde dich an und lade unter **Artifacts** das Windows-Paket herunter. Die [Release-Seite](https://github.com/Matrix-sudo1/Datei-Sortieren/releases) kann eine ältere Version enthalten.
2. Wähle im Explorer **Alle extrahieren**. Im Paket stehen das Setup, das direkt ausführbare Programm, eine Kurzanleitung und SHA-256-Prüfsummen.
3. **Datei-Sortierer-9.3.0-Setup.exe** installiert für dein Benutzerkonto und legt einen Startmenüeintrag an. **Datei-Sortierer-9.3.0.exe** startet ohne Installation. Die Programme sind unsigniert. Windows kann eine Warnung anzeigen.
4. Öffne zunächst einen Testordner mit **Strg+O**. Prüfe mit **F5** die Vorschau und wähle bei Bedarf **Kopieren**. Beim Verschieben hilft **Verlauf** beim Wiederherstellen. Kopien bleiben bestehen. Sichere wichtige Dateien vorab.

### Automatische Sortierung

Wähle unter **Sortieren** einen Ordner. **Automation** prüft neue und geänderte Dateien zweimal auf unveränderte Größe und Zeit. **Zeitplan** startet einmal täglich zur gewünschten Ortszeit. Ein Zeitplan erfasst auch bestehende Dateien. Im Kopiermodus kann deshalb täglich eine weitere Kopie entstehen. Pro Ordner ist eine Automation möglich.

Du kannst das Fenster schließen. Die Automation läuft bis zur Abmeldung oder bis du sie für denselben Ordner beendest. Nach dem Anmelden musst du sie erneut starten. Verpasste Uhrzeiten werden nicht nachgeholt. Die Überwachung lässt gerade wiederhergestellte Dateien bis zur nächsten Änderung liegen. Der tägliche Zeitplan erfasst sie beim nächsten Termin wieder. Beide Modi überspringen angefangene Downloads mit den Endungen `.crdownload`, `.part`, `.partial` und `.download`. Beende laufende Automationen vor Updates oder der Deinstallation.

### Einstellungen und Updates

Beide Varianten verwenden `%LOCALAPPDATA%\Datei-Sortierer` für die Konfiguration, Update-Einstellungen und Automation. Diese Daten bleiben nach der Deinstallation erhalten. Verschiebe oder lösche die Protokolle im Zielordner nur, wenn du den Verlauf nicht mehr brauchst.

Ein Klick auf die Versionsnummer öffnet die Updates. Die automatische Suche fragt beim Start höchstens einmal täglich das neueste stabile Release bei GitHub ab. Die App sendet keine Dateinamen oder Ordnerinhalte. Download und Installation benötigen jeweils deine Freigabe. Bei der portablen Variante öffnet die Update-Funktion ebenfalls das Setup. Für die portable Verwendung lade die neue EXE separat herunter.

## Aus dem Quellcode starten

Unter Windows reicht Python mit Tkinter. Empfohlen wird Python 3.13 (64 Bit). Entpacke den Quellcode und öffne PowerShell im Projektordner.

```powershell
python gui.py
python api.py preview "$HOME\Downloads"
python api.py history "$HOME\Downloads"
```

Für Drag & Drop ist bei der Quellversion `tkinterdnd2` optional. Für direkte Aufrufe von `datei_sortieren.sh` brauchst du Bash ab 4.4, unter Windows zum Beispiel Git Bash. Unter Linux und macOS benötigt die GUI zusätzlich zu Python mit Tkinter ebenfalls Bash ab 4.4.

### Windows-Build

Installiere Inno Setup 6 mit deutscher Sprachdatei und öffne PowerShell im Projektordner. In einer virtuellen Python-Umgebung verwendest du diese Befehle.

```powershell
python -m pip install -r requirements-windows.txt
./build_windows.ps1
```

Im Ordner `dist` liegen die Windows-Pakete und Prüfsummen. GitHub Actions prüft die portable EXE, installiert das Setup in eine temporäre Umgebung, testet die installierte App und deinstalliert sie wieder. Für die Funktionsprüfung nutzt der Workflow Testdaten.

## Weitere Beispiele aus dem Quellcode

## 🧠 Intelligent Sorting

Ersetze in den Beispielen `Downloads` durch den Pfad deines Testordners. So startest du die intelligente Vorschau.

~~~~bash
python api.py intelligent-preview "Downloads"
~~~~

Mit Unterordnern:

~~~~bash
python api.py intelligent-preview "Downloads" --recursive
~~~~

Intelligente Vorschläge enthalten unter anderem:

- Kategorie
- Confidence
- Begründung
- Signalquelle

Die Vorschau lässt die Dateien unverändert.

---

## 📊 Reports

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

## 🧠 Lernregeln

Bestätigte Korrekturen können als lokale Lernregeln gespeichert werden.

Die Regeln liegen unter:

~~~~text
.datei-sortierer/learning-rules.json
~~~~

Beispiel:

~~~~bash
python api.py intelligent-rules "Downloads"
~~~~

---

## 🔐 Sicherheit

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

## ❓ Häufige Probleme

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
