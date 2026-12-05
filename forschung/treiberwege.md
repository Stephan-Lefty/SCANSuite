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
| **D** | Sensoroptionen mit `CAP_HARD_SELECT` | ja | nein |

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
| `epson2` | `wait-for-button` | C |
| `epson` | `wait-for-button` | C |
| `hp5590` | `wait-for-button` | C |
| `genesys` | Gruppe »Scanner sensors and buttons«: Scan, Copy, Email, File, OCR, Extra, Power, »PDF function button 1–4«; dazu `page-loaded` | D |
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
Weg D lässt sich hier also bauen, aber nicht erproben — dafür braucht
es ein `genesys`- oder `plustek`-Gerät.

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
| CanoScan LiDE 35 | `genesys` | D, kein C |
| Epson Perfection 1240U | `epson2` | C |

Die LiDE 35 läuft **nicht** über `plustek`, obwohl das naheliegt — die
Treffer dort gehören zur CanoScan N1240U/LiDE30. Ebenso ist der
»1240«-Treffer in `snapscan` ein Acer 1240, nicht der Epson.

## Was noch ungemessen ist

*Ob `genesys`-Sensoroptionen an einem echten Gerät brauchbare Werte
liefern.* Dass die Namen im Treiber stehen, ist **kein Beweis** — bei
`pixma` stehen ähnliche Optionen drin und melden konstant Null. Zwei
Anwender mit LiDE 110 und LiDE 35 sind am 05.12.2026 um die Messung
gebeten worden.

*Ob der Epson Perfection 1240U `wait-for-button` beherrscht.* Der
Treiber fragt das Gerät; `epson2` enthält auch den Fall »push button
status unsupported«. Bei 26 Jahren Gerätealter ist das nicht
auszuschließen.

*Ob die LiDE 110 am Interrupt doch meldet.* Die Rückmeldung mit 20×
»Input/Output Error an Endpunkt 0x89« entstand, weil SCANSuite den
Endpunkt aus einem gespeicherten Profil nahm statt vom Gerät zu
fragen. Behoben in 0.1.6, bei diesem Anwender nie nachgemessen.
