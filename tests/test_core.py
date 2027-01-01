# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
from datetime import datetime, timedelta, timezone

from tuxotacho.parsers import load_bytes, CardFile, VuFile
from tuxotacho.analysis.engine import analyse, Settings
from tuxotacho.model import DRIVE

from builder import card_file, schedule, vu_gen1, vu_gen2

UTC = timezone.utc
NOW = datetime(2026, 12, 1, tzinfo=UTC)


def normal_week(start):
    plan = []
    for _ in range(5):
        plan += [("A", 0.5), ("L", 4), ("R", 0.75), ("L", 4), ("A", 0.5), ("R", 14.25)]
    plan += [("R", 48)]
    return schedule(start, plan)


def rules(an, include_info=False):
    return sorted(v.rule for v in an.violations if include_info or v.category != "INFO")


def test_card_roundtrip():
    iv = normal_week(datetime(2026, 11, 2, 6, tzinfo=UTC))
    cf = load_bytes(card_file(iv, last_download=datetime(2026, 11, 20, tzinfo=UTC)))
    assert isinstance(cf, CardFile)
    assert not cf.errors, cf.errors
    assert cf.generation == 1
    d = cf.to_driver()
    assert d.surname == "Mustermann"
    assert d.card_number == "DF00000012345601"
    assert d.birth_date.year == 1980
    drive = sum(s.minutes for s in d.segments() if s.activity == DRIVE)
    assert drive == 5 * 8 * 60
    assert cf.best("Events_Data")[0]["type"] == 4
    assert cf.best("Vehicles_Used")[0]["distance"] == 1500


def test_clean_week_has_no_violations():
    iv = normal_week(datetime(2026, 11, 2, 6, tzinfo=UTC))
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    assert rules(an) == []
    assert an.shifts[0].driving == 480
    assert an.shifts[0].rest_type == "regulär"


def test_break_violation():
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC), [("L", 5.5), ("R", 0.75), ("L", 2), ("R", 13)])
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    v = [x for x in an.violations if x.rule == "561-7"]
    assert len(v) == 1 and v[0].value == 330 and v[0].category == "SI"


def test_split_break_ok():
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC),
                  [("L", 2), ("R", 0.25), ("L", 2.5), ("R", 0.5), ("L", 4), ("R", 13)])
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    assert "561-7" not in rules(an)


def test_wrong_split_order():
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC),
                  [("L", 2), ("R", 0.5), ("L", 2), ("R", 0.25), ("L", 1), ("R", 13)])
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    assert "561-7" in rules(an)


def test_daily_driving_and_extensions():
    plan = []
    for _ in range(3):
        plan += [("L", 4.5), ("R", 0.75), ("L", 4.5), ("R", 0.75), ("L", 1), ("R", 12.5)]
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC), plan)
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    v = [x for x in an.violations if x.rule == "561-6.1"]
    assert len(v) == 1                     # third 10 h day
    assert v[0].start.day == 4


def test_daily_driving_11h():
    iv = schedule(datetime(2026, 11, 2, 5, tzinfo=UTC),
                  [("L", 4.5), ("R", 0.75), ("L", 4.5), ("R", 0.75), ("L", 2), ("R", 12)])
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    v = [x for x in an.violations if x.rule == "561-6.1"][0]
    assert v.value == 660 and v.category == "SI"


def test_reduced_daily_rest_count():
    plan = []
    for _ in range(5):
        plan += [("L", 4), ("R", 0.75), ("L", 4), ("A", 4.25), ("R", 10)]
    plan += [("R", 50)]
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC), plan)
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    assert rules(an).count("561-8.4") == 1


def test_short_daily_rest():
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC),
                  [("L", 4), ("R", 0.75), ("L", 4), ("A", 7.25), ("R", 8), ("L", 4), ("R", 12)])
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    v = [x for x in an.violations if x.rule == "561-8.2"]
    assert len(v) == 1 and v[0].value == 480 and v[0].category == "MI"


def test_weekly_rest_6x24():
    plan = []
    for _ in range(7):
        plan += [("L", 4), ("R", 0.75), ("L", 3), ("R", 16.25)]
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC), [("R", 1)] + plan)
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    # no weekly rest recorded at all -> no 6x24 check possible without a previous weekly rest
    plan2 = [("R", 46)] + plan + [("R", 46)]
    iv2 = schedule(datetime(2026, 11, 1, 0, tzinfo=UTC), plan2)
    an2 = analyse(load_bytes(card_file(iv2)).to_driver(), now=NOW)
    v = [x for x in an2.violations if x.rule == "561-8.6"]
    assert len(v) == 1 and v[0].category == "SI"


def test_reduced_weekly_compensation():
    wk = []
    for _ in range(5):
        wk += [("L", 4), ("R", 0.75), ("L", 4), ("R", 15.25)]
    wk = wk[:-1]
    plan = [("R", 46)] + wk + [("R", 30)] + wk + [("R", 30)] + wk + [("R", 12)]
    iv = schedule(datetime(2026, 10, 4, 0, tzinfo=UTC), plan)
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    assert "561-8.6" in rules(an)                       # two reduced weekly rests in a row
    assert any(v.rule == "561-8.6b" for v in an.violations)


