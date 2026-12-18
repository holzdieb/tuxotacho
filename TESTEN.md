# TuxoTacho – Anleitung für Betatester

*[English version](TESTING.md)*

Danke, dass du TuxoTacho testest! Das Programm ist eine **Beta-Version**: Die Auswertung ist
nicht amtlich geprüft oder zertifiziert. Bitte verlass dich bei Kontrollen und gegenüber
Behörden nicht allein darauf und prüfe die Ergebnisse mit deinem bisherigen Programm gegen.

## 1. Installieren

```bash
tar xzf TuxoTacho-<Version>.tar.gz      # oder die .zip entpacken
cd TuxoTacho-<Version>
./install.sh
```

Das Skript fragt nach dem sudo-Passwort (für den Kartenleser-Dienst `pcscd`) und ob ein Starter
auf den Schreibtisch soll. Danach steht TuxoTacho im Startmenü unter **Büro**.

Kartenleser prüfen: `pcsc_scan` im Terminal, Karte stecken – die ATR-Zeile muss erscheinen.
Läuft eine virtuelle Maschine (z. B. Windows in KVM/VirtualBox), darf der Kartenleser dort
**nicht** durchgereicht sein.

Keine Karte zur Hand? Die Demo-Karte `examples/C_20261217_1630_M_Mustermann_DF00001234567800.ddd`
(Fantasiedaten) öffnen.

## 2. Was bitte testen

1. **Kartenleser testen** (Werkzeugleiste): Wird die Karte mit Name und Kartennummer erkannt?
2. **Fahrerkarte auslesen** (Strg+K): Läuft das Auslesen durch? Wie lange dauert es?
3. **Datei öffnen** (Strg+O): eine `.DDD`/`.ESM`/`.C1B`/`.V1B`-Datei aus deinem bisherigen
   Programm, gern auch Fahrtenschreiber-Dateien (VDO, Stoneridge).
4. **Verstöße vergleichen**: Reiter *Verstöße* mit der Liste deines bisherigen Programms
   (GloboFleet, TachoScan, …) für dieselbe Datei. Unterschiede bitte mit Datum notieren.
5. **Restzeiten**, **Kalender** (Tag anklicken), **Monate / Jahre**, **Karte** (GNSS-Orte),
   **Bericht als PDF** einmal ausprobieren.

## 3. Probleme melden

Bitte schick bei Problemen:

- eine kurze Beschreibung: Was hast du gemacht, was ist passiert, was hättest du erwartet?
- das **Fehlerprotokoll**: Hilfe › *Fehlerprotokoll öffnen* (`~/.cache/tuxotacho/fehler.log`)
- bei Kartenleser-Problemen das **Kartenleser-Protokoll** (`~/.cache/tuxotacho/kartenleser.log`)
- bei Installationsproblemen die komplette Ausgabe von `./install.sh`
- Distribution und Version (z. B. „Linux Mint 22“, „openSUSE Tumbleweed“) und das Kartenleser-Modell

## 4. Datenschutz

`.DDD`-Dateien, das Archiv (`~/TuxoTacho/Archiv`) und Screenshots der Auswertung enthalten
**personenbezogene Daten** (Name, Geburtsdatum, Kartennummer, Fahrzeiten, Orte). Schick sie nur
weiter, wenn du damit einverstanden bist – die beiden Protokolldateien enthalten keine
Fahrtdaten, aber Dateinamen mit Namen und Kartennummer.

---
© 2026 Christian Rumpf · GNU GPL v3 oder neuer · ohne Gewähr
