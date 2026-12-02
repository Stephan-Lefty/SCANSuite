[Deutsch](README.md) | [English](README.en.md) | [Änderungsprotokoll](CHANGELOG.md) | [TODO](TODO.md) | [Anleitungen](docs/README.md) | [Geräteprofile](scansuite/geraeteprofile/README.md) | [Datenschutz](DATENSCHUTZ.md)

# SCANSuite für Linux

**Die Tasten Ihres Scanners tun endlich etwas — unter Linux.**

Viele Flachbettscanner haben Tasten am Gerät — für PDF, Kopie oder
E-Mail. Unter Linux tun sie meistens nichts. SCANSuite hört auf diese
Tasten und führt aus, was Sie ihnen zugeordnet haben.

**SCANSuite ist ein reines Linux-Programm.** Es spricht den Scanner
über libusb und SANE an und läuft als Nutzerdienst unter systemd; für
Windows und macOS gibt es das nicht und ist es auch nicht geplant.
Getestet auf Manjaro/KDE und Debian 13; die Pakete gibt es für Debian,
Arch und als Installationsskript für alles andere.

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

Wer lieber selbst herunterlädt: Das Paket liegt bei den
[Veröffentlichungen](https://github.com/Stephan-Lefty/SCANSuite/releases)
und wird mit `sudo apt install ./scansuite.deb` installiert — **mit
dem `./` davor**, sonst sucht `apt` ein Paket dieses Namens in den
Paketquellen.

> Sagt `apt` »Nicht unterstützte Datei«, liegt die Datei meist gar
> nicht im aktuellen Verzeichnis. Die Meldung ist irreführend; `ls`
> schafft Klarheit.

### Arch, Manjaro, EndeavourOS

```
git clone https://github.com/Stephan-Lefty/SCANSuite.git
cd SCANSuite/paketierung/arch
makepkg -si
```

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

## Wie die Dateien heißen

Vier Schemata, keine Formatzeichen zum Auswendiglernen:

| Schema | Beispiel |
|---|---|
| Scan-Datum-Uhrzeit | `Scan-20261201-103045.png` |
| Eigener Name-Nummer | `Rechnung-000001.png` |
| Eigener Name-Datum-Nummer | `Rechnung-20261201-000001.png` |
| Eigener Name-Datum-Uhrzeit | `Rechnung-20261201-103045.png` |

Die fortlaufende Nummer kommt aus dem Zielordner, nicht aus einem
gemerkten Zähler. Ein Zähler liefe auseinander, sobald jemand Dateien
verschiebt — und dann würde eine Vorlage überschrieben, die sich nicht
wiederherstellen lässt. **Eine vorhandene Datei wird nie überschrieben.**

## Welche Scanner

**Geprüft an echter Hardware:**

| Hersteller | Modell | Tasten |
|---|---|---|
| Canon | CanoScan LiDE 400 | PDF, PDF-Abschluss, AUTO SCAN, COPY, SEND |

Steht Ihr Gerät dabei, lässt sich das Profil in der Einrichtung direkt
auswählen. Weitere Profile sind aus dem Quelltext des SANE-Treibers
übernommen und an keinem Gerät nachgemessen; sie greifen automatisch
über die USB-Kennung und sind im Programm als ungeprüft gekennzeichnet.

**Für unbekannte Geräte gibt es das Anlernen.** Der Assistent nimmt
nacheinander Ihre Tastendrücke auf, vergleicht die Pakete und findet
selbst heraus, an welcher Stelle der Tastencode steht. Dasselbe
Verfahren liefert bei der LiDE 400 genau das Byte, das auch im
Treiberquelltext steht — das ist der Prüfstein dafür, dass es trägt.

Voraussetzung ist, dass der Scanner seine Tasten über einen
USB-Interrupt-Endpunkt meldet. Die meisten tun das; welcher Endpunkt es
ist, ermittelt SCANSuite selbst.

### Ein angelerntes Profil beisteuern

Wer ein Gerät angelernt hat, findet im Reiter *Tasten* den Knopf
*Profil beisteuern …*. Er zeigt, **was hinausginge** — Modellkennung
und Tastennamen, nichts Persönliches —, und bietet vier Wege: per Mail
(ohne GitHub-Konto), als vorbereitetes Issue, in die Zwischenablage
oder als Datei.

**SCANSuite verschickt nichts von selbst.** Der Text entsteht, der
Mensch drückt ab.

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
