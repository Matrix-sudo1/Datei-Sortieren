"""Exercise the actual GUI worker and API without opening a window."""
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Headless Linux runners may omit Tk. The test exercises the real worker,
# subprocess, API and filesystem with mocked widgets in both environments.
try:
    import tkinter
except ModuleNotFoundError:
    sys.modules["tkinter"] = Mock()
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
