[Übersicht](../README.md) | [English](../README.en.md) | [Änderungsprotokoll](../CHANGELOG.md) | [TODO](../TODO.md) | [Anleitungen](../docs/README.md) | [Datenschutz](../DATENSCHUTZ.md)

# SCANSuite — Messprotokoll Tastenabfrage

Rechner: Manjaro, KDE Plasma 6.7.4, Wayland, SANE 1.4.0
Scanner: Canon CanoScan LiDE 400 (USB 04a9:1912), Backend `pixma`
Werkzeug: `forschung/sane_tastentest.py` (ctypes direkt an `libsane.so.1`)

Die Seriennummer in den Protokollen (`A1B2C3`) ist erfunden — die
echte gehört nicht in ein öffentliches Repository. An den Messungen
ändert das nichts.

Jeder Lauf lief unter `systemd-run --user -p MemoryMax=200M -p MemorySwapMax=0 --scope`,
damit ein Speicherleck die Shell nicht erneut per OOM abschießen kann.

---

## 2026-11-30, 19:02 — Kurztest Speicherstabilität (2 Minuten)

Gerät einmal geöffnet und offen gehalten, 150 Abfragen im Abstand von 0,5 s.

```
RSS 25324 -> 25324 kB  (+0 kB, max 25324 kB)
Runden 150   Fehler 0
Zuwachs: 0.0 kB/min  bzw. 0.0000 kB je Runde
```

**Ergebnis: kein Speicherzuwachs, exakt null.** Das frühere OOM-Problem lag nicht
im pixma-Backend, sondern im wiederholten `sane_open` des alten Polling-Skripts.
Eine dauerhaft offene Verbindung kostet nichts.

