[Deutsch](README.md) | [English](README.en.md) | [Änderungsprotokoll](CHANGELOG.md) | [TODO](TODO.md) | [Anleitungen](docs/README.md) | [Geräteprofile](scansuite/geraeteprofile/README.md) | [Datenschutz](DATENSCHUTZ.md)

# SCANSuite für Linux

> ### ⚠️ Bitte warten Sie mit der Installation (Stand 05.12.2026)
>
> **Das Konzept wird überarbeitet.** Was an der CanoScan LiDE 400
> funktioniert, funktioniert an vielen anderen Geräten derzeit nicht:
> SCANSuite lauscht bisher auf genau eine Art auf die Tasten — am
> USB-Interrupt-Endpunkt. Das ist an einem einzigen Gerät gemessen und
> war als allgemein ausgegeben. Drei von vier Rückmeldungen aus der
> Community berichteten daraufhin von einem Programm, das auf
> Tastendrücke wartet, die nie ankommen.
>
> **Stand am Abend des 05.12.2026:** Der Umbau trägt schon weit.
> SCANSuite fragt jetzt erst, was ein Gerät hergibt, und wählt danach
> den Weg — der zweite Weg über die Treiberoptionen ist an einer
> CanoScan LiDE 35 belegt, mit allen vier Tasten einzeln. Wo es
> keinen Weg gibt, sagt das Programm es, statt ins Leere zu lauschen.
>
> **Was noch fehlt:** die geführte Einrichtung. Sie bietet das
> Anlernen weiter jedem Gerät an, auch wo es nichts zu lernen gibt.
> Solange das so ist, geht keine neue Fassung raus.
>
> Wer SCANSuite schon installiert hat, kann es behalten; Schaden
> richtet es nicht an. Entfernen geht jederzeit rückstandslos mit
> `./deinstall.sh`.

**Die Tasten Ihres Scanners tun endlich etwas — unter Linux.**

Viele Flachbettscanner haben Tasten am Gerät — für PDF, Kopie oder
E-Mail. Unter Linux tun sie meistens nichts. SCANSuite hört auf diese
Tasten und führt aus, was Sie ihnen zugeordnet haben.

