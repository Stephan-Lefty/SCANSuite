"""Auf Sensortasten lauschen — zyklisch fragen statt warten.

**Der zweite Lauscher, und er arbeitet anders als der erste.** Am
USB-Interrupt-Endpunkt *meldet* das Gerät von selbst; SCANSuite legt
sich hin und wird geweckt. Über SANE-Optionen gibt es das nicht: Dort
muss gefragt werden, wieder und wieder, und zwischen zwei Fragen ist
SCANSuite blind.

Daraus folgt der Takt. Zu langsam gefragt, und ein kurzer Tastendruck
geht verloren; zu schnell, und das Gerät wird mit Abfragen beschäftigt,
die niemandem nützen.

**Der Takt war zu langsam, und die erste Messung hat mich getäuscht.**
Am 05.12.2026 meldete ein Anwender 25 erkannte Drücke und ich wertete
das als Bestätigung — ohne zu wissen, wie oft er gedrückt hatte. Am
06.12.2026 zählte er mit: **70 Versuche, 40 erkannt.** 43 Prozent
gingen verloren, bei einem Druck etwa alle halbe Sekunde.

Der Grund liegt darin, dass `genesys` den Tastenstand **beim Auslesen
zurücksetzt**. Ein Druck, der zwischen zwei Abfragen beginnt und endet,
hinterlässt damit keine Spur. Bei 0,3 Sekunden Takt ist dieses Fenster
so groß wie ein normaler Tastendruck.

Dasselbe Zurücksetzen sorgt dafür, dass eine gehaltene Taste kein
Dauerfeuer erzeugt. Die Flankenerkennung in
`tastensensor.gedrueckt()` deckt trotzdem auch den anderen Fall ab —
es gibt keinen Grund anzunehmen, dass alle Treiber es so machen.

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
#: **Von 0,3 auf 0,1 gesenkt** (06.12.2026). An einer CanoScan LiDE 35
#: gemessen: Mit 0,3 Sekunden gingen bei einem Druck alle halbe
#: Sekunde **43 Prozent verloren** — 70 Versuche, 40 erkannt.
#:
#: Der Treiber setzt den Tastenstand beim Auslesen zurück. Ein Druck
#: muss also in dem Augenblick anliegen, in dem gefragt wird; wer
#: zwischen zwei Abfragen drückt und loslässt, hinterlässt keine Spur.
#: Das Fenster darf deshalb nicht so groß sein wie ein Tastendruck.
#:
#: Zehn Abfragen je Sekunde sind für SANE keine nennenswerte Last —
#: gelesen wird eine Handvoll Fahnen, kein Bild. Dass der Scanner
#: dabei belegt bleibt, ändert sich nicht: Das tut er bei jedem Takt.
#:
#: Wer dennoch Tastendrücke verliert, soll den Wert finden können —
#: deshalb steht er hier oben und nicht im Code versteckt.
TAKT_S = 0.1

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
