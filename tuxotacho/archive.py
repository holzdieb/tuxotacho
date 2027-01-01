# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local archive of downloaded files and download deadlines."""
from __future__ import annotations

from .i18n import _
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path

from .parsers import load_file, CardFile, VuFile


def migrate_from_tacholinux() -> list[str]:
    """One-time takeover of data from the old program name TachoLinux (nothing is deleted)."""
    done = []
    if sys.platform == "win32":
        return done
    home = Path.home()
    cfg_root = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
    cache_root = Path(os.environ.get("XDG_CACHE_HOME", home / ".cache"))
    old_arch, new_arch = home / "TachoLinux", home / "TuxoTacho"
    if old_arch.is_dir() and not new_arch.exists():
        old_arch.rename(new_arch)
        done.append(f"Archiv verschoben: {old_arch} → {new_arch}")
    old_cfg, new_cfg = cfg_root / "tacholinux" / "settings.json", cfg_root / "tuxotacho" / "settings.json"
    if old_cfg.is_file() and not new_cfg.exists():
        new_cfg.parent.mkdir(parents=True, exist_ok=True)
        text = old_cfg.read_text()
        try:
            cfg = json.loads(text)
            a = cfg.get("archive", "")
            if a.startswith(str(old_arch)) and new_arch.exists() and not old_arch.exists():
                cfg["archive"] = str(new_arch) + a[len(str(old_arch)):]
            text = json.dumps(cfg, indent=2, ensure_ascii=False)
        except ValueError:
            pass
        new_cfg.write_text(text)
        done.append(_("Einstellungen übernommen"))
    old_cache, new_cache = cache_root / "tacholinux", cache_root / "tuxotacho"
    if old_cache.is_dir() and not new_cache.exists():
        old_cache.rename(new_cache)
    return done


def base_dir() -> Path:
    env = os.environ.get("TUXOTACHO_ARCHIVE")
    p = Path(env) if env else Path.home() / "TuxoTacho" / "Archiv"
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path() -> Path:
    from .paths import config_dir
    return config_dir() / "settings.json"


def load_config() -> dict:
    try:
        return json.loads(config_path().read_text())
    except (OSError, ValueError):
        return {}


def save_config(cfg: dict):
    p = config_path()
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False))
    try:
        os.chmod(p, 0o600)       # may hold the cloud app password
    except OSError:
        pass


def _clean(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9ÄÖÜäöüß_-]+", "_", s).strip("_") or "unbekannt"


def card_filename(cf: CardFile, when: datetime) -> str:
    """C_YYYYMMDD_HHMM_I_Surname_CARDNO.DDD (usual naming of download tools)."""
    ident = cf.identification
    holder = ident.get("holder", {})
    card = ident.get("card", {})
    initial = (holder.get("first_names") or "X")[:1]
    return (f"C_{when:%Y%m%d_%H%M}_{_clean(initial)}_{_clean(holder.get('surname', ''))}_"
            f"{_clean(card.get('card_number', ''))}.DDD")


def vu_filename(vf: VuFile, when: datetime) -> str:
    reg = (vf.overview.get("vehicle_registration") or {}).get("number", "")
    return f"M_{when:%Y%m%d_%H%M}_{_clean(reg)}_{_clean(vf.overview.get('vin', ''))}.DDD"


def store(raw: bytes, parsed, when: datetime | None = None) -> Path:
    when = when or datetime.now(timezone.utc)
    if isinstance(parsed, CardFile):
        card = parsed.identification.get("card", {}).get("card_number", "unbekannt")
        folder = base_dir() / "Fahrer" / _clean(card)
        name = card_filename(parsed, when)
    else:
        reg = (parsed.overview.get("vehicle_registration") or {}).get("number", "unbekannt")
        folder = base_dir() / "Fahrzeuge" / _clean(reg)
        name = vu_filename(parsed, when)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(raw)
    return path


@dataclass
class ArchiveEntry:
    kind: str            # "Fahrer" / "Fahrzeug"
    key: str
    label: str
    latest: datetime | None
    files: list
    due: datetime | None
    expiry: datetime | None = None       # driver card: end of validity

    @property
    def overdue(self) -> bool:
        return self.due is not None and self.due < datetime.now(timezone.utc)


def ddd_files(folder: Path) -> list[Path]:
    """All download files of a folder, whatever the case of the extension (.DDD, .ddd, .esm, .c1b, ...)."""
    return [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".ddd", ".esm", ".c1b", ".v1b", ".tgd")]


_history_cache: dict = {}


def clear_cache():
    _history_cache.clear()


def card_history(card_number: str, skip: Path | None = None, driver=None) -> list:
    """DriverData of every archived download of this card and, with driver given, of the driver's
    other cards (renewed or replaced card).  Each file is parsed once per change time."""
    from .parsers import load_bytes, download_time_from_name
    root = base_dir() / "Fahrer"
    out = []
    if not card_number or not root.is_dir():
        return out
    folders = [root / _clean(card_number)]
    if driver is not None:
        for f in sorted(p for p in root.iterdir() if p.is_dir()):
            if f not in folders and len(card_number) >= 14 and f.name[:14] == _clean(card_number)[:14]:
                folders.append(f)
            elif f not in folders:
                files = ddd_files(f)
                d = _parse_cached(files[0]) if files else None
                if d is not None and driver.same_driver(d):
                    folders.append(f)
    files = [p for f in folders if f.is_dir() for p in ddd_files(f)]
    for p in files:
        if skip is not None and p.resolve() == Path(skip).resolve():
            continue
        d = _parse_cached(p)
        if d is not None:
            out.append(d)
    return out


