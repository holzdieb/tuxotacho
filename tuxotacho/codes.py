# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Code tables from Annex 1B / 1C, Appendix 1 (data dictionary)."""
from .i18n import _, N_, table
NATIONS = table([
    ("", N_("keine Angabe")), ("A", N_("Österreich")), ("AL", N_("Albanien")), ("AND", N_("Andorra")),
    ("ARM", N_("Armenien")), ("AZ", N_("Aserbaidschan")), ("B", N_("Belgien")), ("BG", N_("Bulgarien")),
    ("BIH", N_("Bosnien und Herzegowina")), ("BY", N_("Belarus")), ("CH", N_("Schweiz")), ("CY", N_("Zypern")),
    ("CZ", N_("Tschechien")), ("D", N_("Deutschland")), ("DK", N_("Dänemark")), ("E", N_("Spanien")),
    ("EST", N_("Estland")), ("F", N_("Frankreich")), ("FIN", N_("Finnland")), ("FL", N_("Liechtenstein")),
    ("FO", N_("Färöer")), ("UK", N_("Vereinigtes Königreich")), ("GE", N_("Georgien")), ("GR", N_("Griechenland")),
    ("H", N_("Ungarn")), ("HR", N_("Kroatien")), ("I", N_("Italien")), ("IRL", N_("Irland")),
    ("IS", N_("Island")), ("KZ", N_("Kasachstan")), ("L", N_("Luxemburg")), ("LT", N_("Litauen")),
    ("LV", N_("Lettland")), ("M", N_("Malta")), ("MC", N_("Monaco")), ("MD", N_("Moldau")),
    ("MK", N_("Nordmazedonien")), ("N", N_("Norwegen")), ("NL", N_("Niederlande")), ("P", N_("Portugal")),
    ("PL", N_("Polen")), ("RO", N_("Rumänien")), ("RSM", N_("San Marino")), ("RUS", N_("Russland")),
    ("S", N_("Schweden")), ("SK", N_("Slowakei")), ("SLO", N_("Slowenien")), ("TM", N_("Turkmenistan")),
    ("TR", N_("Türkei")), ("UA", N_("Ukraine")), ("V", N_("Vatikanstadt")), ("YU", N_("Jugoslawien")),
    ("MNE", N_("Montenegro")), ("SRB", N_("Serbien")), ("UZ", N_("Usbekistan")), ("TJ", N_("Tadschikistan")),
    ("KG", N_("Kirgisistan")), ("TN", N_("Tunesien")), ("MA", N_("Marokko")),
])


def nation(code: int) -> str:
    if code < len(NATIONS):
        return NATIONS[code][0] or "-"
    if code == 0xFD:
        return "EC"
    if code == 0xFE:
        return "EUR"
    if code == 0xFF:
        return "WLD"
    return f"?{code:02X}"


def nation_name(code: int) -> str:
    if code < len(NATIONS):
        return NATIONS[code][1]
    return {0xFD: _("Europäische Gemeinschaft"), 0xFE: _("Europa (nicht EG)"), 0xFF: _("außerhalb Europas")}.get(
        code, f"unbekannt ({code})")


EQUIPMENT = table({0: N_("reserviert"), 1: N_("Fahrerkarte"), 2: N_("Werkstattkarte"), 3: N_("Kontrollkarte"),
             4: N_("Unternehmenskarte"), 5: N_("Herstellerkarte"), 6: N_("Fahrzeugeinheit"), 7: N_("Weggeber"),
             8: N_("GNSS-Empfänger"), 9: N_("Fernkommunikationsmodul"), 10: "ITS-Schnittstelle",
             11: N_("Plombe"), 12: "EGF", 13: N_("Kalibrierungsgerät")})

