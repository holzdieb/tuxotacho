# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Translations. Source texts are German; other languages come from locale/<lang>.json.

The language is fixed when the program starts (setting "language": auto/de/en, or the
TUXOTACHO_LANG environment variable). "auto" follows the desktop language: German, Dutch,
French or Polish if the desktop uses it, English for everything else.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

LANGUAGES = {"auto": "Automatisch / Automatic", "de": "Deutsch", "en": "English", "nl": "Nederlands",
             "fr": "Français", "pl": "Polski"}


def _configured() -> str:
    env = os.environ.get("TUXOTACHO_LANG")
    if env:
        return env
    from .paths import config_dir
    cfg = config_dir() / "settings.json"
    try:
        return json.loads(cfg.read_text()).get("language", "auto")
    except (OSError, ValueError, AttributeError):
        return "auto"


def _system() -> str:
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var, "")
        if v and v not in ("C", "POSIX", "C.UTF-8"):
            code = v.lower()[:2]
            return code if code in LANGUAGES else "en"
    return "de"


def _resolve(lang: str) -> str:
    lang = (lang or "auto").lower()
    if lang == "auto":
        return _system()
    return lang if lang in LANGUAGES else "de"


LANG = _resolve(_configured())
_catalog: dict[str, str] = {}
if LANG != "de":
    try:
        _catalog = json.loads((Path(__file__).parent / "locale" / f"{LANG}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _catalog = {}


def _(text: str) -> str:
    """Translate a German source text (unknown texts are returned unchanged)."""
    return _catalog.get(text, text) if _catalog else text
