"""Auf einen Tastendruck warten — über SANE statt über USB.

**Der Weg für Geräte, die ihre Tasten nicht von selbst melden.**
SCANSuite lauscht sonst am USB-Interrupt-Endpunkt; das tragen nur
Treiber, die das Gerät entsprechend bedienen — belegt ist es für
`pixma`. Drei Anwender mit `genesys`- und Epson-Geräten haben am
04.12.2026 gemeldet, dass dort nie etwas ankommt.

Manche Treiber bieten aber etwas anderes an: eine Option, die den
**Scan selbst** warten lässt, bis jemand am Gerät drückt. Bei `pixma`
heißt sie `button-controlled`, bei `epson2` `wait-for-button`. Das
Warten ist dann Teil des Scans und nicht sein Vorspiel.

**Was dieser Weg kann und was nicht:**

*Er unterscheidet keine Tasten.* Welche gedrückt wurde, erfährt man
nicht — nur **dass** gedrückt wurde. Für einen Scanner mit vier
Tasten bleibt eine einzige Funktion übrig, und der Anwender muss
wissen, welche Taste sein Treiber überhaupt beachtet.

*Er hält das Gerät fest.* Solange gewartet wird, läuft ein Scan —
kein anderes Programm kommt an den Scanner. Beim Lauschen am
Interrupt gibt SCANSuite das Interface zwischendurch frei.

Trotzdem ist er für die betroffenen Geräte **der einzige Weg**, und
eine Taste, die etwas auslöst, ist mehr als vier, die nichts tun.

**Am 05.12.2026 an der CanoScan LiDE 400 belegt**, in drei Schritten:
Die Option ließ sich setzen, der Scan blieb 90 Sekunden stehen statt
loszulaufen, und ein Tastendruck löste ihn aus. Welche Taste wirkt,
sagt der Treiber nicht — bei diesem Gerät war es **PDF**. Die
pixma-Dokumentation nennt »COLOR«, und diese Taste gibt es an der
LiDE 400 gar nicht.
"""

import logging

logger = logging.getLogger(__name__)

#: Die Optionen, mit denen Treiber das Warten anbieten.
#:
#: In der Reihenfolge, in der sie versucht werden. `pixma` nennt sie
#: anders als `epson2`, und beide heißen nicht so, wie die
#: SANE-Spezifikation es vorschreiben würde — **es gibt dort keine
#: Vorschrift.** Für Tasten kennt SANE überhaupt keinen Standard;
#: jedes Backend erfindet seinen eigenen Namen.
WARTEOPTIONEN = (
    "button-controlled",
    "wait-for-button",
)

#: Wie die Option heißt, mit der ein Treiber den Tastenstand nachlädt.
#:
#: Noch nicht benutzt — das wäre der Weg, einzelne Tasten zu
#: unterscheiden. Hier steht er, damit beim nächsten Mal niemand
#: wieder suchen muss.
TASTENSTAND_NACHLADEN = "button-update"


def warteoption(geraet):
    """Welche Warteoption dieses Gerät anbietet, oder None.

    `geraet` ist ein offenes `sane.Geraet`. Geprüft wird nicht nur,
    ob die Option **existiert**, sondern ob sie sich auch **setzen**
    lässt: Eine inaktive Option ist dasselbe wie keine, und ein
    Treiber darf sie je nach Quelle oder Modus abschalten.
    """
    try:
        vorhanden = geraet.optionen()
    except Exception:
        logger.info("Optionen nicht lesbar", exc_info=True)
        return None

    for name in WARTEOPTIONEN:
        option = vorhanden.get(name)
        if option is not None and option.setzbar:
            return name
    return None


def kann_warten(geraet):
    """Kurz: Lässt sich dieses Gerät auf einen Tastendruck einstellen?"""
    return warteoption(geraet) is not None


def einschalten(geraet):
    """Das Warten einschalten. Gibt den Namen der Option zurück.

    `None`, wenn das Gerät keine anbietet — dann scannt es sofort,
    und der Aufrufer muss das wissen. **Stillschweigend sofort zu
    scannen wäre das Schlimmste**: Wer auf einen Tastendruck wartet,
    hätte auf einmal ein Blatt eingezogen, ohne etwas getan zu haben.
    """
    name = warteoption(geraet)
    if name is None:
        return None
    try:
        geraet.setze(name, True)
    except Exception:
        logger.info("Option %r ließ sich nicht setzen", name,
                    exc_info=True)
        return None
    logger.info("Warten auf Tastendruck über die SANE-Option %r", name)
    return name


def ausschalten(geraet, name):
    """Das Warten wieder abschalten.

    **Sonst wartet auch der nächste Scan.** Wer im Fenster auf
    »Testscan« klickt, will nicht erst zum Gerät laufen müssen — und
    wüsste auch nicht, warum nichts passiert.
    """
    if not name:
        return
    try:
        geraet.setze(name, False)
    except Exception:
        logger.info("Option %r ließ sich nicht zurücksetzen", name,
                    exc_info=True)


def abbrechen(geraet):
    """Einen wartenden Scan beenden und das Gerät freigeben.

    **Ohne das bleibt es blockiert.** Am 05.12.2026 beim Erproben
    gesehen: Ein Wartescan, dessen Aufrufer vorher starb, hinterließ
    das Gerät so, dass der nächste Versuch sofort mit »Error during
    device I/O« endete — nach null Sekunden, ohne dass eine Taste im
    Spiel war.

    Das trifft diesen Weg härter als das Lauschen am
    Interrupt-Endpunkt: Dort wird in Sekundenabständen gelesen und
    zwischendurch freigegeben. Hier läuft ein **Scan**, und der hält
    das Gerät, bis er fertig oder abgebrochen ist.
    """
    try:
        geraet._s.lib.sane_cancel(geraet._handle)
    except Exception:
        logger.info("sane_cancel scheiterte", exc_info=True)