EVENT_TYPES = table({
    0x00: N_("Allgemeines Ereignis"),
    0x01: N_("Einstecken einer ungültigen Karte"),
    0x02: N_("Kartenkonflikt"),
    0x03: N_("Zeitüberlappung"),
    0x04: N_("Fahren ohne geeignete Karte"),
    0x05: N_("Karte während der Fahrt eingesteckt"),
    0x06: N_("Letzter Kartenvorgang nicht korrekt abgeschlossen"),
    0x07: N_("Geschwindigkeitsüberschreitung"),
    0x08: N_("Unterbrechung der Stromversorgung"),
    0x09: N_("Fehler Weg- und Geschwindigkeitsdaten"),
    0x0A: N_("Datenkonflikt Fahrzeugbewegung"),
    0x0B: N_("Zeitkonflikt (GNSS)"),
    0x0C: N_("Kommunikationsfehler Fernkommunikation"),
    0x0D: N_("Keine Positionsdaten vom GNSS-Empfänger"),
    0x0E: N_("Kommunikationsfehler externer GNSS-Empfänger"),
    0x10: N_("Sicherheitsverletzung Fahrzeugeinheit"),
    0x11: N_("Authentisierungsfehler Weggeber"),
    0x12: N_("Authentisierungsfehler Fahrtenschreiberkarte"),
    0x13: N_("Unbefugter Wechsel des Weggebers"),
    0x14: N_("Integritätsfehler Karteneingabe"),
    0x15: N_("Integritätsfehler gespeicherte Daten"),
    0x16: N_("Fehler interne Datenübertragung"),
    0x17: N_("Unbefugtes Öffnen des Gehäuses"),
    0x18: "Hardware-Manipulation",
    0x19: N_("Manipulationserkennung GNSS"),
    0x1A: N_("Authentisierungsfehler externer GNSS-Empfänger"),
    0x1B: N_("Zertifikat externer GNSS-Empfänger abgelaufen"),
    0x20: N_("Sicherheitsverletzung Weggeber"),
    0x21: N_("Authentisierungsfehler (Weggeber)"),
    0x22: N_("Integritätsfehler gespeicherte Daten (Weggeber)"),
    0x23: N_("Fehler interne Datenübertragung (Weggeber)"),
    0x24: N_("Unbefugtes Öffnen des Gehäuses (Weggeber)"),
    0x25: N_("Hardware-Manipulation (Weggeber)"),
    0x30: N_("Gerätefehler"),
    0x31: N_("Interner Fehler Fahrzeugeinheit"),
    0x32: N_("Druckerfehler"),
    0x33: N_("Anzeigefehler"),
    0x34: N_("Fehler beim Herunterladen"),
    0x35: N_("Weggeberfehler"),
    0x36: N_("Interner GNSS-Empfänger"),
    0x37: N_("Externer GNSS-Empfänger"),
    0x38: N_("Fernkommunikationsmodul"),
    0x39: "ITS-Schnittstelle",
    0x40: N_("Kartenfehler"),
})


def event_type(code: int) -> str:
    if code in EVENT_TYPES:
        return EVENT_TYPES[code]
    if code >= 0x80:
        return _('Herstellerspezifisch (0x{0:02X})').format(code)
    return _('Ereignis 0x{0:02X}').format(code)


EVENT_PURPOSE = table({
    0: N_("eines der 10 letzten Ereignisse/Störungen"),
    1: N_("längstes Ereignis an einem der letzten 10 Tage"),
    2: N_("eines der 5 längsten Ereignisse der letzten 365 Tage"),
    3: N_("letztes Ereignis an einem der letzten 10 Tage"),
    4: N_("schwerstes Ereignis an einem der letzten 10 Tage"),
    5: N_("eines der 5 schwersten Ereignisse der letzten 365 Tage"),
    6: N_("erstes Ereignis nach der letzten Kalibrierung"),
    7: N_("aktives/andauerndes Ereignis"),
})

SPECIFIC_CONDITIONS = table({
    1: N_("Out of scope – Beginn"),
    2: N_("Out of scope – Ende"),
    3: N_("Fähre/Zug – Beginn"),
    4: N_("Fähre/Zug – Ende"),
})