def test_weekly_driving():
    plan = []
    for _ in range(7):
        plan += [("L", 4.5), ("R", 0.75), ("L", 4.5), ("R", 14.25)]
    iv = schedule(datetime(2026, 11, 2, 0, tzinfo=UTC), plan)
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    v = [x for x in an.violations if x.rule == "561-6.2"]
    assert len(v) == 1 and v[0].value == 63 * 60 and v[0].category == "SI"


def test_arbzg_breaks():
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC), [("A", 3), ("L", 3.5), ("A", 1), ("R", 14)])
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    assert "ArbZG-4" in rules(an)


def test_download_overdue():
    iv = normal_week(datetime(2026, 11, 2, 6, tzinfo=UTC))
    an = analyse(load_bytes(card_file(iv, last_download=datetime(2026, 10, 1, tzinfo=UTC))).to_driver(), now=NOW)
    assert "DL-28" in rules(an, include_info=True)


def test_vu_gen1():
    iv = normal_week(datetime(2026, 11, 2, 6, tzinfo=UTC))
    vf = load_bytes(vu_gen1(iv))
    assert isinstance(vf, VuFile)
    assert not vf.errors, vf.errors
    assert vf.generation == 1
    assert vf.vehicle == "D B-XY 123"
    assert vf.technical["identification"]["manufacturer_name"].startswith("Continental")
    assert len(vf.events["faults"]) == 1 and len(vf.events["events"]) == 1
    drivers = vf.drivers()
    assert drivers[0].card_number == "DF00000012345601"
    drive = sum(s.minutes for s in drivers[0].segments() if s.activity == DRIVE)
    assert drive == 5 * 8 * 60
    an = analyse(drivers[0], now=NOW)
    assert rules(an) == []


def test_vu_gen2():
    iv = normal_week(datetime(2026, 11, 2, 6, tzinfo=UTC))
    vf = load_bytes(vu_gen2(iv))
    assert not vf.errors, vf.errors
    assert vf.generation == 2
    assert vf.technical["identification"]["manufacturer_name"].startswith("Stoneridge")
    drivers = vf.drivers()
    assert drivers[0].surname == "Mustermann"
    drive = sum(s.minutes for s in drivers[0].segments() if s.activity == DRIVE)
    assert drive == 5 * 8 * 60


def test_month_year_summary():
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    from tuxotacho.analysis.engine import analyse, Settings
    from tuxotacho.analysis.summary import summarise, table_rows
    from tuxotacho.parsers import load_bytes
    from builder import card_file, schedule
    utc = timezone.utc
    iv = schedule(datetime(2026, 1, 30, 6, tzinfo=utc),
                  [("L", 4), ("R", 0.75), ("L", 4), ("R", 15), ("L", 4), ("R", 0.75), ("A", 2), ("R", 15)])
    an = analyse(load_bytes(card_file(iv)).to_driver(), Settings())
    months, years = summarise(an, ZoneInfo("Europe/Berlin"))
    assert sum(m.shifts for m in months) == years[0].shifts == len(an.shifts)
    assert sum(m.driving for m in months) == years[0].driving == 12 * 60
    assert years[0].work >= 120
    rows = table_rows(an, ZoneInfo("Europe/Berlin"))
    assert rows[-1][0] == "year"


def test_expiry_reminder_monthly():
    from datetime import datetime, timezone, timedelta
    from tuxotacho import archive
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    cfg = {}
    assert not archive.expiry_reminder_due(cfg, "X", now + timedelta(days=200), now)
    assert archive.expiry_reminder_due(cfg, "X", now + timedelta(days=150), now)
    cfg["expiry_reminded"] = {"X": "2026-12"}
    assert not archive.expiry_reminder_due(cfg, "X", now + timedelta(days=150), now)
    assert archive.expiry_reminder_due(cfg, "X", now + timedelta(days=150), now + timedelta(days=20))


def test_remaining_times():
    from datetime import datetime, timezone, timedelta
    from zoneinfo import ZoneInfo
    from tuxotacho.analysis.engine import analyse, Settings
    from tuxotacho.analysis.remaining import remaining_times
    from tuxotacho.parsers import load_bytes
    from builder import card_file, schedule
    utc = timezone.utc
    t0 = datetime(2026, 11, 2, 6, tzinfo=utc)      # Monday
    iv = schedule(t0, [("L", 4), ("R", 0.75), ("L", 2), ("A", 0.5)])
    an = analyse(load_bytes(card_file(iv)).to_driver(), Settings())
    at = t0 + timedelta(hours=7.25)
    r = {x.label: x for x in remaining_times(an, at, Settings(), ZoneInfo("Europe/Berlin"))}
    assert r["Tägliche Lenkzeit"].measured == 6 * 60
    assert r["Lenkzeit ohne Unterbrechung"].measured == 2 * 60
    assert r["Wöchentliche Lenkzeit"].measured == 6 * 60
    assert r["Zeit bis zur nächsten Tagesruhezeit (allein fahrend)"].measured == 7 * 60 + 15


