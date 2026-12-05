"""Auf Sensortasten lauschen — zyklisch fragen statt warten.

**Der zweite Lauscher, und er arbeitet anders als der erste.** Am
USB-Interrupt-Endpunkt *meldet* das Gerät von selbst; SCANSuite legt
sich hin und wird geweckt. Über SANE-Optionen gibt es das nicht: Dort
muss gefragt werden, wieder und wieder, und zwischen zwei Fragen ist
SCANSuite blind.

Daraus folgt der Takt. Zu langsam gefragt, und ein kurzer Tastendruck
geht verloren; zu schnell, und das Gerät wird mit Abfragen beschäftigt,
die niemandem nützen.

**`TAKT_S` ist am 05.12.2026 an einer CanoScan LiDE 35 bestätigt
worden**: 25 Tastendrücke in 60 Sekunden, alle erkannt — darunter zwei
im Abstand von 0,6 Sekunden. Gemessen hat das ein Anwender aus dem
Forum; hier steht kein `genesys`-Gerät.

Dabei zeigte sich auch, dass `genesys` den Tastenstand beim Auslesen
zurücksetzt. Eine gehaltene Taste erzeugt deshalb kein Dauerfeuer —
die Flankenerkennung in `tastensensor.gedrueckt()` deckt den anderen
Fall ab, für Treiber, die das nicht tun.

**Warum trotzdem ein eigenes Modul.** Man könnte dies in den
bestehenden `Tastenlauscher` hineinbauen. Dagegen spricht, dass der
Unterschied nicht im Detail liegt, sondern im Wesen: anderes Protokoll,
andere Fehlerfälle, andere Sperre auf dem Gerät. Zwei ehrliche Module
sind leichter zu verstehen als eines mit zwei Gesichtern.
"""

import logging
import time

from . import tastensensor

logger = logging.getLogger(__name__)

#: Wie oft nachgefragt wird, in Sekunden.
#:
#: **An einer CanoScan LiDE 35 bestätigt** (05.12.2026): 25 Drücke in
#: 60 Sekunden, alle erkannt, der engste Abstand 0,6 Sekunden. Drei
#: Zehntel ist kurz genug, dass ein normaler Tastendruck nicht
#: durchfällt, und lang genug, dass die Abfrage nicht zur Dauerlast
#: wird.
#:
#: Wer dennoch Tastendrücke verliert, soll den Wert finden können —
#: deshalb steht er hier oben und nicht im Code versteckt.
TAKT_S = 0.3

#: Wie lange höchstens gelauscht wird, bevor neu begonnen wird.
#:
#: **Damit das Gerät regelmäßig freikommt.** Solange gelauscht wird,
#: ist die SANE-Verbindung offen und kein anderes Scanprogramm kommt
#: an das Gerät. Nach dieser Zeit gibt der Lauscher zurück, der Dienst
#: schließt und öffnet neu — in der Lücke kann ein anderes Programm
#: zugreifen.
RUNDE_S = 20.0


class Sensorereignis:
    """Ein Tastendruck, der über eine SANE-Option kam.

    Trägt dieselben Felder wie ein Ereignis vom USB-Endpunkt
    (`code`, `name`), damit der Dienst nicht unterscheiden muss.
    **Nur ist `code` hier ein Name und keine Zahl** — siehe
    `einstellungen.schluessel_fuer`.
    """

    __slots__ = ("code", "name", "wert")

    def __init__(self, code, name, wert=None):
        self.code = code
        self.name = name
        self.wert = wert

    @property
    def codetext(self):
        """Wie der Dienst diese Taste ins Protokoll schreibt.

        Hier ist der Code schon ein Name; die Eigenschaft gibt es
        trotzdem, damit der Dienst nicht zwischen den beiden
        Ereignisarten unterscheiden muss.
        """
        return self.code

    def __repr__(self):
        return "<Sensorereignis %s (%s)>" % (self.code, self.name)

    def __eq__(self, andere):
        return (isinstance(andere, Sensorereignis)
                and andere.code == self.code)

    def __hash__(self):
        return hash(self.code)


class Sensorlauscher:
    """Fragt die Sensortasten eines offenen SANE-Geräts ab."""

    def __init__(self, geraet, takt_s=None, runde_s=None):
        """**`None` und nicht `TAKT_S` als Vorgabe.**

        Ein Standardwert im Kopf der Funktion wird beim *Definieren*
        der Klasse gebunden, nicht beim Aufruf. `takt_s=TAKT_S` hätte
        die beiden Werte für immer festgeschrieben: unveränderbar zur
        Laufzeit und unprüfbar im Test.

        Am 05.12.2026 gleich hineingelaufen — der erste Testlauf hing,
        weil er die 20-Sekunden-Runde nicht herunterdrehen konnte.
        """
        self.geraet = geraet
        self.takt_s = TAKT_S if takt_s is None else takt_s
        self.runde_s = RUNDE_S if runde_s is None else runde_s
        self.tasten = tastensensor.tasten(geraet)

    def lausche(self, melde, abbruch=None):
        """Bis ein Tastendruck kommt, abgebrochen wird oder die Runde endet.

        Ruft `melde(ereignis)` bei jedem erkannten Druck. Gibt die
        Zahl der gemeldeten Ereignisse zurück.
        """
        if not self.tasten:
            logger.info("Dieses Gerät hat keine Sensortasten")
            return 0

        # **Der Anfangszustand wird gelesen und verworfen.** Sonst
        # bekäme ein Anwender, der SCANSuite startet, während eine
        # Taste klemmt oder ihr Stand noch vom letzten Mal anliegt,
        # sofort einen Scan, den er nicht ausgelöst hat.
        vorher = tastensensor.stand(self.geraet, self.tasten)
        if vorher:
            logger.debug("Anfangszustand: %s", vorher)

        gemeldet = 0
        beginn = time.monotonic()
        while time.monotonic() - beginn < self.runde_s:
            if abbruch is not None and abbruch.is_set():
                break
            time.sleep(self.takt_s)

            jetzt = tastensensor.stand(self.geraet, self.tasten)
            if not jetzt:
                # Keine einzige Taste lesbar — das Gerät ist weg oder
                # hat die Verbindung verloren. Weiterzufragen hätte
                # keinen Zweck.
                logger.info("Keine Taste mehr lesbar, Runde beendet")
                break

            for name in tastensensor.gedrueckt(vorher, jetzt):
                option = self.tasten.get(name)
                beschriftung = (tastensensor.beschriftung(option)
                                if option is not None else name)
                logger.info("Sensortaste %s (%s)", name, beschriftung)
                melde(Sensorereignis(name, beschriftung, jetzt.get(name)))
                gemeldet += 1

            vorher = jetzt
            if gemeldet and abbruch is not None and abbruch.is_set():
                # Der Dienst beendet das Lauschen über den Abbruch,
                # sobald er ein Ereignis hat — er muss das Gerät
                # freigeben, bevor er scannen kann.
                break

        return gemeldet
