# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Parser for driver card download files (.DDD / .ESM / .C1B), Annex 1B and 1C.

The file is a concatenation of TLV objects (Appendix 7, DDP_041..046):
    tag = FID (2 bytes) + appendix (1 byte), length = 2 bytes.
    appendix 00 = data of DF Tachograph (Gen1), 01 = its signature,
    appendix 02 = data of DF Tachograph_G2, 03 = its signature.
"""
from __future__ import annotations

from ..i18n import _, N_, table
from dataclasses import dataclass, field
from datetime import timedelta

from .. import codes
from ..binreader import Reader, ParseError, bcd, ia5, time_real
from ..model import (DayRecord, DriverData, Segment, SpecialCondition,
                     REST, AVAILABLE, WORK, DRIVE, UNKNOWN)

FILES = {
    0x0002: "ICC", 0x0005: "IC",
    0x0501: "Application_Identification", 0x0502: "Events_Data", 0x0503: "Faults_Data",
    0x0504: "Driver_Activity_Data", 0x0505: "Vehicles_Used", 0x0506: "Places",
    0x0507: "Current_Usage", 0x0508: "Control_Activity_Data", 0x050E: "Card_Download",
    0x0520: "Identification", 0x0521: "Driving_Licence_Info", 0x0522: "Specific_Conditions",
    0x0523: "VehicleUnits_Used", 0x0524: "GNSS_Places", 0x0525: "Application_Identification_V2",
    0x0526: "Places_Authentication", 0x0527: "GNSS_Places_Authentication",
    0x0528: "Border_Crossings", 0x0529: "Load_Unload_Operations", 0x0530: "Load_Type_Entries",
    0x0540: "VU_Configuration",
    0xC100: "Card_Certificate", 0xC101: "CardSignCertificate", 0xC108: "CA_Certificate",
    0xC109: "Link_Certificate",
}

FILE_TITLES = table({
    "ICC": "Chipkarten-Kennung", "IC": "Chip-Kennung",
    "Application_Identification": N_("Anwendungskennung"), "Events_Data": N_("Ereignisse"),
    "Faults_Data": N_("Störungen"), "Driver_Activity_Data": N_("Fahrertätigkeiten"),
    "Vehicles_Used": N_("Benutzte Fahrzeuge"), "Places": N_("Orte (Beginn/Ende Arbeitstag)"),
    "Current_Usage": N_("Aktuelle Benutzung"), "Control_Activity_Data": N_("Kontrollen"),
    "Card_Download": N_("Letzter Karten-Download"), "Identification": N_("Karten- und Inhaberdaten"),
    "Driving_Licence_Info": N_("Führerschein"), "Specific_Conditions": N_("Besondere Bedingungen"),
    "VehicleUnits_Used": N_("Benutzte Fahrzeugeinheiten"), "GNSS_Places": N_("GNSS-Positionen (3 h Lenkzeit)"),
    "Application_Identification_V2": N_("Anwendungskennung V2"),
    "Places_Authentication": N_("Authentisierung Orte"),
    "GNSS_Places_Authentication": N_("Authentisierung GNSS-Positionen"),
    "Border_Crossings": N_("Grenzübertritte"), "Load_Unload_Operations": N_("Be-/Entladevorgänge"),
    "Load_Type_Entries": N_("Ladungsart-Einträge"), "VU_Configuration": "FE-Konfiguration",
})


@dataclass
class CardFile:
    raw: bytes
    blocks: dict = field(default_factory=dict)       # (fid, gen) -> bytes
    signatures: dict = field(default_factory=dict)   # (fid, gen) -> bytes
    data: dict = field(default_factory=dict)         # gen -> {name: parsed}
    errors: list = field(default_factory=list)
    order: list = field(default_factory=list)
    download_time: object = None

    @property
    def generation(self) -> int:
        if any(gen == 2 for (_g, gen) in self.blocks):
            if (0x0525, 2) in self.blocks:
                return 3   # Gen2 version 2 (Smart-Tacho 2)
            return 2
        return 1

    @property
    def generation_label(self) -> str:
        return {1: _("1. Generation (digital)"), 2: _("2. Generation (Smart-Tacho 1)"),
                3: _("2. Generation Version 2 (Smart-Tacho 2)")}[self.generation]

    def best(self, name: str):
        """Prefer Gen2 data, fall back to Gen1."""
        for gen in (2, 1):
            v = self.data.get(gen, {}).get(name)
            if v:
                return v
        return None

    @property
    def identification(self) -> dict:
        return self.best("Identification") or {}

    def to_driver(self, verify: bool = True) -> DriverData:
        ident = self.identification
        holder = ident.get("holder", {})
        card = ident.get("card", {})
        d = DriverData(card_number=card.get("card_number", ""),
                       surname=holder.get("surname", ""), first_names=holder.get("first_names", ""),
                       birth_date=holder.get("birth_date"), source=_("Fahrerkarte"))
        act = self.best("Driver_Activity_Data") or {}
        d.days = act.get("days", [])
        used = [v for v in (self.best("Vehicles_Used") or []) if v.get("first_use") and v.get("last_use")]
        for day in d.days:
            for seg in day.segments:
                if seg.card_inserted and not seg.vehicle:
                    v = next((v for v in used if v["first_use"] <= seg.start < v["last_use"]), None)
                    if v:
                        seg.vehicle = v["vehicle"].get("number", "")
        sc = self.best("Specific_Conditions") or []
        d.conditions = [SpecialCondition(r["time"], r["code"]) for r in sc]
        dl = self.best("Card_Download")
        if dl:
            d.last_download = dl.get("last_download")
        d.download_time = self.download_time
        if verify:
            from ..signature import verify as verify_sig
            d.signature = verify_sig(self).label
        d.nation = card.get("issuing_state", "") or ""
        countries = [(p["time"], p["country"]) for p in (self.best("Places") or [])
                     if p.get("time") and p.get("country") not in (None, "", "-")]
        countries += [(b["time"], b["country_entered"]) for b in (self.best("Border_Crossings") or [])
                      if b.get("time") and b.get("country_entered") not in (None, "", "-")]
        d.countries = sorted(countries, key=lambda x: x[0])
        d.loads = sorted((x["time"], x.get("operation", "")) for x in (self.best("Load_Unload_Operations") or [])
                         if x.get("time"))
        return d


def parse_card_file(raw: bytes) -> CardFile:
    cf = CardFile(raw=raw)
    pos = 0
    while pos + 5 <= len(raw):
        fid = int.from_bytes(raw[pos:pos + 2], "big")
        app = raw[pos + 2]
        length = int.from_bytes(raw[pos + 3:pos + 5], "big")
        pos += 5
        if length == 0xFFFF or pos + length > len(raw):
            cf.errors.append(_('Ungültige Länge bei Tag {0:04X}{1:02X}').format(fid, app))
            break
        value = raw[pos:pos + length]
        pos += length
        if app in (0, 2):
            gen = 1 if app == 0 else 2
            cf.blocks[(fid, gen)] = value
            cf.order.append((fid, gen))
        elif app in (1, 3):
            cf.signatures[(fid, 1 if app == 1 else 2)] = value
        else:
            cf.errors.append(_('Unbekannter Tag {0:04X}{1:02X}').format(fid, app))
    if not cf.blocks:
        raise ParseError(_("Keine Fahrerkarten-Daten gefunden (kein gültiges TLV-Format)"))

    # Application identification first, it gives the sizes for the rest
    for gen in (1, 2):
        cf.data.setdefault(gen, {})
    for (fid, gen) in sorted(cf.blocks, key=lambda k: (k[0] not in (0x0501, 0x0525), k)):
        name = FILES.get(fid, f"EF_{fid:04X}")
        try:
            cf.data[gen][name] = parse_ef(fid, gen, cf.blocks[(fid, gen)], cf.data[gen])
        except (ParseError, IndexError, ValueError) as e:
            cf.errors.append(f"{name} (Gen{gen}): {e}")
    return cf


# ---------------------------------------------------------------------------
def parse_ef(fid: int, gen: int, b: bytes, ctx: dict):
    r = Reader(b)
    if fid == 0x0002:
        return {"clock_stop": r.u8(), "serial": r.extended_serial(), "approval": r.ia5(8),
                "personaliser": codes.manufacturer(r.u8()),
                "embedder": {"country": r.ia5(2), "module_embedder": r.bytes(2).hex(),
                             "manufacturer_info": r.u8()},
                "ic_identifier": r.bytes(2).hex()}
    if fid == 0x0005:
        return {"ic_serial": r.bytes(4).hex(), "ic_manufacturing_ref": r.bytes(4).hex()}
    if fid == 0x0501:
        a = {"card_type": codes.EQUIPMENT.get(r.u8()), "structure_version": r.bytes(2).hex(),
             "events_per_type": r.u8(), "faults_per_type": r.u8(),
             "activity_length": r.u16(), "vehicle_records": r.u16()}
        if gen == 1:
            a["place_records"] = r.u8()
        else:
            a["place_records"] = r.u16()
            if r.remaining >= 6:
                a["gnss_records"] = r.u16()
                a["specific_condition_records"] = r.u16()
                a["vehicle_unit_records"] = r.u16()
        return a
    if fid == 0x0525:
        return {"length": r.u16(), "border_crossing_records": r.u16(),
                "load_unload_records": r.u16(), "load_type_records": r.u16(),
                "vu_configuration_length": r.u16()}
    if fid == 0x0502:
        n_types = 6 if gen == 1 else 11
        return parse_event_fault(b, n_types, ctx, "events_per_type", is_fault=False)
    if fid == 0x0503:
        return parse_event_fault(b, 2, ctx, "faults_per_type", is_fault=True)
    if fid == 0x0504:
        return parse_activity(b)
    if fid == 0x0505:
        return parse_vehicles(b, gen)
    if fid == 0x0506:
        return parse_places(b, gen)
    if fid == 0x0507:
        return {"session_open": r.time_real(), "vehicle": r.vehicle_registration()}
    if fid == 0x0508:
        t = r.u8()
        rec = {"control_type": codes.control_type(t), "control_bits": t, "time": r.time_real(),
               "control_card": r.full_card_number(), "vehicle": r.vehicle_registration(),
               "download_begin": r.time_real(), "download_end": r.time_real()}
        return rec if rec["time"] else {}
    if fid == 0x050E:
        return {"last_download": r.time_real()}
    if fid == 0x0520:
        card = {"issuing_state": codes.nation(r.u8()), "card_number": ia5(r.bytes(16)),
                "issuing_authority": r.name(), "issue_date": r.time_real(),
                "validity_begin": r.time_real(), "expiry_date": r.time_real()}
        holder = {"surname": r.name(), "first_names": r.name(), "birth_date": r.datef(),
                  "language": r.ia5(2)}
        return {"card": card, "holder": holder}
    if fid == 0x0521:
        return {"issuing_authority": r.name(), "issuing_nation": codes.nation(r.u8()),
                "number": r.ia5(16)}
    if fid == 0x0522:
        return parse_specific_conditions(b, gen)
    if fid == 0x0523:
        return cyclic(b, 10, lambda x: {"time": x.time_real(), "manufacturer": codes.manufacturer(x.u8()),
                                        "device_id": x.u8(), "software_version": x.ia5(4)})
    if fid == 0x0524:
        return cyclic(b, 18, lambda x: {"time": x.time_real(), **gnss_place(x), "odometer": x.odometer()})
    if fid in (0x0526, 0x0527):
        return cyclic(b, 5, lambda x: {"time": x.time_real(), "auth_status": x.u8()})
    if fid == 0x0528:
        return cyclic(b, 17, lambda x: {"country_left": codes.nation(x.u8()),
                                        "country_entered": codes.nation(x.u8()),
                                        **gnss_place_auth(x), "odometer": x.odometer()},
                      key="time")
    if fid == 0x0529:
        ops = {1: _("Beladen"), 2: _("Entladen"), 3: _("Be- und Entladen")}
        return cyclic(b, 20, lambda x: {"time": x.time_real(), "operation": ops.get(x.u8(), "?"),
                                        "place": gnss_place_auth(x), "odometer": x.odometer()})
    if fid == 0x0530:
        lt = {0: _("nicht definiert"), 1: _("Güter"), 2: _("Personen")}
        return cyclic(b, 5, lambda x: {"time": x.time_real(), "load_type": lt.get(x.u8(), "?")})
    if fid in (0xC100, 0xC101, 0xC108, 0xC109):
        return {"length": len(b), "certificate": b.hex()}
    return {"raw": b.hex()}


def gnss_coord(b: bytes) -> float | None:
    v = int.from_bytes(b, "big", signed=True)
    if v == 0x7FFFFF:
        return None
    sign = -1 if v < 0 else 1
    v = abs(v)
    deg = v // 1000
    minutes = (v % 1000) / 10.0
    return round(sign * (deg + minutes / 60.0), 5)


def gnss_place(r: Reader, with_time: bool = True) -> dict:
    d = {}
    if with_time:
        d["gnss_time"] = r.time_real()
    d["accuracy"] = r.u8()
    d["lat"] = gnss_coord(r.bytes(3))
    d["lon"] = gnss_coord(r.bytes(3))
    return d


def gnss_place_auth(r: Reader) -> dict:
    d = {"time": r.time_real()}
    d.update(gnss_place(r, with_time=False))
    d["auth_status"] = r.u8()
    return d


def cyclic(b: bytes, rec_size: int, fn, key: str = "time") -> list:
    """Files with a 2-byte 'pointer newest record' followed by fixed size records."""
    r = Reader(b)
    newest = r.u16()
    out = []
    n = r.remaining // rec_size
    for i in range(n):
        rec = fn(r.sub(rec_size))
        if rec.get(key):
            rec["_index"] = i
            out.append(rec)
    out.sort(key=lambda x: x[key])
    return out


def parse_event_fault(b: bytes, n_types: int, ctx: dict, key: str, is_fault: bool) -> list:
    app = ctx.get("Application_Identification") or {}
    per_type = app.get(key) or (len(b) // 24 // n_types)
    r = Reader(b)
    out = []
    for t in range(n_types):
        for _n in range(per_type):
            if r.remaining < 24:
                break
            x = r.sub(24)
            etype = x.u8()
            begin = x.time_real()
            end = x.time_real()
            veh = x.vehicle_registration()
            if begin is None and etype == 0:
                continue
            out.append({"type": etype, "description": codes.event_type(etype), "begin": begin,
                        "end": end, "vehicle": veh})
    out.sort(key=lambda e: e["begin"] or e["end"] or 0)
    return out


def parse_vehicles(b: bytes, gen: int) -> list:
    size = 31 if gen == 1 else 48
    r = Reader(b)
    r.u16()
    out = []
    while r.remaining >= size:
        x = r.sub(size)
        rec = {"odometer_begin": x.odometer(), "odometer_end": x.odometer(),
               "first_use": x.time_real(), "last_use": x.time_real(),
               "vehicle": x.vehicle_registration(), "block_counter": x.bytes(2).hex()}
        if gen == 2:
            rec["vin"] = x.ia5(17)
        if rec["first_use"]:
            rec["distance"] = max(0, rec["odometer_end"] - rec["odometer_begin"])
            out.append(rec)
    out.sort(key=lambda v: v["first_use"])
    return out


def parse_places(b: bytes, gen: int) -> list:
    r = Reader(b)
    if gen == 1:
        r.u8()
        size = 10
    else:
        r.u16()
        size = 21
    out = []
    while r.remaining >= size:
        x = r.sub(size)
        rec = {"time": x.time_real(), "entry_type": x.u8()}
        rec["entry"] = codes.PLACE_ENTRY.get(rec["entry_type"], str(rec["entry_type"]))
        rec["country"] = codes.nation(x.u8())
        rec["region"] = x.u8()
        rec["odometer"] = x.odometer()
        if gen == 2:
            rec["gnss"] = gnss_place(x)
        if rec["time"]:
            out.append(rec)
    out.sort(key=lambda p: p["time"])
    return out


def parse_specific_conditions(b: bytes, gen: int) -> list:
    r = Reader(b)
    if gen == 2:
        r.u16()
    out = []
    while r.remaining >= 5:
        t = r.time_real()
        c = r.u8()
        if t and c:
            out.append({"time": t, "code": c, "description": codes.SPECIFIC_CONDITIONS.get(c, str(c))})
    out.sort(key=lambda x: x["time"])
    return out


# ---------------------------------------------------------------------------
def decode_activity_change(v: int) -> dict:
    return {"slot": (v >> 15) & 1, "c": (v >> 14) & 1, "p": (v >> 13) & 1,
            "activity": (v >> 11) & 3, "minute": v & 0x7FF}


def changes_to_segments(day_start, changes: list[int]) -> list[Segment]:
    """Convert a list of ActivityChangeInfo of one card day into segments."""
    segs = []
    decoded = [decode_activity_change(v) for v in changes]
    decoded = [d for d in decoded if d["minute"] < 1440]
    decoded.sort(key=lambda d: d["minute"])
    for i, d in enumerate(decoded):
        end_min = decoded[i + 1]["minute"] if i + 1 < len(decoded) else 1440
        if end_min <= d["minute"]:
            continue
        inserted = d["p"] == 0
        if inserted:
            act, crew, manual = d["activity"], bool(d["c"]), False
        else:
            # card not inserted: c=1 activity manually entered, c=0 unknown
            if d["c"] == 1:
                act, crew, manual = d["activity"], False, True
            else:
                act, crew, manual = UNKNOWN, False, False
        segs.append(Segment(day_start + timedelta(minutes=d["minute"]),
                            day_start + timedelta(minutes=end_min), act, crew=crew,
                            slot=d["slot"], card_inserted=inserted, manual=manual))
    return segs


def parse_activity(b: bytes) -> dict:
    r = Reader(b)
    oldest = r.u16()
    newest = r.u16()
    buf = b[4:]
    size = len(buf)
    if size == 0:
        return {"days": []}

    def get(pos, n):
        pos %= size
        if pos + n <= size:
            return buf[pos:pos + n]
        return buf[pos:] + buf[:(pos + n) - size]

    days = []
    pos = newest
    seen = set()
    for _n in range(400):
        if pos in seen or pos >= size:
            break
        seen.add(pos)
        hdr = get(pos, 12)
        prev_len = int.from_bytes(hdr[0:2], "big")
        rec_len = int.from_bytes(hdr[2:4], "big")
        if rec_len < 12 or rec_len > size:
            break
        rec = get(pos, rec_len)
        date = time_real(rec[4:8])
        try:
            presence = bcd(rec[8:10])
        except ValueError:
            presence = None
        distance = int.from_bytes(rec[10:12], "big")
        changes = [int.from_bytes(rec[i:i + 2], "big") for i in range(12, rec_len - 1, 2)]
        if date:
            days.append(DayRecord(date=date, presence_counter=presence, distance=distance,
                                  segments=changes_to_segments(date, changes)))
        if pos == oldest or prev_len == 0:
            break
        pos = (pos - prev_len) % size
    days.sort(key=lambda d: d.date)
    return {"oldest_pointer": oldest, "newest_pointer": newest, "days": days}
