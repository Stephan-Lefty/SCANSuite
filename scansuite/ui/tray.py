"""Das Symbol in der Leiste.

**Ohne Tray muss alles trotzdem gehen.** Plasma kann
StatusNotifierItem von Haus aus, GNOME braucht dafür die
appindicator-Erweiterung — und bei einem Programm, das auf jedem
Linux-Desktop laufen soll, darf die Bedienbarkeit nicht daran hängen,
ob die zufällig installiert ist. Fehlt der Tray, sagt SCANSuite das und
zeigt stattdessen das Fenster.

Der Pause-Schalter ist kein Beiwerk, sondern die Antwort auf einen
gemessenen Konflikt: Solange SCANSuite lauscht, kann Skanpage den
Scanner nicht öffnen — und bekommt dabei die wenig sprechende Meldung
»Invalid argument«. Wer mit einem anderen Programm scannen will, hält
SCANSuite hier kurz an.
"""

import logging

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .. import bilder

logger = logging.getLogger(__name__)


def symbol():
    """Das Programmsymbol, mit Rückfall auf das Systemthema."""
    pfad = bilder.bestes_symbol()
    if pfad is not None:
        return QIcon(str(pfad))
    # Jedes Symbolthema hat eines für Scanner.
    return QIcon.fromTheme("scanner")


class Trayicon(QSystemTrayIcon):
    """Zustand anzeigen, Dienst anhalten, Einstellungen öffnen."""

    def __init__(self, fenster, eltern=None):
        super().__init__(symbol(), eltern)
        self.fenster = fenster

        menue = QMenu()

        self.zustandseintrag = QAction("SCANSuite", menue)
        self.zustandseintrag.setEnabled(False)
        menue.addAction(self.zustandseintrag)
        menue.addSeparator()

        self.pause = QAction("Anhalten", menue)
        self.pause.setCheckable(True)
        self.pause.setToolTip(
            "Gibt den Scanner frei, damit ein anderes Programm ihn "
            "benutzen kann.")
        menue.addAction(self.pause)

        # **Die Tasten zuerst, und mit eigenem Eintrag.** Am
        # 05.12.2026 fragte ein Anwender nach dem vollständigen
        # Durchtesten: »Kann man die Funktionstasten irgendwo selber
        # konfigurieren?« Konnte er — im Reiter *Tasten*, dem ersten
        # im Fenster. Nur hatte er das Fenster nie geöffnet: SCANSuite
        # startet beim Anstecken im Hintergrund, und vom Tray führte
        # der Weg nur über »Einstellungen …«.
        #
        # Wer ein Programm wegen der Scannertasten installiert, sucht
        # sie nicht unter Einstellungen. Also steht sie dort, wo
        # gesucht wird.
        self.tasten = QAction("Tasten belegen …", menue)
        self.tasten.setToolTip(
            "Festlegen, was jede Taste am Scanner auslöst.")
        menue.addAction(self.tasten)

        self.einstellungen = QAction("Einstellungen …", menue)
        menue.addAction(self.einstellungen)

        menue.addSeparator()
        self.beenden = QAction("Beenden", menue)
        menue.addAction(self.beenden)

        self.setContextMenu(menue)
        self.setToolTip("SCANSuite — Rechtsklick: Tasten belegen")

        self.tasten.triggered.connect(self._tasten_zeigen)
        self.einstellungen.triggered.connect(self._fenster_zeigen)
        self.activated.connect(self._angeklickt)

    def _fenster_zeigen(self):
        self.fenster.show()
        self.fenster.raise_()
        self.fenster.activateWindow()

    def _tasten_zeigen(self):
        """Das Fenster öffnen und gleich auf die Tastenbelegung gehen.

        **Nicht nur das Fenster aufmachen.** Wer »Tasten belegen«
        anklickt und dann irgendeinen Reiter sieht, muss noch einmal
        suchen — der Eintrag hätte nichts gespart.

        `reiter` fehlt, wenn kein Scanner gefunden wurde: Dann zeigt
        das Fenster nur einen Hinweis und hat keine Reiter. Das
        Öffnen bleibt trotzdem richtig, denn dort steht, was zu tun
        ist.
        """
        self._fenster_zeigen()
        reiter = getattr(self.fenster, "reiter", None)
        if reiter is not None:
            reiter.setCurrentIndex(0)

    def _angeklickt(self, grund):
        if grund == QSystemTrayIcon.Trigger:
            self._fenster_zeigen()

    def zustand_setzen(self, text):
        """Was im Menükopf und im Tooltip steht."""
        self.zustandseintrag.setText(text)
        self.setToolTip("SCANSuite — %s" % text)
