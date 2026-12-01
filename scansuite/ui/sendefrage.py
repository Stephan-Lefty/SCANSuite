"""Die Frage »Mailprogramm oder Cloud?« aus dem Dienstfaden stellen.

**Das Problem:** Der Tastendruck wird im Dienstfaden verarbeitet, ein
Dialog darf aber nur im Hauptfaden entstehen. Wer im Arbeitsfaden ein
Fenster baut, bekommt eines, das sich noch verschieben lässt, innen
aber tot ist — in MailBurg hat genau das einen Abend gekostet.

**Die Lösung ist ein Zettel und ein Signal.** Der Dienstfaden legt
einen Zettel hin und wartet an einem `threading.Event`. Das Signal
stellt Qt in den Faden zu, in dem dieses Objekt entstanden ist — und
das ist der Hauptfaden. Dort erscheint der Dialog, die Antwort landet
auf dem Zettel, das Event wird gesetzt, der Dienstfaden läuft weiter.

Wird `frage()` aus dem Hauptfaden selbst gerufen, verbindet Qt direkt:
Der Dialog läuft dann sofort ab, und das Warten ist schon vorbei, wenn
es beginnt. Beide Wege funktionieren, ohne dass der Aufrufer wissen
muss, in welchem Faden er sitzt.

**Ohne Wartezeit wäre SCANSuite erpressbar.** Solange die Frage offen
steht, steckt der Dienstfaden darin und hört keine Taste mehr. Wer den
Scanner drückt und dann weggeht, hätte das Programm damit lahmgelegt.
Nach Ablauf der Zeit wird deshalb abgelegt — die sichere Antwort, denn
die Datei liegt zu diesem Zeitpunkt längst im Zielordner.
"""

import logging
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QPushButton, QVBoxLayout,
)

from .. import cloud as cloud_modul
from ..ausfuehrung import IN_DIE_CLOUD, NUR_ABLEGEN, PER_MAIL
from ..texterkennung import finde
from .fliesstext import Fliesstext

logger = logging.getLogger(__name__)

#: Wie lange die Frage offen steht. Lang genug, um vom Scanner zum
#: Rechner zu gehen; kurz genug, dass ein vergessener Dialog den Dienst
#: nicht den Abend über taub macht.
WARTEZEIT_S = 120


class _Zettel:
    """Was zwischen den Fäden hin- und hergeht."""

    def __init__(self, datei):
        self.datei = datei
        self.antwort = None
        self.fertig = threading.Event()


class Sendedialog(QDialog):
    """Drei Knöpfe: Mail, Cloud, nur ablegen.

    Was nicht geht, wird nicht angeboten. Ein Knopf, der zu einer
    Fehlermeldung führt, ist schlechter als keiner — und warum er
    fehlt, steht darunter.
    """

    def __init__(self, dateiname, einstellungen, eltern=None,
                 wartezeit_s=WARTEZEIT_S):
        super().__init__(eltern)
        self.setWindowTitle("Wohin damit?")
        self.antwort = None

        aufbau = QVBoxLayout(self)
        aufbau.addWidget(Fliesstext(
            "<b>%s</b> ist gescannt und liegt im Zielordner." % dateiname))

        self.mail_moeglich = finde("thunderbird") is not None
        self.cloud_moeglich = bool(einstellungen.cloud_art) and \
            cloud_modul.bereit(einstellungen.cloud_art,
                               einstellungen.cloud_ziel)

        hinweise = []
        if not self.mail_moeglich:
            hinweise.append("Thunderbird ist nicht installiert.")
        if not self.cloud_moeglich:
            hinweise.append(self._warum_keine_cloud(einstellungen))
        if hinweise:
            aufbau.addWidget(Fliesstext(" ".join(hinweise)))

        self.knoepfe = QDialogButtonBox()
        self.mail = self.knoepfe.addButton("An Thunderbird",
                                           QDialogButtonBox.AcceptRole)
        self.mail.setEnabled(self.mail_moeglich)
        self.wolke = self.knoepfe.addButton("In die Cloud",
                                            QDialogButtonBox.AcceptRole)
        self.wolke.setEnabled(self.cloud_moeglich)
        self.ablegen = self.knoepfe.addButton("Nur ablegen",
                                              QDialogButtonBox.RejectRole)

        # Vorbelegt ist der Weg, der ohne Netz auskommt. Wer blind die
        # Eingabetaste drückt, verschickt so nichts versehentlich.
        self.ablegen.setDefault(True)

        self.knoepfe.clicked.connect(self._gewaehlt)
        aufbau.addWidget(self.knoepfe)

        self.uhr = QLabel()
        self.uhr.setAlignment(Qt.AlignRight)
        aufbau.addWidget(self.uhr)

        self._rest = int(wartezeit_s)
        self._ticken()
        self._takt = QTimer(self)
        self._takt.timeout.connect(self._ticken)
        self._takt.start(1000)

    @staticmethod
    def _warum_keine_cloud(einstellungen):
        """Den Grund nennen, nicht nur das Ergebnis.

        »Gerade nicht benutzbar« schickt jemanden auf die Suche nach
        einem Netzwerkfehler, obwohl schlicht ein Paket fehlt.
        """
        if not einstellungen.cloud_art:
            return ("Es ist keine Cloud eingerichtet — das geht in den "
                    "Einstellungen unter »Cloud«.")
        if einstellungen.cloud_art == cloud_modul.WEBDAV:
            if not cloud_modul.schluesselbund_da():
                return ("Für den Cloud-Zugang fehlt die Anbindung an den "
                        "Schlüsselbund Ihres Schreibtischs. Sie lässt "
                        "sich in den Einstellungen unter »Cloud« "
                        "nachrüsten.")
            return ("Im Schlüsselbund liegt kein Passwort für diesen "
                    "Zugang. Es gehört in den Einstellungen unter "
                    "»Cloud« neu eingetragen.")
        if einstellungen.cloud_art == cloud_modul.ORDNER:
            return ("Den eingestellten Ordner gibt es nicht (mehr): %s"
                    % (einstellungen.cloud_ordner or "—"))
        if einstellungen.cloud_art == cloud_modul.RCLONE:
            return ("Das rclone-Ziel ist nicht benutzbar — entweder fehlt "
                    "rclone selbst oder das Ziel ist unvollständig.")
        return "Die eingerichtete Cloud ist gerade nicht benutzbar."

    def _ticken(self):
        """Den Rest der Wartezeit anzeigen.

        Ein Dialog, der nach zwei Minuten von selbst verschwindet, sieht
        ohne diese Zeile nach einem Absturz aus.
        """
        if self._rest <= 0:
            self.uhr.setText("")
            return
        self.uhr.setText("Ohne Antwort wird in %d s nur abgelegt."
                         % self._rest)
        self._rest -= 1

    def _gewaehlt(self, knopf):
        if knopf is self.mail:
            self.antwort = PER_MAIL
        elif knopf is self.wolke:
            self.antwort = IN_DIE_CLOUD
        else:
            self.antwort = NUR_ABLEGEN
        self.accept()

    def reject(self):
        """Auch das Wegklicken ist eine Antwort: ablegen."""
        if self.antwort is None:
            self.antwort = NUR_ABLEGEN
        super().reject()


