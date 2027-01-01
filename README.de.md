# TuxoTacho

*[English version](README.md)*

> **Beta-Version** – die Auswertung ist nicht amtlich geprüft, keine Gewähr. Hinweise für Tester: [TESTEN.md](TESTEN.md). Fehlerprotokoll: `~/.cache/tuxotacho/fehler.log` (Hilfe › Fehlerprotokoll öffnen).

Fahrerkarten und Fahrtenschreiber unter Linux auslesen, archivieren und auswerten.

![Übersicht](docs/screenshots/de/01-uebersicht.png)

Weitere Bilder in [docs/screenshots/de](docs/screenshots/de). Zum Ausprobieren ohne eigene Karte liegt eine
Demo-Fahrerkarte mit Fantasiedaten („Mustermann, Max“) in [examples/](examples/).

## Sprache

Die Oberfläche gibt es auf Deutsch, Englisch, Niederländisch, Französisch und Polnisch. Standard ist die Sprache des Desktops; umstellen
unter *Extras › Einstellungen › Sprache / Language* (wirkt sofort) oder einmalig mit
`TUXOTACHO_LANG=en tuxotacho`.

## Funktionen

- **Fahrerkarte auslesen** mit jedem PC/SC-Kartenleser (USB-CCID). Unterstützt sind Karten der
  1. Generation, der 2. Generation (Smart-Tacho 1) und der 2. Generation Version 2 (Smart-Tacho 2).
  Alle Dateien werden mit den Signaturen der Karte als normgerechte `.DDD` gespeichert
  (Anhang 1C, Anlage 7, Kap. 3).
- **Download-Vermerk auf der Karte**: Nach dem Auslesen wird Datum und Uhrzeit in die Datei
  `Card_Download` (LastCardDownload) geschrieben, wie es DDP_035 vorsieht. Abschaltbar.
- **Fahrtenschreiber-Dateien** (Massenspeicher) aller Hersteller lesen: Continental VDO DTCO,
  Stoneridge SE5000, Actia, Intellic usw., alle Generationen. Die Dateien kommen z. B. vom
  Download-Key oder aus der Telematik.
- **Alle Daten anzeigen**: Inhaber, Karte, Führerschein, Tätigkeiten, Ereignisse, Störungen,
  Fahrzeuge, Orte, Kontrollen, GNSS-Positionen, Grenzübertritte, Be-/Entladungen; beim
  Fahrtenschreiber Kartenvorgänge, Ereignisse, Störungen, Kalibrierungen, Geschwindigkeit.
- **Auswertung nach VO (EG) 561/2006** (Stand Mobilitätspaket 2020/1054):
  Lenkzeitunterbrechung (4:30 h, 45 bzw. 15 + 30 min), Tageslenkzeit (9 h, 2× 10 h),
  Wochen- und Doppelwochenlenkzeit (56 h / 90 h), tägliche Ruhezeit (11 h, reduziert 9 h,
  max. 3×, geteilt 3 + 9 h, 24-h-Zeitraum, Mehrfahrerbetrieb 9 h in 30 h),
  Fähre/Zug, Out of scope, wöchentliche Ruhezeit (45 h / 24 h, 6×24-h-Regel,
  zwei Wochen, Ausgleich bis Ende der dritten Folgewoche).
  Einstufung als MSI / VSI / SI / MI nach Anhang III RL 2006/22/EG in der Fassung der Delegierten
  RL (EU) 2024/846.
- **Signaturprüfung**: Die Signaturen von Fahrerkarten- und Fahrtenschreiber-Dateien werden gegen die
  europäischen Wurzelschlüssel (ERCA, veröffentlicht von der Gemeinsamen Forschungsstelle der EU) geprüft.
  Angezeigt wird „gültig“, „ungültig“ (Datei verändert oder beschädigt) oder „nicht geprüft“.
- **Cloud-Abgleich** mit Nextcloud, ownCloud oder jedem WebDAV-Server (Extras › Cloud einrichten): Das Archiv
  wird beim Start und nach jedem Auslesen abgeglichen. Neue Dateien gehen hoch, Dateien anderer Rechner kommen
  herunter, gelöscht wird nichts. Bitte ein App-Passwort verwenden; es steht in der Einstellungsdatei (nur für
  dich lesbar).
