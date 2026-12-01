# Änderungen

Alle bemerkenswerten Änderungen an SCANSuite.
Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
die Versionierung [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

### Behoben

- **Die Texterkennung lief nie.** `ocrmypdf` wurde im Suchpfad gesucht
  statt in der eigenen Umgebung, wohin SCANSuite es selbst holt. Das
  Scheitern blieb dabei unsichtbar: Die Meldung lautete »1 Seite
  gespeichert«, obwohl keine Textebene entstand. Sie sagt jetzt
  »(durchsuchbar)« oder nennt das Scheitern.
- **Speicherleck:** Gescannte Seiten wurden nie freigegeben — rund
  34 MB je Durchgang. Pillow gibt den Puffer eines Bildes erst beim
  Schließen frei.
- SCANSuite ließ sich **mehrfach starten**. Die überzähligen Instanzen
  waren unsichtbar und hielten den Scanner belegt.
- Der Assistent ging **zu schmal auf**; bei 16 pt war das Fenster
  schmaler als sein Inhalt.
- Der Testscan im Assistenten gab den Scanner nicht frei.
- Im Dienstbetrieb stand **nichts im Protokoll**.

### Neu

- **Start, sobald der Scanner angesteckt wird** —
  `./install.sh --nur-mit-scanner`. Ein Tastendruck kann SCANSuite
  nicht starten: Wer nicht läuft, lauscht nicht.
- Hilfe im Programm mit **F1**, sieben Kapitel
- Die Texterkennung lässt sich **wieder entfernen** — nur das, was
  SCANSuite selbst geholt hat; Systempakete bleiben unangetastet
- udev-Regel und systemd-Unit liegen bei
- Die Tasten sind nummeriert, in der Reihenfolge am Gerät

### Belegt

Alle fünf Tasten der LiDE 400 am Gerät: Bilddatei, mehrseitiges PDF,
Texterkennung, Kopie an einen Netzwerkdrucker, Anhang an Thunderbird.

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
