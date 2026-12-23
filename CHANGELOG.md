# Änderungen

Der Abschnitt einer Version wird beim Release automatisch als Text auf Codeberg übernommen.

## Nächste Version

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

## 0.9.10

- Hinweis auf eine möglicherweise fehlende Abfahrtskontrolle: zu wenig „Andere Arbeit“ vor der ersten
  Fahrt einer Schicht oder nach einem Fahrzeugwechsel. Mindestdauer unter Extras › Einstellungen
  (Standard 10 min, 0 = aus).
- Info-Fenster mit Link zu www.christiansblog.eu.
- Windows: Hinweis zur SmartScreen-Warnung, das Setup ist noch nicht signiert.
- Releases werden automatisch gebaut und auf Codeberg veröffentlicht.
