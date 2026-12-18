# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Code tables from Annex 1B / 1C, Appendix 1 (data dictionary)."""
from .i18n import _

NATIONS = [
    ("", _("keine Angabe")), ("A", _("Österreich")), ("AL", _("Albanien")), ("AND", _("Andorra")),
    ("ARM", _("Armenien")), ("AZ", _("Aserbaidschan")), ("B", _("Belgien")), ("BG", _("Bulgarien")),
    ("BIH", _("Bosnien und Herzegowina")), ("BY", _("Belarus")), ("CH", _("Schweiz")), ("CY", _("Zypern")),
    ("CZ", _("Tschechien")), ("D", _("Deutschland")), ("DK", _("Dänemark")), ("E", _("Spanien")),
    ("EST", _("Estland")), ("F", _("Frankreich")), ("FIN", _("Finnland")), ("FL", _("Liechtenstein")),
    ("FO", _("Färöer")), ("UK", _("Vereinigtes Königreich")), ("GE", _("Georgien")), ("GR", _("Griechenland")),
    ("H", _("Ungarn")), ("HR", _("Kroatien")), ("I", _("Italien")), ("IRL", _("Irland")),
    ("IS", _("Island")), ("KZ", _("Kasachstan")), ("L", _("Luxemburg")), ("LT", _("Litauen")),
    ("LV", _("Lettland")), ("M", _("Malta")), ("MC", _("Monaco")), ("MD", _("Moldau")),
    ("MK", _("Nordmazedonien")), ("N", _("Norwegen")), ("NL", _("Niederlande")), ("P", _("Portugal")),
    ("PL", _("Polen")), ("RO", _("Rumänien")), ("RSM", _("San Marino")), ("RUS", _("Russland")),
    ("S", _("Schweden")), ("SK", _("Slowakei")), ("SLO", _("Slowenien")), ("TM", _("Turkmenistan")),
    ("TR", _("Türkei")), ("UA", _("Ukraine")), ("V", _("Vatikanstadt")), ("YU", _("Jugoslawien")),
    ("MNE", _("Montenegro")), ("SRB", _("Serbien")), ("UZ", _("Usbekistan")), ("TJ", _("Tadschikistan")),
    ("KG", _("Kirgisistan")), ("TN", _("Tunesien")), ("MA", _("Marokko")),
]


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


EQUIPMENT = {0: _("reserviert"), 1: _("Fahrerkarte"), 2: _("Werkstattkarte"), 3: _("Kontrollkarte"),
             4: _("Unternehmenskarte"), 5: _("Herstellerkarte"), 6: _("Fahrzeugeinheit"), 7: _("Weggeber"),
             8: _("GNSS-Empfänger"), 9: _("Fernkommunikationsmodul"), 10: "ITS-Schnittstelle",
             11: _("Plombe"), 12: "EGF", 13: _("Kalibrierungsgerät")}

EVENT_TYPES = {
    0x00: _("Allgemeines Ereignis"),
    0x01: _("Einstecken einer ungültigen Karte"),
    0x02: _("Kartenkonflikt"),
    0x03: _("Zeitüberlappung"),
    0x04: _("Fahren ohne geeignete Karte"),
    0x05: _("Karte während der Fahrt eingesteckt"),
    0x06: _("Letzter Kartenvorgang nicht korrekt abgeschlossen"),
    0x07: _("Geschwindigkeitsüberschreitung"),
    0x08: _("Unterbrechung der Stromversorgung"),
    0x09: _("Fehler Weg- und Geschwindigkeitsdaten"),
    0x0A: _("Datenkonflikt Fahrzeugbewegung"),
    0x0B: _("Zeitkonflikt (GNSS)"),
    0x0C: _("Kommunikationsfehler Fernkommunikation"),
    0x0D: _("Keine Positionsdaten vom GNSS-Empfänger"),
    0x0E: _("Kommunikationsfehler externer GNSS-Empfänger"),
    0x10: _("Sicherheitsverletzung Fahrzeugeinheit"),
    0x11: _("Authentisierungsfehler Weggeber"),
    0x12: _("Authentisierungsfehler Fahrtenschreiberkarte"),
    0x13: _("Unbefugter Wechsel des Weggebers"),
    0x14: _("Integritätsfehler Karteneingabe"),
    0x15: _("Integritätsfehler gespeicherte Daten"),
    0x16: _("Fehler interne Datenübertragung"),
    0x17: _("Unbefugtes Öffnen des Gehäuses"),
    0x18: "Hardware-Manipulation",
    0x19: _("Manipulationserkennung GNSS"),
    0x1A: _("Authentisierungsfehler externer GNSS-Empfänger"),
    0x1B: _("Zertifikat externer GNSS-Empfänger abgelaufen"),
    0x20: _("Sicherheitsverletzung Weggeber"),
    0x21: _("Authentisierungsfehler (Weggeber)"),
    0x22: _("Integritätsfehler gespeicherte Daten (Weggeber)"),
    0x23: _("Fehler interne Datenübertragung (Weggeber)"),
    0x24: _("Unbefugtes Öffnen des Gehäuses (Weggeber)"),
    0x25: _("Hardware-Manipulation (Weggeber)"),
    0x30: _("Gerätefehler"),
    0x31: _("Interner Fehler Fahrzeugeinheit"),
    0x32: _("Druckerfehler"),
    0x33: _("Anzeigefehler"),
    0x34: _("Fehler beim Herunterladen"),
    0x35: _("Weggeberfehler"),
    0x36: _("Interner GNSS-Empfänger"),
    0x37: _("Externer GNSS-Empfänger"),
    0x38: _("Fernkommunikationsmodul"),
    0x39: "ITS-Schnittstelle",
    0x40: _("Kartenfehler"),
}


