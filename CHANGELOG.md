# Versionshistorie

Alle Änderungen an TuxoTacho, die neueste Version oben. Der Abschnitt einer Version wird beim Release
automatisch als Text auf die [Release-Seite auf GitHub](https://github.com/holzdieb/tuxotacho/releases)
übernommen. Die Pakete der beiden neuesten Versionen liegen dort zum Herunterladen.

## 0.9.14 – 01.01.2027

- Mindestlohn im Ausland: Aus Grenzübertritten, Orten und Be-/Entladungen ermittelt TuxoTacho, wie lange der
  Fahrer in welchem Land gearbeitet hat. Kabotage und Dreiländerverkehr gelten als Entsendung
  (Richtlinie (EU) 2020/1057), dort zählt der Mindestlohn des Landes (Deutschland, Niederlande, Frankreich,
  Polen). Transit und bilaterale Fahrten zählen mit dem Lohn des Heimatlands. Was sich aus der Karte nicht
  sicher erkennen lässt (z. B. keine Be-/Entladeeinträge auf älteren Karten), erscheint als Hinweis.
  Heimatland ist der Sitz des Arbeitgebers aus den Einstellungen, sonst das Ausstellerland der Fahrerkarte.
- Tariflöhne bei Entsendung als Hinweis: CAO Beroepsgoederenvervoer (Niederlande, ab 16,25 €/h) und
  Convention collective des transports routiers (Frankreich, Gruppe 7 ab 12,93 €/h). Sie hängen von Lohngruppe
  und Betriebszugehörigkeit ab, deshalb nur als Hinweis mit dem niedrigsten Fahrersatz.
- Neue Sprachen: Niederländisch, Französisch und Polnisch. Auswahl unter Extras › Einstellungen, "Automatisch"
  nimmt die Sprache des Desktops. Auch Kalender, Monatsnamen und die Knöpfe der Qt-Dialoge folgen der Sprache.
- Die Sprache wechselt sofort, ohne Neustart. Geöffnete Auswertungen bleiben offen.
- Demokarte: Pausen beim Be- und Entladen als typischer Bedienfehler; lange Fassung über ganze Monate
  (`python3 tests/demo.py ZIEL --long`).

- TuxoTacho ist von Codeberg zu GitHub umgezogen. Die Update-Suche fragt jetzt GitHub, Codeberg nur noch,
  wenn GitHub nicht erreichbar ist. Diese Version kommt noch einmal auf beide Seiten, damit ältere
  Installationen sie finden.

- Gesamtansicht über alle Karten eines Fahrers: Beim Öffnen werden auch die Tage der alten (abgelaufenen oder
  ersetzten) Karte aus dem Archiv ergänzt. Erkannt wird derselbe Fahrer an der Fahrerkennung oder an Name
  und Geburtsdatum.
- Egal welche Datei eines Fahrers geöffnet wird (auch die alte Karte): Die Auswertung zeigt immer den
  neuesten Stand mit allen älteren Daten.
- Ist im Archiv nur ein Fahrer, öffnet TuxoTacho seine Daten beim Start sofort, ohne Umweg über das Archiv.

## 0.9.13 – 30.12.2026

- Abgelaufene Fahrerkarte: Ist die neuere Karte desselben Fahrers schon im Archiv, erscheint kein roter Hinweis
  mehr, nur einmal ein Fenster, die alte Karte nicht mehr zu verwenden.
- Archiv in der Auswertung: Beim Öffnen einer Fahrerkarte werden ältere Tage aus allen früheren Downloads
  dieser Karte im Archiv automatisch ergänzt. Die Karte selbst speichert nur etwa ein Jahr, ältere Tage
  werden überschrieben. Jeder Download bleibt weiterhin als eigene Datei gespeichert. In der Seitenleiste
  steht, wie viele Tage aus dem Archiv kamen. Abschaltbar in den Einstellungen.
- Archiv findet jetzt auch Dateien mit kleingeschriebener Endung (.ddd).

## 0.9.12 – 24.12.2026

- Absturz behoben: Beanstandungen über mehr als 20 Tage (z. B. fehlender Ausgleich der Wochenruhe) ließen die
  Zeitleiste in der Detailansicht abstürzen.
- Knopf „Auswertung und Tipps“ ist jetzt groß und farbig und nennt die Zahl der Vorschläge.
- Auswertung und Tipps: „Fundstellen anzeigen“ zeigt nur noch die Stellen zu genau diesem Tipp.
- Tipp „Lücken ohne Kartendaten“ richtiggestellt: Urlaub, Krankheit und freie Tage reicht es als
  Pause/Ruhezeit nachzutragen, „Andere Arbeit“ nur für Arbeit ohne Fahrzeug.
- Nach einem Update zeigt TuxoTacho beim ersten Start, wo die Versionshinweise stehen (Links zur
  Release-Seite auf Codeberg und GitHub, bei der Quellinstallation auch der Text aus dem Changelog).

## 0.9.11 – 24.12.2026

- Neuer Knopf „Auswertung und Tipps anzeigen“ in der Übersicht: Was aufgefallen ist und was der Fahrer
  besser machen kann, in einfachen Worten (Pausen beim Be-/Entladen, Bereitschaft statt Arbeit beim Warten,
  Lenkzeitunterbrechung, Abfahrtskontrolle, Ruhezeiten, Nachträge). Mit Sprung zu den Fundstellen.
- Hinweis auf Pausen, die beim Be- und Entladen gebucht wurden: wenn laut Karte (Smart-Tacho 2) während der
  Pause be- oder entladen wurde, oder wenn die Pause zwischen zwei Blöcken „Andere Arbeit“ liegt und ohne sie
  die Pausenregeln nicht eingehalten wären. Abschaltbar in den Einstellungen.
- Signaturprüfung: Fahrerkarten- und Fahrtenschreiber-Dateien (1. und 2. Generation) werden gegen die
  europäischen Wurzelschlüssel (ERCA) geprüft. Ergebnis „gültig“, „ungültig“ oder „nicht geprüft“ in der
  Seitenleiste, in der Übersicht des Fahrzeugs, im Bericht und in `tuxotacho info`.
- Schweregrade an Anhang III RL 2006/22/EG in der Fassung der Delegierten RL (EU) 2024/846 angepasst:
  tägliche Ruhezeit unter 11 h (10–11 h MI, 8:30–10 h SI, darunter VSI), reduzierte, geteilte und
  Mehrfahrer-Ruhezeit unter 9 h (8–9 h MI, 7–8 h SI, darunter VSI), Wochenruhe nach der 12-Tage-Regel
  (67–69 h MI, 65–67 h SI, darunter VSI). Neu: 12-Tage-Regel, nachts (22–6 Uhr) höchstens 3 h Lenkzeit vor
  einer Pause. Fundstellen korrigiert (Ausgleich Art. 8 Abs. 6 Unterabs. 3 bzw. Abs. 6b, § 2 Abs. 5 FPersV).
- Ausnahme „zwei reduzierte Wochenruhezeiten hintereinander“ im grenzüberschreitenden Güterverkehr wird jetzt
  geprüft statt pauschal erlaubt: erst ab 20.08.2020, beide Ruhezeiten müssen außerhalb von Sitzland des
  Unternehmens und Wohnsitzland beginnen (Länder aus den Orten und Grenzübertritten der Karte), in jeden vier
  Wochen vier Wochenruhen davon zwei regelmäßige, Ausgleich vor der nächsten Wochenruhe. Fehlen Länderdaten,
  erscheint ein Hinweis. Sitz des Unternehmens unter Extras › Regelwerke wählen.
- Auswertung: Eine Ruhezeit von 24 bis 45 h unter der Woche gilt nur noch als reduzierte Wochenruhe, wenn
  sie für die 6×24-Stunden-Regel nötig ist, sonst als lange tägliche Ruhezeit (kein Ausgleich nötig).
- Einrichtungsassistent beim ersten Start (Sprache, Kartenleser testen, Regelwerk, Lohn und Cloud
  freiwillig, Auslesen/Download-Vermerk/Updates). Erneut aufrufbar über Hilfe › Einrichtungsassistent.
- Archivliste aus der Seitenleiste entfernt, sie öffnet sich jetzt über „Archiv“ in der Symbolleiste
  (oder Ansicht › Archiv …) in einem eigenen Fenster.
- Releases: Auf Codeberg und GitHub bleiben nur die aktuelle und die Vorgängerversion online.
- Cloud-Anbindung (Nextcloud, ownCloud, jeder WebDAV-Server): Extras › Cloud einrichten. Das Archiv wird
  beim Start und nach jedem Auslesen abgeglichen, neue Dateien gehen hoch, Dateien anderer Rechner kommen
  herunter, gelöscht wird nichts.
- Reiter „Fahrzeuge“ fasst die Nutzungen nach Kennzeichen zusammen (Anzahl, Tage, Zeitraum, Strecke).
  Aufgeklappt zeigt jedes Fahrzeug seine einzelnen Nutzungen, Doppelklick öffnet den Tag.
- Kalender: Nach dem Klick auf einen Tag zeigt der Reiter „Verstöße“ nur noch diesen Tag, „Alle Tage anzeigen“
  schaltet zurück. Hinweise werden in der Anzahl mitgenannt.
- Abfahrtskontrolle: Hinweistext nennt die Empfehlung 10 bis 15 Minuten statt einer Vorschrift.

## 0.9.10 – 20.12.2026

- Hinweis auf eine möglicherweise fehlende Abfahrtskontrolle: zu wenig „Andere Arbeit“ vor der ersten
  Fahrt einer Schicht oder nach einem Fahrzeugwechsel. Mindestdauer unter Extras › Einstellungen
  (Standard 10 min, 0 = aus).
- Info-Fenster mit Link zu www.christiansblog.eu.
- Windows: Hinweis zur SmartScreen-Warnung, das Setup ist noch nicht signiert.
- Releases werden automatisch gebaut und auf Codeberg veröffentlicht.

## 0.9.9 – 19.12.2026

- Windows-Version mit Setup (für den angemeldeten Benutzer, ohne Administratorrechte).
- Update-Funktion auch unter Windows über das neue Setup.

## 0.9.8 – 19.12.2026

- Absturz beim Schließen des Update-Fensters behoben.
- Absturzprotokoll auch für Abstürze in Qt.

## 0.9.7 – 19.12.2026

- Updates installieren sich selbst (deb, rpm, AppImage, Quellinstallation) und starten das Programm neu.
- Bei jedem Start wird nach einer neuen Version gesucht.

## 0.9.6 – 19.12.2026

- Karte wird beim Stecken automatisch ausgelesen.
- Stundenzettel für LibreOffice Calc (Beginn, Pausen, Bereitschaft, Ende, Gesamtzeiten).

## 0.9.5 – 18.12.2026

- RPM-Paket und AppImage, Updates auch für das AppImage.

## 0.9.4 – 18.12.2026

- Restzeiten in der Übersicht.
- Monatsübersicht mit Mindestlohn-Prüfung.
- Update-Funktion und .deb-Paket.

## 0.9.3 – 18.12.2026

- Englische Oberfläche.
- Demo-Karte zum Ausprobieren, Screenshots.

## 0.9.2 – 18.12.2026

- Erste veröffentlichte Beta: Fahrerkarte auslesen (mit Download-Vermerk), Fahrtenschreiber-Dateien
  (VDO, Stoneridge und andere) lesen, alle Kartendaten anzeigen, Auswertung nach VO (EG) 561/2006 und ArbZG,
  Kalender, Archiv mit Fälligkeit, Berichte als PDF.
