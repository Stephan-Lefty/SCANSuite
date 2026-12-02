[Deutsch](README.md) | [English](README.en.md) | [Änderungsprotokoll](CHANGELOG.md) | [TODO](TODO.md) | [Anleitungen](docs/README.md) | [Geräteprofile](scansuite/geraeteprofile/README.md) | [Datenschutz](DATENSCHUTZ.md)

# TODO — SCANSuite

SCANSuite für Linux: fragt die Tasten angeschlossener Scanner ab und belegt
sie mit frei wählbaren Funktionen. Mit Oberfläche, geführter Einrichtung,
optionaler Texterkennung und Scans in die Cloud.

Stand: 01.12.2026, nach Fassung 0.1.1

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
- [x] 359 Tests, laufen ohne Scanner

### Gebaut, aber noch nicht am Gerät belegt

- [x] **Sendetaste aufgeteilt**: Auswahl Mailprogramm oder Cloud, mit
      Wartezeit — solange die Frage offen steht, hört SCANSuite auf keine
      Taste
- [x] Drei Wege in die Cloud: synchronisierter Ordner, Nextcloud/WebDAV,
      rclone
- [x] Nextcloud-Zugang in der Oberfläche, Passwort im Schlüsselbund
- [x] Ordnerauswahl **vom Server**, mit Durchsteigen und Anlegen
- [x] Achter Schritt in der geführten Einrichtung (überspringbar)
- [x] Hilfekapitel *Scans in die Cloud*

## Als Nächstes

- [ ] **Anlernen an einem fremden Scanner erproben.** Am eigenen Gerät
      greift es nicht, weil das Profil bekannt ist.
- [x] Angelerntes Profil beisteuern (02.12.2026) — vier Wege, einer davon
      ohne GitHub-Konto; Auswahl geprüfter Geräte in der Einrichtung
- [ ] Der Beisteuern-Knopf ist nie gedrückt worden: Dafür braucht es ein
      angelerntes Gerät, und das eigene ist bekannt.
- [x] Kopie an den Drucker: am Brother HL-L2350DW im WLAN belegt
- [x] Anhang an Thunderbird: belegt, mit Textebene im PDF
- [x] Hilfe im Programm (nicht nur README) — acht Kapitel, F1
- [x] **Hochladen an einer echten Nextcloud belegt** (01.12.2026): SEND
      gedrückt, Auswahl erschienen, Datei über WebDAV hochgeladen, mit
      Textebene. Was dabei auffiel: Es kam keine Rückmeldung auf den
      Bildschirm — behoben, in vier Anläufen. Die Blase steht jetzt mit
      Symbol und Namen im Benachrichtigungsverlauf von Plasma.
- [ ] Die Fehlerfälle beim Hochladen sind weiter nur nachgestellt; »voller
      Speicher« und »Server weg« lassen sich am eigenen Konto nicht
      herbeiführen.
- [x] `python-keyring` ist installiert (01.12.2026). SCANSuite findet
      KWallet über das DBus-Backend; Schreiben, Lesen und Löschen in einer
      Wegwerf-Umgebung nachgewiesen. Der WebDAV-Weg ist jetzt offen.
- [ ] Der **Nachrüst-Knopf für den Schlüsselbund** ist gebaut, aber nie
      gedrückt worden — installiert wurde von Hand über pacman.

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
- [ ] **Übersicht »Getestet auf« ins README** (Stephan, 02.12.2026):
      Welche Systeme, welche Arbeitsumgebungen, welche Geräte — und
      ausdrücklich, was *nicht* geprüft ist. Belegt ist bisher:
      Manjaro/KDE Wayland (Arbeitsrechner, LiDE 400 am Gerät),
      GuideOS 1.1 in einer VM (`.deb` installiert und gestartet,
      ohne Scanner), Debian 13 im CI-Container (Paket gebaut,
      installiert, entfernt). Ungeprüft: GNOME, X11, jedes andere
      Scannermodell.
- [ ] **`TODO.en.md`** — MailBurg hat eins, SCANSuite nicht; die englische
      Leiste zeigt bisher auf die deutsche Fassung. 123 Zeilen, rund zwanzig
      Minuten.
- [ ] Offen: ob `DATENSCHUTZ.md` eine englische Fassung bekommt. MailBurg
      hält `RECHTLICHES.md` auch nur deutsch — aber wer wissen will, ob ein
      Programm seine Scans irgendwohin schickt, sollte das in seiner Sprache
      lesen können.

## Veröffentlichung

- [x] Echte Gerätekennung aus allen Dateien entfernt (ersetzt durch `A1B2C3`)
- [x] Commit-Adresse auf die öffentliche umgeschrieben, solange lokal
- [x] Repo öffentlich, deutsche Beschreibung, englische Themen
- [x] Überall klargestellt, dass es ein Linux-Programm ist: Repo-Beschreibung,
      beide README, Startmenü, AppStream, Debian- und Arch-Paket
- [ ] Offen: ob das Repo selbst von `SCANSuite` in `SCANSuite-fuer-Linux`
      umbenannt wird. Das ändert die URL aller Release-Dateien; GitHub
      leitet zwar um, aber der Strichcode im README zeigt dann ins Leere.
- [x] CI: Tests auf Python 3.11 und 3.13
- [x] `.deb` gebaut, installiert, geprüft und wieder entfernt — in einem
      debian:trixie-Container, nicht auf Ubuntu
- [x] PKGBUILD für Arch
- [x] Release 0.1.0 mit Paket
- [x] **Release 0.1.1 mit Paket** (01.12.2026) — Scans in die Cloud
- [x] Texterkennung am Gerät belegt: 144 Wörter aus einem echten Scan
- [x] Start, sobald der Scanner angesteckt wird (`--nur-mit-scanner`)
- [x] udev-Regel mitgeliefert
- [ ] Das `.deb` auf einem echten Debian ausprobieren. Die CI prüft es im
      Container; ein Anwender hat eine Arbeitsumgebung, einen Scanner und
      ein Symbolthema.
- [ ] Kein Flatpak: SANE-Backends, USB-Zugriff und udev-Regeln sind in
      der Sandbox nicht tragfähig. Begründung in `paketierung/README.md`.
