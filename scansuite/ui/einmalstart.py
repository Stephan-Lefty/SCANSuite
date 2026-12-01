"""SCANSuite darf nur einmal laufen.

**Aus dem Betrieb am 01.12.2026, und es war teuer.** Weil das Fenster
beim Schließen nur ins Tray geht, erzeugte jeder weitere Start eine
neue Instanz. Nach vier Neustarts liefen vier Programme; die erste
hielt seit Stunden das USB-Interface, und die vierte — die, in der
Stephan gerade arbeitete — konnte nicht einmal den eigenen Dienst
freigeben, weil sie gar nichts hielt. Der Testscan scheiterte
daraufhin mit »Invalid argument«, und die Ursache stand nirgends.

Bei einem Programm, das ein Gerät exklusiv belegt, ist die
Mehrfachausführung nicht unschön, sondern ein Fehler: Die
überzähligen Instanzen sind unsichtbar und blockieren.

Gelöst über eine lokale Steckdose (`QLocalServer`). Der zweite Start
meldet sich dort und beendet sich; die erste Instanz holt dafür ihr
Fenster nach vorn — wer ein Programm startet, das schon läuft, will
es sehen und nicht einfach nichts passieren sehen.
"""

import logging

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

logger = logging.getLogger(__name__)

#: Name der Steckdose. Der Benutzername gehört hinein, sonst stolpern
#: zwei Anwender auf demselben Rechner übereinander.
def _steckdosenname():
    import getpass
    try:
        wer = getpass.getuser()
    except Exception:          # pragma: no cover - kein Benutzername
        wer = "unbekannt"
    return "scansuite-%s" % wer


#: Wie lange auf eine Antwort der laufenden Instanz gewartet wird.
WARTEZEIT_MS = 500


class Einmalwache(QObject):
    """Sorgt dafür, dass SCANSuite nur einmal läuft."""

    #: Eine zweite Instanz wollte starten — das Fenster soll nach vorn.
    wieder_gerufen = Signal()

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.server = None
        self.name = _steckdosenname()

    def schon_da(self, zeigen=True):
        """Läuft bereits eine Instanz? Dann wird sie benachrichtigt.

        Gibt True zurück, wenn dieser Start sich beenden soll.

        `zeigen=False` meldet sich nur an, ohne das Fenster der
        laufenden Instanz nach vorn zu holen. **Das ist der
        Unterschied zwischen einem Start von Hand und einem durch
        den Dienst:** Wer SCANSuite selbst aufruft, will es sehen.
        Wer nur den Scanner ansteckt, will kein Fenster, das ihm über
        die Arbeit springt — am 01.12.2026 genau so aufgefallen.
        """
        steckdose = QLocalSocket()
        steckdose.connectToServer(self.name)
        if steckdose.waitForConnected(WARTEZEIT_MS):
            steckdose.write(b"zeigen" if zeigen else b"still")
            steckdose.waitForBytesWritten(WARTEZEIT_MS)
            steckdose.disconnectFromServer()
            logger.info("SCANSuite läuft bereits%s",
                        " — das vorhandene Fenster wird nach vorn geholt"
                        if zeigen else "")
            return True

        # **Eine verwaiste Steckdose aufräumen.** Stürzt SCANSuite ab,
        # bleibt die Datei liegen; ohne dies ließe sich das Programm
        # danach nie wieder starten.
        QLocalServer.removeServer(self.name)
        return False

    def bewachen(self):
        """Die Steckdose aufmachen, damit spätere Starts uns finden."""
        self.server = QLocalServer(self)
        if not self.server.listen(self.name):
            # Kein Grund, den Start abzubrechen: Ohne Wache läuft
            # SCANSuite genauso, es merkt nur nichts von einem zweiten
            # Start.
            logger.warning("Die Einmalwache ließ sich nicht aufstellen: "
                           "%s", self.server.errorString())
            self.server = None
            return False
        self.server.newConnection.connect(self._jemand_klopft)
        return True

    def _jemand_klopft(self):
        verbindung = self.server.nextPendingConnection()
        if verbindung is None:
            return
        # Kurz auf die Nachricht warten: »zeigen« oder »still«.
        gewuenscht = b""
        if verbindung.waitForReadyRead(WARTEZEIT_MS):
            gewuenscht = bytes(verbindung.readAll())
        verbindung.disconnectFromServer()
        if gewuenscht != b"still":
            self.wieder_gerufen.emit()

    def schliessen(self):
        if self.server is not None:
            self.server.close()
            QLocalServer.removeServer(self.name)
            self.server = None
