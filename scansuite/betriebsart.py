"""Wie SCANSuite an die Tasten eines Geräts kommt — oder eben nicht.

**Der Umbau vom einen Weg zur Auswahl.** Bis zum 05.12.2026 las
SCANSuite die Tasten auf genau eine Art: am USB-Interrupt-Endpunkt.
Das war an einem Gerät gemessen und als allgemein ausgegeben; drei
von vier Anwendern standen daraufhin vor einem Programm, das auf
Tastendrücke wartete, die nie ankommen.

Jetzt wird erst gefragt, was das Gerät kann, und danach entschieden.

**Drei Betriebsarten, und die dritte ist auch eine.** Ein Gerät, das
seine Tasten nicht hergibt, soll das sagen dürfen — und trotzdem
scannen können. Alles außer der Tastenerkennung arbeitet unabhängig
davon.

Ein vierter Weg wurde geprüft und verworfen: Die SANE-Optionen
`button-1` und `button-2` abzufragen. Im `pixma`-Backend werden die
Fahnen in `update_button_state()` mit ihrem alten Wert vorbelegt;
nach dem Öffnen sind genau zwei Ereignisse empfangbar, danach ist die
Abfrage tot. Genau deshalb entstand SCANSuite überhaupt mit einem
eigenen USB-Weg. Am 05.12.2026 noch einmal am Gerät gemessen: zehn
Abfragen, zehnmal Null.
"""

import logging

logger = logging.getLogger(__name__)

#: **Alle Tasten einzeln** — am USB-Interrupt-Endpunkt.
#:
#: Das Gerät meldet von sich aus, welche Taste gedrückt wurde.
#: SCANSuite gibt das Interface zwischen den Abfragen frei, sodass
#: andere Scanprogramme den Scanner bekommen können.
#:
#: Belegt an der CanoScan LiDE 400 (Treiber `pixma`).
EINZELNE_TASTEN = "einzelne_tasten"

#: **Eine Taste, irgendeine** — über die SANE-Warteoption.
#:
#: Der Scan selbst wartet, bis am Gerät gedrückt wird. Welche Taste
#: es war, erfährt man nicht; und solange gewartet wird, hält
#: SCANSuite den Scanner fest.
#:
#: Für Geräte, die keinen brauchbaren Interrupt-Endpunkt haben, ist
#: das der einzige Weg — und eine Taste, die etwas auslöst, ist mehr
#: als vier, die nichts tun.
EINE_TASTE = "eine_taste"

#: **Keine Tasten** — aber scannen geht.
#:
#: Auflösung, PDF, Texterkennung, Cloud und die Benennung aus dem
#: Dokument arbeiten unabhängig davon. Nur der Teil, der dem Programm
#: den Namen gibt, bleibt ungenutzt.
OHNE_TASTEN = "ohne_tasten"

#: Was in der Oberfläche steht.
NAMEN = {
    EINZELNE_TASTEN: "Jede Taste einzeln",
    EINE_TASTE: "Eine Taste löst einen Scan aus",
    OHNE_TASTEN: "Ohne Tasten — nur scannen",
}

ERKLAERUNGEN = {
    EINZELNE_TASTEN: (
        "Ihr Gerät meldet jeden Tastendruck von selbst. Jede Taste "
        "lässt sich einzeln belegen, und andere Scanprogramme kommen "
        "zwischendurch an den Scanner."),
    EINE_TASTE: (
        "Ihr Gerät meldet keine einzelnen Tasten, aber der Scan kann "
        "warten, bis Sie am Gerät drücken. Welche Taste es war, "
        "erfährt SCANSuite nicht — es gibt deshalb nur eine "
        "Funktion.\n\n"
        "Solange gewartet wird, ist der Scanner belegt: Ein anderes "
        "Scanprogramm kommt in dieser Zeit nicht daran."),
    OHNE_TASTEN: (
        "Ihr Gerät gibt seine Tasten nicht her — weder von selbst "
        "noch über den Treiber. Scannen geht trotzdem, mit allem "
        "drum herum: Auflösung, PDF, Texterkennung, Cloud und die "
        "Benennung aus dem Dokument."),
}


def moeglich(geraet, sane_geraet=None):
    """Welche Betriebsarten dieses Gerät hergibt, beste zuerst.

    `geraet` ist ein `tasten.usb.GefundenesGeraet`, `sane_geraet` ein
    **offenes** `scannen.sane.Geraet` — oder `None`, wenn sich keines
    öffnen ließ.

    **`OHNE_TASTEN` steht immer dabei**, und zwar zuletzt. Es ist
    keine Fehlermeldung, sondern eine Betriebsart: Wer seine Tasten
    nicht nutzen kann, soll trotzdem scannen.
    """
    wege = []

    if geraet is not None and geraet.lauschstelle is not None:
        wege.append(EINZELNE_TASTEN)

    if sane_geraet is not None:
        from . import tastenwarten
        if tastenwarten.kann_warten(sane_geraet):
            wege.append(EINE_TASTE)

    wege.append(OHNE_TASTEN)
    return wege


def vorschlag(geraet, sane_geraet=None):
    """Welche Betriebsart SCANSuite von sich aus nehmen würde.

    Die beste verfügbare. **Vorgeschlagen, nicht erzwungen** — die
    Oberfläche zeigt sie, und der Anwender darf eine andere wählen.
    Es gibt Gründe für die schlechtere: Wer den Scanner mit einem
    anderen Programm teilt, will vielleicht nicht, dass SCANSuite
    ihn beim Warten festhält.
    """
    return moeglich(geraet, sane_geraet)[0]


def erklaerung(art):
    """Was diese Betriebsart für den Anwender bedeutet."""
    return ERKLAERUNGEN.get(art, "")


def name(art):
    return NAMEN.get(art, art)
