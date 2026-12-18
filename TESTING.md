# TuxoTacho – guide for beta testers

*[Deutsche Version](TESTEN.md)*

Thank you for testing TuxoTacho! The program is a **beta version**: the analysis is not officially
checked or certified. Please do not rely on it alone towards inspectors or authorities, and compare
the results with the program you have used so far.

## 1. Install

```bash
tar xzf TuxoTacho-<version>.tar.gz      # or unpack the .zip
cd TuxoTacho-<version>
./install.sh
```

The script asks for the sudo password (for the card reader service `pcscd`) and whether you want a
desktop launcher. Afterwards TuxoTacho is in the start menu under **Office**.

The interface follows your desktop language (German or English). Change it under
*Tools › Settings › Sprache / Language*.

Check the card reader: run `pcsc_scan` in a terminal and insert the card – the ATR line must appear.
If a virtual machine is running (e.g. Windows in KVM/VirtualBox), the card reader must **not** be
passed through to it.

No card at hand? Open the demo card `examples/C_20261217_1630_M_Mustermann_DF00001234567800.ddd`
(invented data).

## 2. What to test

1. **Test card reader** (toolbar): is the card recognised with name and card number?
2. **Download driver card** (Ctrl+K): does the download finish? How long does it take?
3. **Open file** (Ctrl+O): a `.DDD`/`.ESM`/`.C1B`/`.V1B` file from your current program, vehicle unit
   files (VDO, Stoneridge) are welcome too.
4. **Compare infringements**: the *Infringements* tab against the list of your current program
   (GloboFleet, TachoScan, …) for the same file. Please note differences with the date.
5. Try **Remaining times**, the **calendar** (click a day), **Months / years**, **Map** (GNSS places)
   and **Report as PDF** once.

## 3. Reporting problems

Please send:

- a short description: what did you do, what happened, what did you expect?
- the **error log**: Help › *Open error log* (`~/.cache/tuxotacho/fehler.log`)
- for card reader problems the **card reader log** (`~/.cache/tuxotacho/kartenleser.log`)
- for installation problems the complete output of `./install.sh`
- distribution and version (e.g. "Linux Mint 22", "openSUSE Tumbleweed") and the card reader model

## 4. Privacy

`.DDD` files, the archive (`~/TuxoTacho/Archiv`) and screenshots of the analysis contain
**personal data** (name, date of birth, card number, driving times, places). Only pass them on if you
agree to that. The two log files contain no driving data, but file names with name and card number.

---
© 2026 Christian Rumpf · GNU GPL v3 or later · no warranty
