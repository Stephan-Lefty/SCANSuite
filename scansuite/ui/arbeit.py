"""Der Dienst in einem eigenen Faden.

**Die Regel, die hier alles bestimmt: kein Lambda an einem Signal aus
diesem Faden.** Qt kann einem Lambda keinen Faden zuordnen und ruft es
deshalb sofort auf — im Arbeitsfaden. Wer darin ein Widget anfasst oder
einen Dialog öffnet, bekommt ein Fenster, das sich noch verschieben
lässt, innen aber tot ist. In MailBurg hat genau das einen Abend
gekostet; dort steht seitdem ein Test, der Lambdas an diesen Signalen
verbietet.

Angeschlossen wird deshalb ausschließlich an **Methoden** des
Empfängers. Dann kennt Qt dessen Faden und stellt den Aufruf zu.
"""

import logging

from PySide6.QtCore import QThread, Signal

from ..dienst import Dienst

logger = logging.getLogger(__name__)


def sofort_weiter(dann=None):
    """Steht für »es gibt keinen Dienst, der anzuhalten wäre«.

    Die Vorgabe für `dienst_anhalten` in Fenster und Assistent. Der
    Rückruf wird gleich ausgeführt: Ohne laufenden Dienst ist der
    Scanner frei, und ein Testscan kann sofort beginnen.

    **Sie nimmt ein Argument, und das ist der Punkt.** Vorher stand
    an beiden Stellen ein `lambda: None`. Nach dem Umbau auf den
    Rückruf (05.12.2026) hätte das mit `TypeError` abgebrochen — und
    zwar nur dort, wo der Assistent ohne laufende Anwendung benutzt
    wird: im Test und beim ersten Start ohne Dienst.

    Sie liegt hier und nicht in `fenster.py`, weil `assistent.py`
    aus `fenster.py` importiert; der Gegenweg wäre ein Zirkelimport.
    """
    if dann is not None:
        dann()


class DienstFaden(QThread):
    """Lässt den Dienst laufen, ohne die Oberfläche anzuhalten."""

    #: Text und ob es eine gute Nachricht ist.
    gemeldet = Signal(str, bool)

    #: Der Dienst hat sich beendet — abgezogenes Gerät, Fehler, Abbruch.
    beendet = Signal()

    def __init__(self, scanner, einstellungen, frage_senden=None,
                 eltern=None):
        super().__init__(eltern)
        self.scanner = scanner
        self.einstellungen = einstellungen
        self.frage_senden = frage_senden
        """Eine Funktion, die »Mail oder Cloud?« klärt. Sie wird *aus
        diesem Faden* gerufen und sorgt selbst dafür, dass ihr Dialog
        im Hauptfaden entsteht — siehe `sendefrage.py`."""
        self._soll_enden = False
        self.letzte_meldung = ""

    # Der Dienst erwartet ein Objekt mit is_set() - das sind wir selbst.
    def is_set(self):
        return self._soll_enden or self.isInterruptionRequested()

    def anhalten(self):
        """Den Dienst bitten, sich zu beenden.

        Er merkt es erst nach der laufenden Leseoperation, also
        spätestens nach einer Sekunde — oder nach einem laufenden Scan.
        """
        self._soll_enden = True
        self.requestInterruption()

    def _melde(self, text, gut=True):
        self.letzte_meldung = text
        self.gemeldet.emit(text, gut)

    def run(self):
        self._soll_enden = False
        try:
            Dienst(self.scanner, self.einstellungen,
                   melde=self._melde,
                   frage_senden=self.frage_senden).laufe(self)
        except Exception as fehler:
            logger.exception("Der Dienst ist abgestürzt")
            self._melde("Der Dienst ist abgestürzt: %s" % fehler, False)
        finally:
            self.beendet.emit()


class Tastenfaenger(QThread):
    """Wartet auf einen einzelnen Tastendruck — für das Anlernen.

    Sammelt alle Pakete, die während des Drucks kommen. Manche Geräte
    schicken mehrere; erst daran lässt sich erkennen, welche Stelle ein
    Zähler ist und welche der Tastencode.
    """

    #: Ein Paket kam an (Rohbytes).
    paket = Signal(bytes)

    #: Fertig: Liste der Pakete, oder leer bei Zeitablauf.
    fertig = Signal(list)

    #: Etwas ging schief.
    gescheitert = Signal(str)

    def __init__(self, scanner, lauschstelle, eltern=None):
        super().__init__(eltern)
        self.scanner = scanner
        self.lauschstelle = lauschstelle
        self._soll_enden = False
        self.pakete = []

    def abbrechen(self):
        self._soll_enden = True
        self.requestInterruption()

    def run(self):
        from ..tasten.usb import UsbFehler, UsbKontext

        self._soll_enden = False
        self.pakete = []
        try:
            with UsbKontext() as kontext:
                with kontext.oeffne(self.scanner.geraet.hersteller_id,
                                    self.scanner.geraet.produkt_id) as geraet:
                    geraet.belege(self.lauschstelle.schnittstelle)
                    self._sammeln(geraet)
        except UsbFehler as fehler:
            self.gescheitert.emit(str(fehler))
            return
        except Exception as fehler:        # pragma: no cover
            logger.exception("Tastenfänger abgestürzt")
            self.gescheitert.emit(str(fehler))
            return
        self.fertig.emit(self.pakete)

    def _sammeln(self, geraet):
        """Lesen, bis etwas kam und danach kurz Ruhe war.

        Nach dem ersten Paket wird noch einen Moment weitergelesen:
        Wer sofort aufhört, bekommt bei einem Gerät, das drei Pakete je
        Druck schickt, nur das erste — und hielte dann einen Zähler für
        den Tastencode.
        """
        import time

        ruhe_bis = None
        while not self._soll_enden and not self.isInterruptionRequested():
            rohdaten = geraet.lies_interrupt(
                self.lauschstelle.endpunkt,
                laenge=max(self.lauschstelle.paketgroesse, 8),
                zeitlimit_ms=300)

            if rohdaten:
                self.pakete.append(rohdaten)
                self.paket.emit(rohdaten)
                ruhe_bis = time.monotonic() + 0.8
            elif ruhe_bis is not None and time.monotonic() >= ruhe_bis:
                return


class Scanfaden(QThread):
    """Einen einzelnen Scan machen, ohne die Oberfläche anzuhalten."""

    fertig = Signal(object)        # PIL-Bild
    gescheitert = Signal(str)

    def __init__(self, scanner, einstellungen, eltern=None):
        super().__init__(eltern)
        self.scanner = scanner
        self.einstellungen = einstellungen

    def run(self):
        from ..ausfuehrung import AktionGescheitert
        from ..dienst import Dienst
        from ..scannen import sane as sane_modul

        try:
            dienst = Dienst(self.scanner, self.einstellungen)
            with sane_modul.SaneSitzung() as sitzung:
                sitzung.geraete()
                bild = dienst._scanne_eine_seite(sitzung)
        except (AktionGescheitert, sane_modul.SaneFehler) as fehler:
            self.gescheitert.emit(str(fehler))
            return
        except Exception as fehler:        # pragma: no cover
            logger.exception("Testscan abgestürzt")
            self.gescheitert.emit(str(fehler))
            return
        self.fertig.emit(bild)
