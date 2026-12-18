# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Code tables from Annex 1B / 1C, Appendix 1 (data dictionary)."""

NATIONS = [
    ("", "keine Angabe"), ("A", "Österreich"), ("AL", "Albanien"), ("AND", "Andorra"),
    ("ARM", "Armenien"), ("AZ", "Aserbaidschan"), ("B", "Belgien"), ("BG", "Bulgarien"),
    ("BIH", "Bosnien und Herzegowina"), ("BY", "Belarus"), ("CH", "Schweiz"), ("CY", "Zypern"),
    ("CZ", "Tschechien"), ("D", "Deutschland"), ("DK", "Dänemark"), ("E", "Spanien"),
    ("EST", "Estland"), ("F", "Frankreich"), ("FIN", "Finnland"), ("FL", "Liechtenstein"),
    ("FO", "Färöer"), ("UK", "Vereinigtes Königreich"), ("GE", "Georgien"), ("GR", "Griechenland"),
    ("H", "Ungarn"), ("HR", "Kroatien"), ("I", "Italien"), ("IRL", "Irland"),
    ("IS", "Island"), ("KZ", "Kasachstan"), ("L", "Luxemburg"), ("LT", "Litauen"),
    ("LV", "Lettland"), ("M", "Malta"), ("MC", "Monaco"), ("MD", "Moldau"),
    ("MK", "Nordmazedonien"), ("N", "Norwegen"), ("NL", "Niederlande"), ("P", "Portugal"),
    ("PL", "Polen"), ("RO", "Rumänien"), ("RSM", "San Marino"), ("RUS", "Russland"),
    ("S", "Schweden"), ("SK", "Slowakei"), ("SLO", "Slowenien"), ("TM", "Turkmenistan"),
    ("TR", "Türkei"), ("UA", "Ukraine"), ("V", "Vatikanstadt"), ("YU", "Jugoslawien"),
    ("MNE", "Montenegro"), ("SRB", "Serbien"), ("UZ", "Usbekistan"), ("TJ", "Tadschikistan"),
    ("KG", "Kirgisistan"), ("TN", "Tunesien"), ("MA", "Marokko"),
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
    return {0xFD: "Europäische Gemeinschaft", 0xFE: "Europa (nicht EG)", 0xFF: "außerhalb Europas"}.get(
        code, f"unbekannt ({code})")


EQUIPMENT = {0: "reserviert", 1: "Fahrerkarte", 2: "Werkstattkarte", 3: "Kontrollkarte",
             4: "Unternehmenskarte", 5: "Herstellerkarte", 6: "Fahrzeugeinheit", 7: "Weggeber",
             8: "GNSS-Empfänger", 9: "Fernkommunikationsmodul", 10: "ITS-Schnittstelle",
             11: "Plombe", 12: "EGF", 13: "Kalibrierungsgerät"}

EVENT_TYPES = {
    0x00: "Allgemeines Ereignis",
    0x01: "Einstecken einer ungültigen Karte",
    0x02: "Kartenkonflikt",
    0x03: "Zeitüberlappung",
    0x04: "Fahren ohne geeignete Karte",
    0x05: "Karte während der Fahrt eingesteckt",
    0x06: "Letzter Kartenvorgang nicht korrekt abgeschlossen",
    0x07: "Geschwindigkeitsüberschreitung",
    0x08: "Unterbrechung der Stromversorgung",
    0x09: "Fehler Weg- und Geschwindigkeitsdaten",
    0x0A: "Datenkonflikt Fahrzeugbewegung",
    0x0B: "Zeitkonflikt (GNSS)",
    0x0C: "Kommunikationsfehler Fernkommunikation",
    0x0D: "Keine Positionsdaten vom GNSS-Empfänger",
    0x0E: "Kommunikationsfehler externer GNSS-Empfänger",
    0x10: "Sicherheitsverletzung Fahrzeugeinheit",
    0x11: "Authentisierungsfehler Weggeber",
    0x12: "Authentisierungsfehler Fahrtenschreiberkarte",
    0x13: "Unbefugter Wechsel des Weggebers",
    0x14: "Integritätsfehler Karteneingabe",
    0x15: "Integritätsfehler gespeicherte Daten",
    0x16: "Fehler interne Datenübertragung",
    0x17: "Unbefugtes Öffnen des Gehäuses",
    0x18: "Hardware-Manipulation",
    0x19: "Manipulationserkennung GNSS",
    0x1A: "Authentisierungsfehler externer GNSS-Empfänger",
    0x1B: "Zertifikat externer GNSS-Empfänger abgelaufen",
    0x20: "Sicherheitsverletzung Weggeber",
    0x21: "Authentisierungsfehler (Weggeber)",
    0x22: "Integritätsfehler gespeicherte Daten (Weggeber)",
    0x23: "Fehler interne Datenübertragung (Weggeber)",
    0x24: "Unbefugtes Öffnen des Gehäuses (Weggeber)",
    0x25: "Hardware-Manipulation (Weggeber)",
    0x30: "Gerätefehler",
    0x31: "Interner Fehler Fahrzeugeinheit",
    0x32: "Druckerfehler",
    0x33: "Anzeigefehler",
    0x34: "Fehler beim Herunterladen",
    0x35: "Weggeberfehler",
    0x36: "Interner GNSS-Empfänger",
    0x37: "Externer GNSS-Empfänger",
    0x38: "Fernkommunikationsmodul",
    0x39: "ITS-Schnittstelle",
    0x40: "Kartenfehler",
}


def event_type(code: int) -> str:
    if code in EVENT_TYPES:
        return EVENT_TYPES[code]
    if code >= 0x80:
        return f"Herstellerspezifisch (0x{code:02X})"
    return f"Ereignis 0x{code:02X}"


EVENT_PURPOSE = {
    0: "eines der 10 letzten Ereignisse/Störungen",
    1: "längstes Ereignis an einem der letzten 10 Tage",
    2: "eines der 5 längsten Ereignisse der letzten 365 Tage",
    3: "letztes Ereignis an einem der letzten 10 Tage",
    4: "schwerstes Ereignis an einem der letzten 10 Tage",
    5: "eines der 5 schwersten Ereignisse der letzten 365 Tage",
    6: "erstes Ereignis nach der letzten Kalibrierung",
    7: "aktives/andauerndes Ereignis",
}

SPECIFIC_CONDITIONS = {
    1: "Out of scope – Beginn",
    2: "Out of scope – Ende",
    3: "Fähre/Zug – Beginn",
    4: "Fähre/Zug – Ende",
}

CALIBRATION_PURPOSE = {
    0: "reserviert", 1: "Aktivierung", 2: "Ersteinbau", 3: "Einbau",
    4: "Nachprüfung", 5: "Eintrag amtliches Kennzeichen durch Unternehmen",
    6: "Zeiteinstellung ohne Kalibrierung", 7: "Änderung Ladungsart-Voreinstellung",
}

PLACE_ENTRY = {
    0: "Beginn (Karte eingesteckt / Eingabe)",
    1: "Ende (Karte entnommen / Eingabe)",
    2: "Beginn, manuell eingegeben",
    3: "Ende, manuell eingegeben",
    4: "Beginn, von FE angenommen",
    5: "Ende, von FE angenommen",
    6: "Beginn, GNSS-Position",
    7: "Ende, GNSS-Position",
}

ACTIVITY_NAMES = {0: "Ruhezeit/Pause", 1: "Bereitschaft", 2: "Arbeit", 3: "Lenken", 4: "unbekannt"}

MANUFACTURERS = {
    0x00: "keine Angabe", 0x10: "Actia", 0x11: "Security Printing and Systems", 0x12: "Austria Card",
    0x13: "AKD", 0x15: "ASELSAN", 0x17: "Real Casa de la Moneda", 0x18: "BARBÉ", 0x20: "CETIS",
    0x21: "certSIGN", 0x22: "RUE Cryptotech", 0x23: "CMT", 0x24: "Pars Ar-Ge", 0x28: "Datakom",
    0x29: "DVLA", 0x30: "IDEMIA NL", 0x32: "intellic", 0x38: "FNMT", 0x39: "First Print Yard",
    0x40: "Giesecke+Devrient", 0x43: "Giesecke+Devrient GB", 0x44: "Giesecke+Devrient sa/nv",
    0x45: "GrafoCARD", 0x48: "Hungarian Banknote Printing", 0x50: "Imprimerie Nationale",
    0x51: "INCM", 0x52: "InfoCamere", 0x60: "IDEMIA / Bundesdruckerei-Personalisierung", 0x61: "KazTACHOnet", 0x68: "LESIKAR", 0x69: "LEDA-SL",
    0x78: "NAP automotive", 0x81: "Morpho e-documents / ORGA", 0x82: "ORGA Zelenograd",
    0x84: "ORGA Kartensysteme", 0x88: "Asseco CZ", 0x89: "PWPW", 0x8A: "Pasaco",
    0x98: "TahoNetSoft", 0xA1: "Continental (VDO)", 0xA2: "Stoneridge Electronics", 0xA3: "Gemalto",
    0xA4: "3M", 0xA5: "STMicroelectronics", 0xA6: "Státní tiskárna cenin", 0xAB: "T-Systems",
    0xAC: "Gemalto AG / Trüb", 0xAD: "Trüb Baltic", 0xAE: "TEMPEST", 0xAF: "Trueb-DEMAX",
    0xB0: "TAYROL", 0xB1: "Lodvila", 0xD8: "TOBB", 0xE0: "Turker Roll Paper",
}


def manufacturer(code: int) -> str:
    return MANUFACTURERS.get(code, f"Hersteller 0x{code:02X}")


def control_type(v: int) -> str:
    parts = []
    if v & 0x80:
        parts.append("Karte heruntergeladen")
    if v & 0x40:
        parts.append("FE heruntergeladen")
    if v & 0x20:
        parts.append("Ausdruck")
    if v & 0x10:
        parts.append("Anzeige")
    if v & 0x08:
        parts.append("Straßenkontrolle")
    return ", ".join(parts) or "-"
