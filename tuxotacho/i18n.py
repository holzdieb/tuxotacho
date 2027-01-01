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


def _load(lang: str) -> dict[str, str]:
    if lang == "de":
        return {}
    try:
        return json.loads((Path(__file__).parent / "locale" / f"{lang}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


LANG = _resolve(_configured())
_catalog: dict[str, str] = _load(LANG)
_tables: list = []      # (table, German original) of every table()


def _(text: str) -> str:
    """Translate a German source text (unknown texts are returned unchanged)."""
    return _catalog.get(text, text) if _catalog else text


def N_(text: str) -> str:
    """Mark a German text for translation without translating it (for table())."""
    return text


def _translate(obj):
    if isinstance(obj, str):
        return _(obj)
    if isinstance(obj, tuple):
        return tuple(_translate(x) for x in obj)
    if isinstance(obj, list):
        return [_translate(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _translate(v) for k, v in obj.items()}
    return obj


def _fill(table, values):
    if isinstance(table, dict):
        table.clear()
        table.update(values)
    else:
        table[:] = values


def table(obj):
    """A module-level dict or list of N_() texts. It is translated now and again whenever the
    language is switched, in place, so imported references stay valid."""
    import copy
    _tables.append((obj, copy.deepcopy(obj)))
    _fill(obj, _translate(obj))
    return obj


def set_language(lang: str) -> str:
    """Switch the language while the program runs. Returns the language code in use."""
    global LANG, _catalog
    LANG = _resolve(lang)
    _catalog = _load(LANG)
    for tab, original in _tables:
        _fill(tab, _translate(original))
    return LANG
