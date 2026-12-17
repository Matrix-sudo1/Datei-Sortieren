# 📂 Datei-Sortierer

Der **Datei-Sortierer 9.3.0** ordnet Dateien nach Kategorien und zeigt die geplanten Ziele vor dem Start. Unter Windows läuft die App eigenständig. Die intelligente Sortierung verwendet nachvollziehbare Regeln.

## Neu für Windows

- Wähle zwischen einem Setup für dein Benutzerkonto und einer direkt startbaren EXE. Beide bringen Python und Drag & Drop mit.
- Die Fortschrittsanzeige zeigt die Zahl der Dateien, den Prozentwert und nach den ersten Dateien eine geschätzte Restzeit.
- Über **Automation** überwachst du neue und geänderte Dateien. **Zeitplan** sortiert einmal täglich. Pro Ordner läuft eine dieser beiden Funktionen bis zum Beenden oder Abmelden. Der PC muss zum gewählten Zeitpunkt wach sein.
- Unter **Verlauf** wählst du einen von bis zu zehn gespeicherten Läufen. Die App nimmt ihn und alle neueren Läufe der Reihe nach zurück. Ein offener Lauf erscheint zusätzlich. Bei Konflikten bleiben belegte Dateinamen geschützt.
- Über die Versionsnummer in der Seitenleiste steuerst du die tägliche Suche nach stabilen GitHub-Releases beim Start. Die Windows-App kann ein neueres Setup nach Bestätigung herunterladen, dessen SHA-256 mit der GitHub-Angabe vergleichen und nach erneuter Bestätigung starten. Fehlt die Prüfsumme, bietet sie die Release-Seite an.

## Hinweise zum aktuellen Quellcode

- Die Option **Kopieren** gilt auch für „Auswahl sortieren“. Kopien bleiben beim Rückgängigmachen erhalten.
- Beim erneuten Sortieren mit Unterordnern bleiben Dateien im passenden Zielordner an ihrem Platz. Versteckte Dateien und Ordner mit führendem Punkt, darunter `.git` und `.datei-sortierer`, werden ausgelassen.
- Bei Namenskonflikten folgen auf `Bild.jpg` die Namen `Bild_1.jpg`, `Bild_2.jpg` usw. Die normale Vorschau reserviert diese Namen bereits für den jeweiligen Durchlauf.
- Für `--bericht DATEI` einen freien Dateinamen wählen. Ein vorhandener Bericht wird nicht überschrieben.
- Während der Sortierung wechselt „Alle sortieren“ zu „Abbrechen“. Beim Abbruch wird die aktuelle Datei fertig verarbeitet. Bereits verschobene Dateien lassen sich mit der Funktion „Rückgängig“ zurückholen.
- Die Vorschau lässt sich nicht mit `--undo`, `--watch` oder Änderungen am Zeitplan kombinieren. Unbekannte Optionen führen zum Abbruch.

## Oberfläche

Die Seitenleiste verbindet Sortieren, Verlauf, Statistiken, Lernregeln, Automation, Zeitplan und Konfiguration. Mit Strg+1 bis Strg+7 wechselst du direkt zwischen diesen Bereichen. Unten in der Seitenleiste wechselst du das Farbschema.

1. Öffne einen Ordner mit Strg+O.
2. Mit F5 siehst du die normale Vorschau. „Alle sortieren“ startet die reguläre Sortierung nach den eingestellten Optionen.
3. Für eine gezielte Auswahl klicke auf „Analysieren“, prüfe die Vorschläge und nutze „Auswahl sortieren“. Die Auswahl gilt nur für diese Aktion.

Der Fenstertest `python tests/test_layout.py` benötigt eine grafische Sitzung mit Tk. Unter Linux funktioniert auch `xvfb-run -a python3 tests/test_layout.py`.

## Neu in 9.1.0

