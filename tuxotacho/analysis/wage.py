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
    required: float | None = None   # euro due with the minimum wages of the countries (time abroad)
    unsure: float = 0.0    # extra euro if the undecidable time abroad was posting
    abroad: list | None = None      # readable lines about the time abroad
    tariffs: list | None = None     # hints about sector wages of the host countries

    @property
    def text(self) -> str:
        if self.status == "none" or self.minimum is None:
            return ""
        mw = eur(self.minimum)
        if self.status == "partial":
            return _("Monat nicht vollständig in den Daten – Festgehalt wird erst für ganze Monate geprüft")
        if self.required is not None:
            if self.status == "low":
                return _("✘ {0} unter dem Mindestlohn (Heimatland und Entsendungen: mindestens {1})").format(
                    eur(self.missing), eur(self.required))
            return _("✔ Mindestlohn eingehalten (mit Entsendungen mindestens {0})").format(eur(self.required))
        if self.status == "ok" and self.hourly is None:
            return _("✔ Stundenlohn über dem Mindestlohn ({0}/h)").format(mw)
        if self.status == "ok":
            return _("✔ {0}/h – Mindestlohn {1}/h eingehalten").format(eur(self.hourly), mw)
        return _("✘ nur {0}/h – unter dem Mindestlohn von {1}/h, es fehlen {2}").format(
            eur(self.hourly), mw, eur(self.missing))

    @property
    def hint(self) -> str:
        """Hint when the pay might be too low if undecidable time abroad was posting."""
        if self.status != "ok" or self.unsure < 1:
            return ""
        return _("Hinweis: Falls die nicht eindeutige Zeit im Ausland Kabotage oder Dreiländerverkehr war, "
                 "könnten bis zu {0} fehlen.").format(eur(self.unsure))


def eur(v: float) -> str:
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def check(pay: dict | None, year: int, month: int, paid_minutes: int, partial: bool = False,
          posting=None, pln_per_eur: float | None = None) -> WageCheck:
    """pay: {"type": "hourly"|"monthly", "amount": gross euro}.
    posting: MonthPosting of the month (time abroad), see analysis/posting.py."""
    minimum = minimum_wage(year, month)
    hours = paid_minutes / 60
    if not pay or not pay.get("type") or not pay.get("amount") or minimum is None:
        return WageCheck("none", minimum, None, hours)
    amount = float(pay["amount"])
    if posting is not None and posting.foreign():
        return _check_abroad(pay["type"], amount, year, month, hours, partial, posting, pln_per_eur)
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


def _check_abroad(kind: str, amount: float, year: int, month: int, hours: float, partial: bool,
                  posting, pln_per_eur: float | None) -> WageCheck:
    from .posting import PLN_PER_EUR, country_lines, minimum as country_minimum, tariff_hints
    day = date(year, month, 1)
    rate = pln_per_eur or PLN_PER_EUR
    minimum = country_minimum(posting.home, day, rate)
    lines = country_lines(posting, day, rate)
    due = posting.required(day, rate)
    if due is None or minimum is None:
        return WageCheck("none", minimum, None, hours, abroad=lines)
    required, unsure = due
    if kind != "hourly" and partial:
        return WageCheck("partial", minimum, None, hours, abroad=lines)
    paid_hours = sum(posting.minutes.values()) / 60
    if kind == "hourly":
        tariffs = tariff_hints(posting, amount, day, rate)
        missing, extra = posting.shortfall(amount, day, rate)
        if missing > 0:
            return WageCheck("low", minimum, amount, hours, missing, required=required, unsure=extra, abroad=lines,
                             tariffs=tariffs)
        return WageCheck("ok", minimum, amount, hours, required=required, unsure=extra, abroad=lines,
                         tariffs=tariffs)
    paid = amount
    hourly = round(amount / paid_hours, 2) if paid_hours else None
    tariffs = tariff_hints(posting, hourly or 0.0, day, rate)
    if paid + 0.005 >= required:
        extra = round(min(unsure, required + unsure - paid), 2) if paid < required + unsure else 0.0
        return WageCheck("ok", minimum, hourly, hours, required=required, unsure=max(0.0, extra), abroad=lines,
                         tariffs=tariffs)
    return WageCheck("low", minimum, hourly, hours, round(required - paid, 2), required=required,
                     unsure=unsure, abroad=lines, tariffs=tariffs)
