# TODO — SCANSuite

Scansuite für Linux: fragt die Tasten angeschlossener Scanner ab und belegt
sie mit frei wählbaren Funktionen. Mit Oberfläche, geführter Einrichtung und
optionaler Texterkennung.

Stand: 01.12.2026, 14:05 Uhr

---

## Erledigt

### Forschung

- [x] Speicherstabilität einer dauerhaft offenen SANE-Verbindung gemessen —
      null Byte Zuwachs. Das alte OOM kam vom wiederholten `sane_open`.
- [x] Ursache gefunden, warum die Tastenabfrage über SANE nicht trägt:
      Fehler in `update_button_state()` des pixma-Backends, nach dem Öffnen
      sind nur zwei Ereignisse empfangbar.
- [x] Entscheidung: Tasten am USB-Interrupt-Endpunkt lesen, nicht über SANE
- [x] Alle fünf Tasten der LiDE 400 am Gerät gemessen, Wiederholungen bestätigt
- [x] Gerätekonflikt geklärt: Der Zyklus abgeben → scannen → zurücknehmen trägt

### Gebaut und am Gerät belegt

- [x] Profilschicht, Paketdekodierung, Lauscher, Geräteerkennung
- [x] Scannen über eigene SANE-Anbindung: Farbe, Graustufen, PNG und PDF
- [x] Der Dienst, der alles verbindet — **Tastendruck löst Scan aus**,
      belegt für AUTO SCAN und für mehrseitiges PDF
- [x] Oberfläche mit PySide6 im Design von MailBurg, Farben aus der
      Systempalette, Kontraste in den Tests
- [x] Tray-Symbol mit Pause-Schalter
- [x] Desktop-Benachrichtigungen (ohne sie merkt niemand, dass etwas läuft)
- [x] Vier Namensschemata, fortlaufende Nummer aus dem Zielordner
- [x] Zielordner wählbar
- [x] Installation: `install.sh`, Startmenü, Symbole, AppStream
- [x] Geführte Einrichtung in sieben Schritten
- [x] Anlernen unbekannter Geräte — findet die Tastenstelle selbst
- [x] Lauschstelle (Interface und Endpunkt) wird automatisch ermittelt
- [x] Nachrüsten per Klick, ohne Terminal
- [x] README zweisprachig, CHANGELOG, LICENSE
- [x] Angelernte Profile überleben den Neustart (`~/.config/scansuite/profile.json`)
      und haben Vorrang vor den mitgelieferten
- [x] Geführte Einrichtung am Gerät durchlaufen, Testscan inbegriffen
- [x] Nachrüsten per Klick gelaufen — ocrmypdf aus PyPI, ohne sudo
- [x] Einmalstart: SCANSuite lässt sich nicht mehr mehrfach starten
- [x] 202 Tests, laufen ohne Scanner

## Als Nächstes

- [ ] **Anlernen an einem fremden Scanner erproben.** Am eigenen Gerät
      greift es nicht, weil das Profil bekannt ist.
- [ ] Kopie an den Drucker und Anhang an Thunderbird sind nie ausgelöst worden
- [ ] Texterkennung ist installiert, aber nie über eine Taste gelaufen
- [ ] Hilfe im Programm (nicht nur README)

## Noch offen

- [ ] Scan dauert in der Kette 10–11,5 s statt 5,5 s, weil das Gerät je Scan
      geöffnet und geschlossen wird. Bei vielen Seiten lohnt eine Messung.
- [ ] Die Gerätesuche findet auch Mäuse und Tastaturen — sie muss auf
      Scanner eingegrenzt werden, wofür SANE die zuverlässigste Quelle ist.
- [ ] Alle Profile außer `lide400` sind aus dem Treiberquelltext übernommen
      und an keinem Gerät geprüft. Die Markierung `bestaetigt` muss ehrlich
      bleiben.
- [ ] Lesbarkeitswerkzeug nach MailBurgs Vorbild, das jedes Fenster bei
      9 bis 24 pt durchspielt

## Veröffentlichung

- [x] Echte Gerätekennung aus allen Dateien entfernt (ersetzt durch `A1B2C3`)
- [x] Commit-Adresse auf die öffentliche umgeschrieben, solange lokal
- [x] Repo öffentlich, deutsche Beschreibung, englische Themen
- [x] CI: Tests auf Python 3.11 und 3.13
- [x] `.deb` gebaut, installiert, geprüft und wieder entfernt — in einem
      debian:trixie-Container, nicht auf Ubuntu
- [x] PKGBUILD für Arch
- [x] Release 0.1.0 mit Paket
- [ ] udev-Regel mitliefern, damit der Zugriff nicht von der Gruppe `lp`
      abhängt — auf anderen Distributionen heißt sie `scanner` oder `plugdev`
- [ ] Das `.deb` auf einem echten Debian ausprobieren. Die CI prüft es im
      Container; ein Anwender hat eine Arbeitsumgebung, einen Scanner und
      ein Symbolthema.
- [ ] Kein Flatpak: SANE-Backends, USB-Zugriff und udev-Regeln sind in
      der Sandbox nicht tragfähig. Begründung in `paketierung/README.md`.