- Die Oberfläche startet Sortierung, Undo und Log im Hintergrund. Die Aktivitätsleiste zeigt laufende Aktionen, die Statistik zählt erfolgreiche Dateien je Kategorie.
- Wiederholtes `--undo` nimmt bis zu zehn Verschiebevorgänge in umgekehrter Reihenfolge zurück. Kopien und leere Durchläufe verbrauchen keine Stufe. Leere Ordner bleiben erhalten.
- Die Vorschau bewahrt offene Journale. Bitte die versteckten Dateien `.sortier_log.txt*` im Zielordner belassen. Ein Undo ersetzt kein Backup.
- `--duplikate --dry-run` zeigt Gruppen ohne Änderungen. Die Suche verwendet SHA-256 und prüft vor jeder Aktion den Inhalt mit `cmp`. Namenskonflikte im Ordner Duplikate erhalten einen eigenen Dateinamen.
- Tests für die Wiederherstellung laufen mit `bash tests/test_recovery.sh`. Der GUI-Test benötigt Python mit Tkinter und läuft mit `python3 tests/test_gui_worker.py` ohne sichtbares Fenster.

## Kernfunktionen

- Sortierung nach Dateityp
- Sortierung nach Datum
- Dry-Run / Vorschau
- Rückgängig für den letzten Lauf oder mehrere aufeinanderfolgende Sortierungen
- Protokollierung
- Duplikaterkennung
- eigene Kategorien über `config.txt`
- Profile: `fotos`, `buero`, `entwickler`
- Ignorier-Liste
- rekursive Sortierung
- mehrere Ordner
- Watch-Modus und Benachrichtigungen
- Cronjob-Verwaltung auf Linux/macOS
- HTML-Bericht
- optionale Tkinter-GUI mit Drag & Drop und Dark/Light Theme



## 🚀 Installation

Eine ausführliche Schritt-für-Schritt-Anleitung befindet sich unter **[docs/INSTALLATION.md](docs/INSTALLATION.md)**.

### Schnellstart unter Windows