def test_passenger_12_day_rule():
    from datetime import datetime, timezone
    from tuxotacho.analysis.engine import analyse, Settings
    from tuxotacho.parsers import load_bytes
    from builder import card_file, schedule
    t0 = datetime(2026, 9, 5, 6, tzinfo=timezone.utc)   # driving starts 06:00 local time (CEST)
    plan = [("R", 46)]
    for _ in range(9):                       # 9 working days without weekly rest
        plan += [("L", 4), ("R", 0.75), ("L", 3), ("R", 16.25)]
    plan += [("R", 70)]
    d = load_bytes(card_file(schedule(t0, plan))).to_driver()
    goods = [v for v in analyse(d, Settings()).violations if v.rule == "561-8.6"]
    pax = [v for v in analyse(d, Settings(passenger_12day=True)).violations if v.rule.startswith("561-8.6")
           and "reduziert" not in v.title]
    assert goods
    assert not pax


def test_12_day_rule_night_driving():
    # same plan, but driving starts at 23:00 local time: 4 h at night without a break (Art. 8(6a)(d), row E7)
    t0 = datetime(2026, 9, 5, 0, tzinfo=UTC)
    plan = [("R", 46)]
    for _i in range(9):
        plan += [("L", 4), ("R", 0.75), ("L", 3), ("R", 16.25)]
    plan += [("R", 70)]
    d = load_bytes(card_file(schedule(t0, plan))).to_driver()
    night = [v for v in analyse(d, Settings(passenger_12day=True)).violations if "nachts" in v.title
             or "night" in v.title]
    assert night and night[0].category == "SI"
    assert not [v for v in analyse(d, Settings()).violations if "nachts" in v.title or "night" in v.title]


def test_severity_rows_2024_846():
    from tuxotacho.analysis.engine import cat_below
    # D1-D3 daily rest 11 h, D4-D6 reduced 9 h
    assert [cat_below(x * 60, 10, 8.5) for x in (10.5, 9, 8)] == ["MI", "SI", "VSI"]
    assert [cat_below(x * 60, 8, 7) for x in (8.5, 7.5, 6.5)] == ["MI", "SI", "VSI"]


def test_catalogues_are_complete_and_keep_placeholders():
    import json
    import re
    from pathlib import Path
    from tuxotacho.i18n import LANGUAGES
    folder = Path(__file__).parent.parent / "tuxotacho" / "locale"
    en = json.loads((folder / "en.json").read_text(encoding="utf-8"))
    for lang in set(LANGUAGES) - {"auto", "de"}:
        cat = json.loads((folder / f"{lang}.json").read_text(encoding="utf-8"))
        assert set(cat) == set(en), lang
        for de, text in cat.items():
            assert sorted(re.findall(r"\{(\d+)", de)) == sorted(re.findall(r"\{(\d+)", text)), (lang, de)
            assert de.count("<") == text.count("<"), (lang, de)


def test_rest_running_at_download_is_not_judged():
    t0 = datetime(2026, 11, 2, 6, tzinfo=UTC)
    iv = schedule(t0, [("L", 4), ("R", 0.75), ("L", 4), ("R", 2)])
    d = load_bytes(card_file(iv)).to_driver()
    d.download_time = t0 + timedelta(hours=10, minutes=45)
    an = analyse(d, now=NOW)
    assert "561-8.2" not in rules(an)
    assert an.shifts[-1].rest_type == "offen"


def test_minimum_wage_check():
    from tuxotacho.analysis.wage import check, minimum_wage
    assert minimum_wage(2026, 12) == 13.90
    assert minimum_wage(2027, 1) == 14.60
    assert check({"type": "hourly", "amount": 18.0}, 2027, 1, 200 * 60).status == "ok"
    low = check({"type": "hourly", "amount": 14.0}, 2027, 1, 100 * 60)
    assert low.status == "low" and round(low.missing, 2) == 60.0
    assert check({"type": "monthly", "amount": 2800}, 2026, 11, 190 * 60).status == "ok"
    assert check({"type": "monthly", "amount": 2400}, 2026, 11, 190 * 60).status == "low"
    assert check({"type": "monthly", "amount": 2400}, 2026, 12, 90 * 60, partial=True).status == "partial"
    assert check({}, 2026, 11, 190 * 60).status == "none"


def test_update_version_compare():
    from tuxotacho.updater import parse_version, newer, Release
    assert parse_version("v0.10.0") > parse_version("0.9.9")
    assert newer(Release("99.0.0", "v99.0.0", "", ""))
    assert not newer(Release("0.0.1", "v0.0.1", "", ""))


