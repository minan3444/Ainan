"""Koşum için seçilebilen markalı tarayıcılar ve bu makinede hangilerinin kurulu olduğu."""
import os
import shutil
from pathlib import Path

from app.domain.values import CHANNELS

_WINDOWS = {"chrome": r"Google\Chrome\Application\chrome.exe", "msedge": r"Microsoft\Edge\Application\msedge.exe"}
_UNIX = {"chrome": ("google-chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
         "msedge": ("microsoft-edge", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")}


def installed() -> list[str]:
    if os.name != "nt":
        return [name for name in CHANNELS if any(shutil.which(path) for path in _UNIX[name])]
    roots = [os.environ.get(key) for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    return [name for name in CHANNELS if any(root and Path(root, _WINDOWS[name]).is_file() for root in roots)]
