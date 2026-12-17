"""Exercise the packaged Windows app without using personal documents or the network."""
from pathlib import Path
import tempfile
import time

from api import dispatch
from appinfo import FROZEN, VERSION, config_path


def verify_installation(app_class):
    import tkinter
    if FROZEN:
        from tkinterdnd2 import TkinterDnD
        window = TkinterDnD.Tk()
    else:
        window = tkinter.Tk()
    window.withdraw()
    try:
        app = app_class(window)
        assert VERSION in window.title()
        assert config_path().is_file()
        for tab in app.tab_buttons:
            app._tab_wechseln(tab)
            window.update_idletasks()
        app._updates_dialog()
        with tempfile.TemporaryDirectory(prefix="Test mit Umlauten ä-") as directory:
            root = Path(directory)
            def run(command, *args, **kwargs):
                data = dispatch([command, directory, *args], **kwargs)
                assert data["success"], data
                return data["events"]

            source = root / "Grüße aus Tirol.JPG"
            source.write_bytes(b"photo")
            run("preview")
            assert source.exists()
            progress = []
            run("sort", progress=lambda n, total: progress.append((n, total)))
            assert progress == [(0, 1), (1, 1)], progress
            assert (root / "Bilder" / source.name).read_bytes() == b"photo"
            app.ordner_pfad.set(directory)
            app._verlauf_auswahl()
            window.update_idletasks()
            run("undo", "--through", run("history")[0]["id"])
            assert source.read_bytes() == b"photo"
            run("automation-start", "--interval", "1")
            try:
                run("automation-pause")
                assert run("automation-status")[0]["status"] == "paused"
                (root / "Neu.txt").write_text("neu")
                run("automation-resume")
                end = time.monotonic() + 15
                while not (root / "Dokumente" / "Neu.txt").is_file() and time.monotonic() < end:
                    time.sleep(.25)
                assert (root / "Dokumente" / "Neu.txt").read_text() == "neu"
                assert source.is_file()
            finally:
                run("automation-stop")
    finally:
        window.destroy()
