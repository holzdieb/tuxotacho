# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fehlerprotokoll: ~/.cache/tuxotacho/fehler.log (rotierend, max. 3 × 500 kB).

Hard crashes inside Qt (segfault, abort) do not reach Python's exception hooks. faulthandler
writes their Python stack to absturz.log; the next start moves it into fehler.log."""
from __future__ import annotations

import faulthandler
import logging
import os
import threading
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


def crash_file() -> Path:
    return log_dir() / "absturz.log"


_crash_fh = None


def _watch_crashes():
    global _crash_fh
    p = crash_file()
    try:
        old = p.read_text(encoding="utf-8", errors="replace").strip() if p.exists() else ""
        if old:
            log.critical("Absturz beim letzten Lauf:\n%s", old)
        _crash_fh = open(p, "w", encoding="utf-8")
        faulthandler.enable(_crash_fh, all_threads=True)
    except OSError:
        pass


def qt_message(mode, context, message):
    """Qt's own warnings about threads and objects, and every critical/fatal message."""
    from PySide6.QtCore import QtMsgType
    if mode in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
        log.error("Qt: %s", message)
    elif mode == QtMsgType.QtWarningMsg and ("thread" in message.lower() or "QObject" in message):
        log.warning("Qt: %s", message)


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

    def thread_hook(args):
        log.critical("Unbehandelter Fehler im Thread %s", args.thread.name if args.thread else "?",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    threading.excepthook = thread_hook
    _watch_crashes()
