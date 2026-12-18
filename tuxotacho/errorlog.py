# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fehlerprotokoll: ~/.cache/tuxotacho/fehler.log (rotierend, max. 3 × 500 kB)."""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

log = logging.getLogger("tuxotacho")


def log_dir() -> Path:
    p = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "tuxotacho"
    p.mkdir(parents=True, exist_ok=True)
    return p


def log_file() -> Path:
    return log_dir() / "fehler.log"


def setup():
    """Attach the rotating file handler once and log uncaught exceptions."""
    if any(isinstance(h, RotatingFileHandler) for h in log.handlers):
        return
    try:
        h = RotatingFileHandler(log_file(), maxBytes=500_000, backupCount=3, encoding="utf-8")
    except OSError:
        return
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%d.%m.%Y %H:%M:%S"))
    log.addHandler(h)
    log.setLevel(logging.INFO)
    from . import __version__
    import platform
    log.info("Start TuxoTacho %s, Python %s, %s", __version__, platform.python_version(), platform.platform())
    previous = sys.excepthook

    def hook(etype, value, tb):
        log.critical("Unbehandelter Fehler", exc_info=(etype, value, tb))
        previous(etype, value, tb)
    sys.excepthook = hook
