# Welcher SANE-Treiber seine Tasten wie hergibt

**Gemessen am 05.12.2026** auf Manjaro, `sane-backends` aus den
Paketquellen. Die Messung geht ohne Hardware: Die Optionsnamen stehen
als Zeichenketten im Treiber selbst.

```
for lib in /usr/lib/sane/libsane-*.so.1; do
  echo "=== $(basename "$lib") ==="
  strings "$lib" | grep -xE "button-controlled|wait-for-button|button-[0-9]|page-loaded"
done
```

## Warum die Messung nötig war

Bis zu diesem Tag las SCANSuite Tasten auf **genau eine Art**: am
USB-Interrupt-Endpunkt. Das war an einer CanoScan LiDE 400 gemessen
(Treiber `pixma`) und als allgemein ausgegeben. Drei von vier
Rückmeldungen aus der Community berichteten daraufhin von einem
Programm, das auf Tastendrücke wartet, die nie ankommen.

Die Annahme war nicht falsch, sondern **zu schmal**. Es gibt mehrere
Wege, und kein Treiber bietet alle an.

## Die vier Wege

| Weg | Wie | Unterscheidet Tasten? | Hält das Gerät? |
|---|---|---|---|
| **A** | USB-Interrupt-Endpunkt, an SANE vorbei | ja | nein, gibt zwischendurch frei |
| **B** | `button-1`/`button-2` zyklisch lesen | ja | nein | 
| **C** | `button-controlled` / `wait-for-button` | **nein** | ja, ein Scan läuft |
| **D** | Sensoroptionen mit `CAP_HARD_SELECT` | ja | ja, Verbindung offen |

**Weg B ist verworfen.** Im `pixma`-Backend belegt
`update_button_state()` die Fahnen mit ihrem alten Wert vor; nach dem
Öffnen sind genau zwei Ereignisse empfangbar, danach ist die Abfrage
tot. Am 05.12.2026 am Gerät nachgemessen: zehn Abfragen, zehnmal Null.
Genau dieser Mangel war der Anlass, SCANSuite überhaupt mit einem
eigenen USB-Weg zu bauen.

## Was in den Treibern steht

| Treiber | Gefunden | Weg |
|---|---|---|
| `pixma` | `button-controlled`, `button-update`, `button-1`, `button-2` | C belegt, B defekt |
| `epson2` | `wait-for-button`, **kein** `[hardware]` | **C gemessen**, im Dienst nicht gebaut |
| `epson` | `wait-for-button` | C |
| `hp5590` | `wait-for-button` | C |
| `genesys` | Gruppe »Scanner sensors and buttons«: Scan, Copy, Email, File, OCR, Extra, Power, »PDF function button 1–4«; dazu `page-loaded` | **D, belegt** |
| `plustek` | »This option reflects the status of the scanner buttons«, »Scanner button %d« | D |
| `canon_dr` | `button-3` | D (unsicher) |
| `fujitsu`, `epjitsu`, `gt68xx`, `p5` | nur `page-loaded` | keiner |

**`page-loaded` ist keine Taste.** Es ist der Papiersensor im
Einzug — er meldet, dass ein Blatt liegt, nicht dass jemand gedrückt
hat.

## SANE hat doch einen Standard für Tasten

Eine frühere Notiz in diesem Projekt behauptete, SANE kenne für Tasten
keinen Standard. **Das ist falsch.** Es gibt die Fähigkeitsfahne
`SANE_CAP_HARD_SELECT` für Optionen, die der Anwender *am Gerät*
auslöst. Was fehlt, ist nur eine Vorschrift für die **Namen** — jedes
Backend erfindet eigene.

Deshalb sollte Weg D **generisch** über die Fahne gehen und nicht über
eine Namensliste: Das deckt `genesys`, `plustek`, `canon_dr` und alles
Künftige ab, ohne gepflegt zu werden. `CAP_HARD_SELECT` ist in
`scansuite/scannen/sane.py` seit Längerem definiert, aber nie
ausgewertet worden.

## Am eigenen Gerät gemessen (CanoScan LiDE 400, `pixma`)

```
scanimage -A -d pixma:… | grep -i button
```

| Option | Typ | cap | Fahnen |
|---|---|---|---|
| `button-controlled` | bool | 5 | soft-select, soft-detect |
| `button-update` | button | 69 | soft-select, soft-detect, advanced |
| `button-1` | int | 68 | soft-detect, advanced |
| `button-2` | int | 68 | soft-detect, advanced |

**`pixma` trägt `CAP_HARD_SELECT` nicht** (das wäre Bit 1, Wert 2).
Weg D ließ sich hier also bauen, aber nicht erproben — gemessen hat
ihn am selben Tag ein Anwender mit einer LiDE 35 (siehe unten).

Zum Vergleich, was `scanimage` anzeigt: Bei `pixma` steht
`[read-only]` hinter diesen Optionen, bei `genesys` steht
`[hardware]`. **Der Unterschied ist der ganze Grund für Weg D.**

## Welches Gerät über welchen Treiber läuft

Auch das nicht geraten, sondern im Treiber nachgesehen:

