# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Parser for vehicle unit (mass memory) download files, Annex 1B/1C Appendix 7.

Works for every type-approved tachograph (Continental VDO DTCO, Stoneridge SE5000,
Actia SmarTach, Efkon, Intellic ...) since the download format is standardised.

File = sequence of blocks: SID 0x76, TREP, data.
    TREP 01..05  first generation
    TREP 21..25  second generation (Smart tachograph)
    TREP 31..35  second generation version 2 (Smart tachograph 2), 24 used for speed
"""
from __future__ import annotations

from ..i18n import _, N_, table
from dataclasses import dataclass, field
from datetime import timedelta, datetime

from .. import codes
from ..binreader import Reader, ParseError, time_real
from ..model import DayRecord, DriverData, Segment, SpecialCondition, UNKNOWN, merge_segments
from .card import decode_activity_change, gnss_place, gnss_place_auth

TREP_NAMES = {1: "overview", 2: "activities", 3: "events", 4: "speed", 5: "technical"}
BLOCK_TITLES = table({"overview": N_("Übersicht"), "activities": N_("Tätigkeiten"), "events": N_("Ereignisse und Störungen"),
                "speed": N_("Detaillierte Geschwindigkeit"), "technical": N_("Technische Daten")})


@dataclass
class VuFile:
    raw: bytes
    generation: int = 1
    overview: dict = field(default_factory=dict)
    activities: list = field(default_factory=list)       # one dict per downloaded day
    events: dict = field(default_factory=lambda: {"faults": [], "events": [], "overspeed": [],
                                                   "time_adjustments": [], "overspeed_control": {},
                                                   "power_interruptions": []})
    speed_blocks: list = field(default_factory=list)
    technical: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    blocks: list = field(default_factory=list)            # (trep, offset, length, signature)
    download_time: object = None

    @property
    def generation_label(self) -> str:
        return {1: "1. Generation (digital)", 2: "2. Generation (Smart-Tacho 1)",
                3: "2. Generation Version 2 (Smart-Tacho 2)"}.get(self.generation, "?")

    @property
    def manufacturer(self) -> str:
        ident = self.technical.get("identification") or {}
        return ident.get("manufacturer_name", "")

    @property
    def vehicle(self) -> str:
        v = self.overview.get("vehicle_registration") or {}
        return f"{v.get('nation', '')} {v.get('number', '')}".strip()

    # ------------------------------------------------------------------
    def drivers(self) -> list[DriverData]:
        """Split the VU activity data into one DriverData per card (plus 'ohne Karte')."""
        per_card: dict[str, DriverData] = {}
        names: dict[str, tuple] = {}
        for day in self.activities:
            for iw in day.get("card_iw", []):
                fc = iw.get("card") or {}
                num = fc.get("number", "")
                if num:
                    names[num] = (iw["holder"]["surname"], iw["holder"]["first_names"])

        def driver(num):
            if num not in per_card:
                sur, first = names.get(num, ("", ""))
                if not num:
                    sur, first = _("Ohne Karte"), _('(Fahrzeug {0})').format(self.vehicle)
                per_card[num] = DriverData(card_number=num, surname=sur, first_names=first,
                                           source=_('Fahrtenschreiber {0}').format(self.vehicle))
                from ..signature import verify
                per_card[num].signature = verify(self).label
            return per_card[num]

        iw_all = []
        for day in self.activities:
            for iw in day.get("card_iw", []):
                if iw.get("insertion"):
                    iw_all.append(iw)

        def card_at(slot: int, t: datetime) -> str:
            for iw in iw_all:
                if iw.get("slot") != slot:
                    continue
                ins = iw["insertion"]
                wd = iw.get("withdrawal") or datetime.max.replace(tzinfo=ins.tzinfo)
                if ins <= t < wd:
                    return (iw.get("card") or {}).get("number", "")
            return ""

        for day in self.activities:
            date = day["date"]
            if not date:
                continue
            for seg in day.get("segments", []):
                if seg.card_inserted:
                    num = card_at(seg.slot, seg.start + timedelta(seconds=30))
                else:
                    if seg.activity != 3 or seg.slot != 0:
                        continue          # only driving without card in the driver slot matters
                    num = ""
                d = driver(num)
                d.days.append(DayRecord(date=date, presence_counter=None, distance=0, segments=[seg]))
        # merge single-segment day records into real days
        for d in per_card.values():
            by_day: dict = {}
            for rec in d.days:
                by_day.setdefault(rec.date, []).extend(rec.segments)
            d.days = [DayRecord(date=k, presence_counter=None, distance=0, segments=merge_segments(v))
                      for k, v in sorted(by_day.items())]
        return sorted(per_card.values(), key=lambda d: (d.card_number == "", d.display_name))


def parse_vu_file(raw: bytes) -> VuFile:
    vf = VuFile(raw=raw)
    pos = 0
    gens = set()
    while pos < len(raw) - 2:
        if raw[pos] != 0x76:
            vf.errors.append(_('Unerwartete Daten bei Offset {0} (0x{1:02X})').format(pos, raw[pos]))
            break
        trep = raw[pos + 1]
        start = pos + 2
        r = Reader(raw, start)
        base = trep & 0x0F
        gen = 1 if trep < 0x20 else (2 if trep < 0x30 else 3)
        name = TREP_NAMES.get(base)
        if name is None:
            vf.errors.append(_('Unbekannter Block TREP 0x{0:02X}').format(trep))
            break
        try:
            if gen == 1:
                GEN1_PARSERS[name](r, vf)
            else:
                parse_gen2_block(r, vf, name, gen)
        except (ParseError, IndexError, ValueError) as e:
            vf.errors.append(_('Block {0} (TREP {1:02X}): {2}').format(BLOCK_TITLES[name], trep, e))
            break
        gens.add(gen)
        vf.blocks.append((trep, pos, r.pos - pos))
        pos = r.pos
    if not vf.blocks:
        raise ParseError(_("Keine Fahrtenschreiber-Daten gefunden"))
    vf.generation = max(gens) if gens else 1
    vf.activities.sort(key=lambda d: d["date"] or datetime.min)
    return vf


# ---------------------------------------------------------------------------
# Gen1
def _cert(r: Reader) -> str:
    return r.bytes(194).hex()


def g1_overview(r: Reader, vf: VuFile):
    o = vf.overview
    o["member_state_certificate"] = _cert(r)
    o["vu_certificate"] = _cert(r)
    o["vin"] = r.ia5(17)
    o["vehicle_registration"] = r.vehicle_registration()
    o["current_time"] = r.time_real()
    o["downloadable_from"] = r.time_real()
    o["downloadable_to"] = r.time_real()
    o["card_slots"] = card_slots(r.u8())
    o["last_download"] = {"time": r.time_real(), "card": r.full_card_number(), "company": r.name()}
    n = r.u8()
    o["company_locks"] = [{"lock_in": r.time_real(), "lock_out": r.time_real(), "company": r.name(),
                           "address": r.address(), "card": r.full_card_number()} for _n in range(n)]
    n = r.u8()
    o["controls"] = [{"control_type": codes.control_type(r.u8()), "time": r.time_real(),
                      "card": r.full_card_number(), "download_begin": r.time_real(),
                      "download_end": r.time_real()} for _n in range(n)]
    o["signature"] = r.bytes(128).hex()


def card_slots(v: int) -> dict:
    names = {0: _("keine Karte"), 1: _("Fahrerkarte"), 2: _("Werkstattkarte"), 3: _("Kontrollkarte"), 4: _("Unternehmenskarte")}
    return {"driver": names.get(v & 0x0F, str(v & 0x0F)), "codriver": names.get(v >> 4, str(v >> 4))}


def iw_record(x: Reader, gen: int) -> dict:
    rec = {"holder": x.holder_name()}
    rec["card"] = x.full_card_number() if gen == 1 else x.full_card_number_gen()
    rec["expiry"] = x.time_real()
    rec["insertion"] = x.time_real()
    rec["odometer_insertion"] = x.odometer()
    rec["slot"] = x.u8()
    rec["withdrawal"] = x.time_real()
    rec["odometer_withdrawal"] = x.odometer()
    rec["previous_vehicle"] = x.vehicle_registration()
    rec["previous_withdrawal"] = x.time_real()
    if gen >= 2:
        x.u8()
    rec["manual_input"] = bool(x.u8())
    return rec


def vu_changes_to_segments(date, changes: list[int]) -> list[Segment]:
    segs = []
    for slot in (0, 1):
        lst = [decode_activity_change(v) for v in changes]
        lst = [c for c in lst if c["slot"] == slot and c["minute"] < 1440]
        for i, c in enumerate(lst):
            end = lst[i + 1]["minute"] if i + 1 < len(lst) else 1440
            if end <= c["minute"]:
                continue
            segs.append(Segment(date + timedelta(minutes=c["minute"]), date + timedelta(minutes=end),
                                c["activity"], crew=bool(c["c"]), slot=slot, card_inserted=c["p"] == 0))
    return segs


def place_record(x: Reader, gen: int, auth: bool = False) -> dict:
    p = {"time": x.time_real(), "entry_type": x.u8()}
    p["entry"] = codes.PLACE_ENTRY.get(p["entry_type"], str(p["entry_type"]))
    p["country"] = codes.nation(x.u8())
    p["region"] = x.u8()
    p["odometer"] = x.odometer()
    if gen >= 2:
        p["gnss"] = gnss_place_auth(x) if auth else gnss_place(x)
    return p


def g1_activities(r: Reader, vf: VuFile):
    day = {"date": r.time_real(), "odometer_midnight": r.odometer()}
    n = r.u16()
    day["card_iw"] = [iw_record(r.sub(129), 1) for _n in range(n)]
    n = r.u16()
    changes = [r.u16() for _n in range(n)]
    day["segments"] = vu_changes_to_segments(day["date"], changes) if day["date"] else []
    n = r.u8()
    day["places"] = []
    for _n in range(n):
        x = r.sub(28)
        card = x.full_card_number()
        p = place_record(x, 1)
        p["card"] = card
        day["places"].append(p)
    n = r.u16()
    day["specific_conditions"] = [{"time": r.time_real(), "code": r.u8()} for _n in range(n)]
    r.skip(128)
    vf.activities.append(day)


def event_record(x: Reader, gen: int, fault: bool) -> dict:
    e = {"type": x.u8()}
    e["description"] = codes.event_type(e["type"])
    e["purpose"] = codes.EVENT_PURPOSE.get(x.u8(), "")
    e["begin"] = x.time_real()
    e["end"] = x.time_real()
    rd = (lambda: x.full_card_number()) if gen == 1 else (lambda: x.full_card_number_gen())
    e["card_driver_begin"] = rd()
    e["card_codriver_begin"] = rd()
    e["card_driver_end"] = rd()
    e["card_codriver_end"] = rd()
    if not fault:
        e["similar_events"] = x.u8()
    return e


def overspeed_record(x: Reader, gen: int) -> dict:
    e = {"type": x.u8()}
    e["description"] = codes.event_type(e["type"])
    e["purpose"] = codes.EVENT_PURPOSE.get(x.u8(), "")
    e["begin"] = x.time_real()
    e["end"] = x.time_real()
    e["max_speed"] = x.u8()
    e["avg_speed"] = x.u8()
    e["card"] = x.full_card_number() if gen == 1 else x.full_card_number_gen()
    e["similar_events"] = x.u8()
    return e


def time_adj_record(x: Reader, gen: int) -> dict:
    return {"old_time": x.time_real(), "new_time": x.time_real(), "workshop": x.name(),
            "workshop_address": x.address(),
            "card": x.full_card_number() if gen == 1 else x.full_card_number_gen()}


def g1_events(r: Reader, vf: VuFile):
    ev = vf.events
    n = r.u8()
    ev["faults"] += [event_record(r.sub(82), 1, True) for _n in range(n)]
    n = r.u8()
    ev["events"] += [event_record(r.sub(83), 1, False) for _n in range(n)]
    ev["overspeed_control"] = {"last_control": r.time_real(), "first_since": r.time_real(),
                               "number_since": r.u8()}
    n = r.u8()
    ev["overspeed"] += [overspeed_record(r.sub(31), 1) for _n in range(n)]
    n = r.u8()
    ev["time_adjustments"] += [time_adj_record(r.sub(98), 1) for _n in range(n)]
    r.skip(128)


def g1_speed(r: Reader, vf: VuFile):
    n = r.u16()
    for _n in range(n):
        t = r.time_real()
        vf.speed_blocks.append((t, list(r.bytes(60))))
    r.skip(128)


def vu_identification(x: Reader, gen: int, size: int) -> dict:
    d = {"manufacturer_name": x.name(), "manufacturer_address": x.address(), "part_number": x.ia5(16),
         "serial": x.extended_serial(), "software_version": x.ia5(4),
         "software_installation": x.time_real(), "manufacturing_date": x.time_real()}
    d["approval_number"] = x.ia5(8 if gen == 1 else 16)
    if gen >= 2 and x.remaining >= 2:
        d["generation"] = x.u8()
        d["ability"] = x.u8()
    if x.remaining >= 12:
        d["digital_map_version"] = x.ia5(12)
    return d


def calibration_record(x: Reader, gen: int) -> dict:
    c = {"purpose": codes.CALIBRATION_PURPOSE.get(x.u8(), "?"), "workshop": x.name(),
         "workshop_address": x.address(), "workshop_card": x.full_card_number(),
         "workshop_card_expiry": x.time_real(), "vin": x.ia5(17),
         "vehicle_registration": x.vehicle_registration(), "w": x.u16(), "k": x.u16(),
         "l_mm": x.u16() / 8.0, "tyre_size": x.ia5(15), "authorised_speed": x.u8(),
         "old_odometer": x.odometer(), "new_odometer": x.odometer(),
         "old_time": x.time_real(), "new_time": x.time_real(), "next_calibration": x.time_real()}
    return c


def g1_technical(r: Reader, vf: VuFile):
    t = vf.technical
    t["identification"] = vu_identification(r.sub(116), 1, 116)
    t["sensor"] = [{"serial": r.extended_serial(), "approval": r.ia5(8), "pairing_date": r.time_real()}]
    n = r.u8()
    t.setdefault("calibrations", [])
    t["calibrations"] += [calibration_record(r.sub(167), 1) for _n in range(n)]
    r.skip(128)


GEN1_PARSERS = {"overview": g1_overview, "activities": g1_activities, "events": g1_events,
                "speed": g1_speed, "technical": g1_technical}


# ---------------------------------------------------------------------------
# Gen2: blocks are sequences of record arrays, closed by a signature array
def read_record_arrays(r: Reader) -> list[tuple[int, int, list[bytes]]]:
    arrays = []
    while True:
        rtype = r.u8()
        size = r.u16()
        n = r.u16()
        recs = [r.bytes(size) for _n in range(n)]
        arrays.append((rtype, size, recs))
        if rtype == 0x08:
            return arrays
        if len(arrays) > 20:
            raise ParseError(_("Signatur am Blockende fehlt"))


def parse_gen2_block(r: Reader, vf: VuFile, name: str, gen: int):
    arrays = read_record_arrays(r)
    if name == "activities":
        day = {"date": None, "card_iw": [], "segments": [], "places": [], "gnss": [],
               "specific_conditions": [], "border_crossings": [], "load_unload": []}
        changes = []
        for rtype, size, recs in arrays:
            for b in recs:
                x = Reader(b)
                if rtype == 0x06:
                    day["date"] = x.time_real()
                elif rtype == 0x05:
                    day["odometer_midnight"] = x.odometer()
                elif rtype == 0x0D:
                    day["card_iw"].append(iw_record(x, 2))
                elif rtype == 0x01:
                    changes.append(x.u16())
                elif rtype == 0x1C:
                    card = x.full_card_number_gen()
                    p = place_record(x, 2, auth=size >= 41)
                    p["card"] = card
                    day["places"].append(p)
                elif rtype == 0x16:
                    g = {"time": x.time_real(), "card_driver": x.full_card_number_gen(),
                         "card_codriver": x.full_card_number_gen()}
                    g.update(gnss_place_auth(x) if size >= 57 else gnss_place(x))
                    g["odometer"] = x.odometer()
                    day["gnss"].append(g)
                elif rtype == 0x09:
                    day["specific_conditions"].append({"time": x.time_real(), "code": x.u8()})
                elif rtype == 0x22:
                    day["border_crossings"].append({
                        "card_driver": x.full_card_number_gen(), "card_codriver": x.full_card_number_gen(),
                        "country_left": codes.nation(x.u8()), "country_entered": codes.nation(x.u8()),
                        **gnss_place_auth(x), "odometer": x.odometer()})
                elif rtype == 0x23:
                    ops = {1: _("Beladen"), 2: _("Entladen"), 3: _("Be- und Entladen")}
                    day["load_unload"].append({
                        "time": x.time_real(), "operation": ops.get(x.u8(), "?"),
                        "card_driver": x.full_card_number_gen(), "card_codriver": x.full_card_number_gen(),
                        "place": gnss_place_auth(x), "odometer": x.odometer()})
        if day["date"]:
            day["segments"] = vu_changes_to_segments(day["date"], changes)
        vf.activities.append(day)
        return
    if name == "overview":
        o = vf.overview
        for rtype, size, recs in arrays:
            for b in recs:
                x = Reader(b)
                if rtype == 0x04:
                    o["member_state_certificate"] = b.hex()
                elif rtype == 0x0F:
                    o["vu_certificate"] = b.hex()
                elif rtype == 0x0A:
                    o["vin"] = x.ia5(17)
                elif rtype == 0x0B:
                    o["vehicle_registration"] = {"nation": "", "number": x.vehicle_registration_number()}
                elif rtype == 0x24:
                    o["vehicle_registration"] = x.vehicle_registration()
                elif rtype == 0x03:
                    o["current_time"] = x.time_real()
                elif rtype == 0x13:
                    o["downloadable_from"] = x.time_real()
                    o["downloadable_to"] = x.time_real()
                elif rtype == 0x02:
                    o["card_slots"] = card_slots(x.u8())
                elif rtype == 0x14:
                    o["last_download"] = {"time": x.time_real(), "card": x.full_card_number_gen(),
                                          "company": x.name()}
                elif rtype == 0x10:
                    o.setdefault("company_locks", []).append({
                        "lock_in": x.time_real(), "lock_out": x.time_real(), "company": x.name(),
                        "address": x.address(), "card": x.full_card_number_gen()})
                elif rtype == 0x11:
                    o.setdefault("controls", []).append({
                        "control_type": codes.control_type(x.u8()), "time": x.time_real(),
                        "card": x.full_card_number_gen(), "download_begin": x.time_real(),
                        "download_end": x.time_real()})
        return
    if name == "events":
        ev = vf.events
        for rtype, size, recs in arrays:
            for b in recs:
                x = Reader(b)
                if rtype == 0x18:
                    ev["faults"].append(event_record(x, 2, True))
                elif rtype == 0x15:
                    ev["events"].append(event_record(x, 2, False))
                elif rtype == 0x1A:
                    ev["overspeed_control"] = {"last_control": x.time_real(), "first_since": x.time_real(),
                                               "number_since": x.u8()}
                elif rtype == 0x1B:
                    ev["overspeed"].append(overspeed_record(x, 2))
                elif rtype == 0x1E:
                    ev["time_adjustments"].append(time_adj_record(x, 2))
                elif rtype == 0x1D:
                    ev["time_adjustments"].append({"old_time": x.time_real(), "new_time": x.time_real(),
                                                   "workshop": "GNSS", "workshop_address": "", "card": None})
                elif rtype == 0x1F:
                    e = {"type": x.u8()}
                    e["description"] = codes.event_type(e["type"])
                    e["purpose"] = codes.EVENT_PURPOSE.get(x.u8(), "")
                    e["begin"] = x.time_real()
                    e["end"] = x.time_real()
                    ev["power_interruptions"].append(e)
        return
    if name == "speed":
        for rtype, size, recs in arrays:
            if rtype == 0x12:
                for b in recs:
                    vf.speed_blocks.append((time_real(b[0:4]), list(b[4:64])))
        return
    if name == "technical":
        t = vf.technical
        for rtype, size, recs in arrays:
            for b in recs:
                x = Reader(b)
                if rtype == 0x19:
                    t["identification"] = vu_identification(x, 2, size)
                elif rtype == 0x20:
                    t.setdefault("sensor", []).append({"serial": x.extended_serial(), "approval": x.ia5(16),
                                                       "pairing_date": x.time_real()})
                elif rtype == 0x21:
                    t.setdefault("gnss_receiver", []).append({"serial": x.extended_serial(),
                                                              "approval": x.ia5(16),
                                                              "coupling_date": x.time_real()})
                elif rtype == 0x0C:
                    t.setdefault("calibrations", []).append(calibration_record(x, 2))
                elif rtype == 0x0E:
                    t.setdefault("cards", []).append(b.hex())
        return
