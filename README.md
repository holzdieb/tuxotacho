# TuxoTacho

*[Deutsche Version](README.de.md)*

> **Beta** – the analysis is not officially certified, no warranty. Notes for testers: [TESTING.md](TESTING.md).
> Error log: `~/.cache/tuxotacho/fehler.log` (Help › Open error log).

Download, archive and analyse tachograph driver cards and vehicle units on Linux.

![Overview](docs/screenshots/en/01-overview.png)

More pictures in [docs/screenshots/en](docs/screenshots/en). To try it without a card of your own, a demo
driver card with invented data ("Mustermann, Max") is in [examples/](examples/).

## Language

The user interface is available in German, English, Dutch, French and Polish. By default it follows the
desktop language (English for any other language). Change it under *Tools › Settings › Sprache / Language*
(takes effect immediately) or for one start with `TUXOTACHO_LANG=en tuxotacho`.

## Features

- **Download driver cards** with any PC/SC card reader (USB CCID). Supported are 1st generation cards,
  2nd generation (Smart Tachograph 1) and 2nd generation version 2 (Smart Tachograph 2).
  All files are saved with the card's signatures as a standard `.DDD` file
  (Annex 1C, Appendix 7, chapter 3).
- **Download record on the card**: after the download, date and time are written to the
  `Card_Download` file (LastCardDownload) as required by DDP_035. Can be switched off.
- **Vehicle unit files** (mass memory) from all manufacturers: Continental VDO DTCO, Stoneridge SE5000,
  Actia, Intellic etc., all generations, e.g. from a download key or a telematics system.
- **Show all data**: holder, card, driving licence, activities, events, faults, vehicles, places,
  controls, GNSS positions, border crossings, load/unload operations; for vehicle units card sessions,
  events, faults, calibrations and speed.
- **Analysis under Regulation (EC) 561/2006** (as amended by the Mobility Package, 2020/1054):
  breaks (4:30 h, 45 or 15 + 30 min), daily driving (9 h, twice 10 h), weekly and fortnightly driving
  (56 h / 90 h), daily rest (11 h, reduced 9 h at most 3×, split 3 + 9 h, 24-hour period, multi-manning
  9 h in 30 h), ferry/train, out of scope, weekly rest (45 h / 24 h, 6×24 h rule, two weeks,
  compensation by the end of the third following week), optional 12-day rule for international
  occasional passenger transport. Classified as MSI / VSI / SI / MI under Annex III Directive 2006/22/EC
  as replaced by Delegated Directive (EU) 2024/846.
- **Signature check**: the signatures of driver card and vehicle unit files are verified against the
  European root keys (ERCA, published by the EU Joint Research Centre). The result is shown as "valid",
  "invalid" (file changed or damaged) or "not checked".
- **Cloud sync** with Nextcloud, ownCloud or any WebDAV server (Tools › Set up cloud): the archive is
  synchronised at start and after every download. New files go up, files from other computers come down,
  nothing is deleted. Use an app password; it is stored in the settings file (readable only by you).
- **German Working Hours Act** (ArbZG §§ 3, 4, 21a) for employed drivers, can be switched off.
- **Departure check hint**: notes shifts (and changes of vehicle) where less than a chosen amount of other
  work (default 10 min) is recorded before the first drive. Shown as a hint, not as an infringement.
- **Remaining times**: how much driving and working time is left today, this week and this fortnight.
- **Calendar and day view**, 8-week overview, monthly and yearly summary including kilometres.
- **Card reader menu**: choose the reader, test the reader and check the card (read only), status in the
  status bar. When a driver card is inserted it is downloaded automatically, stored in the archive and
  opened (can be switched off in the settings; then only a bar with name, due date and "Download now").
- **Time sheet for LibreOffice Calc** (File menu): one sheet per month with begin, breaks, availability
  and end of every shift, totals below, weekends and public holidays coloured. Begin/end = card
  inserted/withdrawn, plus adjustable minutes before and after (settings, default 15/45).
- **Archive** with due dates: driver cards every 28 days, vehicles every 90 days, and a reminder
  starting six months before the driver card expires.
- **Reports** as PDF or HTML.
- **Monthly and yearly performance** in the sidebar (working days, working time, driving time, km): the year is
  shown by default, choosing a month in the calendar switches to that month.
- **Minimum wage check** (German MiLoG: 13.90 €/h in 2026, 14.60 €/h from 2027; for cabotage and cross-trade
  the minimum wage of the Netherlands, France or Poland, worked out from border crossings and load/unload entries): enter the gross hourly wage or the
  fixed monthly salary in the sidebar; a month below the minimum wage is shown in red right away.
