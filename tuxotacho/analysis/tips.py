# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Suggestions for the driver: what to do better, in plain words.

Built from the violations and hints of the analysis and from simple statistics of the
recorded activities.  Each tip says what was noticed, why it matters and what to do.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ..i18n import _
from ..model import AVAILABLE, WORK, DRIVE, fmt_minutes
from .engine import Analysis, H

GOOD, NOTE, WARN = "good", "note", "warn"


@dataclass
class Tip:
    level: str          # good / note / warn
    title: str
    text: str
    count: int = 0
    rules: tuple = ()   # violation rules the tip is about (for "show")


def tips(an: Analysis, since: datetime | None = None) -> list[Tip]:
    def inside(v):
        return since is None or (v.end or v.start) > since

    vs = [v for v in an.violations if inside(v)]

    def n(*rules):
        return sum(1 for v in vs if v.rule in rules)

    segs = [s for s in an.segments if since is None or s.end > since]
    work = sum(s.minutes for s in segs if s.activity == WORK)
    avail = sum(s.minutes for s in segs if s.activity == AVAILABLE)
    drive = sum(s.minutes for s in segs if s.activity == DRIVE)
    out: list[Tip] = []

    c = n("PAUSE-LADEN")
    if c:
        out.append(Tip(WARN, _("Pause beim Be- und Entladen"), _(
            "{0}× ist eine Pause zwischen zwei Arbeitsblöcken gebucht oder während laut Karte be- oder entladen "
            "wurde. Eine Pause zählt nur, wenn du dich in der Zeit wirklich erholst. Wer an der Rampe hilft, die "
            "Ladung sichert, überwacht oder Papiere macht, arbeitet. Bei einer Kontrolle kann so eine Pause "
            "aberkannt werden, dann fehlt sie dir. Tipp: Beim Be- und Entladen „Andere Arbeit“ (gekreuzte Hämmer) wählen "
            "und die Pause erst danach machen, wenn du wirklich Ruhe hast.").format(c), c, ("PAUSE-LADEN",)))

    c_arbzg = n("ArbZG-3", "ArbZG-21a")
    if work > 0 and avail < 0.05 * (work + avail) and (c_arbzg or work > 0.3 * (work + drive)):
        out.append(Tip(NOTE, _("Wartezeiten als Bereitschaft buchen"), _(
            "Bereitschaft ist kaum gebucht ({0} h), andere Arbeit dagegen {1} h. Musst du warten und weißt "
            "vorher ungefähr, wie lange (an der Rampe, beim Zoll, an der Grenze, auf die Fähre), dann ist das "
            "Bereitschaft (Quadrat mit Schrägstrich). Bereitschaft zählt nicht als Arbeitszeit nach dem "
            "Arbeitszeitgesetz und hilft so gegen Überschreitungen der 10 h am Tag oder 60 h in der Woche. Sie "
            "ist aber auch keine Pause: Wer wirklich frei hat, bucht Pause.").format(
                fmt_minutes(avail), fmt_minutes(work)) + (" " + _("Im Zeitraum gab es {0} Überschreitungen der Arbeitszeit.").format(c_arbzg) if c_arbzg else ""),
            c_arbzg, ("ArbZG-3", "ArbZG-21a")))

    c = n("561-7")
    if c:
        out.append(Tip(WARN, _("Lenkzeitunterbrechung"), _(
            "{0}× wurde länger als 4:30 h ohne ausreichende Pause gelenkt. Nach spätestens 4:30 h Lenkzeit "
            "brauchst du 45 min Pause. Du kannst sie teilen, aber nur in dieser Reihenfolge: erst mindestens "
            "15 min, dann mindestens 30 min. Tipp: Plane die Pause schon bei etwa 4 h ein, dann bleibt Luft "
            "für Stau oder einen besetzten Parkplatz.").format(c), c, ("561-7",)))

    c = n("ABF")
    if c:
        out.append(Tip(NOTE, _("Abfahrtskontrolle"), _(
            "{0}× ist vor der ersten Fahrt kaum „Andere Arbeit“ gebucht. Die Abfahrtskontrolle (Licht, Reifen, "
            "Ladungssicherung, Papiere) ist Arbeitszeit. Fehlt sie auf der Karte, kann das bei einer Kontrolle "
            "oder nach einem Unfall Fragen aufwerfen. Tipp: Nach dem Stecken der Karte „Andere Arbeit“ lassen und "
            "die Kontrolle in Ruhe machen, empfohlen sind 10 bis 15 Minuten.").format(c), c, ("ABF",)))

    c = n("561-6.1")
    if c:
        out.append(Tip(WARN, _("Tageslenkzeit"), _(
            "{0}× war die Tageslenkzeit zu lang. Erlaubt sind 9 h, zweimal pro Woche 10 h. Tipp: Die Restzeiten in "
            "der Übersicht zeigen dir, wie viel heute noch geht.").format(c), c, ("561-6.1",)))

    c = n("561-8.2", "561-8.4", "561-8.5")
    if c:
        out.append(Tip(WARN, _("Tägliche Ruhezeit"), _(
            "{0}× war die tägliche Ruhezeit zu kurz. Sie muss innerhalb von 24 h nach Schichtbeginn liegen: "
            "11 h, höchstens dreimal zwischen zwei Wochenruhen 9 h, oder geteilt 3 h + 9 h. Tipp: Rechne vom "
            "Beginn der Schicht 24 h weiter, bis dahin muss die Ruhezeit fertig sein.").format(c), c,
            ("561-8.2", "561-8.4", "561-8.5")))

    c = n("561-8.6", "561-8.6b")
    if c:
        out.append(Tip(WARN, _("Wöchentliche Ruhezeit"), _(
            "{0}× gab es Probleme mit der Wochenruhe (zu spät, zweimal verkürzt oder Ausgleich fehlt). Spätestens "
            "nach sechs 24-Stunden-Zeiträumen ist eine Wochenruhe fällig. Wird sie auf 24 h verkürzt, muss die "
            "fehlende Zeit bis zum Ende der dritten Folgewoche an eine Ruhezeit von mindestens 9 h angehängt "
            "werden.").format(c), c, ("561-8.6", "561-8.6b")))

    c = n("ArbZG-4")
    if c:
        out.append(Tip(WARN, _("Ruhepausen nach dem Arbeitszeitgesetz"), _(
            "{0}× fehlte eine Ruhepause nach § 4 ArbZG. Spätestens nach 6 h Arbeit (Lenken und andere Arbeit "
            "zusammen) brauchst du eine Pause, ab 6 h Arbeit am Tag 30 min, ab 9 h 45 min. Nur Pausen ab 15 min "
            "zählen.").format(c), c, ("ArbZG-4",)))

    c = n("DATA-GAP")
    if c:
        out.append(Tip(NOTE, _("Lücken ohne Kartendaten"), _(
            "{0}× gibt es mitten im Zeitraum Zeiten ohne Kartendaten und ohne Nachtrag. Das lässt sich beim nächs"
            "ten Stecken der Karte nachholen: Urlaub, Krankheit, freie Tage und Ruhe einfach als Pause/Ruhezeit ("
            "Bett) nachtragen. Nur wenn du ohne Fahrzeug gearbeitet hast (z. B. im Lager), gehört das als „Andere"
            " Arbeit“ in den Nachtrag. So ist die Lücke bei einer Kontrolle erklärt (Art. 34 Abs. 3 VO (EU) 165/2014).").format(c), c,
            ("DATA-GAP",)))

    c = n("DL-28")
    if c:
        out.append(Tip(NOTE, _("Karte regelmäßig auslesen"), _(
            "Die Karte wurde nicht innerhalb von 28 Tagen ausgelesen. Der Unternehmer muss die Daten spätestens "
            "alle 28 Tage sichern (§ 2 Abs. 5 FPersV)."), c, ("DL-28",)))

    if not any(t.level == WARN for t in out):
        out.insert(0, Tip(GOOD, _("Gut gemacht"), _(
            "Im Zeitraum gibt es keine Verstöße gegen Lenk-, Ruhe- und Pausenzeiten. Weiter so!")))
    return out
