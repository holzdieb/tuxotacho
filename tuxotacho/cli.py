# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Command line interface: tuxotacho <command> ..."""
from __future__ import annotations

from .i18n import _

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .analysis.engine import analyse, Settings
from .signature import verify
from .binreader import to_jsonable
from .model import fmt_minutes
from .parsers import load_file, CardFile, VuFile, ParseError
from .report import html_report, fdt, tzinfo


def settings_from(args) -> Settings:
    st = Settings()
    if getattr(args, "unknown_not_rest", False):
        st.unknown_as_rest = False
    if getattr(args, "no_arbzg", False):
        st.check_arbzg = False
    if getattr(args, "international", False):
        st.international_derogation = True
    dep = getattr(args, "departure_check", None)
    if dep is not None:
        st.departure_check_min = dep
    return st


def drivers_of(parsed):
    if isinstance(parsed, CardFile):
        return [parsed.to_driver()]
    return parsed.drivers()


def cmd_info(args):
    p = load_file(args.file)
    tz = tzinfo(args.tz)
    if isinstance(p, CardFile):
        ident = p.identification
        print(_('Fahrerkarte  {0}').format(p.generation_label))
        print(_('  Inhaber:    {0}, {1}').format(ident.get('holder', {}).get('surname'), ident.get('holder', {}).get('first_names')))
        print(_('  Karte:      {0}  ({1})').format(ident.get('card', {}).get('card_number'), ident.get('card', {}).get('issuing_state')))
        print(_('  Gültig bis: {0}').format(fdt(ident.get('card', {}).get('expiry_date'), tz)))
        dl = p.best("Card_Download") or {}
        print(_('  Letzter Download: {0}').format(fdt(dl.get('last_download'), tz)))
        days = (p.best('Driver_Activity_Data') or {}).get('days', [])
        if days:
            print(_('  Tätigkeitsdaten: {0} Tage, {1:%d.%m.%Y} – {2:%d.%m.%Y}').format(len(days), days[0].date, days[-1].date))
        print(_('  Ereignisse: {0}, Störungen: {1}, Fahrzeuge: {2}').format(len(p.best('Events_Data') or []), len(p.best('Faults_Data') or []), len(p.best('Vehicles_Used') or [])))
        sig = verify(p)
        print(_('  Signaturen: {0}. {1}').format(sig.label, sig.detail))
    else:
        print(_('Fahrtenschreiber  {0}').format(p.generation_label))
        ident = p.technical.get("identification", {})
        print(_('  Hersteller: {0}  Software {1}').format(ident.get('manufacturer_name', '-'), ident.get('software_version', '')))
        print(_('  Fahrzeug:   {0}  FIN {1}').format(p.vehicle, p.overview.get('vin', '')))
        print(_('  Zeitraum:   {0} – {1}').format(fdt(p.overview.get('downloadable_from'), tz), fdt(p.overview.get('downloadable_to'), tz)))
        print(_('  Tage: {0}, Ereignisse: {1}, Störungen: {2}').format(len(p.activities), len(p.events['events']), len(p.events['faults'])))
        sig = verify(p)
        print(_('  Signaturen: {0}. {1}').format(sig.label, sig.detail))
        for d in p.drivers():
            print(_('  Fahrer: {0} ({1})').format(d.display_name, d.card_number or 'ohne Karte'))
    for e in p.errors:
        print("  WARNUNG:", e)


def cmd_analyse(args):
    p = load_file(args.file)
    st = settings_from(args)
    tz = tzinfo(args.tz)
    for d in drivers_of(p):
        an = analyse(d, st)
        print(f"\n== {d.display_name} ({d.card_number or '-'}) ==")
        if an.period:
            print(_('Zeitraum {0} – {1}, {2} Arbeitstage').format(fdt(an.period[0], tz), fdt(an.period[1], tz), len(an.shifts)))
        if not an.violations:
            print(_("Keine Verstöße."))
        for v in an.violations:
            print(f"[{v.category:5}] {fdt(v.start, tz)}  {v.title}: {v.text}")


def cmd_json(args):
    p = load_file(args.file)
    if isinstance(p, CardFile):
        out = {"type": "card", "generation": p.generation, "data": p.data, "errors": p.errors}
    else:
        out = {"type": "vu", "generation": p.generation, "overview": p.overview, "activities": p.activities,
               "events": p.events, "technical": p.technical, "errors": p.errors}

    def default(o):
        if hasattr(o, "__dict__"):
            return to_jsonable(o.__dict__)
        return str(o)
    json.dump(to_jsonable(out), sys.stdout, indent=1, ensure_ascii=False, default=default)


