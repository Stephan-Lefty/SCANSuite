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

        self.einstellungen = QAction("Einstellungen …", menue)
        menue.addAction(self.einstellungen)

        menue.addSeparator()
        self.beenden = QAction("Beenden", menue)
        menue.addAction(self.beenden)

        self.setContextMenu(menue)
        self.setToolTip("SCANSuite")

        self.einstellungen.triggered.connect(self._fenster_zeigen)
        self.activated.connect(self._angeklickt)

    def _fenster_zeigen(self):
        self.fenster.show()
        self.fenster.raise_()
        self.fenster.activateWindow()

    def _angeklickt(self, grund):
        if grund == QSystemTrayIcon.Trigger:
            self._fenster_zeigen()

    def zustand_setzen(self, text):
        """Was im Menükopf und im Tooltip steht."""
        self.zustandseintrag.setText(text)
        self.setToolTip("SCANSuite — %s" % text)
