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

#: **Alle Tasten einzeln** — über SANE-Sensoroptionen.
#:
#: Derselbe Nutzen wie `EINZELNE_TASTEN`, aber über SANE statt über
#: USB: Der Treiber führt je Taste eine Option mit der Fahne
#: `CAP_HARD_SELECT`, und SCANSuite fragt sie zyklisch ab.
#:
#: Für `genesys`-Geräte der einzige Weg zu allen Tasten — am
#: 05.12.2026 an einer CanoScan LiDE 35 belegt, dass die vier
#: Optionen da und richtig gekennzeichnet sind (`scan`, `file`,
#: `email`, `copy`).
#:
#: **Der Preis:** Das Gerät bleibt offen, solange gelauscht wird. Ein
#: anderes Scanprogramm kommt in dieser Zeit nicht daran.
SENSORTASTEN = "sensortasten"

#: **Eine Taste, irgendeine** — über die SANE-Warteoption.
#:
#: Der Scan selbst wartet, bis am Gerät gedrückt wird. Welche Taste
#: es war, erfährt man nicht; und solange gewartet wird, hält
#: SCANSuite den Scanner fest.
#:
#: **Gebaut (`tastenwarten.py`), aber im Dienst nicht eingebaut** —
#: siehe `IM_DIENST`. Für Geräte, die keinen brauchbaren
#: Interrupt-Endpunkt haben, wäre das der einzige Weg, und eine
#: Taste, die etwas auslöst, ist mehr als vier, die nichts tun.
EINE_TASTE = "eine_taste"

#: **Keine Tasten** — aber scannen geht.
#:
#: Auflösung, PDF, Texterkennung, Cloud und die Benennung aus dem
#: Dokument arbeiten unabhängig davon. Nur der Teil, der dem Programm
#: den Namen gibt, bleibt ungenutzt.
OHNE_TASTEN = "ohne_tasten"

#: Welche Betriebsarten der Dienst wirklich bedienen kann.
#:
#: **`EINE_TASTE` fehlt hier, und das ist Absicht.** Am 05.12.2026
#: beim Formulieren einer Nachricht an einen Anwender aufgefallen: Der
#: Weg ist gebaut und am Gerät belegt (`tastenwarten.py`), aber der
#: Dienst kann ihn nicht ausführen. Er fiel in dessen `else`-Zweig und
#: hätte am USB-Interrupt gelauscht — also genau der Fehler, den diese
#: Fassung behebt, nur für eine andere Geräteklasse.
#:
#: Ihn einzubauen ist mehr als eine Verzweigung: Beim Wartescan ist
#: das **Warten Teil des Scans**. Das Bild ist fertig, wenn der
#: Tastendruck kommt, und passt nicht in die Abfolge »warte auf
#: Ereignis, dann scanne«. Dazu fehlt hier ein Gerät zum Erproben.
#:
#: Bis dahin gilt: **lieber »geht nicht« sagen als falsch lauschen.**
#: Ein Gerät, das nur diesen Weg hätte, bekommt `OHNE_TASTEN` und
#: damit die ehrliche Auskunft.
IM_DIENST = frozenset({"einzelne_tasten", "sensortasten", "ohne_tasten"})

#: Was in der Oberfläche steht.
NAMEN = {
    EINZELNE_TASTEN: "Jede Taste einzeln",
    SENSORTASTEN: "Jede Taste einzeln (über den Treiber)",
    EINE_TASTE: "Eine Taste löst einen Scan aus",
    OHNE_TASTEN: "Ohne Tasten — nur scannen",
}

ERKLAERUNGEN = {
    EINZELNE_TASTEN: (
        "Ihr Gerät meldet jeden Tastendruck von selbst. Jede Taste "
        "lässt sich einzeln belegen, und andere Scanprogramme kommen "
        "zwischendurch an den Scanner."),
    SENSORTASTEN: (
        "Der Treiber Ihres Geräts führt jede Taste als eigene "
        "Option. SCANSuite fragt sie regelmäßig ab, deshalb lässt "
        "sich jede Taste einzeln belegen.\n\n"
        "Solange SCANSuite lauscht, ist der Scanner belegt: Ein "
        "anderes Scanprogramm kommt in dieser Zeit nicht daran. Über "
        "den Pause-Schalter in der Leiste geben Sie ihn frei."),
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
    sensortasten = False

    if sane_geraet is not None:
        from . import tastensensor
        sensortasten = tastensensor.kann_sensoren(sane_geraet)

    # **Sensortasten zuerst, und das war am 06.12.2026 ein Fehler
    # weniger.** Bis dahin stand der USB-Endpunkt vorn, begründet
    # damit, dass er das Gerät zwischendurch freigibt.
    #
    # Der Vergleich war schief. `CAP_HARD_SELECT` ist ein **Beleg**:
    # Der Treiber sagt ausdrücklich, dass der Mensch diese Taste
    # auslöst. Ein Interrupt-Endpunkt ist bloß **vorhanden** — und bei
    # `genesys`-Geräten ist er das, ohne je etwas zu melden.
    #
    # Ein Anwender mit einer CanoScan LiDE 35 lief genau hinein: Vier
    # Sensortasten gefunden, trotzdem `einzelne_tasten` gewählt. Der
    # Assistent bot ihm das Anlernen an, das bei seinem Gerät nichts
    # registrieren kann, und der Dienst lauschte ins Leere.
    if sensortasten:
        wege.append(SENSORTASTEN)

    if geraet is not None and geraet.lauschstelle is not None:
        wege.append(EINZELNE_TASTEN)

    if sane_geraet is not None:
        from . import tastenwarten
        # Die Warteoption zuletzt: Sie unterscheidet die Tasten nicht.
        if tastenwarten.kann_warten(sane_geraet):
            wege.append(EINE_TASTE)

    wege.append(OHNE_TASTEN)
    return wege


def moeglich_im_dienst(geraet, sane_geraet=None):
    """Nur die Wege, die der Dienst auch gehen kann.

    **Der Unterschied zu `moeglich` ist eine Frage der Ehrlichkeit.**
    `moeglich` sagt, was ein Gerät hergibt — das gehört in die
    Diagnose, denn es ist für den Anwender eine Auskunft über seine
    Hardware. Der Dienst dagegen darf nur wählen, was er ausführen
    kann; ein Weg, den er nur zur Hälfte kennt, lauscht ins Leere.

    `OHNE_TASTEN` bleibt immer übrig, auch wenn ein Gerät mehr könnte
    als SCANSuite. Dann ist der Anwender nicht schlechter dran als
    vorher, erfährt aber den Grund.
    """
    gefiltert = [w for w in moeglich(geraet, sane_geraet)
                 if w in IM_DIENST]
    return gefiltert or [OHNE_TASTEN]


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