def cmd_report(args):
    p = load_file(args.file)
    st = settings_from(args)
    for i, d in enumerate(drivers_of(p)):
        an = analyse(d, st)
        html = html_report(an, args.tz)
        out = Path(args.output) if args.output else Path(args.file).with_suffix(".html")
        if i:
            out = out.with_name(f"{out.stem}_{i}{out.suffix}")
        out.write_text(html, encoding="utf-8")
        print(_("Bericht:"), out)


def cmd_readers(args):
    from .card.reader import list_readers
    for r in list_readers():
        print(r)


def cmd_read(args):
    from .card.reader import CardSession
    from .parsers import load_bytes
    from . import archive
    s = CardSession(args.reader)

    def prog(i, n, label):
        print(f"\r[{i:2}/{n}] {label:30}", end="", flush=True)
    from .card.reader import write_log, log_path
    try:
        res = s.download(mark_download=not args.no_mark, progress=prog)
    except Exception as e:
        s.log.append(f"FEHLER: {e}")
        print(_('\nProtokoll: {0}').format(log_path()))
        raise
    finally:
        write_log(s.log)
        s.disconnect()
    print()
    parsed = load_bytes(res.data)
    path = archive.store(res.data, parsed, res.timestamp)
    if args.output:
        out = Path(args.output)
        if out.is_dir():
            out = out / path.name
        out.write_bytes(res.data)
        print(_("Gespeichert:"), out)
    print(_("Archiv:"), path)
    for w in res.warnings:
        print(_("Hinweis:"), w)
    if args.no_mark:
        print(_("Download-Vermerk wurde NICHT auf die Karte geschrieben."))
    else:
        for k, v in res.download_marked.items():
            print(_('Download-Vermerk {0}: {1}').format(k, 'geschrieben' if v is True else v))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    from . import archive
    from .errorlog import setup as setup_errorlog
    archive.migrate_from_tacholinux()
    setup_errorlog()
    if argv and not argv[0].startswith("-") and Path(argv[0]).is_file():
        from .gui.app import run
        return run([sys.argv[0]] + argv)
    ap = argparse.ArgumentParser(prog="tuxotacho", description=_("Fahrerkarten und Fahrtenschreiber auslesen und auswerten"))
    ap.add_argument("--version", action="version", version=__version__)
    ap.add_argument("--tz", default="Europe/Berlin", help=_("Zeitzone für die Anzeige (Standard Europe/Berlin)"))
    sub = ap.add_subparsers(dest="cmd")

    def common(p):
        p.add_argument("--unknown-not-rest", action="store_true", help=_("Zeiten ohne Daten nicht als Ruhezeit werten"))
        p.add_argument("--no-arbzg", action="store_true", help=_("Arbeitszeitgesetz nicht prüfen"))
        p.add_argument("--international", action="store_true",
                       help=_("Ausnahme grenzüberschreitender Güterverkehr (2 reduzierte Wochenruhezeiten)"))
        p.add_argument("--departure-check", type=int, metavar="MIN",
                       help=_("Mindestdauer andere Arbeit vor der ersten Fahrt (Abfahrtskontrolle, 0 = aus, Standard 10)"))

    p = sub.add_parser("info", help=_("Kurzinfo zu einer .DDD-Datei")); p.add_argument("file"); p.set_defaults(fn=cmd_info)
    p = sub.add_parser("analyse", help=_("Verstöße auswerten")); p.add_argument("file"); common(p); p.set_defaults(fn=cmd_analyse)
    p = sub.add_parser("report", help=_("HTML-Bericht erzeugen")); p.add_argument("file"); p.add_argument("-o", "--output")
    common(p); p.set_defaults(fn=cmd_report)
    p = sub.add_parser("json", help=_("Alle Daten als JSON ausgeben")); p.add_argument("file"); p.set_defaults(fn=cmd_json)
    p = sub.add_parser("readers", help=_("Kartenleser auflisten")); p.set_defaults(fn=cmd_readers)
    p = sub.add_parser("read", help=_("Fahrerkarte auslesen"))
    p.add_argument("--reader"); p.add_argument("-o", "--output")
    p.add_argument("--no-mark", action="store_true", help=_("Download-Vermerk nicht auf die Karte schreiben"))
    p.set_defaults(fn=cmd_read)
    args = ap.parse_args(argv)
    if not getattr(args, "fn", None):
        from .gui.app import run
        return run()
    try:
        args.fn(args)
    except ParseError as e:
        print(_("Fehler:"), e, file=sys.stderr)
        return 2
    except Exception as e:  # card errors etc.
        if type(e).__name__ in ("CardError", "FileNotFound"):
            print(_("Kartenfehler:"), e, file=sys.stderr)
            return 3
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