Nebenbefund: `sane_init` lädt sämtliche Backends, erkennbar an drei Fehlern des
Canon-Netzwerkbackends `bjnp` („bind socket to local address failed"). Harmlos,
aber ein Dauerdienst sollte später über eine eigene `dll.conf` nur die wirklich
benötigten Backends laden.

Protokoll: `kurztest.log`

---

## 2026-11-30, 19:11 — Fehlschlag: `sane_open` ohne vorherige Geräteabfrage

```
FEHLER sane_open: Invalid argument
```

Ursache: Das pixma-Backend baut seine interne Geräteliste erst in
`sane_get_devices()` auf. Wird `sane_open()` direkt mit dem Gerätenamen gerufen,
kennt das Backend den Namen nicht und antwortet mit `SANE_STATUS_INVAL`.
Beim ersten Lauf ging es nur durch, weil ein vorheriges `scanimage` das Gerät
noch warm hatte.

**Regel für SCANSuite: `sane_get_devices()` ist vor `sane_open()` Pflicht,
nicht Kür.** Kostet etwa 4 Sekunden und muss einmal pro Dienststart passieren.

---

## 2026-11-30, 19:13 — Tastentest mit `button-update` (abgebrochen)

```
TASTE #1  t=4.4s  button-1=1  target=5
TASTE #2  t=6.1s  button-2=1  target=6
[1.0 min] Runden 102  Fehler 0  Tasten 2
```

Fünf Tasten gedrückt, zwei Ereignisse erkannt — und die beiden kamen in den
ersten sechs Sekunden, also noch aus dem gepufferten Rest des vorherigen
Versuchs. Die eigentlichen fünf Drücke erzeugten in 102 Abfragen nichts.

Protokoll: `tastentest.log`

---

## 2026-11-30, 19:16 — Tastentest ohne `button-update`

```
[1.0 min] Runden 76  Fehler 0  Tasten 0
```

Fünf Tasten gedrückt, **null** Ereignisse. Damit ist belegt: Ohne das Setzen von
`button-update` liefert das Backend auf diesem Gerät keine frischen Tastendaten —
entgegen der Angabe in `sane-pixma(5)`, die die Option als veraltet und
entbehrlich bezeichnet.

Protokoll: `tasten2.log`

---

## 2026-11-30, 19:20 — Ruhemessung, alle Rohwerte (30 Sekunden)

Ohne jeden Tastendruck, jede Runde vollständig protokolliert:

```
STARTWERTE  button-1=0  button-2=0  original=0  target=0  scan-resolution=0  document-type=0
runde 30    button-1=0  button-2=0  original=0  target=0  scan-resolution=0  document-type=0
```

**Entscheidend: Die Werte stehen auf 0 und bleiben dort.** Die zuvor vermutete
Verklemmung („Tastenwerte bleiben auf 1 kleben und blockieren neue Drücke")
ist damit widerlegt. Die Werte fallen sehr wohl zurück.

Protokoll: `ruhe.log`

---

## Quellcode-Befund: wie `pixma` die Tasten liest

Aus `backend/pixma/pixma.c` der sane-backends:

```c
uint32_t ev = pixma_wait_event (ss->s, 300);
switch (ev & ~PIXMA_EV_ACTION_MASK) {
  case PIXMA_EV_BUTTON1: b1 = 1; break;
  case PIXMA_EV_BUTTON2: b2 = 1; break;
}
```

Dazu ein Cache, der verhindert, dass jedes Lesen einer Tastenoption einen
eigenen Geräteabruf auslöst:

```c
if (! ss->button_option_is_cached[BUTTON_GROUP_INDEX(n)])
  update_button_state (ss, info);
ss->button_option_is_cached[BUTTON_GROUP_INDEX(n)] = 0;
```

`update_button_state()` markiert anschließend alle Tastenoptionen als frisch.
Das Setzen von `button-update` ruft nichts anderes als dasselbe
`update_button_state()` auf — es ist ein Auslöser, kein Schalter.

### Die tragende Erkenntnis

`pixma_wait_event()` lauscht nur **300 Millisekunden** am USB-Interrupt-Endpunkt.
Bei 500 ms Pause zwischen den Abfragen ist der Scanner mehr als die halbe Zeit
unbelauscht. Tastendrücke, die in diese Lücke fallen, gehen verloren — das
erklärt zwanglos, warum zwei von fünf Drücken ankamen und bei langsamerem
Takt gar keiner.

**Daraus folgt für SCANSuite: kein `sleep` zwischen den Abfragen.** Die 300 ms
Blockierzeit des Backends sind die natürliche Taktung; lückenloses Lesen
belastet den Bus nicht zusätzlich, schließt aber das Zeitfenster.

---

## Dokumentierte Bedeutung von `target` (aus `sane-pixma(5)`)

> Returns the value of the target of the scan operation if the scanner provides
> that data. The values depend on the scanner type. Known values:
> 1 = save to disk, 2 = save to pdf, 3 = send to email, 4 = send to application
> **oder** 1 = JPEG, 2 = TIFF, 3 = PDF, 4 = Compact PDF.
> For some scanners this value is equivalent to the number of the pressed button.

Es gibt also zwei konkurrierende Deutungen. Welche für die LiDE 400 gilt, ist
**offen**. Eigene Vormessung ergab die Werte 1, 2, 3, 5, 6 für die fünf Tasten;
bestätigt sind bisher nur `target=5` zusammen mit `button-1` und `target=6`
zusammen mit `button-2`. Die Zuordnung zu den Tastenbeschriftungen
(PDF, PDF-Abschluss, AUTO SCAN, COPY, SEND) ist **noch nicht gemessen**.

Weitere dokumentierte Felder:
`scan-resolution`: 1 = 75 dpi, 2 = 150 dpi, 3 = 300 dpi, 4 = 600 dpi
`original`: 1 = Dokument, 2 = Foto, 5 = Film; bzw. 1 = A4, 2 = Letter,
8 = 10x15, 9 = 13x18, b = automatisch

---

## Stand der Werkzeuglage auf dem Rechner

| Werkzeug | Zustand |
|---|---|
| tesseract | 5.5.4, Sprachen `deu`, `eng`, `afr`, `osd` |
| PyQt6 | 6.12.0 |
| CUPS (`lp`, `lpstat`) | vorhanden |
| Thunderbird | 160.0 |
| ocrmypdf | **fehlt**, liegt in `extra` |
| img2pdf | **fehlt**, liegt in `extra` |
| scanbd | nicht installiert |
| python-sane | nicht installiert, wird auch nicht gebraucht (ctypes) |

---

## Noch offen

1. **Lückenloses Lesen testen** — ohne `sleep`, mit `button-update`, fünf Tasten
   der Reihe nach. Das ist der nächste Schritt und entscheidet, ob der SANE-Weg
   trägt.
2. **Zuordnung Wert → Taste** messen, sobald Punkt 1 sitzt.
3. **Fremdprogramm-Konflikt**: Was passiert, wenn Skanpage scannen will, während
   SCANSuite das Gerät hält? Erwartet wird ein sauberes `DEVICE_BUSY`, belegt ist
   es nicht.
4. **Standby**: Übersteht die offene Verbindung es, wenn der Scanner nach längerer
   Ruhe die Lampe abschaltet? Braucht einen Langlauf, eilt aber nicht.
5. **Rückfallebene**, falls der SANE-Weg scheitert: Tasten direkt vom
   USB-Interrupt-Endpunkt lesen. Das Gerät hängt an `usbfs`, ein
   `/dev/input`-Gerät gibt es nicht.

---

# 2026-12-01 — Der SANE-Weg scheitert, der USB-Weg trägt

## 07:30 — Lückenlose Abfrage bestätigt die Taktung

Abfrage ohne `sleep`, 30 Sekunden Ruhe:

```
Runden 100 in 30 s   = exakt 300 ms je Durchlauf
RSS 54228 -> 54228 kB  (+0 kB)
```

Die 300 ms sind die Blockierzeit von `pixma_wait_event()` und sonst nichts.
Damit lauscht das Backend lückenlos — die gestrige Lückentheorie war also
sauber ausgeräumt, ohne das Problem zu lösen.

## 07:31 — Fünf Tasten gedrückt, zwei erkannt. Wieder.

```
TASTE #1  t=66.1s  button-1=1  target=5
TASTE #2  t=67.4s  button-2=1  target=6   (button-1 bleibt auf 1)
```

Identisches Muster wie am Vortag, trotz lückenloser Abfrage. Damit war die
Lücke als Ursache ausgeschlossen.

## Die Ursache: ein Fehler im pixma-Backend

Aus `backend/pixma/pixma.c`, `update_button_state()`:

```c
SANE_Int b1 = OVAL (opt_button_1).w;      /* ALTER Wert, nicht 0 */
SANE_Int b2 = OVAL (opt_button_2).w;
uint32_t ev = pixma_wait_event (ss->s, 300);
switch (ev & ~PIXMA_EV_ACTION_MASK) {
    case PIXMA_EV_BUTTON1: b1 = 1; break;
    case PIXMA_EV_BUTTON2: b2 = 1; break;
}
if (b1 != OVAL (opt_button_1).w || b2 != OVAL (opt_button_2).w) {
    OVAL (opt_target).w = GET_EV_TARGET(ev);    /* nur innerhalb des if */
    ...
}
```

Zwei Mängel greifen ineinander. Die Fahnen werden mit ihrem **alten** Wert
vorbelegt und können deshalb nur von 0 auf 1 steigen, nie zurückfallen. Und
`target`, `original`, `scan-resolution`, `document-type` werden ausschließlich
dann geschrieben, wenn sich eine Fahne gerade geändert hat.

**Folge: Nach dem Öffnen des Geräts sind genau zwei Tastenereignisse
empfangbar — ein Button-1 und ein Button-2. Danach ist die Bedingung für immer
falsch und `target` eingefroren.** Jeder weitere Druck wird vom Scanner
gemeldet und vom Backend verworfen.

Damit ist die SANE-Optionsabfrage für einen Dauerdienst unbrauchbar. Ein
Zurücksetzen durch Schließen und Neuöffnen wäre ein Umweg um einen Fremdfehler
herum und würde das Gerät bei jedem Ereignis für Sekunden taub machen.

## Der Ausweg: direkt am Interrupt-Endpunkt lauschen

Die LiDE 400 hat auf Interface 0 einen eigenen Interrupt-Endpunkt:

```
bEndpointAddress 0x89  EP 9 IN
  Transfer Type   Interrupt
  wMaxPacketSize  64 bytes
  bInterval       11
```

Von dort liest `pixma_wait_event()`. Wir lesen selbst — und umgehen die
fehlerhafte Zustandsverwaltung vollständig. Zugriff ohne Sonderrechte:
`/dev/bus/usb/...` gehört `root:lp`, Stephan ist in der Gruppe `lp`.
`libusb-1.0` ist vorhanden und wird wie `libsane` per ctypes angebunden,
also ohne Zusatzpaket. `pyusb` wird nicht gebraucht.

## Die Tastentabelle — aus dem Quellcode, nicht geraten

Aus `backend/pixma/pixma_mp150.c`, `handle_interrupt()`, Zweig `LIDE400_PID`:

```c
/* target in buf[0x13] 01=copy; 02=auto; 03=send; 05=start PDF; 06=finish PDF
 * "Finish PDF" is Button-2, all others are Button-1 */
```

| Taste (physisch von links) | `buf[0x13]` | meldet sich als |
|---|---|---|
| PDF (Seite anhängen) | `0x05` | Button-1 |
| PDF-Abschluss | `0x06` | **Button-2** |
| AUTO SCAN | `0x02` | Button-1 |
| COPY | `0x01` | Button-1 |
| SEND | `0x03` | Button-1 |

Das deckt sich mit der Vormessung (Werte 1, 2, 3, 5, 6) samt der Lücke bei 4.
Es erklärt auch, warum über SANE stets `target=5` und danach `target=6` kam:
Beim Drücken von links sind das die ersten beiden Tasten, und sie sind
zufällig die einzigen, die unterschiedliche Button-Fahnen setzen.

## 07:41 — Beweis am Gerät

`forschung/usb_tastenlauscher.py`, Interface 0 belegt, Endpunkt 0x89:

```
TASTE #1  t= 0.1s  buf[0x13]=0x05  Button-1  PDF (Seite anhaengen)
TASTE #2  t= 0.4s  buf[0x13]=0x02  Button-1  AUTO SCAN
TASTE #3  t= 2.6s  buf[0x13]=0x01  Button-1  COPY
TASTE #4  t= 3.7s  buf[0x13]=0x03  Button-1  SEND

Pakete 4   Tastendruecke 4   Timeouts 300   Fehler 0
RSS 20260 -> 20260 kB  (+0 kB)
```

Vier Tasten, vier Ereignisse, alle korrekt aufgelöst — darunter **vier Mal
Button-1 hintereinander**, woran das Backend scheitert. Über fünf Minuten kein
Byte Speicherzuwachs, und mit 20 MB statt 54 MB, weil keine SANE-Backends
geladen werden.

Das Paket ist 32 Byte lang und weitgehend leer:

```
00 00 00 00 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 05 00 ...
            ^buf[4] Druckmarke               ^buf[0x13] Tastencode
```

Außer der Druckmarke in `buf[4]` und dem Tastencode in `buf[0x13]` sendet die
LiDE 400 nichts. Die Suite muss nichts weiter auswerten.

### Noch ausstehend

`0x06` (PDF-Abschluss) ist am Gerät **noch nicht bestätigt**; beim Durchgang
wurde die Taste übersprungen. Ebenso steht der Nachweis aus, dass wiederholte
Drücke **derselben** Taste ankommen — erwartet wird es, gemessen ist es nicht.

## 07:47–08:04 — Tabelle vollständig, Wiederholungen bestätigt

18-Minuten-Lauf des USB-Lauschers:

```
07:52:00  TASTE #1  t= 316.9s  buf[0x13]=0x06  Button-2  PDF-Abschluss
08:04:19  TASTE #2  t=1056.1s  buf[0x13]=0x06  Button-2  PDF-Abschluss
08:04:21  TASTE #3  t=1057.7s  buf[0x13]=0x06  Button-2  PDF-Abschluss
08:04:22  TASTE #4  t=1059.3s  buf[0x13]=0x06  Button-2  PDF-Abschluss

Pakete 4   Tastendruecke 4   Timeouts 1082   Fehler 0
RSS 20236 -> 20236 kB  (+0 kB)
```

Damit sind **alle fünf Tasten der LiDE 400 am Gerät gemessen**, keine mehr nur
aus dem Quellcode abgeleitet. Drei Drücke derselben Button-2-Taste im Abstand
von je 1,6 Sekunden kamen vollständig an — genau das, woran das SANE-Backend
scheitert, wo nach dem ersten Button-2 Schluss ist.

Zwei Nebenbefunde:

Zwischen dem ersten und dem zweiten Druck lagen **12 Minuten Ruhe**. Das
Ereignis kam danach unverändert an. Die Standby-Frage ist damit zwar nicht
abschließend geklärt, aber eine Viertelstunde Untätigkeit übersteht die
Verbindung nachweislich.

Über 18 Minuten und 1082 Leseversuche kein einziger Fehler und kein Byte
Speicherzuwachs. Das Gerät wurde am Ende sauber freigegeben.

## Bestätigte Tastentabelle der CanoScan LiDE 400

| Taste (physisch von links) | `buf[0x13]` | Fahne | gemessen |
|---|---|---|---|
| PDF (Seite anhängen) | `0x05` | Button-1 | 01.12. 07:41 |
| PDF-Abschluss | `0x06` | Button-2 | 01.12. 07:52, 08:04 (3×) |
| AUTO SCAN | `0x02` | Button-1 | 01.12. 07:41 |
| COPY | `0x01` | Button-1 | 01.12. 07:41 |
| SEND | `0x03` | Button-1 | 01.12. 07:41 |

Paketaufbau: 32 Byte, `buf[4]` = Druckmarke (`0x01`), `buf[0x13]` = Tastencode,
alle übrigen Bytes null.

---

## Ergebnis der Forschungsphase

Der Weg steht fest: **Tasten werden am USB-Interrupt-Endpunkt gelesen, nicht
über SANE.** Begründung in Kurzform:

- Das pixma-Backend liefert nach dem Öffnen nur zwei Tastenereignisse, danach
  nie wieder eines. Für einen Dauerdienst unbrauchbar.
- Der USB-Weg liefert jeden Druck, beliebig oft wiederholbar.
- Er braucht keine Sonderrechte, kein Zusatzpaket (`libusb-1.0` per ctypes),
  und belegt 20 statt 54 MB, weil keine SANE-Backends geladen werden.

Zum Scannen selbst bleibt SANE die Grundlage — dort gelten die Befunde vom
30.11.: Gerät einmal öffnen und offen halten, und `sane_get_devices()` vor
`sane_open()` nicht vergessen.

### Weiterhin offen

- Was passiert, wenn Skanpage scannen will, während SCANSuite das
  USB-Interface belegt? Erwartet wird `LIBUSB_ERROR_BUSY` in die eine und
  eine Fehlermeldung in die andere Richtung. Ungeprüft.
- Echter Standby über Stunden.
- Alle Profile außer `lide400` sind aus dem Quellcode übernommen und an keinem
  Gerät geprüft.

---

## 2026-12-01, später Vormittag — Probelauf des fertigen Moduls

Nicht mehr das Forschungsskript, sondern `python3 -m scansuite.tasten --lausche`
über die neue Kette aus Geräteerkennung, Profilzuordnung, libusb-Anbindung,
Dekoder und Rückruf:

```
Lausche an LiDE 400. Tasten drücken, Strg+C beendet.
  [   7.9s] PDF                    Code 0x05  Button-1
  [   9.9s] PDF-Abschluss          Code 0x06  Button-2
  [  12.2s] AUTO SCAN              Code 0x02  Button-1
  [  14.1s] COPY                   Code 0x01  Button-1
  [  15.9s] SEND                   Code 0x03  Button-1

Pakete 5, Ereignisse 5, Zeitüberschreitungen 36, Fehler 0, Laufzeit 39.9 s
```

Fünf Drücke, fünf Ereignisse, kein Verlust. Die Geräteerkennung liest
Modellname und Seriennummer aus dem Gerät und ordnet das Profil selbsttätig zu.

Dabei aufgefallen und behoben: Die Ausgabe war blockgepuffert und erschien
erst beim Beenden, sobald sie in eine Datei ging. Für ein Werkzeug, mit dem
man Tasten ausprobiert, der denkbar ungünstigste Fehler. Jetzt zeilengepuffert.

---

## 2026-12-01, 09:24 — Gerätekonflikt und Abgabe-Zyklus

### Der Konflikt ist real

Mit laufendem Lauscher:

```
scanimage: open of device pixma:04A91912_A1B2C3 failed: Invalid argument
```

Gegenprobe ohne Lauscher, derselbe Befehl: Scan gelingt, 10476 Byte PNM.
Solange SCANSuite das USB-Interface hält, kann SANE das Gerät nicht öffnen.

**Achtung bei der Fehlermeldung:** SANE meldet `Invalid argument`, nicht
`Device busy`. Dieselbe Meldung kommt auch, wenn `sane_open()` ohne vorherige
Geräteabfrage gerufen wird. Aus der Meldung allein lässt sich die Ursache also
nicht ablesen — die Oberfläche muss das erklären, sonst steht der Benutzer vor
einem Rätsel, wenn Skanpage sich weigert.

### Der Zyklus trägt

`forschung/abgabe_test.py`:

```
1. Interface belegen        gelauscht, 4 Runden, keine Störung
2. Scan bei belegtem Iface  wie erwartet gescheitert
3. Interface freigeben      freigegeben
4. Scan ohne Interface      Scan gelungen, 10476 Byte empfangen
5. Interface zurücknehmen   zurückgenommen, 4 Runden gelauscht
```

Damit steht die Architektur: Der Dienst hält das Interface, gibt es für die
Dauer eines Scans ab und nimmt es danach zurück. Der Scan dauerte sechs
Sekunden; nur so lange ist der Lauscher taub, was unerheblich ist.

### Nebenbefund: Der SANE-Name lässt sich selbst bilden

`pixma:04A91912_A1B2C3` setzt sich zusammen aus Hersteller- und
Produktkennung und der USB-Seriennummer:

```
"pixma:%04X%04X_%s" % (hersteller_id, produkt_id, seriennummer)
```

SCANSuite kann den Namen also aus den USB-Angaben errechnen und braucht dafür
nicht `sane_get_devices()`, das rund vier Sekunden kostet.

---

## 2026-12-01, Mittag — Scannen über die eigene SANE-Anbindung

`python3 -m scansuite.scannen`, ctypes direkt an libsane, ohne scanimage:

```
SANE 1.4.0 über libsane.so.1
Gerät: pixma:04A91912_A1B2C3
Auflösung: 150 dpi     Modus: Color     60 x 40 mm
Seite 1: 354x236, RGB, 250632 Byte, 5.4 s
```

Die Maße stimmen auf den Pixel: 60 mm bei 150 dpi sind 354 Pixel, 40 mm
sind 236. Das Bild wurde angesehen — gleichmäßiges Weiß des leeren Geräts,
keine Streifen, keine Schräglage, keine Farbverschiebung. Zeilenlänge und
Farbreihenfolge werden also richtig gedeutet.

Graustufen und PDF-Ausgabe:

```
Auflösung: 75 dpi     Modus: Gray     50 x 50 mm
Seite 1: 148x148, L, 21904 Byte, 5.8 s
PDF-Seiten: 1    Seitengröße 50.1 x 50.1 mm
```

Die Auflösung landet korrekt im PDF, gescannte Seiten drucken damit in
Originalgröße.

Ein Scan dauert rund 5,5 Sekunden, unabhängig von der Auflösung — das ist
überwiegend die Anfahrt des Schlittens.

---

## 2026-12-01, 10:20 — Die Kette vom Scan zur Datei

Über `Dienst._handle()` und die `Werkstatt`, also den Weg, den auch ein
Tastendruck nimmt — nur ohne den Tastendruck selbst:

```
SANE-Name aus USB gebildet: pixma:04A91912_A1B2C3
   AUTO SCAN: Gescannt nach Scan-20261201-102027.png      (11.5 s)
   PDF: Seite 1 gesammelt.                                (10.0 s)
   PDF: Seite 2 gesammelt.                                (10.0 s)
   PDF-Abschluss: 2 Seiten gespeichert als …102047.pdf     (0.0 s)

PDF-Seiten: 2    je 40.0 x 40.0 mm
PNG: (118, 118) RGB
```

Nachgeprüft statt geglaubt: Das PDF hat wirklich zwei Seiten, und die
Maße stimmen — 40 mm bei 75 dpi sind 118 Pixel.

Der aus den USB-Angaben errechnete SANE-Name trägt; die vier Sekunden
teure Geräteabfrage entfällt damit pro Scan.

**Eine Zahl, die beachtet werden sollte:** Ein Scan dauert hier 10 bis
11,5 Sekunden statt der 5,5 aus der Einzelmessung. Der Unterschied ist
das Öffnen und Schließen des Geräts, das bei jedem Scan dazukommt. Für
einen Tastendruck ist das hinnehmbar; wer viele Seiten am Stück scannt,
würde es merken. Das Gerät zwischen den Seiten offen zu halten geht
nicht, solange der Lauscher danach das Interface zurückhaben will.

### Noch offen

Der Tastendruck selbst als Auslöser. Dass die Tasten ankommen, ist
belegt; dass die Kette läuft, auch. Dass beides zusammen am Gerät
funktioniert, ist es nicht.

---

## 2026-12-01, 10:22 bis 10:27 — SCANSuite tut, wozu es gebaut wurde

Erster Lauf des fertigen Dienstes, ausgelöst durch echte Tastendrücke:

```
[    4.2s] AUTO SCAN: Scannen und ablegen …
[   16.8s] AUTO SCAN: Gescannt nach Scan-20261201-102201.png
```

```
Scan-20261201-102201.png   17.148.654 Byte   2552 x 3508 Pixel
```

2552 x 3508 Pixel bei 300 dpi sind 216 x 297 mm — ein volles A4-Blatt.

Zweiter Lauf, mehrseitiges PDF über die Tasten:

```
[    4.2s] PDF: Seite an PDF anhängen …
[   15.1s] PDF: 1 Seite gesammelt.
[   35.6s] PDF: Seite an PDF anhängen …
[   46.5s] PDF: 2 Seiten gesammelt.
[   55.2s] PDF-Abschluss: PDF abschließen …
[   55.3s] PDF-Abschluss: 2 Seiten gespeichert als Scan-20261201-102719.pdf

Scan-20261201-102719.pdf     2 Seite(n), 216 x 297 mm
```

Damit ist die ganze Kette am Gerät belegt: Taste → Interface abgeben →
über SANE scannen → Interface zurücknehmen → Datei ablegen.

### Der wichtigste Befund des Tages kam aus dem Betrieb

Stephans erste Rückmeldung auf den funktionierenden Scan lautete:
**»habe Auto Scan gedrückt – passiert nix«.**

Gearbeitet hatte der Dienst sehr wohl — zwölf Sekunden lang, mit einer
17-MB-Datei als Ergebnis. Nur stand davon nichts auf dem Bildschirm:
Die Meldungen gingen auf die Standardausgabe, und die sieht bei einem
Hintergrunddienst niemand.

Das ist dieselbe Klasse wie MailBurgs Regel *»Eine Auskunft ist erst
dann eine, wenn sie dort landet, wo jemand hinsieht«* — bei einem
Dienst ohne Fenster wiegt sie schwerer. Man drückt eine Taste und hat
keinen Anhalt, ob etwas geschieht, ob es noch läuft oder ob es
schiefging.

Daraus `scansuite/melden.py`: Desktop-Benachrichtigungen über
`notify-send`, wobei die laufende Meldung durch die nächste ersetzt
statt gestapelt wird. Fehlt `notify-send`, läuft SCANSuite weiter —
eine fehlende Benachrichtigung darf keinen Scan verhindern.

### Nebenbefund: »1 Seiten«

In der eigenen Ausgabe aufgefallen. Steht jetzt an einer Stelle
(`_seiten()`), mit zwei Tests — sonst macht man es in jeder neuen
Meldung einzeln wieder falsch.

### Zeiten

Ein Scan braucht in der Kette rund elf Sekunden, der PDF-Abschluss
selbst 0,1 Sekunden. Während eines Scans ist der Dienst taub, weil das
USB-Interface abgegeben ist; wer in dieser Zeit drückt, drückt ins
Leere. Das gehört in die Hilfe.

### Benachrichtigungen kommen an — bestätigt

Am Bildschirm geprüft, 01.12.2026: Die Meldungen erscheinen, auch wenn
der Dienst unter `systemd-run --scope` läuft. Der Zugang zur
Sitzungs-D-Bus bleibt also erhalten; für den späteren Autostart über
eine `systemd --user`-Einheit ist das die gute Nachricht, denn die
läuft in derselben Sitzung.

---

# 2026-12-01, Nachmittag — vom Werkzeug zum Programm

## Installation

`install.sh` legt eine venv unter `~/.local/share/scansuite` an, und zwar
mit `--system-site-packages`. Der Grund ist handfest: Auf Arch, Manjaro
und Debian 12 aufwärts ist das System-Python nach PEP 668 »extern
verwaltet«, und `pip install --user` verweigert dort den Dienst. So
kommen PySide6 und Pillow weiter vom Paketmanager und bekommen dessen
Sicherheitsupdates.

Geprüft wurde aus `/tmp`, nicht aus dem Repo — sonst misst man die
Arbeitskopie statt der Installation:

```
/home/.../scansuite/venv/lib/python3.14/site-packages/scansuite
Scanner:  LiDE 400 [lide400]
```

### Zwei Befunde aus den Prüfwerkzeugen

`desktop-file-validate` meldete »more than one main category«:
`Graphics` und `Utility` sind **beide** Hauptkategorien, und das hätte
SCANSuite **zweimal im Startmenü** erscheinen lassen. Jetzt nur noch
`Graphics;Scanning;`.

`appstreamcli validate` fand eine fehlende Homepage und fehlende
Entwicklerangaben. Beides ergänzt. Die verbleibende Warnung — die
GitHub-URLs seien nicht erreichbar — ist korrekt und löst sich mit der
Veröffentlichung.

## Automatische Suche der Lauschstelle

Interface und Endpunkt waren fest einprogrammiert (0 und 0x89). Das gilt
für Canon, nicht allgemein. Jetzt werden sie aus der
USB-Konfigurationsbeschreibung gelesen: gesucht wird der erste
Interrupt-Endpunkt, der vom Gerät zum Rechner führt.

Am Bus gegengeprüft:

```
LiDE 400   04a9:1912   <Lauschstelle Interface 0, Endpunkt 0x89, 64 Byte>
```

Genau die Werte, die vorher aus dem Treiberquelltext abgeschrieben waren.

**Offen:** Die Suche findet auch Mäuse, Tastaturen und USB-Hubs. Für die
Geräteliste muss auf Scanner eingegrenzt werden.

## Anlernen unbekannter Geräte

`scansuite/anlernen.py`. Das Verfahren: Drückt jemand nacheinander
verschiedene Tasten, unterscheiden sich die Pakete an genau einer
Stelle. Eine Stelle zählt nur, wenn sie *innerhalb* einer Taste immer
gleich ist und *zwischen* den Tasten verschieden — sonst ist es ein
Zähler, kein Tastencode.

**Der Prüfstein steht in den Tests:** Füttert man das Verfahren mit
Paketen im Muster der LiDE 400, findet es Byte **0x13** — genau das,
was im Treiberquelltext steht. Das Verfahren kommt also ohne
Quelltextwissen zum selben Ergebnis.

Bei nur einer angelernten Taste gibt es nichts zu unterscheiden; dann
gilt »Paket empfangen heißt gedrückt«. Lassen sich zwei Tasten nicht
auseinanderhalten, wird das gemeldet statt geraten.

## Nachrüsten ohne Terminal

Nach Stephans Vorgabe: »Können wir die Befehle per Klick auswählen
lassen, ohne dass der Nutzer das Terminal öffnen muss.«

Übernommen aus MailBurg samt der vier Festlegungen: Der Befehl wird
gezeigt, bevor er läuft. Ein sichtbares Terminal statt `pkexec`.
Niemals von selbst. Und wo es nicht geht, steht der Grund da.

Dazu die beiden Fallen, die dort Zeit gekostet haben: Gewartet wird auf
eine **Datei**, nicht auf den Prozess — `gnome-terminal` kehrt sofort
zurück. Und der Geometrieschalter wird aus der **Hilfe des Terminals**
gelesen, weil er bei jedem anders heißt; ein geratener Schalter
verhindert den Start.

## Geführte Einrichtung

Sieben Schritte nach Stephans Vorgabe: Voraussetzungen — Scanner suchen
— Tasten erkennen — zuordnen — Ablage — Auflösung — Testscan. Beim
ersten Start läuft sie von selbst; erkannt wird das am Fehlen der
Einstellungsdatei, nicht an einer leeren Tastenbelegung (die wäre auch
dann leer, wenn jemand bewusst alle Tasten abgeschaltet hat).

**Nicht belegt:** Der Assistent ist nie von Anfang bis Ende durchlaufen
worden. Dass sich alle sieben Seiten aufbauen, ist geprüft; das
Anlernen und der Testscan sind es nur in Tests.

## Dateinamen

Das freie Zeitformat (`Scan-%Y%m%d-%H%M%S`) ist raus — für einen
Anwender ist das die falsche Frage. Stattdessen vier Schemata zur
Auswahl, mit Beispiel in der Oberfläche.

Die fortlaufende Nummer kommt **aus dem Zielordner**, nicht aus einem
gemerkten Zähler. Ein Zähler liefe auseinander, sobald jemand Dateien
verschiebt oder den Ordner wechselt — und dann würde eine Vorlage
überschrieben, die sich nicht wiederherstellen lässt.

## Stand

176 Tests, alle grün und ohne Scanner lauffähig. Erster Commit liegt.
Die echte Gerätekennung ist aus allen Dateien ersetzt (`A1B2C3`), bevor
überhaupt ein Commit entstand.

## 2026-12-01, 11:50 — Der Assistent ging zu klein auf

Stephans Rückmeldung: »erste Fenster zu klein!«. Nachgemessen, und es
war schlimmer als ein Schönheitsfehler:

| Schrift | Inhalt braucht | Fenster öffnete mit |
|---|---|---|
| Standard | 498 × 321 | 524 × 445 |
| 16 pt | **530** × 468 | **524** × 533 |

Bei 16 pt war das Fenster **schmaler als sein Inhalt** — rechts fehlte
das Ende jeder Zeile. Das trifft ausgerechnet die, die die Schrift
vergrößert haben, um besser zu lesen. Dieselbe Klasse wie MailBurgs
Suchmaske, die bei 16 pt 774 px breit war, während der Inhalt 795
verlangte.

Zwei Ursachen:

**Qt bemisst einen Assistenten nach der ersten Seite** und behält diese
Größe für alle folgenden. Die Scanseite trägt aber mehr als die
Testscanseite.

**Und meine eigene Messung hatte es verdeckt:** Im Prüfskript stand
`w.resize(620, 480)` — ich hatte die Größe von Hand gesetzt und damit
genau das überschrieben, was zu prüfen war.

Behoben: Die Mindestgröße wird aus der Schrift gerechnet (78 Zeichen
breit, 28 Zeilen hoch), gedeckelt auf 90 % des Bildschirms, und bei
jedem Seitenwechsel nachgerechnet — wachsen ja, schrumpfen nie.
Nachgemessen bei Standard, 12, 16, 20 und 24 pt: Das Fenster ist überall
breiter als sein Inhalt.

**Nebenbefund aus dem Bild:** Die Prüfliste auf der ersten Seite hatte
drei Einträge und den Platz für zehn. Ein halbleeres Fenster liest sich
wie ein kaputtes. Listen bekommen jetzt die Höhe ihrer Einträge.

Das Hauptfenster war nicht betroffen — dort stand
`QLayout.SetMinimumSize` von Anfang an.

## 2026-12-01, 12:10 — »Ziel nicht gefunden: ocrmypdf«

Der Nachrüstknopf lief, das Terminal ging auf, das Passwort wurde
abgefragt — und dann:

```
Fehler: Ziel nicht gefunden: ocrmypdf
```

**Mein Paketname war geraten, nicht nachgesehen.** `ocrmypdf` ist in
den offiziellen Arch-Repos nicht enthalten; es liegt im AUR.
Nachgeprüft:

```
pacman -Si ocrmypdf   -> Paket »ocrmypdf« wurde nicht gefunden
pacman -Ss tesseract-data-deu -> extra/... [Installiert]
```

Genau die Regel, die seit Wochen gilt: *Befehle nachsehen, nicht
erinnern.* Sie hat für die Paketnamen nicht gegriffen.

### Drei Befunde daraus

**Ein falscher Name lässt die ganze Installation scheitern.** `pacman`
und `apt` brechen ab, sobald *ein* Paket der Liste unauffindbar ist —
die übrigen werden dann auch nicht installiert, obwohl es sie gibt.
Deshalb prüft SCANSuite jetzt mit `pacman -Si` beziehungsweise
`apt-cache show`, ob ein Paket überhaupt existiert, bevor es angeboten
wird.

**Die deutschen Sprachdaten waren längst installiert.** Der Befehl
hätte sie gar nicht gebraucht; nur der falsche zweite Name brachte den
Aufruf zu Fall.

**Es gibt einen Weg ohne Verwalterrechte, und er ist der bessere.**
`ocrmypdf` ist ein Python-Programm und liegt auf PyPI (17.14.2).
SCANSuite kann es in seine eigene venv holen — kein AUR, kein `sudo`.
Die Systemprogramme, die ocrmypdf braucht, sind auf diesem Rechner da:
ghostscript, tesseract, qpdf.

Damit sucht `texterkennung.finde()` ein Programm jetzt zuerst in
`sys.prefix/bin` und erst danach im Suchpfad der Shell.

Der Plan für dieses System:

```
Fehlt: ['Texterkennung']
  In die eigene Umgebung von SCANSuite, ohne Verwalterrechte: Texterkennung
Befehl: ~/.local/share/scansuite/venv/bin/python -m pip install --upgrade ocrmypdf
```

### Nebenbei aufgeräumt

Die Befehlstabelle stand doppelt — einmal in `texterkennung.py`, einmal
als Paketnamen in `nachruesten.py`. Die erste nannte noch
`sudo pacman -S ocrmypdf` und ist entfernt. *Zwei Stellen über dieselbe
Sache laufen auseinander*, und hier war die eine schon falsch.

## 2026-12-01, 13:15 — Der Testscan scheiterte am eigenen Dienst

Im Assistenten, letzte Seite:

```
Der Scan ist gescheitert: Der Scan ist gescheitert: Gerät
'pixma:04A91912_A1B2C3' öffnen: Invalid argument — Ungültige Angabe.
Oft heißt das in Wahrheit: Das Gerät wurde nicht gefunden oder ist
bereits belegt.
```

**Der Tastendienst lief und hielt das USB-Interface.** Genau der
Konflikt, der am selben Vormittag gemessen und für den der
Abgabe-Zyklus gebaut wurde — nur steckte der im Dienst und nicht im
Assistenten.

*Dieselbe Sache an zwei Stellen, eine nachgezogen, die andere nicht* —
in MailBurg die häufigste Fehlerklasse überhaupt, hier zum ersten Mal.

Behoben: Der Assistent bekommt Rückrufe zum Anhalten und Starten des
Dienstes. Vor dem Testscan wird freigegeben, nach dem Verlassen des
Assistenten wieder gelauscht — auch beim Abbrechen. Wer den Dienst
über das Tray von Hand angehalten hat, behält das; eine bewusste
Entscheidung darf nicht stillschweigend überschrieben werden.

**Nebenbefund aus demselben Bild:** »Der Scan ist gescheitert: Der
Scan ist gescheitert: …«. Die Meldung trug ihren Satzanfang schon und
wurde noch einmal eingepackt.

## Die Tastenreihenfolge war nirgends zugesichert

Stephans Hinweis: »Hier muss noch irgendwie rein, dass das die Tasten
von links nach rechts sind!«

Die Profile führen die Tasten in der physischen Reihenfolge — aber das
stand nirgends, weder in der Oberfläche noch als Zusage im Code. Wer
fünf gleich aussehende Knöpfe vor sich hat, findet den gemeinten nur
über seine Lage.

Jetzt steht es im Docstring von `Profil.tasten` als ausdrückliche
Zusage, die Oberfläche nummeriert durch (»1. PDF«, »2. PDF-Abschluss«)
und sagt dazu, was die Nummer bedeutet. Und der Anlernassistent bittet
ausdrücklich, von links nach rechts zu drücken — sonst stimmt die
zugesicherte Reihenfolge für ein angelerntes Profil nicht.

## 2026-12-01, 13:40 — Vier Instanzen, und die erste hielt das Gerät

Der Testscan scheiterte weiterhin, obwohl der Assistent den Dienst
jetzt anhielt. **Die Änderung hatte die Lage nicht geändert — also
wurde gemessen statt ein zweites Mal geraten.**

Der nachgestellte Ablauf (Dienst starten, anhalten, scannen) brachte
eine Zeile, die vorher nirgends stand:

```
Dienst: Zugriff auf den Scanner gescheitert: Interface 0 nicht zu
        belegen: Resource busy — hält ein anderes Programm den
        Scanner fest?
```

Nachgesehen, wer:

```
126744  scansuite-fenster
152272  scansuite-fenster
181235  scansuite-fenster
186099  scansuite-fenster
```

**Vier Instanzen.** Jedes »bitte neu starten« im Lauf des Tages hatte
eine weitere erzeugt — das Fenster zu schließen beendet SCANSuite ja
nicht, es geht ins Tray. Die erste hielt seit Stunden das
USB-Interface; die vierte, in der Stephan arbeitete, konnte nichts
freigeben, weil sie nichts hielt.

Die Freigabe im Assistenten war also richtig gebaut und wirkungslos.

**Der eigentliche Fehler:** SCANSuite ließ sich mehrfach starten. Bei
einem Programm, das ein Gerät exklusiv belegt, ist das kein
Schönheitsfehler — die überzähligen Instanzen sind unsichtbar und
blockieren, und die Fehlermeldung zeigt in eine ganz andere Richtung.

Behoben mit `ui/einmalstart.py`: Eine lokale Steckdose
(`QLocalServer`), deren Name den Benutzernamen trägt. Der zweite Start
meldet sich dort und beendet sich; die erste Instanz holt ihr Fenster
nach vorn — wer ein laufendes Programm startet, will es sehen und
nicht einfach nichts passieren sehen. Eine verwaiste Steckdose nach
einem Absturz wird aufgeräumt, sonst ließe sich SCANSuite danach nie
wieder starten.

Sechs Tests halten das fest, darunter der Absturzfall und der mit zwei
Anwendern auf einem Rechner.

**Die Lehre, die sich an diesem Tag zum zweiten Mal zeigt:** Wenn eine
Änderung die Lage nicht ändert, ist die nächste Handlung eine Messung
und keine weitere Änderung. Beide Male hat die Messung in drei Minuten
geklärt, was eine Vermutung nicht geschafft hätte.

## 2026-12-01, 13:50 — Der Assistent läuft durch

Stephan: »Testscan hat funktioniert«.

Damit ist die geführte Einrichtung vom ersten bis zum letzten Schritt
am Gerät belegt: Voraussetzungen prüfen, Scanner finden, Tasten
bestätigen, zuordnen, Ablage, Auflösung, Testscan — einschließlich der
Freigabe des USB-Interfaces vor dem Scan und der Rücknahme danach.

Dazu gelaufen: das Nachrüsten per Klick (ocrmypdf aus PyPI in die
eigene venv, ohne Verwalterrechte) und der Einmalstart.

### Was an einem Tag von außen gefunden wurde

Fünf Befunde, und **keiner kam aus einem Test**:

1. »habe Auto Scan gedrückt – passiert nix« → der Dienst arbeitete,
   sagte es nur niemandem. Daraus `melden.py`.
2. »erste Fenster zu klein!« → bei 16 pt war das Fenster schmaler als
   sein Inhalt.
3. »Ziel nicht gefunden: ocrmypdf« → der Paketname war geraten; es
   gibt das Paket in Arch nicht.
4. »Hier muss noch rein, dass das die Tasten von links nach rechts
   sind« → die Reihenfolge war nirgends zugesichert.
5. Der gescheiterte Testscan → vier Instanzen, die erste hielt das
   Gerät.

*Eine Frage von außen trifft die Stelle, an der man selbst nicht mehr
hinsieht* — in MailBurg am 27.11. notiert, hier an einem einzigen Tag
fünfmal bestätigt.

### Weiterhin nicht belegt

- Texterkennung im Einsatz: ocrmypdf ist installiert, aber noch nie
  über eine Taste gelaufen.
- Kopie an den Drucker und Anhang an Thunderbird.
- Anlernen an einem fremden Scanner. Am eigenen Gerät greift es nicht,
  weil das Profil bekannt ist.

## 2026-12-01, 14:00 — Veröffentlicht

github.com/Stephan-Lefty/SCANSuite, MIT, Fassung 0.1.0, mit
Debian-Paket am Release.

### Drei Befunde beim Veröffentlichen

**Die Commits trugen die falsche Mailadresse.** In MailBurg wird mit
`stephan-lefty@protonmail.com` committet, meine Commits trugen
`stephan.roesner@…`. Die Historie wurde umgeschrieben, solange sie
noch lokal war — danach wäre die private Adresse dauerhaft öffentlich
gewesen. Nachgesehen statt angenommen: Der Unterschied fiel nur auf,
weil die Autoren beider Repos verglichen wurden.

**Die Symbolprüfung im Paketbau prüfte nichts.** Sie lief im
Quellverzeichnis und fand die Dateien im Repo:

```
Symbol: /__w/SCANSuite/SCANSuite/scansuite/bilder/.../scansuite.png
```

Genau so ist in MailBurg das Wappen beim Anwender nie angekommen. Sie
läuft jetzt aus `/tmp` und verlangt einen Pfad unter `/usr`. Danach:

```
liegt in /usr/lib/python3/dist-packages/scansuite
Symbol: /usr/lib/python3/dist-packages/scansuite/bilder/...
sauber entfernt
```

**Das Paket hing nicht am Release, und der Lauf blieb trotzdem grün.**
In `debian:trixie` gibt es `gh` nicht in den Paketquellen; der
Nachinstallationsversuch lief ins Leere, abgefangen von einem
`|| true`. *Ein Auffangnetz darf keine Auskunft erfinden* — hier in
der Form, dass ein grüner Lauf etwas behauptete, das nicht geschehen
war. Das Anhängen liegt jetzt in einem eigenen Job außerhalb des
Containers, und danach wird nachgesehen, ob es wirklich dranhängt.

### Ein Prüfwerkzeug, das Falsches meldete

`werkzeuge/paket_pruefen.py` kannte zuerst nur die Systeminstallation
und meldete bei der venv-Installation fünf Fehler, die keine waren. Ein
Prüfwerkzeug, das Falsches meldet, entwertet seine übrigen Befunde —
dieselbe Lehre wie bei MailBurgs Lesbarkeitswerkzeug am 06.09.2026. Es
kennt jetzt beide Installationsarten.

## 2026-12-01, 14:33 — Die Texterkennung lief nie, und niemand merkte es

Stephan schaltete die Texterkennung ein und scannte. Das PDF entstand,
die Meldung lautete »1 Seite gespeichert« — und `pdftotext` fand
nichts darin.

### Gemessen, nicht geraten

Drei Fragen, drei Antworten:

```
texterkennung in den Einstellungen:  True, gespeichert 14:32:33
PDF entstand:                        14:33
Hat das Bild überhaupt Text?         ja, tesseract liest ihn von Hand
ocrmypdf von Hand auf dasselbe PDF:  Rückgabe 0, PDF/A erzeugt
```

Alles in Ordnung — und trotzdem kein Text. Also lag es am Aufruf.

### Eine halbe Korrektur von mir

```python
subprocess.run(["ocrmypdf", ...])
```

Das sucht im **Suchpfad**. Dort liegt ocrmypdf auf Arch nicht; es
liegt in der venv, weil SCANSuite es selbst dorthin geholt hat. Für
genau diesen Fall war `texterkennung.finde()` gebaut worden — und der
Aufruf nicht nachgezogen. *Dieselbe Sache an zwei Stellen, eine
nachgezogen, die andere nicht.*

Dasselbe galt für `lp` und `thunderbird` und für die Vorabprüfung in
`fuehre_aus()`. Alle vier benutzen jetzt `finde()`.

### Der schwerere Teil: Es war unsichtbar

`_pdf_schreiben()` rief die Texterkennung auf und **warf ihr Ergebnis
weg**. Die Meldung lautete »1 Seite gespeichert«, als wäre alles
geschehen.

**Ein PDF ohne Textebene sieht aus wie eines mit.** Wer es nicht
erfährt, legt das Dokument ab und sucht Monate später vergeblich
darin — und hält dann die Texterkennung für unbrauchbar statt für
abgeschaltet.

Die Meldung sagt es jetzt: »(durchsuchbar)«, oder »ABER die
Texterkennung ist gescheitert, siehe Protokoll«. Schweigt sie, war
keine verlangt.

### Gegenprobe ohne Scanner

```
Meldung: 1 Seite gespeichert als …143728.pdf (durchsuchbar)
Text im PDF: Rechnung Nummer 4711 / Seefeld in Tirol / Betrag 123,45 Euro
```

Vier neue Tests halten das fest, darunter einer, der prüft, dass die
Werkstatt wirklich `finde()` benutzt und nicht wieder `shutil.which`.

**Nebenbefund:** Die vorhandenen Tests für fehlende Programme patchten
`shutil.which` und prüften nach der Umstellung nichts mehr — sie waren
grün, ohne noch etwas zu messen.

## 2026-12-01, 14:40 — Texterkennung am Gerät belegt

Nach der Korrektur, zweiter Versuch mit echtem Papier:

```
Scan-20261201-143955.pdf
JA — 144 Wörter erkannt.
    SPORT * MODE * TRACHT
    Innsbrucker Str. 24
    ...
```

Damit ist die Texterkennung über eine Taste am Gerät belegt.

## SCANSuite starten, wenn der Scanner angesteckt wird

Stephans Frage: »Muss man die Scansuite vorher starten? Oder kann die
Tastenbetätigung sie starten?«

**Ein Tastendruck kann es nicht.** Um ihn zu bemerken, muss jemand am
USB-Endpunkt lauschen — wer nicht läuft, lauscht nicht. Daran führt
kein Weg vorbei.

Das Anstecken ist der früheste Zeitpunkt, und das geht. Nachgesehen:

```
dev-bus-usb-001-011.device   loaded active plugged   LiDE 400
E: SYSTEMD_USER_WANTS=printer.target
E: TAGS=:uaccess:seat:systemd:
```

udev meldet das Gerät bereits an systemd. Eine Zeile in der
udev-Regel hängt SCANSuite daran:

```
ENV{libsane_matched}=="yes", TAG+="systemd", ENV{SYSTEMD_USER_WANTS}+="scansuite.service"
```

`./install.sh --nur-mit-scanner` legt die Unit ab und nennt den
Befehl für die Regel, der Verwalterrechte braucht.

**Die Unit hat bewusst keinen `[Install]`-Abschnitt.** Mit einem
ließe sie sich dauerhaft aktivieren und liefe bei jeder Anmeldung —
also genau das, was dieser Weg vermeiden soll.

### Zwei eigene Fehler dabei

`systemd-analyze verify` meldete, dass `StartLimitBurst` und
`StartLimitIntervalSec` in `[Service]` stehen. Dort werden sie
stillschweigend übergangen; das Limit hätte nie gegolten.

Und meine Wächtertests suchten `[Install]` im Dateitext — und fanden
es im Kommentar, der erklärt, warum es keinen gibt. *Ein Wächtertest,
der auf einen Wortlaut zeigt, hält den Wortlaut fest und nicht seinen
Sinn.* Sie lesen die Unit jetzt mit `configparser` ein.

### Und ein Fehler im Vorgehen

Ich habe mit `python -m unittest … | tail -3 && git commit` committet.
Der Rückgabewert kommt von `tail`, nicht von den Tests — ein roter
Lauf ging durch und wurde gepusht. Derselbe Pipe-Fehler steht dreimal
in MailBurgs Regelsammlung; ich habe ihn trotzdem gemacht.

## 2026-12-01, 15:00 — Ein Speicherleck, gefunden durch eine Nebenbemerkung

In Stephans `systemctl status` stand eine Zeile, die nicht zur Sache
gehörte:

```
scansuite.service: Consumed 9.029s CPU time over 2min 6.899s wall
clock time, 299.8M memory peak.
```

**299,8 MB für einen Dienst, der lauscht.** Nachgemessen, fünf
zweiseitige Durchgänge bei 300 dpi:

```
Start:              25.4 MB
nach Durchgang 1:   67.7 MB
nach Durchgang 2:  136.3 MB
nach Durchgang 5:  238.9 MB
```

Linear wachsend, rund 34 MB je Durchgang. **Pillow gibt den Puffer
eines Bildes erst beim Schließen frei**, und die gescannten Seiten
wurden nie geschlossen. Ein A4-Scan bei 300 dpi belegt 27 MB; wer
einen Stapel Papier scannt, treibt das ins Unermessliche.

Behoben: `_freigeben()` schließt die Seiten, nachdem das PDF
geschrieben ist — und erst dann, denn vorher wären sie bei einem
Fehler verloren. Dasselbe für `scan_datei`, `kopie_drucken` und
`an_thunderbird`.

```
nach Durchgang 1:   33.5 MB
nach Durchgang 5:   33.5 MB
```

### Der Test war erst falsch, und die Gegenprobe hat es gezeigt

Der erste Entwurf rief `gc.collect()` — und blieb grün, auch nachdem
die Korrektur entfernt war. Nachgemessen:

| | mit `gc.collect()` | ohne |
|---|---|---|
| mit Korrektur | +0,0 MB | +0,0 MB |
| ohne Korrektur | +0,0 MB | **+205,2 MB** |

Der Sammler räumt den Speicher irgendwann ohnehin ein; im Betrieb
läuft er nur nicht auf Zuruf, und »irgendwann« ist zu spät. *Eine
Prüfung, die die fragliche Umgebung nicht nachstellt, misst etwas
anderes* — hier in ihrer unangenehmsten Form: Sie hätte die
Korrektur bestätigt und das Leck durchgelassen.

Ohne `gc.collect()` ist der Test rot, sobald die Freigabe fehlt
(51,2 MB Zuwachs). Die Gegenprobe gehört dazu: *Ein Test, der nicht
rot werden kann, ist keiner.*

### Und warum es niemand vorher sah

Es gab keinen Speichertest. Gefunden wurde es nur, weil systemd die
Spitze im Status ausweist und Stephan diesen Status zeigte. **Das war
Zufall**, und deshalb gibt es jetzt `tests/test_speicher.py`.

## 2026-12-01, 15:04 — COPY am Netzwerkdrucker

Stephan hat die COPY-Taste gedrückt. CUPS bestätigt:

```
HL-L2350DW_series-222   stephan   985088   Di 01 Dez 2026 15:04:42 CET
Gerät: lpd://BRW5C619941914D/BINARY_P1
```

Brother HL-L2350DW über LPD im WLAN. Damit ist die Kette Taste →
Scan → PDF → CUPS → Netzwerkdrucker belegt.

### Nebenbefund: Der Dienst schwieg im Protokoll

Zum Druckauftrag stand im `journalctl` kein Wort. Im Dienstbetrieb
läuft SCANSuite versteckt; die Meldungen gingen nur in die
Statuszeile eines unsichtbaren Fensters und in eine Benachrichtigung,
die nach Sekunden verschwindet.

**Für einen Dienst ist das Journal der Ort, an dem jemand
nachsieht.** Ein Dienst, der nur bei Fehlern spricht, lässt sich
nicht nachvollziehen — und wer wissen will, ob der Druckauftrag raus
ist, hat nichts in der Hand.

Jede Meldung geht jetzt zusätzlich ins Protokoll, auf INFO. Das ist
eine Zeile je Tastendruck, kein Rauschen.

## 2026-12-01, 15:06 — SEND, und damit alles belegt

```
Scan-20261201-150611.pdf   1 Seite, Textebene: 145 Wörter
Thunderbird: offen
```

Damit ist jede Aktion am Gerät nachgewiesen:

| Taste | Aktion | belegt |
|---|---|---|
| PDF | Seite sammeln | 10:27 |
| PDF-Abschluss | PDF schreiben | 10:27 |
| AUTO SCAN | Bilddatei ablegen | 10:22 |
| COPY | Kopie an den Drucker | 15:04 |
| SEND | Anhang an Thunderbird | 15:06 |

Dazu die Texterkennung (14:40, 144 Wörter) und der Start durch
Anstecken (14:53).

**Offen bleibt allein das Anlernen an einem fremden Scanner.** Am
eigenen Gerät greift es nicht, weil das Profil bekannt ist; das
Verfahren selbst ist gegen Messdaten belegt (es findet bei
LiDE-400-Mustern dasselbe Byte wie der Treiberquelltext).