def full_history(d) -> "DriverData":
    """The driver's complete history: the newest archived download of this driver (any of their
    cards) completed with all older days.  Returns a new DriverData; d itself is not changed
    unless it is the newest one."""
    import dataclasses
    hist = card_history(d.card_number, driver=d)

    def last_day(x):
        return max((day.date for day in x.days), default=None)

    base = d
    for h in hist:
        lh, lb = last_day(h), last_day(base)
        if lh is not None and (lb is None or lh > lb):
            base = h
    if base is not d:
        base = dataclasses.replace(base, days=list(base.days), conditions=list(base.conditions),
                                   countries=list(base.countries), loads=list(base.loads))
        base.signature = d.signature
    base.add_history([h for h in hist + [d] if h is not base])
    return base


def newest_file(files: list[Path]) -> Path:
    """The download with the most recent activity data (not the newest file name: an old card can be
    read today)."""
    def key(p):
        d = _parse_cached(p)
        last = max((x.date for x in d.days), default=None) if d else None
        return (last or datetime.min.replace(tzinfo=timezone.utc), p.name.upper())
    return max(files, key=key)


def drivers_in_archive() -> list[list[Path]]:
    """Files of the archive grouped by driver (a driver with a renewed card is one group)."""
    root = base_dir() / "Fahrer"
    groups: list[tuple] = []
    if not root.is_dir():
        return []
    for f in sorted(p for p in root.iterdir() if p.is_dir()):
        files = ddd_files(f)
        if not files:
            continue
        d = _parse_cached(sorted(files, key=lambda p: p.name.upper())[-1])
        if d is None:
            continue
        for g in groups:
            if g[0].same_driver(d):
                g[1].extend(files)
                break
        else:
            groups.append((d, list(files)))
    return [g[1] for g in groups]


def _parse_cached(p: Path):
    from .parsers import load_bytes, download_time_from_name
    try:
        key = (str(p), p.stat().st_mtime)
        d = _history_cache.get(key)
        if d is None:
            parsed = load_bytes(p.read_bytes())
            if not isinstance(parsed, CardFile):
                return None
            parsed.download_time = download_time_from_name(str(p))
            d = parsed.to_driver(verify=False)
            _history_cache[key] = d
        return d
    except Exception:
        return None


def scan() -> list[ArchiveEntry]:
    out = []
    root = base_dir()
    for kind, sub, days in (("Fahrer", "Fahrer", 28), ("Fahrzeug", "Fahrzeuge", 90)):
        d = root / sub
        if not d.exists():
            continue
        for folder in sorted(p for p in d.iterdir() if p.is_dir()):
            files = sorted(ddd_files(folder), key=lambda p: p.name.upper(), reverse=True)
            if not files:
                continue
            latest = None
            expiry = None
            label = folder.name
            m = re.match(r"[CM]_(\d{8})_(\d{4})", files[0].name)
            if m:
                latest = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
            try:
                p = load_file(files[0])
                if isinstance(p, CardFile):
                    h = p.identification.get("holder", {})
                    label = f"{h.get('surname', '')}, {h.get('first_names', '')}"
                    expiry = p.identification.get("card", {}).get("expiry_date")
                else:
                    label = p.vehicle or folder.name
            except Exception:
                pass
            due = latest + timedelta(days=days) if latest else None
            out.append(ArchiveEntry(kind, folder.name, label, latest, files, due, expiry))
    return out


EXPIRY_WARN_DAYS = 183     # warn about 6 months before the driver card expires


def expiry_reminder_due(cfg: dict, card_number: str, expiry: datetime | None,
                        now: datetime | None = None) -> bool:
    """True when the driver card expires within ~6 months and no reminder was shown this month."""
    if not expiry or not card_number:
        return False
    now = now or datetime.now(timezone.utc)
    if expiry - now > timedelta(days=EXPIRY_WARN_DAYS):
        return False
    month = now.strftime("%Y-%m")
    return cfg.get("expiry_reminded", {}).get(card_number) != month


def successor_card(card_number: str, name: str, expiry) -> ArchiveEntry | None:
    """A newer driver card of the same driver in the archive (same 14-digit driver identification
    or same name) that is valid longer than this one."""
    if not isinstance(expiry, datetime):
        return None
    best = None
    for e in scan():
        if e.kind != "Fahrer" or e.key == card_number or not isinstance(e.expiry, datetime):
            continue
        same = (len(card_number) >= 14 and e.key[:14] == card_number[:14]) or (name and e.label == name)
        if same and e.expiry > expiry and (best is None or e.expiry > best.expiry):
            best = e
    return best


def mark_expiry_reminded(cfg: dict, card_number: str, now: datetime | None = None):
    now = now or datetime.now(timezone.utc)
    cfg.setdefault("expiry_reminded", {})[card_number] = now.strftime("%Y-%m")
    save_config(cfg)