CALIBRATION_PURPOSE = table({
    0: N_("reserviert"), 1: N_("Aktivierung"), 2: N_("Ersteinbau"), 3: N_("Einbau"),
    4: N_("Nachprüfung"), 5: N_("Eintrag amtliches Kennzeichen durch Unternehmen"),
    6: N_("Zeiteinstellung ohne Kalibrierung"), 7: N_("Änderung Ladungsart-Voreinstellung"),
})

PLACE_ENTRY = table({
    0: N_("Beginn (Karte eingesteckt / Eingabe)"),
    1: N_("Ende (Karte entnommen / Eingabe)"),
    2: N_("Beginn, manuell eingegeben"),
    3: N_("Ende, manuell eingegeben"),
    4: N_("Beginn, von FE angenommen"),
    5: N_("Ende, von FE angenommen"),
    6: N_("Beginn, GNSS-Position"),
    7: N_("Ende, GNSS-Position"),
})

ACTIVITY_NAMES = table({0: N_("Ruhezeit/Pause"), 1: N_("Bereitschaft"), 2: N_("Arbeit"), 3: N_("Lenken"), 4: N_("unbekannt")})

MANUFACTURERS = table({
    0x00: N_("keine Angabe"), 0x10: N_("Actia"), 0x11: N_("Security Printing and Systems"), 0x12: N_("Austria Card"),
    0x13: "AKD", 0x15: "ASELSAN", 0x17: N_("Real Casa de la Moneda"), 0x18: "BARBÉ", 0x20: "CETIS",
    0x21: "certSIGN", 0x22: N_("RUE Cryptotech"), 0x23: "CMT", 0x24: N_("Pars Ar-Ge"), 0x28: N_("Datakom"),
    0x29: "DVLA", 0x30: N_("IDEMIA NL"), 0x32: "intellic", 0x38: "FNMT", 0x39: N_("First Print Yard"),
    0x40: "Giesecke+Devrient", 0x43: N_("Giesecke+Devrient GB"), 0x44: N_("Giesecke+Devrient sa/nv"),
    0x45: "GrafoCARD", 0x48: N_("Hungarian Banknote Printing"), 0x50: N_("Imprimerie Nationale"),
    0x51: "INCM", 0x52: "InfoCamere", 0x60: N_("IDEMIA / Bundesdruckerei-Personalisierung"), 0x61: "KazTACHOnet", 0x68: "LESIKAR", 0x69: "LEDA-SL",
    0x78: N_("NAP automotive"), 0x81: N_("Morpho e-documents / ORGA"), 0x82: N_("ORGA Zelenograd"),
    0x84: N_("ORGA Kartensysteme"), 0x88: N_("Asseco CZ"), 0x89: "PWPW", 0x8A: N_("Pasaco"),
    0x98: "TahoNetSoft", 0xA1: N_("Continental (VDO)"), 0xA2: N_("Stoneridge Electronics"), 0xA3: N_("Gemalto"),
    0xA4: "3M", 0xA5: "STMicroelectronics", 0xA6: N_("Státní tiskárna cenin"), 0xAB: "T-Systems",
    0xAC: N_("Gemalto AG / Trüb"), 0xAD: N_("Trüb Baltic"), 0xAE: "TEMPEST", 0xAF: "Trueb-DEMAX",
    0xB0: "TAYROL", 0xB1: N_("Lodvila"), 0xD8: "TOBB", 0xE0: N_("Turker Roll Paper"),
})


def manufacturer(code: int) -> str:
    return MANUFACTURERS.get(code, f"Hersteller 0x{code:02X}")


def control_type(v: int) -> str:
    parts = []
    if v & 0x80:
        parts.append(_("Karte heruntergeladen"))
    if v & 0x40:
        parts.append(_("FE heruntergeladen"))
    if v & 0x20:
        parts.append(_("Ausdruck"))
    if v & 0x10:
        parts.append(_("Anzeige"))
    if v & 0x08:
        parts.append(_("Straßenkontrolle"))
    return ", ".join(parts) or "-"
