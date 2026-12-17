"""Application version and location of writable preferences."""
from pathlib import Path
import os
import sys

VERSION = "9.3.0"
ROOT = Path(__file__).resolve().parent
FROZEN = bool(getattr(sys, "frozen", False))
PREFERENCES = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Datei-Sortierer"


def config_path() -> Path:
    original = ROOT / "config.txt"
    if not FROZEN:
        return original
    target = PREFERENCES / "config.txt"
    PREFERENCES.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        try:
            with target.open("xb") as stream:
                stream.write(original.read_bytes())
        except FileExistsError:
            pass
    return target