def test_timesheet_shifts_and_ods(tmp_path):
    import zipfile
    from zoneinfo import ZoneInfo
    from tuxotacho import timesheet
    from tuxotacho.model import DriverData, DayRecord, Segment, REST, WORK, AVAILABLE
    tz = ZoneInfo("Europe/Berlin")
    t = lambda h, m, d=5: datetime(2026, 1, d, h, m, tzinfo=tz).astimezone(timezone.utc)
    segs = [
        Segment(t(5, 58), t(9, 0), DRIVE),
        Segment(t(9, 0), t(9, 45), REST),
        Segment(t(9, 45), t(10, 15), AVAILABLE),
        Segment(t(10, 15), t(15, 0), WORK),
        Segment(t(15, 0), t(15, 28), REST),       # card still in after work
        Segment(t(15, 28), t(23, 59), REST, card_inserted=False),
        # next day: card left in overnight, long rest must not be part of the shift
        Segment(t(4, 0, 6), t(6, 1, 6), REST),
        Segment(t(6, 1, 6), t(14, 26, 6), DRIVE),
        Segment(t(14, 26, 6), t(14, 47, 6), REST),
    ]
    drv = DriverData(surname="Mustermann", first_names="Max",
                     days=[DayRecord(t(0, 0), None, 0, segs)])
    sh = timesheet.shifts(drv, tz, 15, 45)
    first = sh[datetime(2026, 1, 5).date()]
    assert first.begin.strftime("%H:%M") == "05:43" and first.end.strftime("%H:%M") == "16:13"
    assert first.breaks == 45 and first.available == 30
    second = sh[datetime(2026, 1, 6).date()]
    assert second.card_in.strftime("%H:%M") == "06:01" and second.card_out.strftime("%H:%M") == "14:47"
    p = tmp_path / "s.ods"
    assert timesheet.write_ods(p, drv, 2026, tz, 15, 45) == 2
    with zipfile.ZipFile(p) as z:
        assert z.namelist()[0] == "mimetype"
        content = z.read("content.xml").decode()
    assert "PT05H43M00S" in content and "PT16H13M00S" in content and 'table:name="Feiertage"' in content
    assert timesheet.easter(2026) == datetime(2026, 4, 5).date()


def test_update_assets_and_package_commands(monkeypatch):
    import json
    from pathlib import Path
    from tuxotacho import updater
    rels = [{"tag_name": "v9.9.9", "html_url": "x", "body": "", "assets": [
        {"name": "tuxotacho_9.9.9_amd64.deb", "browser_download_url": "https://h/a.deb"},
        {"name": "tuxotacho-9.9.9-1.x86_64.rpm", "browser_download_url": "https://h/a.rpm"},
        {"name": "TuxoTacho-9.9.9-x86_64.AppImage", "browser_download_url": "https://h/a.AppImage"},
        {"name": "TuxoTacho-9.9.9-setup.exe", "browser_download_url": "https://h/s.exe"}]}]
    monkeypatch.setattr(updater, "_get", lambda url: json.dumps(rels).encode())
    rel = updater.latest_release()
    assert (rel.deb_url, rel.rpm_url, rel.appimage_url) == ("https://h/a.deb", "https://h/a.rpm", "https://h/a.AppImage")
    assert rel.exe_url == "https://h/s.exe"
    monkeypatch.setattr(updater.shutil, "which", lambda name: name in ("zypper",))
    assert updater.package_command("rpm", Path("/t/p.rpm"))[:3] == ["zypper", "--non-interactive", "install"]
    monkeypatch.setattr(updater.shutil, "which", lambda name: name in ("apt-get", "dnf"))
    assert updater.package_command("deb", Path("/t/p.deb"))[0] == "apt-get"
    assert updater.package_command("rpm", Path("/t/p.rpm"))[0] == "dnf"


def test_departure_check_hint():
    day = [("A", 5 / 60), ("L", 4), ("R", 0.75), ("L", 4), ("A", 0.5), ("R", 15)]
    ok = [("A", 0.25), ("L", 4), ("R", 0.75), ("L", 4), ("A", 0.5), ("R", 14.5)]
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC), day + ok)
    driver = load_bytes(card_file(iv)).to_driver()
    an = analyse(driver, now=NOW)
    hints = [v for v in an.violations if v.rule == "ABF"]
    assert len(hints) == 1 and hints[0].value == 5 and hints[0].category == "INFO"
    assert hints[0].end == datetime(2026, 11, 2, 6, 5, tzinfo=UTC)
    off = Settings()
    off.departure_check_min = 0
    assert not [v for v in analyse(driver, off, now=NOW).violations if v.rule == "ABF"]


def test_cloud_dav_url():
    from tuxotacho.cloud import dav_url
    assert dav_url("cloud.example.de", "max") == "https://cloud.example.de/remote.php/dav/files/max/"
    assert dav_url("https://example.de/nextcloud/", "a b") == "https://example.de/nextcloud/remote.php/dav/files/a%20b/"
    assert dav_url("https://example.de/webdav", "u") == "https://example.de/webdav/"