**SCANSuite ist ein reines Linux-Programm.** Es spricht den Scanner
über libusb und SANE an und läuft als Nutzerdienst unter systemd; für
Windows und macOS gibt es das nicht und ist es auch nicht geplant.
Pakete gibt es für Debian und Arch, sonst ein Installationsskript —
und weiter unten steht genau, [worauf es geprüft ist](#getestet-auf)
und worauf nicht.

![SCANSuite](grafik/scansuite.png)

## Was eine Taste auslösen kann

| Aktion | Was passiert |
|---|---|
| Scannen und ablegen | Eine Seite als Bilddatei im Zielordner |
| Seite an PDF anhängen | Sammelt Seiten, schreibt noch nichts |
| PDF abschließen | Schreibt die gesammelten Seiten als ein PDF |
| Kopie an den Drucker | Scannt und schickt es an CUPS |
| Als Anhang an Thunderbird | Öffnet eine neue Nachricht mit dem PDF |
| In die Cloud hochladen | Legt das PDF ab **und** lädt es hoch |
| Verschicken — nachfragen, wohin | Scannt und fragt: Mail oder Cloud? |
| Nichts tun | Die Taste bleibt unbelegt |

Dazu eine **optionale Texterkennung**: Ist `ocrmypdf` vorhanden, legt
SCANSuite den erkannten Text als unsichtbare Ebene in das PDF. Das Bild
bleibt unverändert, das Dokument wird durchsuchbar. Fehlt das Programm,
arbeitet alles andere unverändert weiter — und SCANSuite bietet an, es
per Klick nachzurüsten.

## Scans in die Cloud

Drei Wege, und der erste ist der bessere, wo es ihn gibt:

| Weg | Wofür |
|---|---|
| **In einen Ordner legen** | Nextcloud, Dropbox, Seafile — alles mit Client. Ein Dateikopiervorgang: kann an keinem Netzwerkfehler scheitern und geht auch offline. |
| **Nextcloud oder WebDAV** | SCANSuite kennt den Zugang selbst. Mit Ordnerauswahl vom Server — zum Durchsteigen und Anlegen. |
| **rclone** | Für Ziele ohne Client. Verlangt ein mit `rclone config` eingerichtetes Ziel. |

**Das Passwort liegt im Schlüsselbund, nie in der Einstellungsdatei.**
Die ist Klartext und landet in jeder Sicherung. Fehlt `keyring`,
bietet SCANSuite den WebDAV-Weg gar nicht erst an — und einen Knopf,
es nachzurüsten. Für Nextcloud gehört dort ein **App-Passwort** hinein,
nicht das eigene: Es lässt sich einzeln widerrufen.

**Hochgeladen wird zusätzlich, nicht stattdessen.** Die Datei liegt in
jedem Fall im Zielordner.

## Installieren

### Debian, Ubuntu, GuideOS

Ein Befehl — er holt die neueste Fassung und installiert sie:

```
sudo apt install -y wget && cd /tmp && wget -qO scansuite.deb https://github.com/Stephan-Lefty/SCANSuite/releases/latest/download/scansuite.deb && sudo apt install ./scansuite.deb
```

Das `apt install -y wget` davor ist Absicht: Auf einem schlanken
System fehlt `wget`, und dann scheiterte der Befehl an der ersten
Zeile. Ist es schon da, sagt `apt` das und macht weiter.

Danach steht SCANSuite im Startmenü unter *Grafik*.

> **Das Paket braucht Debian 13 (trixie) oder neuer.** Darin steckt
> PySide6; in Debian 12 (bookworm) und in Ubuntu vor 24.04 gibt es
> `python3-pyside6` nicht, und `apt` meldet dann »ist aber nicht
> installierbar«. Auf solchen Systemen führt der Weg über
> [»Alle anderen«](#alle-anderen) weiter unten: Das
> Installationsskript holt PySide6 bei Bedarf selbst.


Wer lieber selbst herunterlädt: Das Paket liegt bei den
[Veröffentlichungen](https://github.com/Stephan-Lefty/SCANSuite/releases)
und wird mit `sudo apt install ./scansuite.deb` installiert — **mit
dem `./` davor**, sonst sucht `apt` ein Paket dieses Namens in den
Paketquellen.

> Sagt `apt` »Nicht unterstützte Datei«, liegt die Datei meist gar
> nicht im aktuellen Verzeichnis. Die Meldung ist irreführend; `ls`
> schafft Klarheit.

### Arch, Manjaro, EndeavourOS

Ein Befehl — er holt auch die Bauwerkzeuge, falls sie fehlen:

```
sudo pacman -S --needed --noconfirm base-devel git && cd /tmp && rm -rf SCANSuite && git clone --depth 1 https://github.com/Stephan-Lefty/SCANSuite.git && cd SCANSuite/paketierung/arch && makepkg -si
```

`base-devel` enthält `fakeroot`, `gcc` und alles weitere, was
`makepkg` zum Bauen braucht. Auf einem frischen Arch fehlt es — dann
bricht der Bau ab, bevor er anfängt. Die Laufzeitabhängigkeiten holt
`makepkg -si` anschließend selbst.

### Alle anderen

```
git clone https://github.com/Stephan-Lefty/SCANSuite.git
cd SCANSuite
./install.sh
```

Das legt eine eigene Umgebung unter `~/.local/share/scansuite` an und
nutzt die Systempakete mit. Auf Arch, Manjaro und Debian 12 aufwärts
ist das auch der einzige Weg ohne Paket: Dort ist das System-Python
nach PEP 668 »extern verwaltet«, und `pip install --user` verweigert
den Dienst.

Soll SCANSuite mit der Anmeldung starten:

```
./install.sh --mit-autostart
```

### Beim ersten Start

Ein Assistent führt durch alles: Voraussetzungen prüfen, Scanner
suchen, Tasten erkennen, Tasten zuordnen, Ablage, Cloud (freiwillig),
Auflösung und zum Schluss ein Testscan. Später erreichen Sie ihn über
*Einrichtung wiederholen …*, die Hilfe über **F1**.

## Benutzen

```
scansuite-fenster     Fenster und Tastendienst
scansuite             nur der Dienst, ohne Fenster
scansuite --zeigen    was erkannt und eingestellt ist
```

Im Tray-Symbol lässt sich SCANSuite **anhalten**. Das ist nötig, wenn
Sie mit einem anderen Programm scannen wollen: Solange SCANSuite auf
die Tasten hört, hält es den Scanner belegt.

> **Unter GNOME gibt es kein Tray-Symbol** — die Symbolablage fehlt
> dort ohne Erweiterung. SCANSuite kann sich dann nicht verstecken,
> und das Schließen des Fensters beendet es. Für den Dauerbetrieb
> richten Sie es als Dienst ein: `./install.sh --nur-mit-scanner`.
> Dann startet es, sobald ein Scanner angesteckt wird, und braucht
> kein Fenster.

## Wie die Dateien heißen

Fünf Schemata, keine Formatzeichen zum Auswendiglernen:

| Schema | Beispiel |
|---|---|
| Scan-Datum-Uhrzeit | `Scan-20261201-103045.png` |
| Eigener Name-Nummer | `Rechnung-000001.png` |
| Eigener Name-Datum-Nummer | `Rechnung-20261201-000001.png` |
| Eigener Name-Datum-Uhrzeit | `Rechnung-20261201-103045.png` |
| Aus dem Dokument | `Stadtwerke Musterstadt-20261127.pdf` |

Die fortlaufende Nummer kommt aus dem Zielordner, nicht aus einem
gemerkten Zähler. Ein Zähler liefe auseinander, sobald jemand Dateien
verschiebt — und dann würde eine Vorlage überschrieben, die sich nicht
wiederherstellen lässt. **Eine vorhandene Datei wird nie überschrieben.**

### Aus dem Dokument

Wer einen Stapel Post abarbeitet, hat am Ende zwanzig Dateien, die
alle auf dieselbe Viertelstunde datiert sind. Der Scanzeitpunkt ist
die unwichtigste Angabe an einem Brief.

Dieses Schema liest **Absender und Briefdatum aus dem erkannten Text**
und benennt die Datei danach. Das Datum steht hinten: Vorn sortierte
der Dateimanager nach Datum, so stehen alle Briefe derselben Stelle
beieinander.

Es braucht die eingeschaltete Texterkennung — gelesen wird derselbe
Text, den `tesseract` ohnehin erzeugt, ein zweiter Erkennungslauf
würde die Scandauer verdoppeln.

**Es wird nicht jeder Brief erkannt, und das ist kein Fehler.** Ein
Lieferschein hat keinen Briefkopf. Fehlt Absender oder Datum, behält
die Datei den Namen aus der Vorgabe — *lieber kein Name als ein
falscher*: Eine Datei, die `Scan-20261203-101544.pdf` heißt, finden
Sie wieder; eine, die nach dem falschen Absender heißt, suchen Sie
unter dem richtigen Namen und finden sie nie.

**Die Anordnung zählt mit, nicht nur die Wörter.** Ein deutscher
Geschäftsbrief ist genormt: Über dem Anschriftenfeld steht klein die
Absenderzeile für den Fensterumschlag, das Datum rechts im oberen
Drittel. SCANSuite liest diese Lage aus dem PDF — das ist ein
stärkeres Signal als jedes Wort im Text. Dafür wird `pdftotext`
gebraucht (Paket `poppler-utils`); fehlt es, arbeitet die Benennung
weiter, nur schlechter.

Gemessen an fünf echten Briefen: **vier benannt, einer auf die
Vorgabe zurückgefallen.** Bei dem einen hatte die Texterkennung den
Briefkopf zerstört — ist der Name Teil einer Logo-Grafik, liest ihn
keine Erkennung richtig. Steht im Brief nur ein Monat (»Im November
2026«), endet der Name auf `JJJJMM`: Einen Tag dazuzuschreiben, der
dort nicht steht, wäre eine Behauptung.

**Den Empfänger erkennt SCANSuite an seiner Lage**, nicht an seinem
Namen: Nach DIN 5008 steht das Anschriftenfeld links unterhalb der
kleingedruckten Absenderzeile. Wer dort steht, bekommt den Brief —
das trägt auch für Post, die Sie für andere verwalten.

Das Feld *Meine Anschrift* in den Einstellungen können Sie deshalb
leer lassen. Es ist nur der Rückfall, wenn sich die Lage nicht
ermitteln lässt ([Datenschutz](DATENSCHUTZ.md)).

Was bei einem bestimmten Brief herauskäme, und warum:

```
scansuite --brief brief.pdf
```

Das zeigt den erkannten Text, alle Kandidaten mit ihrer Bewertung und
den Namen, der entstünde. Die Vorlage wird dabei nicht angefasst.

## Welche Scanner

> **Stand 05.12.2026 — zwei Wege statt einem.** SCANSuite las die
> Tasten bisher nur am **USB-Interrupt-Endpunkt**. Das war an einem
> einzigen Gerät gemessen und als allgemein ausgegeben; drei von vier
> Anwendern standen daraufhin vor einem Programm, das auf
> Tastendrücke wartete, die nie ankommen.
>
> Inzwischen fragt SCANSuite **erst, was Ihr Gerät hergibt**, und
> wählt danach:
>
> | Weg | Für wen | Stand |
> |---|---|---|
> | USB-Interrupt | Canon mit `pixma` | an der CanoScan LiDE 400 belegt |
> | Treiberoptionen | `genesys`, `plustek` und andere | an der CanoScan LiDE 35 belegt — 25 Tastendrücke, vier Tasten einzeln |
> | keiner | Geräte, die ihre Tasten nicht hergeben | SCANSuite sagt es, statt ins Leere zu lauschen |
>
> Der zweite Weg deckt die **älteren CanoScan-Modelle** ab, die über
> `genesys` laufen — und damit genau die Geräte, bei denen vorher
> nichts ankam.
>
> **Woran Sie sind**, zeigt `scansuite --geraete` unter »Wie kommt
> SCANSuite an die Tasten?«. Dort steht der gemessene Weg für Ihr
> Gerät, nicht eine Schätzung aus einer Liste.

**Geprüft an echter Hardware:**

| Hersteller | Modell | Tasten |
|---|---|---|
| Canon | CanoScan LiDE 400 | PDF, PDF-Abschluss, AUTO SCAN, COPY, SEND |

Steht Ihr Gerät dabei, lässt sich das Profil in der Einrichtung direkt
auswählen.

> **Geräte, die ihre Tasten über den Treiber hergeben, brauchen hier
> keinen Eintrag.** Dort liest SCANSuite die Tasten samt Beschriftung
> aus den Treiberoptionen — es gibt kein Profil, das jemand nachmessen
> müsste. Belegt ist dieser Weg an einer **CanoScan LiDE 35**
> (`genesys`): vier Tasten — Scan, File, Email, Copy —, 25
> Tastendrücke in 60 Sekunden, alle einzeln erkannt. Weitere Profile sind aus dem Quelltext des SANE-Treibers
übernommen und an keinem Gerät nachgemessen; sie greifen automatisch
über die USB-Kennung und sind im Programm als ungeprüft gekennzeichnet.

**Für unbekannte Geräte gibt es das Anlernen.** Der Assistent nimmt
nacheinander Ihre Tastendrücke auf, vergleicht die Pakete und findet
selbst heraus, an welcher Stelle der Tastencode steht. Dasselbe
Verfahren liefert bei der LiDE 400 genau das Byte, das auch im
Treiberquelltext steht — das ist der Prüfstein dafür, dass es trägt.

Das Anlernen braucht einen USB-Interrupt-Endpunkt, und **den haben
längst nicht alle Geräte**. Bei Scannern, die ihre Tasten über den
Treiber hergeben, ist es nicht nötig: Dort stehen die Tasten samt
Beschriftung schon in den Treiberoptionen, es gibt also nichts zu
lernen.

### Welcher Treiber Ihr Gerät bedient

Daran hängt, auf welchem Weg SCANSuite an Ihre Tasten kommt. **Jeder
Treiber macht es anders, und kein Treiber kann alles.**

| Treiber | Geräte | Aussicht |
|---|---|---|
| **pixma** | rund 280 Canon-Modelle der Reihen PIXMA MP, MG, MX, TR, TS, E und G — bei den Flachbettscannern **nur CanoScan LiDE 300 und 400** | Alle Tasten einzeln, am USB-Interrupt. An der LiDE 400 belegt. |
| **genesys** | CanoScan LiDE 35, 40, 50, 60, 80, 90, 100, 110, 120, 200, 210, 220, 500F, 700F; dazu Plustek OpticBook und OpticFilm, HP ScanJet, Medion, Xerox, Syscan, Pentax, Visioneer | Alle Tasten einzeln, über den Treiber. **An der LiDE 35 belegt** — 25 Tastendrücke, vier Tasten getrennt. |
| **plustek** | Plustek, Canon N1240U und LiDE 30, Mustek, UMAX | Tasten über den Treiber. Noch keine Rückmeldung. |
| **epson2** | Epson-Geräte | Nur »auf Tastendruck warten« — eine Funktion für alle Tasten, nicht einzeln. Noch keine Rückmeldung. |
| alle anderen | | Unbekannt. `scansuite --geraete` misst es für Ihr Gerät. |

Die Treiber unterscheiden sich nicht nur darin, **ob** sie die Tasten
hergeben, sondern auch **wie genau**: Bei `epson2` erfährt SCANSuite
nur, dass gedrückt wurde, nicht welche Taste es war. Dort bleibt eine
Funktion übrig statt vier.

Wie diese Tabelle entstanden ist, steht in
[forschung/treiberwege.md](forschung/treiberwege.md) — mit den
Befehlen, damit sie nachprüfbar ist.

**So sehen Sie nach, woran Sie sind:**

```
scansuite --geraete
```

Unter »Kommen die Tasten an?« steht der Treiber Ihres Geräts und was
davon zu erwarten ist.

> **Aussicht ist kein Versprechen.** Die 280 PIXMA-Modelle laufen über
> denselben Treiber wie die geprüfte LiDE 400 — ob jedes von ihnen
> seine Tasten genauso meldet, hat niemand nachgemessen. Die Angaben
> in der Tabelle beruhen auf *einem* geprüften Gerät und drei
> Rückmeldungen. Jede weitere ist willkommen.

**Was auch ohne passenden Treiber geht:** Scannen. SCANSuite nutzt
dafür SANE wie jedes andere Scanprogramm — Auflösung, Farbmodus, PDF,
Texterkennung, Cloud und die Benennung aus dem Dokument arbeiten
unabhängig davon, ob die Tasten ankommen. Nur der eine Teil, der dem
Programm den Namen gibt, bleibt dann ungenutzt.

### Scanner im Netzwerk

**SCANSuite kann die Tasten eines Netzwerkscanners nicht lesen** —
und das ist kein Fehler, sondern die Bauart. Gelesen wird am
USB-Interrupt-Endpunkt; ein Gerät im Netz hat keinen. Die Protokolle
dafür, eSCL und AirScan, kennen gar kein Tastenereignis: Das Gerät
kann dem Rechner nicht sagen, dass jemand an seinem Bedienfeld
gedrückt hat.

Das betrifft Multifunktionsgeräte wie einen Ricoh MP oder einen
Epson WorkForce im WLAN. **Scannen lässt sich damit trotzdem** — mit
`scanimage`, Simple Scan oder gscan2pdf, die alle über SANE gehen.

Damit niemand einen Fehler sucht, wo keiner ist, zeigt

```
scansuite --geraete
```

beides nebeneinander: was am USB hängt und was SANE kennt, mit dem
Vermerk, welches Gerät im Netz steht.

### Ein angelerntes Profil beisteuern

Wer ein Gerät angelernt hat, findet im Reiter *Tasten* den Knopf
*Profil beisteuern …*. Er zeigt, **was hinausginge** — Modellkennung
und Tastennamen, nichts Persönliches —, und bietet vier Wege: per Mail
(ohne GitHub-Konto), als vorbereitetes Issue, in die Zwischenablage
oder als Datei.

**SCANSuite verschickt nichts von selbst.** Der Text entsteht, der
Mensch drückt ab.

## Getestet auf

**Drei Prüfungen, drei verschiedene Aussagen.** Das steht hier so
genau, weil »läuft unter Linux« am 02.12.2026 stimmte und SCANSuite
auf Debian trotzdem nicht startete: Im Paket fehlte ein Qt-Modul, das
auf Arch Teil desselben Pakets ist.

| System | Womit geprüft | Was das belegt |
|---|---|---|
| **Manjaro, KDE Plasma (Wayland)** | Canon CanoScan LiDE 400 am Gerät, Python 3.14, PySide6 6.12 | Alles: fünf Tasten, Scannen, PDF, Texterkennung, Kopie an einen Netzwerkdrucker, Anhang an Thunderbird, Upload nach Nextcloud |
| **Debian 13, GNOME** | `.deb` installiert und gestartet, **ohne Scanner** | Das Paket ist vollständig, und die Oberfläche geht auch unter GNOME auf |
| **Arch, GNOME** | aus dem `PKGBUILD` gebaut und gestartet, **ohne Scanner** | Der Bau trägt, und SCANSuite läuft auf beiden Paketwelten unter GNOME |
| **GuideOS 1.1** (in einer VM) | `.deb` installiert und gestartet, **ohne Scanner** | Dasselbe auf einem Debian-Ableger |
| **Debian 13** (CI-Container) | Paket gebaut, installiert, geprüft, wieder entfernt | Abhängigkeiten, Dateiorte, Deinstallation — **ohne Bildschirm** |
| **Python 3.11 und 3.13** | die Testreihe bei jedem Push | Dass der Code auf der ältesten zugesagten Fassung läuft |

### Was ausdrücklich nicht geprüft ist

- **Andere Arbeitsumgebungen als KDE und GNOME** — Xfce, Cinnamon,
  LXQt und die übrigen. GNOME ist inzwischen auf Debian *und* Arch
  belegt, allerdings nur bis zum geöffneten Fenster. SCANSuite benutzt nur Systempalette und
  Standard-Qt, aber nachgesehen hat dort niemand.
- **X11.** Entwickelt und benutzt wird unter Wayland.
- **Der Tastendienst unter GNOME.** Dort ist bisher nur belegt, dass
  sich das Programm öffnet — ein Scanner war nicht angeschlossen.
- **Jeder Scanner außer der LiDE 400.** Die übrigen Profile stammen
  aus dem Quelltext des SANE-Treibers; sie greifen automatisch, sind
  aber an keinem Gerät nachgemessen — das Programm sagt das auch.
- **Das Anlernen an einem fremden Gerät.** Am eigenen greift es nicht,
  weil das Profil bekannt ist.
- **Die Fehlerfälle beim Hochladen.** »Voller Speicher« und »Server
  weg« sind gegen nachgestellte Antworten geprüft, nicht an einem
  echten Konto.

Läuft es bei Ihnen auf etwas anderem — oder eben nicht —, ist das eine
[Meldung](https://github.com/Stephan-Lefty/SCANSuite/issues) wert.
Diese Tabelle wächst nur so.

## Warum nicht über SANE

SANE kennt Tastenoptionen (`button-1`, `button-2`), und der nächstliegende
Weg wäre, sie abzufragen. Das trägt nicht: Im `pixma`-Backend werden die
Fahnen in `update_button_state()` mit ihrem **alten** Wert vorbelegt und
können deshalb nur von 0 auf 1 steigen; die Begleitfelder werden nur
geschrieben, wenn sich eine Fahne gerade geändert hat.

Nach dem Öffnen des Geräts sind damit **genau zwei** Tastenereignisse
empfangbar — danach ist die Abfrage tot. Für einen Dienst, der stundenlang
lauschen soll, ist das unbrauchbar. Gemessen und belegt in
[forschung/messprotokoll.md](forschung/messprotokoll.md).

SCANSuite liest die Tasten deshalb selbst am USB-Interrupt-Endpunkt.
Zum **Scannen** bleibt SANE die Grundlage.

## Voraussetzungen

| | |
|---|---|
| Python | 3.10 oder neuer |
| PySide6 | für die Oberfläche |
| Pillow | für Bilder und PDF |
| libusb-1.0 | für die Tasten |
| libsane | für das Scannen |
| ocrmypdf | freiwillig, für die Texterkennung |
| CUPS, Thunderbird | freiwillig, für Kopie und Anhang |
| keyring | freiwillig, für den Cloud-Zugang über WebDAV |
| rclone | freiwillig, nur für den rclone-Weg |

`libusb` und `libsane` werden über ctypes angesprochen, nicht über
Python-Pakete — sie liegen ohnehin auf jedem System, auf dem gescannt
wird.

### Zugriff auf den Scanner

Auf Systemen mit systemd ist das meist schon geregelt: systemd setzt
über `70-uaccess.rules` eine Zugriffsberechtigung für den angemeldeten
Benutzer, sobald SANE das Gerät erkennt — unabhängig von Gruppen.
`./install.sh` prüft das am Ende und sagt Bescheid.

Klemmt es doch, hilft meist die Gruppe (`lp` auf Arch und Manjaro,
`scanner` auf Debian und Ubuntu):

```
sudo usermod -aG scanner $USER
```

Danach einmal ab- und wieder anmelden. Für die seltenen Fälle, in
denen auch das nicht reicht — Systeme ohne systemd, oder Scanner, die
SANE nicht kennt — liegt in [udev/](udev/) eine Regel samt
Anleitung.

## Mitarbeiten

Tests laufen ohne Scanner:

```
python3 -m unittest discover -s tests
```

Wenn Sie ein Gerät anlernen, das SCANSuite noch nicht kennt: Der
Knopf *Profil beisteuern …* im Reiter *Tasten* bereitet alles vor. Die
Profile liegen als Dateien in
[scansuite/geraeteprofile/](scansuite/geraeteprofile/) — eine je Gerät,
mit einer Anleitung daneben. Daraus lässt sich ein Profil
machen, von dem alle etwas haben.

## Lizenz

MIT. Siehe [LICENSE](LICENSE).
