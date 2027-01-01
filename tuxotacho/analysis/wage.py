# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimum wage check (Mindestlohngesetz) per month.

Paid working time is driving + other work + availability: under the MiLoG availability
(Bereitschaftszeit) has to be paid with at least the minimum wage, too.
"""
from __future__ import annotations

from ..i18n import _, N_, table
from dataclasses import dataclass
from datetime import date

# (valid from, euro per hour), newest last
MIN_WAGE = [
    (date(2024, 1, 1), 12.41),
    (date(2025, 1, 1), 12.82),
    (date(2026, 1, 1), 13.90),
    (date(2027, 1, 1), 14.60),
]

PAY_TYPES = table({"": N_("keine Angabe"), "hourly": N_("Stundenlohn brutto"), "monthly": N_("Festgehalt brutto im Monat")})


def minimum_wage(year: int, month: int) -> float | None:
    day = date(year, month, 1)
    rate = None
    for start, eur in MIN_WAGE:
        if start <= day:
            rate = eur
    return rate


@dataclass
class WageCheck:
    status: str            # "ok", "low", "partial", "none"
    minimum: float | None
    hourly: float | None   # effective gross hourly wage (None for an hourly wage above the minimum)
    hours: float
    missing: float = 0.0   # euro below the minimum for the whole month

    @property
    def text(self) -> str:
        if self.status == "none" or self.minimum is None:
            return ""
        mw = eur(self.minimum)
        if self.status == "partial":
            return _("Monat nicht vollständig in den Daten – Festgehalt wird erst für ganze Monate geprüft")
        if self.status == "ok" and self.hourly is None:
            return _("✔ Stundenlohn über dem Mindestlohn ({0}/h)").format(mw)
        if self.status == "ok":
            return _("✔ {0}/h – Mindestlohn {1}/h eingehalten").format(eur(self.hourly), mw)
        return _("✘ nur {0}/h – unter dem Mindestlohn von {1}/h, es fehlen {2}").format(
            eur(self.hourly), mw, eur(self.missing))


def eur(v: float) -> str:
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def check(pay: dict | None, year: int, month: int, paid_minutes: int, partial: bool = False) -> WageCheck:
    """pay: {"type": "hourly"|"monthly", "amount": gross euro}."""
    minimum = minimum_wage(year, month)
    hours = paid_minutes / 60
    if not pay or not pay.get("type") or not pay.get("amount") or minimum is None:
        return WageCheck("none", minimum, None, hours)
    amount = float(pay["amount"])
    if pay["type"] == "hourly":
        if amount >= minimum:
            return WageCheck("ok", minimum, None, hours)
        return WageCheck("low", minimum, amount, hours, round((minimum - amount) * hours, 2))
    if partial:
        return WageCheck("partial", minimum, None, hours)
    if hours <= 0:
        return WageCheck("none", minimum, None, hours)
    effective = amount / hours
    if effective >= minimum:
        return WageCheck("ok", minimum, round(effective, 2), hours)
    return WageCheck("low", minimum, round(effective, 2), hours, round(minimum * hours - amount, 2))
