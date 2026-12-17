"""Exercise the actual GUI worker and API without opening a window."""
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Headless Linux runners may omit Tk. The test exercises the real worker,
# subprocess, API and filesystem with mocked widgets in both environments.
try:
    import tkinter
except ModuleNotFoundError:
    sys.modules["tkinter"] = Mock(Canvas=object, TclError=RuntimeError)
import gui
from gui import DateiSortiererApp

app = Mock()
app.api_pfad = str(ROOT / "api.py")
app.laeuft = False
app._nach = lambda fn, *a, **kw: fn(*a, **kw)
with tempfile.TemporaryDirectory() as folder:
    photo = Path(folder) / "example.jpg"
    photo.write_bytes(b"sample")
    for action in ("sort", "undo"):
        finished = threading.Event()
        DateiSortiererApp._api_aktion(app, [action, folder], action, finished.set)
        assert finished.wait(20), app._verlauf_schreiben.call_args_list
        assert not app.laeuft
        assert photo.exists() == (action == "undo")
    app._zeige_statistiken.assert_called_once_with({"Bilder": 1})
    assert app.activity.stop.call_count == 2
    assert photo.read_bytes() == b"sample"
print("GUI worker, statistics and undo passed.")

with tempfile.TemporaryDirectory() as folder:
    photo = Path(folder) / "Urlaub.jpg"
    photo.write_bytes(b"selected")
    other = Path(folder) / "Rechnung.pdf"
    other.write_bytes(b"untouched")
    preview = json.loads(subprocess.check_output(
        [sys.executable, app.api_pfad, "intelligent-preview", folder]))
    app.ordner_pfad.get.return_value = folder
    app._intelligent_laeuft = app._vorschau_laeuft = False
    app._intelligent_plan_hash = preview["events"][-1]["plan_hash"]
    app._intelligent_rows = [
        dict(source=str(photo), selected=True, decision="auto"),
        dict(source=str(other), selected=False, decision="auto"),
    ]
    app.kopieren_var.get.return_value = True
    app.bericht_var.get.return_value = False
    app.unterordner_var.get.return_value = False
    app.notify_var.get.return_value = False
    app._api_aktion.side_effect = lambda *a, **kw: DateiSortiererApp._api_aktion(app, *a, **kw)
    done = threading.Event()
    app._intelligent_vorschau = done.set
    with patch.object(gui.messagebox, "askyesno", return_value=True):
        DateiSortiererApp._intelligent_sortieren(app)
        assert done.wait(20), app._verlauf_schreiben.call_args_list
    assert photo.read_bytes() == (photo.parent / "Bilder" / photo.name).read_bytes()
    assert other.is_file() and not (other.parent / "Dokumente").exists()
    app._F = gui.THEMES["dark"]
    app.regeln_frame.winfo_children.return_value = []
    with patch.object(gui.tk, "Label"):
        DateiSortiererApp._lernregeln_laden(app)
    assert "0 Lernregel" in app.regeln_status.configure.call_args.kwargs["text"]
    app._config_api.side_effect = lambda args: DateiSortiererApp._config_api(app, args)
    app._config_datei.return_value = str(ROOT / "config.txt")
    DateiSortiererApp._config_laden(app)
    app.config_text.insert.assert_called_once_with(
        "1.0", (ROOT / "config.txt").read_text(encoding="utf-8"))
print("GUI intelligent copy, rules and config passed.")

with tempfile.TemporaryDirectory() as folder:
    source = Path(folder) / "keep.jpg"
    source.touch()
    done = threading.Event()

    def cancel_when_ready(busy):
        if busy:
            DateiSortiererApp._abbrechen(app)

    app._buttons_sperren.side_effect = cancel_when_ready
    DateiSortiererApp._api_aktion(app, ["sort", folder], "SORTIERUNG", done.set)
    assert done.wait(20), app._verlauf_schreiben.call_args_list
    assert "abgebrochen" in app.status_unten.configure.call_args.kwargs["text"]
    assert source.is_file() and app._abbruch_pfad is None
print("GUI cancellation passed.")