class Sendefrage(QObject):
    """Stellt die Frage — egal, aus welchem Faden gefragt wird."""

    #: Trägt den Zettel in den Hauptfaden. **Nur an eine Methode
    #: anschließen**, nie an ein Lambda: Einem Lambda kann Qt keinen
    #: Faden zuordnen und ruft es sofort auf, also im falschen.
    _zu_fragen = Signal(object)

    def __init__(self, einstellungen, eltern=None, wartezeit_s=WARTEZEIT_S):
        super().__init__(eltern)
        self.einstellungen = einstellungen
        self.wartezeit_s = wartezeit_s
        self._zu_fragen.connect(self._zeigen)

    def frage(self, datei):
        """Fragen und auf die Antwort warten.

        Darf aus jedem Faden gerufen werden. Gibt eine der Antworten
        aus `scansuite.ausfuehrung` zurück, bei Zeitablauf
        `NUR_ABLEGEN`.
        """
        zettel = _Zettel(datei)
        self._zu_fragen.emit(zettel)
        # Etwas Luft über die angezeigte Zeit hinaus: Der Dialog soll
        # seine Uhr selbst ablaufen lassen, nicht mitten im letzten
        # Moment unter den Händen wegbrechen.
        # Etwas Luft über die angezeigte Zeit hinaus: Der Dialog schließt
        # sich selbst, und dafür muss der Hauptfaden noch einmal
        # drankommen. Läuft auch das ab, hängt die Oberfläche — dann ist
        # ohnehin nichts mehr zu retten, und der Scan liegt im Ordner.
        if not zettel.fertig.wait(self.wartezeit_s + 5):
            logger.info("Niemand hat geantwortet, der Scan bleibt liegen")
            return NUR_ABLEGEN
        return zettel.antwort or NUR_ABLEGEN

    def _zeigen(self, zettel):
        """Läuft im Hauptfaden — hier darf ein Fenster entstehen."""
        try:
            dialog = Sendedialog(
                zettel.datei.name, self.einstellungen,
                eltern=self.parent(), wartezeit_s=self.wartezeit_s)
            # Nach Ablauf macht er sich selbst zu, statt bis zum
            # nächsten Tag offen stehen zu bleiben.
            QTimer.singleShot(int(self.wartezeit_s * 1000), dialog.reject)
            dialog.exec()
            zettel.antwort = dialog.antwort or NUR_ABLEGEN
        except Exception:
            logger.exception("Die Nachfrage ließ sich nicht anzeigen")
            zettel.antwort = NUR_ABLEGEN
        finally:
            # **Immer.** Ohne das wartet der Dienstfaden die volle Zeit
            # ab und SCANSuite hört zwei Minuten lang keine Taste.
            zettel.fertig.set()