- **Arbeitszeitgesetz** (§§ 3, 4, 21a ArbZG) für angestellte Fahrer.
- **Abfahrtskontrolle**: Hinweis auf Schichten (und Fahrzeugwechsel), bei denen vor der ersten Fahrt
  weniger andere Arbeit gebucht ist als eingestellt (Standard 10 min). Kein Verstoß, nur ein Hinweis.
- **Menü Kartenleser**: Leser auswählen, Leser testen und Karte prüfen (nur lesen), Status in der Statusleiste, eine gesteckte Fahrerkarte wird automatisch ausgelesen, im Archiv gespeichert und geöffnet (abschaltbar in den Einstellungen, dann nur Leiste mit Name, Fälligkeit und „Jetzt auslesen“).
- **Stundenzettel für LibreOffice Calc** (Menü Datei): ein Tabellenblatt pro Monat mit Beginn, Pausen, Bereitschaft und Ende jeder Schicht, Gesamtzeiten darunter, Wochenenden und Feiertage farbig. Beginn/Ende = Karte gesteckt/gezogen plus einstellbare Minuten davor und danach (Einstellungen, Standard 15/45).
- **Archiv** mit Fristen: Fahrerkarte alle 28 Tage, Fahrzeug alle 90 Tage.
- **Berichte** als PDF oder HTML.
- **Monats- und Jahresleistung** in der Seitenleiste (Arbeitstage, Arbeitszeit, Lenkzeit, km): Standard ist das
  ganze Jahr, ein Monat im Kalender schaltet auf diesen Monat um.
- **Mindestlohn-Prüfung** (MiLoG: 13,90 €/h in 2026, 14,60 €/h ab 2027; bei Kabotage und Dreiländerverkehr der
  Mindestlohn der Niederlande, Frankreichs oder Polens, ermittelt aus Grenzübertritten und Be-/Entladungen): Bruttostundenlohn oder Festgehalt in der
  Seitenleiste eintragen; ein Monat unter dem Mindestlohn wird sofort rot angezeigt.
- **Updates**: TuxoTacho sucht bei jedem Start auf GitHub nach einer neuen Version (auch Hilfe › Nach Updates suchen; abschaltbar in den Einstellungen). Ein Klick installiert sie: Skript-Installationen werden im Programmordner aktualisiert, das AppImage wird ersetzt, .deb/.rpm-Installationen bekommen das neue Paket über apt/dnf/zypper (Passwortabfrage). Danach startet TuxoTacho von selbst neu.

## Download

Versionen (Quellarchiv, .deb, .rpm, AppImage, Windows-Setup):
https://github.com/holzdieb/tuxotacho/releases

TuxoTacho ist von Codeberg zu GitHub umgezogen. Dieses Repository ist jetzt die Hauptadresse, das
Codeberg-Repository wird nicht mehr aktualisiert.

Was sich in jeder Version geändert hat, steht in der [Versionshistorie](CHANGELOG.md).

Das Windows-Setup ist derzeit nicht signiert (siehe [Code signing policy](CODE_SIGNING.md)).

## Installation

### Windows

`TuxoTacho-<version>-setup.exe` aus dem Release installiert TuxoTacho für den angemeldeten Benutzer (ohne
Administratorrechte) mit Startmenü-Eintrag, Desktop-Symbol und Verknüpfung für `.ddd`-Dateien. Kartenleser laufen
über den Windows-Smartcard-Dienst, meist ohne zusätzlichen Treiber. Einstellungen und Protokolle liegen in
`%APPDATA%\TuxoTacho` und `%LOCALAPPDATA%\TuxoTacho`, das Archiv in `%USERPROFILE%\TuxoTacho`. Updates installieren
sich selbst. Das Setup wird unter Linux gebaut: `packaging/build-windows.sh` (braucht `nsis`, kein Wine).

Das Setup ist noch nicht signiert. Deshalb zeigt Windows SmartScreen beim ersten Start „Der Computer wurde
durch Windows geschützt“. Auf **Weitere Informationen** und dann **Trotzdem ausführen** klicken. Blockiert der
Browser den Download, in der Download-Liste **Beibehalten** wählen.