- **Updates**: at every start TuxoTacho looks for a new version on GitHub (also Help › Check for updates;
  can be switched off in the settings). One click installs it: script installations are updated in place,
  the AppImage is replaced, .deb/.rpm installations get the new package via apt/dnf/zypper (password prompt).
  Afterwards TuxoTacho restarts by itself.

## Download

Releases (source archive, .deb, .rpm, AppImage, Windows setup):
https://github.com/holzdieb/tuxotacho/releases

TuxoTacho has moved from Codeberg to GitHub. This repository is the main home now; the Codeberg
repository is no longer updated.

What changed in each version is listed in the [version history](CHANGELOG.md) (German).

The Windows setup is currently not code-signed (see [code signing policy](CODE_SIGNING.md)).

## Installation

### Windows

`TuxoTacho-<version>-setup.exe` from the release installs TuxoTacho for the current user (no administrator
rights needed) with start menu entry, desktop icon and `.ddd` file association. Card readers work through the
Windows smart card service; most readers need no extra driver. Settings and logs are in `%APPDATA%\TuxoTacho`
and `%LOCALAPPDATA%\TuxoTacho`, the archive in `%USERPROFILE%\TuxoTacho`. Updates install themselves.
Building the setup on Linux: `packaging/build-windows.sh` (needs `nsis`, no Wine).

The setup is not code-signed yet, so Windows SmartScreen shows "Windows protected your PC" on the first
start. Click **More info** and then **Run anyway**. If the browser blocks the download, choose **Keep**
in the download list.

### Debian, Ubuntu, Linux Mint: .deb package

```bash
sudo apt install ./tuxotacho_<version>_amd64.deb
```

The package brings its own Qt (PySide6) and installs the card reader service `pcscd` as a dependency.
Build it yourself with `sh packaging/build-deb.sh` (result in `dist/`).

### Fedora, openSUSE: .rpm package

```bash
sudo dnf install ./tuxotacho-<version>-1.x86_64.rpm        # Fedora
sudo zypper install ./tuxotacho-<version>-1.x86_64.rpm     # openSUSE
```

Build it with `sh packaging/build-rpm.sh` (needs `rpmbuild`, on Debian/Mint `apt install rpm`).

### Every distribution: AppImage

```bash
chmod +x TuxoTacho-<version>-x86_64.AppImage
./TuxoTacho-<version>-x86_64.AppImage
```

One file with its own Python and Qt. Only the card reader service `pcscd` has to be installed.
Build it with `sh packaging/build-appimage.sh`.

### All common distributions: install script

```bash
./install.sh
```

The script detects the package manager (apt, dnf, zypper, pacman, apk, xbps) and installs the card reader
service `pcscd`, the CCID driver and `pyscard`; where the distribution has no pyscard package it is built
automatically. `pcscd` is started via systemd, OpenRC or runit. The program itself is installed without
root into `~/.local/share/tuxotacho`. Afterwards **TuxoTacho** is in the start menu under *Office*;
a desktop launcher is optional.

Tested: Linux Mint / Ubuntu. Fedora, openSUSE, Arch, Alpine and Void are supported by the script.

Test the card reader: `pcsc_scan` (insert the card, the ATR must appear).

## Command line

```bash
tuxotacho-cli readers                 # list card readers
tuxotacho-cli read -o ~/Downloads     # download the card (+ download record)
tuxotacho-cli read --no-mark          # without writing to the card
tuxotacho-cli info file.ddd           # short info
tuxotacho-cli analyse file.ddd        # infringements
tuxotacho-cli report file.ddd         # HTML report
tuxotacho-cli json file.ddd           # all data as JSON
```

Archive: `~/TuxoTacho/Archiv` (change it in the settings or with `TUXOTACHO_ARCHIVE`).

## Notes

- Calculations are done in UTC like in the tachograph; times are shown in the configured time zone.
- Periods without data (card not inserted, no manual entry) count as rest by default.
- The signature check for vehicle unit files has not yet been confirmed with real device files. If not a
  single block signature matches, TuxoTacho therefore shows "not checked" instead of "invalid".
- The program is an aid and does not replace a legal review.

## Copyright and licence

© 2026 Christian Rumpf

TuxoTacho is free software: you can redistribute it and/or modify it under the terms of the GNU General
Public License, version 3 or (at your option) any later version (see `LICENSE`). It comes without any
warranty. References used: Regulations (EU) 2016/799 and (EEC) 3821/85 Annex 1B, and the projects
readesm and tachoparser.

## Code signing policy

See [CODE_SIGNING.md](CODE_SIGNING.md).
