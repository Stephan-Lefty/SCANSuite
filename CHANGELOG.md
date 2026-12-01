# Änderungen

Alle bemerkenswerten Änderungen an SCANSuite.
Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
die Versionierung [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

## [0.1.0] – 2026-12-01

Erste Fassung. An einem Tag entstanden, an einem Gerät belegt.

### Neu

- **Tastenerkennung** über den USB-Interrupt-Endpunkt. Alle fünf Tasten
  der Canon CanoScan LiDE 400 am Gerät gemessen, Wiederholungen
  bestätigt.
- **Geräteprofile** als Datenschicht: fünf Profile nach dem Quelltext
  des SANE-Treibers, erweiterbar ohne Codeänderung.
- **Anlernen unbekannter Geräte**: Der Assistent vergleicht die Pakete
  mehrerer Tastendrücke und findet selbst, an welcher Stelle der
  Tastencode steht.
- **Scannen** über eine eigene SANE-Anbindung: Farbe, Graustufen,
  Strichzeichnung, Ausgabe als PNG oder mehrseitiges PDF.
- **Aktionen**: ablegen, PDF sammeln, PDF abschließen, Kopie an den
  Drucker, Anhang an Thunderbird.
- **Oberfläche** mit PySide6 im Design von MailBurg; Farben aus der
  Systempalette, damit helle, dunkle und Hochkontrast-Themen tragen.
- **Geführte Einrichtung** in sieben Schritten, mit Testscan am Ende.
- **Texterkennung** über ocrmypdf, freiwillig — fehlt sie, bietet
  SCANSuite an, sie per Klick nachzurüsten, ohne Terminal.
- **Vier Namensschemata** mit fortlaufender Nummer aus dem Zielordner.
- **Tray-Symbol** mit Pause-Schalter, damit andere Scanprogramme an
  das Gerät kommen.
- **Desktop-Benachrichtigungen** — ohne sie merkt niemand, dass der
  Dienst arbeitet.

### Bekannte Einschränkungen

- Nur die **CanoScan LiDE 400** ist am Gerät geprüft. Alle anderen
  Profile stammen aus dem Treiberquelltext und sind ungeprüft; das
  Programm sagt das auch.
- Die Aktionen **Kopie an den Drucker** und **Anhang an Thunderbird**
  sind gebaut und in Tests geprüft, aber nie an echter Hardware
  ausgelöst worden.
- Die **Texterkennung** ist gebaut und ungetestet: ocrmypdf war auf dem
  Entwicklungsrechner nicht installiert.
- Während eines Scans hört SCANSuite **keine Tasten** — das USB-Interface
  ist dann an SANE abgegeben. Ein Scan dauert rund zehn Sekunden.

[Unveröffentlicht]: https://github.com/Stephan-Lefty/SCANSuite/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Stephan-Lefty/SCANSuite/releases/tag/v0.1.0