### Debian, Ubuntu, Linux Mint: .deb-Paket

```bash
sudo apt install ./tuxotacho_<version>_amd64.deb
```

Das Paket bringt sein eigenes Qt (PySide6) mit und installiert den Kartenleser-Dienst `pcscd` als Abhängigkeit.
Selbst bauen: `sh packaging/build-deb.sh` (Ergebnis in `dist/`).

### Fedora, openSUSE: .rpm-Paket

```bash
sudo dnf install ./tuxotacho-<version>-1.x86_64.rpm        # Fedora
sudo zypper install ./tuxotacho-<version>-1.x86_64.rpm     # openSUSE
```

Selbst bauen: `sh packaging/build-rpm.sh` (braucht `rpmbuild`, unter Debian/Mint `apt install rpm`).

### Jede Distribution: AppImage

```bash
chmod +x TuxoTacho-<version>-x86_64.AppImage
./TuxoTacho-<version>-x86_64.AppImage
```

Eine einzige Datei mit eigenem Python und Qt. Nur der Kartenleser-Dienst `pcscd` muss installiert sein.
Selbst bauen: `sh packaging/build-appimage.sh`.

### Alle gängigen Distributionen: Installationsskript

```bash
./install.sh
```

Das Skript erkennt den Paketmanager (apt, dnf, zypper, pacman, apk, xbps) und installiert den
Kartenleser-Dienst `pcscd`, den CCID-Treiber und `pyscard` – wo die Distribution kein fertiges
pyscard-Paket hat, wird es automatisch gebaut. `pcscd` wird über systemd, OpenRC bzw. runit
gestartet. Das Programm selbst landet ohne root in `~/.local/share/tuxotacho`. Danach steht
**TuxoTacho** im Startmenü unter *Büro*; auf Wunsch kommt ein Starter auf den Schreibtisch.

Getestet: Linux Mint / Ubuntu. Fedora, openSUSE, Arch, Alpine und Void sind vorgesehen.

Kartenleser testen: `pcsc_scan` (Karte stecken, die ATR muss erscheinen).

## Kommandozeile

```bash
tuxotacho-cli readers                 # Kartenleser auflisten
tuxotacho-cli read -o ~/Downloads     # Karte auslesen (+ Download-Vermerk)
tuxotacho-cli read --no-mark          # ohne Vermerk auf der Karte
tuxotacho-cli info datei.ddd          # Kurzinfo
tuxotacho-cli analyse datei.ddd       # Verstöße
tuxotacho-cli report datei.ddd        # HTML-Bericht
tuxotacho-cli json datei.ddd          # alle Daten als JSON
```

Archiv: `~/TuxoTacho/Archiv` (änderbar in den Einstellungen oder über `TUXOTACHO_ARCHIVE`).

## Hinweise

- Berechnet wird in UTC wie im Fahrtenschreiber, angezeigt in der eingestellten Zeitzone.
- Zeiten ohne Daten (Karte nicht gesteckt, kein Nachtrag) gelten standardmäßig als Ruhezeit.
- Die Signaturprüfung für Fahrtenschreiber-Dateien ist noch nicht mit echten Gerätedateien bestätigt.
  Passt keine einzige Blocksignatur, zeigt TuxoTacho deshalb „nicht geprüft“ statt „ungültig“.
- Das Programm ist eine Hilfe und ersetzt keine rechtliche Prüfung.

## Copyright und Lizenz

© 2026 Christian Rumpf

TuxoTacho ist freie Software: Sie darf unter den Bedingungen der GNU General Public License,
Version 3 oder (nach Wahl) jeder neueren Version, weitergegeben und verändert werden (siehe `LICENSE`).
Das Programm wird ohne jede Gewährleistung bereitgestellt. Als Nachschlagewerk dienten die Verordnungen (EU) 2016/799 und
(EWG) 3821/85 Anhang 1B sowie die Projekte readesm und tachoparser.

## Code signing policy

Siehe [CODE_SIGNING.md](CODE_SIGNING.md) (englisch).
