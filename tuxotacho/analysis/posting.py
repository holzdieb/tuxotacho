# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimum wages of other countries for time worked abroad (posting of drivers).

Directive (EU) 2020/1057: a driver is posted to another state, and must get at least that state's
minimum wage there, for cabotage and cross-trade operations. Transit and bilateral operations
(loading or unloading in the state of establishment) are not posting, the home wage applies.

The card tells the country at every moment (places at begin/end of the day, border crossings) and,
on Smart Tachograph 2 cards, where goods were loaded and unloaded. From that:
  * loaded and unloaded in the same foreign state   -> cabotage, posting (certain)
  * loaded and unloaded in two different foreign states -> cross-trade, posting (certain)
  * loaded or unloaded in the state of establishment -> bilateral, no posting
  * time abroad without load/unload entries or with an unknown country -> not decidable, only a hint
"""
from __future__ import annotations

from ..i18n import _, N_
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from ..model import DRIVE, WORK, AVAILABLE

# (valid from, gross per hour in the national currency), newest last
MIN_WAGES = {
    "D": ("EUR", [(date(2024, 1, 1), 12.41), (date(2025, 1, 1), 12.82), (date(2026, 1, 1), 13.90),
                  (date(2027, 1, 1), 14.60)]),
    "NL": ("EUR", [(date(2024, 1, 1), 13.27), (date(2024, 7, 1), 13.68), (date(2025, 1, 1), 14.06),
                   (date(2025, 7, 1), 14.40), (date(2026, 1, 1), 14.71), (date(2026, 7, 1), 14.99),
                   (date(2027, 1, 1), 15.29)]),
    "F": ("EUR", [(date(2024, 1, 1), 11.65), (date(2024, 11, 1), 11.88), (date(2026, 1, 1), 12.31),
                  (date(2026, 12, 1), 12.51)]),
    # Poland fixes a monthly minimum; the hourly minimum rate is used as the reference per hour
    "PL": ("PLN", [(date(2024, 1, 1), 27.70), (date(2024, 7, 1), 28.10), (date(2025, 1, 1), 30.50),
                   (date(2026, 1, 1), 31.40), (date(2027, 1, 1), 32.30)]),
}
# Sector wages from generally binding collective agreements (gross euro per hour). They depend on the
# wage group and years of service, so TuxoTacho only gives a hint with the lowest driver rate.
TARIFFS = {
    "NL": (N_("CAO Beroepsgoederenvervoer, chauffeur schaal C/D ab Stufe 1"),
           [(date(2026, 1, 1), 15.63), (date(2027, 1, 1), 16.25)]),
    "F": (N_("Convention collective des transports routiers, groupe 7 (150 M) bei Einstellung"),
          [(date(2026, 1, 1), 12.43), (date(2027, 1, 1), 12.93)]),
}
PLN_PER_EUR = 4.25          # default exchange rate, can be changed in the settings (cfg "pln_eur")

PAID = (DRIVE, WORK, AVAILABLE)


def minimum(country: str, day: date, pln_per_eur: float = PLN_PER_EUR) -> float | None:
    """Minimum wage per hour in euro, None for countries without a table."""
    if country not in MIN_WAGES:
        return None
    cur, table = MIN_WAGES[country]
    rate = None
    for start, value in table:
        if start <= day:
            rate = value
    if rate is None:
        return None
    return round(rate / pln_per_eur, 2) if cur == "PLN" else rate


# kinds of time
HOME, EXEMPT, POSTED, UNSURE = "home", "exempt", "posted", "unsure"


@dataclass
class MonthPosting:
    home: str
    minutes: dict = field(default_factory=dict)      # (country, kind) -> paid minutes
    operations: dict = field(default_factory=dict)   # country -> set of "cabotage"/"cross-trade"

    def add(self, country: str, kind: str, minutes: float):
        self.minutes[(country, kind)] = self.minutes.get((country, kind), 0) + minutes

    def foreign(self) -> dict:
        """country -> {kind: minutes} for the time abroad."""
        out: dict = {}
        for (c, k), m in self.minutes.items():
            if c != self.home and m >= 1:
                out.setdefault(c, {})[k] = out.get(c, {}).get(k, 0) + m
        return out

    def shortfall(self, hourly: float, day: date, pln_per_eur: float = PLN_PER_EUR) -> tuple[float, float] | None:
        """For an hourly wage: (euro missing for certain, extra euro missing if the undecidable time
        abroad was posting). Every hour counts for itself."""
        base = minimum(self.home, day, pln_per_eur)
        if base is None:
            return None
        sure = extra = 0.0
        for (c, k), m in self.minutes.items():
            h = m / 60
            host = minimum(c, day, pln_per_eur) if c != self.home else None
            due = max(base, host) if k == POSTED and host is not None else base
            sure += h * max(0.0, due - hourly)
            if k == UNSURE and host is not None and host > max(base, hourly):
                extra += h * (host - max(base, hourly))
        return round(sure, 2), round(extra, 2)

    def required(self, day: date, pln_per_eur: float = PLN_PER_EUR) -> tuple[float, float] | None:
        """(euro that must at least be paid, extra euro if all undecidable time abroad was posting)."""
        base = minimum(self.home, day, pln_per_eur)
        if base is None:
            return None
        sure = extra = 0.0
        for (c, k), m in self.minutes.items():
            h = m / 60
            host = minimum(c, day, pln_per_eur) if c != self.home else None
            if k == POSTED and host is not None:
                sure += h * max(base, host)
            else:
                sure += h * base
                if k == UNSURE and host is not None and host > base:
                    extra += h * (host - base)
        return round(sure, 2), round(extra, 2)


def tariff(country: str, day: date) -> tuple[str, float] | None:
    if country not in TARIFFS:
        return None
    label, table = TARIFFS[country]
    rate = None
    for start, value in table:
        if start <= day:
            rate = value
    return (_(label), rate) if rate is not None else None


def tariff_hints(mp: "MonthPosting", hourly: float, day: date, pln_per_eur: float = PLN_PER_EUR) -> list[str]:
    """Hints where a sector wage of the host country could be above the pay for posted time."""
    from .wage import eur
    from ..codes import NATIONS
    names = dict(NATIONS)
    out = []
    for c, kinds in mp.foreign().items():
        t = tariff(c, day)
        mins = kinds.get(POSTED, 0) + kinds.get(UNSURE, 0)
        if t is None or mins < 1:
            continue
        label, rate = t
        legal = minimum(c, day, pln_per_eur) or 0
        paid = max(hourly, legal)
        if rate <= paid:
            continue
        out.append(_("Tariflohn {0}: {1} mindestens {2}/h. Je nach Lohngruppe und Betriebszugehörigkeit könnten "
                     "für {3} h bis zu {4} fehlen.").format(names.get(c, c), label, eur(rate), fmt(mins),
                                                           eur(mins / 60 * (rate - paid))))
    return out


def _country_changes(driver) -> list:
    return sorted(driver.countries, key=lambda c: c[0])


def country_at(changes: list, t: datetime, max_age=timedelta(days=3)) -> str | None:
    found = None
    for when, country in changes:
        if when > t:
            break
        found = (when, country)
    if found is None or t - found[0] > max_age or found[1] in ("", "-", "EC", "EUR"):
        return None
    return found[1]


def operations(driver, changes: list) -> list:
    """(start, end, kind, countries) of transport operations from the load/unload entries.
    kind: "bilateral", "cabotage", "cross-trade" or "unknown"."""
    code = {_("Beladen"): 1, _("Entladen"): 2, _("Be- und Entladen"): 3}
    out = []
    start = start_c = None
    for t, op in sorted(getattr(driver, "loads", []) or []):
        c = code.get(op)
        if c in (2, 3) and start is not None:
            out.append((start, t, start_c, country_at(changes, t)))
            start = None
        if c in (1, 3):
            start, start_c = t, country_at(changes, t)
    return out


def classify(load_c: str | None, unload_c: str | None, home: str) -> str:
    if load_c is None or unload_c is None:
        return "unknown"
    if load_c == home or unload_c == home:
        return "bilateral"
    return "cabotage" if load_c == unload_c else "cross-trade"


def posting_by_month(an, home: str, tz) -> dict:
    """(year, month) -> MonthPosting, months split at local midnight like the monthly summary."""
    driver = an.driver
    changes = _country_changes(driver)
    ops = [(s, e, classify(lc, uc, home)) for s, e, lc, uc in operations(driver, changes)]
    result: dict = {}
    cuts = sorted({t for t, _c in changes} | {t for s, e, _k in ops for t in (s, e)})
    for seg in an.segments:
        if seg.activity not in PAID:
            continue
        points = [seg.start] + [t for t in cuts if seg.start < t < seg.end] + [seg.end]
        for a, b in zip(points, points[1:]):
            # split at local midnight so that every piece lies in one month
            cur = a
            while cur < b:
                loc = cur.astimezone(tz)
                nxt_local = datetime(loc.year, loc.month, loc.day, tzinfo=tz) + timedelta(days=1)
                nxt = min(b, nxt_local.astimezone(cur.tzinfo))
                mins = (nxt - cur).total_seconds() / 60
                country = country_at(changes, cur + (nxt - cur) / 2) or "?"
                mp = result.setdefault((loc.year, loc.month), MonthPosting(home))
                if country == home:
                    kind = HOME
                else:
                    op = next((k for s, e, k in ops if s <= cur and nxt <= e), None)
                    if country == "?" or op in (None, "unknown"):
                        kind = UNSURE
                    elif op == "bilateral":
                        kind = EXEMPT
                    else:
                        kind = POSTED
                        mp.operations.setdefault(country, set()).add(op)
                mp.add(country, kind, mins)
                cur = nxt
    return result


def country_lines(mp: MonthPosting, day: date, pln_per_eur: float = PLN_PER_EUR) -> list[str]:
    """Readable lines for the time abroad in one month."""
    from ..codes import NATIONS
    names = dict(NATIONS)
    from .wage import eur
    lines = []
    for c, kinds in sorted(mp.foreign().items(), key=lambda x: -sum(x[1].values())):
        name = names.get(c, c) if c != "?" else _("Land unbekannt")
        host = minimum(c, day, pln_per_eur)
        rate = _(" · Mindestlohn {0}/h").format(eur(host)) if host is not None else ""
        parts = []
        if kinds.get(POSTED):
            ops = ", ".join(sorted(_("Kabotage") if o == "cabotage" else _("Dreiländerverkehr")
                                   for o in mp.operations.get(c, ())))
            parts.append(_("{0} h Entsendung ({1})").format(fmt(kinds[POSTED]), ops))
        if kinds.get(EXEMPT):
            parts.append(_("{0} h Transit/bilateral").format(fmt(kinds[EXEMPT])))
        if kinds.get(UNSURE):
            parts.append(_("{0} h nicht eindeutig").format(fmt(kinds[UNSURE])))
        lines.append(f"{name}: " + ", ".join(parts) + rate)
    return lines


def fmt(minutes: float) -> str:
    m = int(round(minutes))
    return f"{m // 60}:{m % 60:02d}"