1. Öffne den erfolgreichen [GitHub-Actions-Lauf](https://github.com/Matrix-sudo1/Datei-Sortieren/actions) für Version 9.3.0. Lade unter **Artifacts** das Paket **Datei-Sortierer-9.3.0-Windows-x64** herunter und entpacke es. Dafür musst du bei GitHub angemeldet sein.
2. Öffne **Datei-Sortierer-9.3.0-Setup.exe** zur Installation oder **Datei-Sortierer-9.3.0.exe** für den direkten Start. Beide Programme sind unsigniert.
3. Probiere die Vorschau in einem Testordner aus. Sichere wichtige Dateien vor dem Verschieben.

Aus dem Quellcode kannst du die Oberfläche mit `python gui.py` starten. Du benötigst Python mit Tkinter. Die Anleitung beschreibt auch den [Windows-Build](docs/INSTALLATION.md).

### Linux / macOS

Installiere Python ab 3.9 mit Tkinter und Bash ab 4.4. Unter macOS muss die neuere Bash im `PATH` vor der Systemversion stehen. Prüfe die Version mit `bash --version`.

```bash
chmod +x datei_sortieren.sh
python3 gui.py
```

Für die CLI:

```bash
bash datei_sortieren.sh ~/Downloads --dry-run
```

### Erste sichere Nutzung

Für die erste Sortierung empfiehlt sich zunächst eine Vorschau:

```bash
bash datei_sortieren.sh ~/Downloads --dry-run
```

Bei intelligentem Sortieren sollte zuerst die Vorschau geprüft werden. Das **Confirmation Gate** verhindert eine unbeabsichtigte Ausführung ohne ausdrückliche Bestätigung.

## CLI

```bash
chmod +x datei_sortieren.sh

bash datei_sortieren.sh ~/Downloads
bash datei_sortieren.sh ~/Downloads --dry-run
bash datei_sortieren.sh ~/Downloads --nach-datum
bash datei_sortieren.sh ~/Downloads --unterordner
bash datei_sortieren.sh ~/Downloads --undo
bash datei_sortieren.sh ~/Downloads --duplikate

bash datei_sortieren.sh ~/Fotos --profil fotos
bash datei_sortieren.sh ~/Dokumente --profil buero
bash datei_sortieren.sh ~/Projekt --profil entwickler
bash datei_sortieren.sh --profile-list

bash datei_sortieren.sh ~/Downloads --config meine.txt
bash datei_sortieren.sh ~/Downloads --ignore meine_ignore.txt

bash datei_sortieren.sh --ordner ~/Downloads ~/Desktop
bash datei_sortieren.sh ~/Downloads --watch --notify
bash datei_sortieren.sh ~/Downloads --cronjob 20:00
bash datei_sortieren.sh --cronjob-list
bash datei_sortieren.sh --cronjob-remove
bash datei_sortieren.sh ~/Downloads --bericht
bash datei_sortieren.sh --help
```

## Konfiguration

Eigene Kategorien verwenden das Format:

```text
Bilder=jpg jpeg png gif
Dokumente=pdf doc docx txt
Code=py js ts sh
```

Kategorien dürfen die Buchstaben A–Z und a–z, Ziffern, Bindestriche und Unterstriche enthalten. Jede Kategorie hat eine Zeile. Weise jede Dateiendung genau einer Kategorie zu. Die Großschreibung der Endung spielt keine Rolle.

Die mitgelieferten Profile verwenden dasselbe Format und werden von beiden Sortierfunktionen geladen.

## JSON-API

Die JSON-API nutzt unter Windows die native Sortierfunktion und auf anderen Systemen die Bash-Engine. Sie liefert strukturierte Antworten mit Ereignissen.

```bash
python3 api.py preview ~/Downloads
python3 api.py sort ~/Downloads --recursive
python3 api.py undo ~/Downloads
python3 api.py log ~/Downloads
python3 api.py config config.txt
python3 api.py profiles
python3 api.py intelligent-preview ~/Downloads
python3 api.py intelligent-preview ~/Downloads --recursive
python3 api.py history ~/Downloads
python3 api.py automation-start ~/Downloads --recursive
python3 api.py automation-status ~/Downloads
python3 api.py automation-pause ~/Downloads
python3 api.py automation-resume ~/Downloads
python3 api.py automation-stop ~/Downloads
python3 api.py config-save config.txt --content 'Bilder=jpg png\nDokumente=pdf txt'
```

Mit `python api.py undo ORDNER --through ID` nimmst du alle Läufe bis einschließlich des ausgewählten Eintrags aus `history` zurück. Unter Windows startet `python api.py automation-start ORDNER --daily 20:00` den täglichen Zeitplan für die laufende Anmeldung.

Die Bash-Engine kann dafür optionale NDJSON-Ereignisse über `--json` ausgeben. Dadurch muss die GUI keine menschenlesbare CLI-Ausgabe mehr parsen.

## GUI

```bash
python gui.py
```

Voraussetzungen:

- Python ab 3.9 mit Tkinter für den Quellcode
- Bash ab 4.4 für Linux, macOS und die direkten Aufrufe von `datei_sortieren.sh`
- optional `tkinterdnd2` für natives Drag & Drop

### Engine-basierte Vorschau

Die GUI berechnet die Vorschau nicht mehr mit einer eigenen Kopie der Kategorien. Die Vorschau nutzt für jede Plattform dieselbe Planung wie die Sortierung.

Seit v8.5 laufen auch Sortieren, Undo und Log der GUI über `api.py`. Seit v8.6 gibt es zusätzlich einen validierten Konfigurationseditor in der GUI; Lesen, Validieren und Speichern laufen ebenfalls über die JSON-API. Damit ist die GUI vollständig vom menschenlesbaren Bash-Output entkoppelt. Vorschau und reale Sortierung verwenden dieselbe Engine und dieselbe JSON-Schnittstelle.

Damit verwenden Vorschau und reale Sortierung dieselbe:

- Kategoriezuordnung
- Konfiguration
- Kollisionslogik
- Ignore-Logik
- rekursive Behandlung

Das verhindert, dass GUI und CLI unterschiedliche Ergebnisse anzeigen.

## Sicherheit

v8.0 behandelt insbesondere folgende Bereiche als sicherheitsrelevant:

- Cronjob-Shell-Quoting
- Pfad- und Kategorienvalidierung
- Symlink-Behandlung
- temporäre Dateien
- HTML-Escaping
- Benachrichtigungsparameter
- Undo-Verhalten

Die Anwendung verändert keine Symlinks als Quelldateien. Cronjob-Pfade werden vor dem Eintrag in `crontab` shell-sicher quotiert.

## Tests

Unter Linux lässt sich die Testsammlung aus dem Projektordner starten.

```bash
bash tests/test_regression.sh
bash tests/test_phase10_release_hardening.sh
bash tests/test_recovery.sh
bash tests/test_cron.sh
bash tests/test_watch.sh
python3 tests/test_sorting.py -v
python3 tests/test_gui_worker.py
```

Die Tests laufen auch unter Windows mit `python`. Für den Kompatibilitätstest des Shell-Skripts wird Git Bash benötigt. Der Cron-Test verwendet einen simulierten Zeitplan. Für den separaten Fenstertest siehe oben.

Die Tests prüfen unter anderem


- Bash- und Python-Syntax
- Standardsortierung
- Profile
- rekursive Sortierung
- Schutz gegen erneute Verarbeitung erzeugter Zielordner
- maschinenlesbare JSON-Fehlerfälle
- Konfigurationsvalidierung und crash-sicheres atomisches Speichern
- Pending-Journal und Integritaetspruefung beim Undo
- TOCTOU-/Race-Schutz fuer Quelldateien und Symlink-Ablehnung beim Undo
- GUI-Konfigurationseditor über die JSON-API
- Watch-Engine mit Event- und Polling-Fallback
- verwaltete Automation mit Start/Stop/Pause/Fortsetzen/Status
- Profil-Liste über die JSON-API

Zusätzlich werden die JSON-API, Sonderzeichen im Journal, Pending-Journals, beschaedigte Journals und der NUL-delimitierte Log-Reader regressionsgeprüft.

## Projektstruktur

```text
Datei-Sortierer/
├── datei_sortieren.sh
├── gui.py
├── api.py
├── intelligent.py
├── config.txt
├── ignore.txt
├── profile/
│   ├── fotos.txt
│   ├── buero.txt
│   └── entwickler.txt
├── tests/
│   ├── test_regression.sh
│   ├── test_phase10_release_hardening.sh
│   ├── test_recovery.sh
│   ├── test_cron.sh
│   ├── test_watch.sh
│   ├── test_sorting.py
│   ├── test_gui_worker.py
│   └── test_layout.py
├── .github/
│   └── workflows/
│       └── tests.yml
├── SECURITY.md
├── SECURITY_PATCHES.md
└── README.md
```

## Plattformen

- Linux
- macOS
- Windows x64

Unter Windows laufen Überwachung und täglicher Zeitplan ohne Bash. Unter Linux setzt die Prozesssteuerung `/proc` voraus. Unter macOS startest du die Überwachung mit `bash datei_sortieren.sh ~/Downloads --watch` und beendest sie mit Strg+C.

## Lizenz

MIT License.


## v8.7 Security & Reliability

v8.7 fuehrt ein zweistufiges Journal ein: Eine laufende Sortierung schreibt zuerst in `.sortier_log.txt.pending`. Erst nach dem Sortierlauf wird dieses Journal atomar als aktives Undo-Journal uebernommen. Dadurch wird ein bestehendes funktionierendes Journal bei einem Prozessabbruch nicht vorzeitig zerstoert.

Vor einer Dateioperation wird die Quelldatei erneut auf Existenz, Symlink-Status und eine Signatur aus Device/Inode/Groesse/mtime geprueft. Aenderungen zwischen Erkennung und Operation fuehren zum Abbruch der betreffenden Datei.

Undo und Log-Anzeige validieren das NUL-delimitierte Journal und lehnen unvollstaendige Datensaetze ab. Symlinks werden beim Undo nicht als wiederherzustellende Quelldateien akzeptiert.

Die JSON-API speichert Konfigurationen weiterhin atomar, verwendet dafuer aber einen eindeutigen temporaeren Dateinamen im Zielverzeichnis, synchronisiert den Inhalt vor dem Replace und verweigert das direkte Ersetzen eines bestehenden Config-Symlinks.


## v8.8 Automation

Unter Linux mit `/proc` kann die JSON-API den Watch-Modus als Hintergrundprozess steuern. Er schreibt sein Protokoll unter `.datei-sortierer/automation.log` und seinen Zustand unter `.datei-sortierer/automation.json`.

Beispiele:

```bash
python3 api.py automation-start ~/Downloads --recursive --interval 10
python3 api.py automation-status ~/Downloads
python3 api.py automation-pause ~/Downloads
python3 api.py automation-resume ~/Downloads
python3 api.py automation-stop ~/Downloads
```

Mit `--recursive` (Bash `--unterordner`) erfasst die Überwachung auch Unterordner. Bereits vorhandene Dateien bleiben beim Start der regelmäßigen Prüfung liegen. Die GUI enthält dafür einen eigenen **Automation**-Tab.

Die Zustandsdatei enthält nur PID, Status, Zielordner, Optionen und Startzeit. Sie wird mit restriktiven Dateirechten geschrieben und atomar ersetzt.

## v9.0 Intelligent Sorting

v9.0 führt eine deterministische Klassifizierungsschicht ein. Sie schlägt für jede reguläre Datei eine Kategorie, eine Konfidenz, eine Begründung und die verwendete Signalquelle vor.

Priorität der Signale:

1. explizite Dateiendung aus der geladenen Konfiguration → **Konfidenz 1.00**
2. ermittelter MIME-Typ → **Konfidenz 0.85**
3. konservative Dateinamen-Signale → **Konfidenz bis 0.65**
4. kein belastbares Signal → **Sonstiges / Konfidenz 0.00**

Die Klassifizierung schlägt Kategorien vor. Erst nach Freigabe startet die plattformspezifische Sortierung. Beide Varianten verwenden dasselbe Undo-Journal.

Der JSON-Endpunkt ist:

    python3 api.py intelligent-preview ~/Downloads
    python3 api.py intelligent-preview ~/Downloads --recursive
    python3 api.py intelligent-preview ~/Downloads --profile buero
    python3 api.py intelligent-preview ~/Downloads --config meine.txt
    python3 api.py intelligent-sort ~/Downloads --confirm

Jedes Ereignis enthält mindestens source, category, confidence, reason und die Signalquelle. Dadurch kann eine spätere GUI- oder Automationsschicht Vorschläge anzeigen oder anhand definierter Konfidenzgrenzen bewerten, ohne direkt in den Sortierkern einzugreifen.


## v9.0 Phase 5 – Intelligent Sort mit Confirmation Gate

`intelligent-sort` ist bewusst nicht automatisch ausführbar. Ohne `--confirm` wird ausschließlich ein maschinenlesbarer Confirmation-Gate-Status ausgegeben und keine Datei verändert. Mit `--confirm` werden standardmäßig nur Vorschläge mit der Confidence-Policy `auto` verarbeitet; `review` und `leave` bleiben unangetastet.

Unter Windows erhält die native Sortierfunktion die Auswahl direkt. Auf Linux und macOS übergibt die API einen temporären, NUL-delimitierten Plan an Bash. Beide Varianten prüfen Quelle, Ziel und Dateisignatur erneut und protokollieren die Verschiebungen.

Die GUI verlangt vor dem intelligenten Sortieren eine ausdrückliche Bestätigung und sortiert ebenfalls nur die sicheren Vorschläge.


## v9.0 Phase 6 – Interaktiver Intelligent-Sort-Workflow

Die GUI zeigt intelligente Vorschläge jetzt als explizite Auswahlliste. Vorschläge mit hoher Konfidenz (**🟢 Sicher**) sind standardmäßig vorgewählt, mittlere Konfidenzen (**🟡 Prüfen**) können bewusst ausgewählt werden und niedrige Konfidenzen (**🔴 Nicht automatisch**) sind gesperrt.

Vor der Ausführung erzeugt die API einen deterministischen Plan-Hash. Beim Sortieren werden die Auswahl, Klassifizierung und aktuellen Dateisignaturen erneut geprüft. Ein veralteter Plan wird abgelehnt.


## v9.0 Phase 7 – Intelligent Sort Reports

Intelligent Sort schreibt zusätzlich einen strukturierten Bericht unter `.datei-sortierer/intelligent-report.json`. Der Bericht enthält Plan-Hash, Zeitstempel, Klassifizierungen, Auswahl und Engine-Ergebnis. Der Bericht wird atomar geschrieben und mit restriktiven Dateirechten angelegt. Auch ein reiner Confirmation-Preview erzeugt einen Bericht, ohne Dateien zu verändern.


## v9.0 Phase 8 – Deterministische Lernregeln

Phase 8 ergänzt ein explizites Feedback-System für intelligente Klassifizierung. Eine vom Benutzer bestätigte Korrektur kann als lokale Regel gespeichert werden. Lernregeln sind getrennt von der normalen `config.txt` und werden vor Extension-, MIME- und Dateinamen-Signalen ausgewertet.

Unter `.datei-sortierer/learning-rules.json` werden Regeln mit restriktiven Dateirechten und atomarem Replace gespeichert. Jede Regel enthält eine ID, Quelle (`extension`, `mime` oder `filename_token`), Muster, Zielkategorie, Aktivierungsstatus und Erstellungszeitpunkt. Die Vorschau verschiebt keine Dateien.

Beispiele:

```bash
python3 api.py intelligent-rule-add ~/Downloads --source extension --pattern xyz --category Code --id ext-xyz-code
python3 api.py intelligent-rules ~/Downloads
python3 api.py intelligent-rule-remove ~/Downloads --id ext-xyz-code
```

In der GUI kann ein intelligenter Vorschlag über **Als Regel übernehmen** als dauerhafte Korrektur gespeichert werden. Die nächste Intelligent-Vorschau verwendet die Regel deterministisch und weist das verwendete `rule_id` aus.


## v9.0 Phase 9 – Rule Management & Explainability

Die Lernregeln können jetzt vollständig verwaltet werden. Über die JSON-API lassen sich Regeln auflisten, aktivieren/deaktivieren und löschen:

```bash
python3 api.py intelligent-rules ~/Downloads
python3 api.py intelligent-rule-set ~/Downloads --id ext-xyz-code --enabled false
python3 api.py intelligent-rule-set ~/Downloads --id ext-xyz-code --enabled true
python3 api.py intelligent-rule-remove ~/Downloads --id ext-xyz-code
```

Die API verhindert außerdem widersprüchliche Regeln mit identischer Quelle und identischem Muster. Dadurch bleibt die Regelauflösung deterministisch.

Die GUI besitzt einen eigenen **Lernregeln**-Tab. Dort werden Status, Quelle, Muster und Zielkategorie angezeigt; Regeln können aktiviert, deaktiviert oder gelöscht werden. Die Intelligent-Vorschau kann anschließend sofort erneut ausgeführt werden.

Die Explainability-Daten sind ebenfalls Bestandteil der intelligenten Klassifizierung und damit der Phase-7-Reports: Bei einer angewendeten Lernregel werden `signal=learning_rule`, `rule_id`, `rule_source` und eine menschenlesbare Begründung gespeichert.


## v9.0 Phase 10 – Release Hardening

Die Automation wurde für den Release-Kandidaten weiter gehärtet:

- Der API-Status akzeptiert einen gespeicherten PID-Eintrag nur noch, wenn /proc/<pid>/cmdline weiterhin exakt auf die erwartete Watch-Engine, den Zielordner und --watch zeigt.
- Bei PID-Wiederverwendung oder einem nicht mehr passenden Prozess wird der Automation-Status verworfen.
- Das Automation-Intervall ist über API und GUI zwischen 1 und 86400 Sekunden konfigurierbar.
- Die GUI kann für die Automation optional Profil, Config-Datei und Ignore-Datei übergeben.
- Die GUI führt Statusabfragen nicht mehr doppelt aus.

Damit bleibt die Automation nach einem Neustart bzw. bei einer PID-Wiederverwendung fail-closed, bevor Steuerbefehle an einen fremden Prozess gesendet werden.