def test_long_rest_mid_week_is_daily_rest_when_not_needed():
    day = [("A", 0.5), ("L", 4), ("R", 0.75), ("L", 4), ("A", 0.5)]
    # job starts Monday; 25 h rest from Tuesday evening, regular weekend rest within 6 x 24 h
    plan = day + [("R", 14.25)] + day + [("R", 25.25)] + day + [("R", 14.25)] + day + [("R", 62.25)]
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC), plan)
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    assert len(an.weekly_rests) == 1 and an.weekly_rests[0].rest >= 62 * 60
    assert not [v for v in an.violations if v.rule.startswith("561-8.6")]
    assert not any("wöchentlich reduziert" in sh.rest_type for sh in an.shifts)


def test_long_rest_counts_as_reduced_weekly_rest_when_needed():
    day = [("A", 0.5), ("L", 4), ("R", 0.75), ("L", 4), ("A", 0.5)]
    plan = []
    for _ in range(5):
        plan += day + [("R", 14.25)]
    plan += [("R", 16)]                 # 30 h weekend rest = reduced weekly rest
    for _ in range(6):
        plan += day + [("R", 14.25)]
    plan += [("R", 50)]
    iv = schedule(datetime(2026, 11, 2, 6, tzinfo=UTC), plan)
    an = analyse(load_bytes(card_file(iv)).to_driver(), now=NOW)
    assert [b.rest // 60 for b in an.weekly_rests][:1] == [30]


def _two_reduced_abroad(start, country="F", compensate=True):
    day = [("A", 0.5), ("L", 4), ("R", 0.75), ("L", 4), ("A", 0.5)]
    plan = []
    rests = [48, 48, 30, 30, 75 if compensate else 45, 48, 48]
    for r in rests:
        for _ in range(4):
            plan += day + [("R", 14.25)]
        plan += day + [("R", r)]
    iv = schedule(start, plan)
    driver = load_bytes(card_file(iv)).to_driver()
    driver.nation = "D"
    reduced = [b for b in analyse(driver, now=NOW).weekly_rests if b.rest < 45 * 60]
    assert len(reduced) == 2
    driver.countries = [(b.start - timedelta(minutes=1), country) for b in reduced]
    return driver


def _rules_86(driver, derogation=True):
    st = Settings()
    st.international_derogation = derogation
    return [v.rule if v.category != "INFO" else (v.rule, "INFO") for v in analyse(driver, st, now=NOW).violations
            if v.rule.startswith("561-8.6") and v.rule != "561-8.6b"]


def test_two_reduced_weekly_rests_abroad_derogation():
    start = datetime(2026, 3, 2, 6, tzinfo=UTC)
    assert _rules_86(_two_reduced_abroad(start)) == []
    assert _rules_86(_two_reduced_abroad(start), derogation=False) == ["561-8.6"]
    assert _rules_86(_two_reduced_abroad(start, country="D")) == ["561-8.6"]
    assert _rules_86(_two_reduced_abroad(start, compensate=False)) == ["561-8.6"]
    no_data = _two_reduced_abroad(start)
    no_data.countries = []
    assert _rules_86(no_data) == [("561-8.6x", "INFO")]


def test_derogation_only_from_20_august_2020():
    # the first reduced rest starts 413:15 h after the start of the plan: 20.08.2020 11:15 / 13.08.2020 11:15
    first = datetime(2020, 8, 3, 6, tzinfo=UTC)
    reduced = [b for b in analyse(_two_reduced_abroad(first), now=NOW).weekly_rests if b.rest < 45 * 60]
    assert reduced[0].start.date() == datetime(2020, 8, 20).date()
    assert _rules_86(_two_reduced_abroad(datetime(2020, 8, 3, 6, tzinfo=UTC))) == []
    assert _rules_86(_two_reduced_abroad(datetime(2020, 7, 27, 6, tzinfo=UTC))) == ["561-8.6"]


# --- signature check ---------------------------------------------------------------
def _tlv_items(raw):
    pos, out = 0, []
    while pos + 5 <= len(raw):
        fid, app, n = int.from_bytes(raw[pos:pos + 2], "big"), raw[pos + 2], int.from_bytes(raw[pos + 3:pos + 5], "big")
        out.append((fid, app, raw[pos + 5:pos + 5 + n]))
        pos += 5 + n
    return out


def _tlv(fid, app, v):
    return fid.to_bytes(2, "big") + bytes([app]) + len(v).to_bytes(2, "big") + v


def _g1_keys():
    import hashlib
    from cryptography.hazmat.primitives.asymmetric import rsa
    from tuxotacho import signature as S

    def new(ref):
        k = rsa.generate_private_key(public_exponent=65537, key_size=1024)
        pn = k.private_numbers()
        return k, S.RsaKey(ref, pn.public_numbers.n, pn.public_numbers.e), pn.d

    def cert(ca, ca_d, key):
        c = (b"\x01" + ca.ref + b"\x00" * 7 + b"\xff" * 4 + key.ref + key.n.to_bytes(128, "big")
             + key.e.to_bytes(8, "big"))
        sr = b"\x6a" + c[:106] + hashlib.sha1(c).digest() + b"\xbc"
        return pow(int.from_bytes(sr, "big"), ca_d, ca.n).to_bytes(128, "big") + c[106:] + ca.ref
    return new, cert


def test_signature_gen1_card_valid_and_tampered(monkeypatch):
    import pytest
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    from tuxotacho import signature as S
    new, cert = _g1_keys()
    _rk, root, root_d = new(b"TESTROOT")
    _mk, ms, ms_d = new(b"TESTMSCA")
    card_priv, card, _cd = new(b"TESTCARD")
    monkeypatch.setattr(S, "ROOT_G1", root)
    plain = card_file(normal_week(datetime(2026, 11, 2, 6, tzinfo=UTC)))
    out = b""
    for fid, app, v in _tlv_items(plain):
        if app in (1, 3):
            continue                       # the builder's dummy signatures
        out += _tlv(fid, app, v)
        if app == 0 and fid not in (0x0002, 0x0005) and fid < 0xC100:
            out += _tlv(fid, 1, card_priv.sign(v, padding.PKCS1v15(), hashes.SHA1()))
    out += _tlv(0xC108, 0, cert(root, root_d, ms)) + _tlv(0xC100, 0, cert(ms, ms_d, card))
    res = S.verify_card(load_bytes(out))
    assert res.status == S.VALID and res.checked > 3, (res.failed, res.notes)
    # change one byte of the activity data
    i = out.index(b"\x05\x04\x00") + 20
    bad = out[:i] + bytes([out[i] ^ 1]) + out[i + 1:]
    res = S.verify_card(load_bytes(bad))
    assert res.status == S.INVALID and res.failed
    # unknown root: not checked, never "invalid"
    monkeypatch.setattr(S, "ROOT_G1", S.RsaKey(b"OTHERKEY", root.n, root.e))
    assert S.verify_card(load_bytes(bad)).status == S.UNCHECKED


def test_signature_gen2_ecdsa_and_certificates():
    import os
    import pytest
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    from tuxotacho import signature as S
    for oid, curve, h in (("1.3.36.3.3.2.8.1.1.7", ec.BrainpoolP256R1(), hashes.SHA256()),
                          ("1.3.36.3.3.2.8.1.1.11", ec.BrainpoolP384R1(), hashes.SHA384()),
                          ("1.3.36.3.3.2.8.1.1.13", ec.BrainpoolP512R1(), hashes.SHA512()),
                          ("1.2.840.10045.3.1.7", ec.SECP256R1(), hashes.SHA256()),
                          ("1.3.132.0.34", ec.SECP384R1(), hashes.SHA384()),
                          ("1.3.132.0.35", ec.SECP521R1(), hashes.SHA512())):
        k = ec.generate_private_key(curve)
        data = os.urandom(200)
        r, s = decode_dss_signature(k.sign(data, ec.ECDSA(h)))
        L = (k.curve.key_size + 7) // 8
        sig = r.to_bytes(L, "big") + s.to_bytes(L, "big")
        pt = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        assert S.ecdsa_verify(oid, pt, data, sig)
        assert not S.ecdsa_verify(oid, pt, data + b"!", sig)
    # the built-in ERCA Gen2 root certificate is self-signed
    root = S.g2_parse_certificate(S.ERCA_G2_ROOT1)
    assert root.car == root.key.ref and S.g2_check(root, [root.key]) is not None


def test_signature_demo_vu_is_unchecked_not_invalid():
    from tuxotacho import signature as S
    for raw in (vu_gen1(normal_week(datetime(2026, 11, 2, 6, tzinfo=UTC))),
                vu_gen2(normal_week(datetime(2026, 11, 2, 6, tzinfo=UTC)))):
        assert S.verify(load_bytes(raw)).status == S.UNCHECKED


def test_break_while_unloading_hint():
    # 4:30 h driving, "break" of 45 min between two blocks of other work (unloading), then 4 h driving
    t0 = datetime(2026, 11, 3, 5, tzinfo=UTC)
    plan = [("A", 0.25), ("L", 4.5), ("A", 0.25), ("R", 0.75), ("A", 0.25), ("L", 4), ("A", 0.25), ("R", 13.75)]
    d = load_bytes(card_file(schedule(t0, plan))).to_driver()
    an = analyse(d, Settings())
    hints = [v for v in an.violations if v.rule == "PAUSE-LADEN"]
    assert len(hints) == 1 and "gebraucht" in hints[0].text or "needed" in hints[0].text
    assert not [v for v in an.violations if v.rule == "561-7"]      # the booked break itself is accepted
    # a long lunch break that is not needed for any rule: no hint without a load entry
    plan = [("A", 0.25), ("L", 2), ("A", 0.25), ("R", 0.75), ("A", 0.25), ("L", 2), ("R", 15.5)]
    d = load_bytes(card_file(schedule(t0, plan))).to_driver()
    assert not [v for v in analyse(d, Settings()).violations if v.rule == "PAUSE-LADEN"]
    # ... but with an unload entry of the card inside the break there is one
    d.loads = [(t0 + timedelta(hours=2.75), "Entladen")]
    hints = [v for v in analyse(d, Settings()).violations if v.rule == "PAUSE-LADEN"]
    assert len(hints) == 1 and hints[0].title.startswith(("Pause während", "Break booked"))


def test_tips_for_the_driver():
    from tuxotacho.analysis.tips import tips, WARN, GOOD
    t0 = datetime(2026, 11, 3, 5, tzinfo=UTC)
    plan = [("A", 0.25), ("L", 4.5), ("A", 0.25), ("R", 0.75), ("A", 0.25), ("L", 4), ("A", 0.25), ("R", 13.75)]
    an = analyse(load_bytes(card_file(schedule(t0, plan))).to_driver(), Settings())
    tt = tips(an)
    assert tt[0].level == WARN and "PAUSE-LADEN" in tt[0].rules
    an = analyse(load_bytes(card_file(normal_week(datetime(2026, 11, 2, 6, tzinfo=UTC)))).to_driver(), Settings())
    assert any(t.level == GOOD for t in tips(an)) or any(t.level == WARN for t in tips(an))


def test_archive_history_adds_older_days(tmp_path, monkeypatch):
    from tuxotacho import archive
    monkeypatch.setenv("TUXOTACHO_ARCHIVE", str(tmp_path))
    old = card_file(normal_week(datetime(2026, 10, 5, 6, tzinfo=UTC)) + normal_week(datetime(2026, 10, 12, 6, tzinfo=UTC)))
    new = card_file(normal_week(datetime(2026, 10, 12, 6, tzinfo=UTC)) + normal_week(datetime(2026, 10, 19, 6, tzinfo=UTC)))
    for raw, when in ((old, datetime(2026, 10, 18, tzinfo=UTC)), (new, datetime(2026, 10, 25, tzinfo=UTC))):
        p = archive.store(raw, load_bytes(raw), when)
    p.rename(p.with_suffix(".ddd"))          # lower-case extension is found too
    d = load_bytes(new).to_driver()
    first = d.days[0].date
    added = d.add_history(archive.card_history(d.card_number))
    assert added > 0 and d.days[0].date < first and d.history_files == 1
    dates = [x.date for x in d.days]
    assert len(dates) == len(set(dates)) and dates == sorted(dates)
    assert d.add_history(archive.card_history(d.card_number)) == 0     # nothing twice


def test_expired_card_with_successor_in_archive(tmp_path, monkeypatch):
    from tuxotacho import archive
    monkeypatch.setenv("TUXOTACHO_ARCHIVE", str(tmp_path))
    iv = normal_week(datetime(2026, 10, 5, 6, tzinfo=UTC))
    old_exp, new_exp = datetime(2025, 11, 10, tzinfo=UTC), datetime(2030, 11, 10, tzinfo=UTC)
    old = card_file(iv, card_no="DF00000012345600", expiry=old_exp)
    assert archive.successor_card("DF00000012345600", "Mustermann, Max", old_exp) is None
    new = card_file(iv, card_no="DF00000012345601", expiry=new_exp)
    archive.store(new, load_bytes(new), datetime(2026, 10, 12, tzinfo=UTC))
    archive.store(old, load_bytes(old), datetime(2025, 11, 1, tzinfo=UTC))
    s = archive.successor_card("DF00000012345600", "Mustermann, Max", old_exp)
    assert s is not None and s.key == "DF00000012345601"
    assert archive.successor_card("DF00000012345601", "Mustermann, Max", new_exp) is None


def test_archive_history_includes_the_old_card(tmp_path, monkeypatch):
    from tuxotacho import archive
    monkeypatch.setenv("TUXOTACHO_ARCHIVE", str(tmp_path))
    old = card_file(normal_week(datetime(2025, 10, 6, 6, tzinfo=UTC)), card_no="DF00000012345600",
                    expiry=datetime(2025, 11, 10, tzinfo=UTC))
    new = card_file(normal_week(datetime(2026, 10, 5, 6, tzinfo=UTC)), card_no="DF00000012345601")
    other = card_file(normal_week(datetime(2025, 9, 1, 6, tzinfo=UTC)), card_no="DF00000099999901",
                      surname="Anders", first="Anna")
    for raw, when in ((old, datetime(2025, 11, 1, tzinfo=UTC)), (new, datetime(2026, 10, 12, tzinfo=UTC)),
                      (other, datetime(2025, 9, 8, tzinfo=UTC))):
        archive.store(raw, load_bytes(raw), when)
    d = load_bytes(new).to_driver()
    added = d.add_history(archive.card_history(d.card_number, driver=d))
    assert added > 0 and d.days[0].date.year == 2025 and d.days[0].date.month == 10   # old card, not Anna


def test_full_history_from_the_old_card_and_single_driver(tmp_path, monkeypatch):
    from tuxotacho import archive
    monkeypatch.setenv("TUXOTACHO_ARCHIVE", str(tmp_path))
    old = card_file(normal_week(datetime(2025, 10, 6, 6, tzinfo=UTC)), card_no="DF00000012345600")
    new = card_file(normal_week(datetime(2026, 4, 6, 6, tzinfo=UTC)), card_no="DF00000012345601")
    archive.store(new, load_bytes(new), datetime(2026, 4, 12, tzinfo=UTC))
    p_old = archive.store(old, load_bytes(old), datetime(2026, 12, 29, tzinfo=UTC))   # old card read later
    d = archive.full_history(load_bytes(old).to_driver())
    years = {x.date.year for x in d.days}
    assert years == {2025, 2026} and d.card_number == "DF00000012345601"
    groups = archive.drivers_in_archive()
    assert len(groups) == 1 and archive.newest_file(groups[0]) != p_old


def test_update_asks_github_first_and_codeberg_only_as_fallback(monkeypatch):
    import json
    from tuxotacho import updater
    asked = []
    def get(url):
        asked.append(url)
        if "api.github.com" in url:
            raise updater.UpdateError("offline")
        return json.dumps([{"tag_name": "v9.9.9", "html_url": "cb", "body": "", "assets": []}]).encode()
    monkeypatch.setattr(updater, "_get", get)
    rel = updater.latest_release()
    assert "api.github.com" in asked[0] and "codeberg.org" in asked[1] and rel.version == "9.9.9"
    monkeypatch.setattr(updater, "_get", lambda url: json.dumps([{"tag_name": "v9.9.8", "html_url": "gh", "assets": []}]).encode())
    assert updater.latest_release().source_url.startswith("https://github.com/holzdieb/tuxotacho/archive/refs/tags/")


def test_language_switch_at_runtime_retranslates_tables():
    from tuxotacho import i18n, codes
    from tuxotacho.model import ACTIVITY_LABELS, DRIVE
    old = i18n.LANG
    try:
        i18n.set_language("fr")
        assert ACTIVITY_LABELS[DRIVE] == "Conduite" and i18n._("Fahrzeug") == "Véhicule"
        i18n.set_language("de")
        assert ACTIVITY_LABELS[DRIVE] == "Lenken" and codes.EVENT_TYPES[2] == "Kartenkonflikt"
    finally:
        i18n.set_language(old)


def test_posting_rules_and_foreign_minimum_wages():
    from datetime import date
    from tuxotacho.analysis.posting import classify, minimum, MonthPosting, POSTED, UNSURE, HOME
    assert classify("D", "NL", "D") == "bilateral" and classify("NL", "D", "D") == "bilateral"
    assert classify("NL", "NL", "D") == "cabotage" and classify("NL", "F", "D") == "cross-trade"
    assert classify(None, "NL", "D") == "unknown"
    assert minimum("NL", date(2027, 1, 1)) == 15.29 and minimum("D", date(2026, 12, 1)) == 13.90
    assert minimum("PL", date(2026, 5, 1), 4.0) == round(31.40 / 4.0, 2) and minimum("B", date(2026, 5, 1)) is None
    mp = MonthPosting("D")
    mp.add("D", HOME, 100 * 60)
    mp.add("NL", POSTED, 10 * 60)
    mp.add("F", UNSURE, 10 * 60)     # F is below D -> no extra
    required, extra = mp.required(date(2026, 9, 1))
    assert required == round(100 * 13.90 + 10 * 14.99 + 10 * 13.90, 2) and extra == 0.0
    from tuxotacho.analysis.wage import check
    low = check({"type": "hourly", "amount": 14.0}, 2026, 9, 120 * 60, posting=mp)
    assert low.status == "low" and round(low.missing, 2) == round(10 * (14.99 - 14.0), 2)


def test_demo_card_shows_cabotage_in_the_netherlands(tmp_path):
    import subprocess
    import sys
    from datetime import date
    from zoneinfo import ZoneInfo
    from pathlib import Path
    from tuxotacho.parsers import load_file
    from tuxotacho.analysis.posting import posting_by_month, POSTED
    subprocess.run([sys.executable, str(Path(__file__).parent / "demo.py"), str(tmp_path), "--long"], check=True,
                   capture_output=True)
    d = load_file(str(next(tmp_path.glob("*.ddd")))).to_driver()
    months = posting_by_month(analyse(d, now=NOW), "D", ZoneInfo("Europe/Berlin"))
    assert months[(2026, 9)].minutes.get(("NL", POSTED), 0) > 60


def test_sector_wage_hint_for_posted_time():
    from datetime import date
    from tuxotacho.analysis.posting import MonthPosting, POSTED, HOME
    from tuxotacho.analysis.wage import check
    mp = MonthPosting("D")
    mp.add("D", HOME, 150 * 60)
    mp.add("NL", POSTED, 10 * 60)
    c = check({"type": "hourly", "amount": 15.50}, 2027, 1, 160 * 60, posting=mp)
    assert c.status == "ok" and c.tariffs and "16,25 €" in c.tariffs[0]
