[Übersicht](../../README.md) | [English](../../README.en.md) | [Änderungsprotokoll](../../CHANGELOG.md) | [TODO](../../TODO.md) | [Anleitungen](../../docs/README.md) | [Datenschutz](../../DATENSCHUTZ.md)

# Geräteprofile

Je Gerät eine Datei. Hier steht, wie ein Scanner seine Tastendrücke im
USB-Paket ablegt — als Daten, nicht als Programmzeilen. **Ein neues
Gerät ist ein Dateieintrag, keine neue Programmfassung.**

## Wo die rohen Zuschriften liegen

**Nicht hier, sondern neben dem Repo** im Ordner
`SCANSuite-Zuschriften/`.
Eine Zuschrift kommt von einem fremden Rechner, und was einmal in
einem öffentlichen Repo steht, steht dort — auch in der Historie. Ein
Ordner im Repo wäre nur eine `.gitignore` weit von einem Unfall
entfernt.

In diesen Ordner wandert erst, was durchgesehen und ergänzt ist.

## Ein beigesteuertes Profil einpflegen

Was aus SCANSuite herauskommt (Reiter *Tasten*, *Profil beisteuern …*),
ist fast schon der fertige Eintrag. Vier Felder fehlen — und es sind
genau die, über die ohnehin ein Mensch entscheiden muss:

| Feld | Was hinein muss |
|---|---|
| `fassung` | `1` — die Fassung des Dateiformats |
| `bestaetigt` | `true` nur, wenn es jemand **am echten Gerät** gemessen hat |
| `hersteller` | Für die Auswahlliste, etwa `"Canon"` |
| `produkte` | Liste der USB-Produktkennungen statt der einzelnen `produkt_id` |

Dazu kann `modell` gesetzt werden, wenn sich die Typenbezeichnung nicht
sauber aus der `bezeichnung` ergibt. Leer heißt: Bezeichnung ohne den
Herstellernamen.

Die Datei heißt wie die `kennung` darin — ein Test prüft das.

## `bestaetigt` ist eine Zusage

Ein Profil mit `bestaetigt: true` erscheint in der Auswahlliste
geprüfter Geräte, und wer es dort findet, verlässt sich darauf.
**Eine Zuschrift allein genügt dafür nicht:** Wer sein Gerät anlernt,
misst seine eigenen Tastencodes — ob die Reihenfolge stimmt und der
Testscan lief, steht in der Zuschrift, nicht in der Datei.

Im Zweifel `false`. Das Profil greift trotzdem automatisch über die
USB-Kennung; es taucht nur nicht in der Liste auf.

## Die Reihenfolge der Tasten

`tasten` steht **in der Reihenfolge, in der die Tasten am Gerät
sitzen — von links nach rechts.** Das ist keine Nebensache: Die
Oberfläche nummeriert danach durch, und wer fünf gleich aussehende
Knöpfe vor sich hat, findet den gemeinten nur über seine Lage.

## Wenn etwas nicht stimmt

Eine unlesbare Datei übergeht SCANSuite und läuft weiter — ein Profil
ist eine Bequemlichkeit, keine Voraussetzung. Ohne passendes greift
`generisch`, und die Tasten lassen sich anlernen. Was übergangen
wurde, steht im Protokoll.