def event_type(code: int) -> str:
    if code in EVENT_TYPES:
        return EVENT_TYPES[code]
    if code >= 0x80:
        return _('Herstellerspezifisch (0x{0:02X})').format(code)
    return _('Ereignis 0x{0:02X}').format(code)


EVENT_PURPOSE = {
    0: _("eines der 10 letzten Ereignisse/Störungen"),
    1: _("längstes Ereignis an einem der letzten 10 Tage"),
    2: _("eines der 5 längsten Ereignisse der letzten 365 Tage"),
    3: _("letztes Ereignis an einem der letzten 10 Tage"),
    4: _("schwerstes Ereignis an einem der letzten 10 Tage"),
    5: _("eines der 5 schwersten Ereignisse der letzten 365 Tage"),
    6: _("erstes Ereignis nach der letzten Kalibrierung"),
    7: _("aktives/andauerndes Ereignis"),
}

SPECIFIC_CONDITIONS = {
    1: _("Out of scope – Beginn"),
    2: _("Out of scope – Ende"),
    3: _("Fähre/Zug – Beginn"),
    4: _("Fähre/Zug – Ende"),
}

CALIBRATION_PURPOSE = {
    0: _("reserviert"), 1: _("Aktivierung"), 2: _("Ersteinbau"), 3: _("Einbau"),
    4: _("Nachprüfung"), 5: _("Eintrag amtliches Kennzeichen durch Unternehmen"),
    6: _("Zeiteinstellung ohne Kalibrierung"), 7: _("Änderung Ladungsart-Voreinstellung"),
}

PLACE_ENTRY = {
    0: _("Beginn (Karte eingesteckt / Eingabe)"),
    1: _("Ende (Karte entnommen / Eingabe)"),
    2: _("Beginn, manuell eingegeben"),
    3: _("Ende, manuell eingegeben"),
    4: _("Beginn, von FE angenommen"),
    5: _("Ende, von FE angenommen"),
    6: _("Beginn, GNSS-Position"),
    7: _("Ende, GNSS-Position"),
}

ACTIVITY_NAMES = {0: _("Ruhezeit/Pause"), 1: _("Bereitschaft"), 2: _("Arbeit"), 3: _("Lenken"), 4: _("unbekannt")}

MANUFACTURERS = {
    0x00: _("keine Angabe"), 0x10: _("Actia"), 0x11: _("Security Printing and Systems"), 0x12: _("Austria Card"),
    0x13: "AKD", 0x15: "ASELSAN", 0x17: _("Real Casa de la Moneda"), 0x18: "BARBÉ", 0x20: "CETIS",
    0x21: "certSIGN", 0x22: _("RUE Cryptotech"), 0x23: "CMT", 0x24: _("Pars Ar-Ge"), 0x28: _("Datakom"),
    0x29: "DVLA", 0x30: _("IDEMIA NL"), 0x32: "intellic", 0x38: "FNMT", 0x39: _("First Print Yard"),
    0x40: "Giesecke+Devrient", 0x43: _("Giesecke+Devrient GB"), 0x44: _("Giesecke+Devrient sa/nv"),
    0x45: "GrafoCARD", 0x48: _("Hungarian Banknote Printing"), 0x50: _("Imprimerie Nationale"),
    0x51: "INCM", 0x52: "InfoCamere", 0x60: _("IDEMIA / Bundesdruckerei-Personalisierung"), 0x61: "KazTACHOnet", 0x68: "LESIKAR", 0x69: "LEDA-SL",
    0x78: _("NAP automotive"), 0x81: _("Morpho e-documents / ORGA"), 0x82: _("ORGA Zelenograd"),
    0x84: _("ORGA Kartensysteme"), 0x88: _("Asseco CZ"), 0x89: "PWPW", 0x8A: _("Pasaco"),
    0x98: "TahoNetSoft", 0xA1: _("Continental (VDO)"), 0xA2: _("Stoneridge Electronics"), 0xA3: _("Gemalto"),
    0xA4: "3M", 0xA5: "STMicroelectronics", 0xA6: _("Státní tiskárna cenin"), 0xAB: "T-Systems",
    0xAC: _("Gemalto AG / Trüb"), 0xAD: _("Trüb Baltic"), 0xAE: "TEMPEST", 0xAF: "Trueb-DEMAX",
    0xB0: "TAYROL", 0xB1: _("Lodvila"), 0xD8: "TOBB", 0xE0: _("Turker Roll Paper"),
}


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