```
for l in /usr/lib/sane/libsane-*.so.1; do
  strings "$l" | grep -qi "MODELL" && basename "$l"
done
```

| Gerät | Treiber | Weg |
|---|---|---|
| CanoScan LiDE 400 | `pixma` | A (im Betrieb), C |
| CanoScan LiDE 110 | `genesys` | D, kein C |
| CanoScan LiDE 35 | `genesys` | **D belegt** (25 Drücke, 4 Tasten), kein C |
| Epson Perfection 1240U | `epson2` | **C gemessen** (06.12.2026), kein D |

Die LiDE 35 läuft **nicht** über `plustek`, obwohl das naheliegt — die
Treffer dort gehören zur CanoScan N1240U/LiDE30. Ebenso ist der
»1240«-Treffer in `snapscan` ein Acer 1240, nicht der Epson.

## Weg D ist belegt (05.12.2026, CanoScan LiDE 35)

Ein Anwender aus dem Forum hat mit `werkzeuge/tastenprobe.py` an einer
CanoScan LiDE 35 gemessen (Treiber `genesys`, LMDE):

```
4 Tasten über SANE gefunden:
   scan                     Scan button
   file                     File button
   email                    Email button
   copy                     Copy button

      2.4s  copy      3.4s  scan      4.0s  file      4.9s  email
      5.5s  email     6.1s  email     7.9s  file      8.5s  scan
      …
ERGEBNIS: Dieser Weg funktioniert.
25 Tastendrücke erkannt, auf 4 verschiedenen Tasten:
   copy 8x · email 6x · file 5x · scan 6x
```

**Drei Dinge sind damit belegt:**

*Die Optionen liefern Werte.* Das war die offene Frage — bei `pixma`
stehen ähnliche Optionen im Treiber und melden konstant Null.

*Die Tasten sind unterscheidbar.* Alle vier getrennt, über 60 Sekunden
hinweg, ohne Verwechslung. Weg D ist damit so gut wie Weg A und
deutlich besser als Weg C, der nur »irgendeine Taste« kennt.

*Der Takt von 0,3 s reicht.* Zwei Drücke im Abstand von 0,6 Sekunden
(5,5 s und 6,1 s) wurden beide erkannt.

Nebenbei ergibt sich, dass `genesys` den Tastenstand **beim Auslesen
zurücksetzt**: Sonst hätte eine gehaltene Taste Dauerfeuer erzeugt.
Die Flankenerkennung in `tastensensor.gedrueckt()` deckt trotzdem auch
den anderen Fall ab — es gibt keinen Grund anzunehmen, dass alle
Treiber das so machen.

## Was noch ungemessen ist

*Ob dabei Tastendrücke verloren gingen.* 25 wurden erkannt; wie oft
der Anwender gedrückt hat, ist nicht bekannt. Für den Takt wäre das
die genauere Auskunft.

*Ob die LiDE 110 dasselbe tut.* Gleicher Treiber, aber anderes Modell;
`genesys` führt je Modell eigene Tastenlisten (die LiDE 110 hat bei
manchen Fassungen »PDF function button 1–4« statt scan/file/email/copy).
Harry hat gesagt, dass er den Scanner nicht braucht — das wird
voraussichtlich offen bleiben, und das ist in Ordnung.

## Weg C ist am Epson gemessen (06.12.2026)

Der Anwender mit dem **Epson Perfection 1240U** (26 Jahre alt, Treiber
`epson2`) hat seine Optionsliste geschickt. Zwei Befunde:

```
    --wait-for-button[=(yes|no)] [no] [advanced]
        After sending the scan command, wait until the button on the
        scanner is pressed to actually start the scan process.
```

*Die Warteoption ist da und setzbar* — nicht `[inactive]`. Der Zweifel
war berechtigt, denn `epson2` kennt auch den Fall »push button status
unsupported«; dieses Gerät beherrscht es.

*Eine Sensoroption gibt es nicht.* In der ganzen Liste steht kein
einziges `[hardware]`. Weg D fällt für `epson2` damit aus — die
Warteoption ist der einzige Weg.

**Damit ist Weg C für ein echtes Gerät belegt und bleibt trotzdem
ungebaut.** Der Grund steht in `betriebsart.IM_DIENST`: Beim
Wartescan ist das Warten Teil des Scans, das Bild ist fertig, wenn
gedrückt wird. Das passt nicht in die Abfolge »warte auf Ereignis,
dann scanne«, die der Dienst für die beiden anderen Wege benutzt.

Der Anwender selbst hat dazu gesagt, er scanne wenig und benutze sonst
sein eigenes Werkzeug — es wartet also niemand darauf. Die Entscheidung
über den Einbau hängt damit an künftigen Rückmeldungen von
Epson-Besitzern und nicht an diesem einen Fall.

*Ob die LiDE 110 am Interrupt doch meldet.* Die Rückmeldung mit 20×
»Input/Output Error an Endpunkt 0x89« entstand, weil SCANSuite den
Endpunkt aus einem gespeicherten Profil nahm statt vom Gerät zu
fragen. Behoben in 0.1.6, bei diesem Anwender nie nachgemessen.
