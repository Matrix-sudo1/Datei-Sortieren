"""Tk layout smoke test. Requires a graphical desktop or xvfb-run."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gui

root = gui.tk.Tk()
root.attributes("-alpha", 0.0)
errors = []
root.report_callback_exception = lambda *exc: errors.append(exc)
app = gui.DateiSortiererApp(root)
try:
    for size in ("920x640", "1160x770"):
        root.geometry(size)
        for _ in range(2):
            for key, button in app.tab_buttons.items():
                button.invoke()
                root.update()
                assert button.winfo_ismapped()
                visible = [page for page in app.tab_buttons
                           if getattr(app, "frame_" + page).winfo_ismapped()]
                assert visible == [key], visible
            app._tab_wechseln("sortieren")
            app._tabelle_leeren()
            app._tabelle_zeile("Jahresbericht" * 8 + ".pdf", "Dokumente",
                               "Projekte/" * 10 + "Bericht.pdf", 0)
            root.update()
            for btn in (app.start_btn, app.intelligent_btn, app.reset_btn, app.vorschau_btn,
                        app.intelligent_sort_btn):
                assert btn.winfo_ismapped() and btn.winfo_width() >= btn.winfo_reqwidth(), btn.cget("text")
                assert btn.winfo_height() >= btn.winfo_reqheight(), btn.cget("text")
                assert btn.winfo_rooty() + btn.winfo_height() <= (
                    app.frame_sortieren.winfo_rooty() + app.frame_sortieren.winfo_height())
            app.activity.start()
            root.update()
            assert app.activity.find_all()
            app.activity.stop()
            assert not app.activity.find_all()
            assert app.tabelle_canvas.winfo_height() > 75
            app._tabelle_leeren()
            app._preview_header(True)
            row = dict(name="Bild.jpg", category="Bilder", confidence="98%",
                       decision="auto", selected=True, label="Sicher", reason="Dateityp")
            app._intelligent_zeile(row, 0)
            root.update()
            assert row["var"].get()
            app.theme_btn.invoke()
            root.update()
            assert app.root.cget("bg") == app._F["bg"]
    assert not errors, errors
    print("All pages, window sizes and themes passed.")
finally:
    root.destroy()
