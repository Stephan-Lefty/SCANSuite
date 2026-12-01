"""Der Dialog, der fehlende Pakete nachinstalliert.

Zeigt den Befehl, bevor er läuft, startet ihn in einem sichtbaren
Terminal und sieht danach nach, ob es wirklich geklappt hat.

**Gewartet wird auf eine Datei, nicht auf den Prozess.**
`gnome-terminal` kehrt sofort zurück, weil es die Arbeit an einen
Server weiterreicht — wer auf diesen Prozess wartet, wartet nicht.

**Das Terminal bekommt eine Position neben dem Dialog.** Sonst landet
die Passwortabfrage hinter dem Fenster, das zum Eingeben auffordert.
Gemessen wird gegen den Dialog, nicht gegen das Hauptfenster: Der
Dialog steht im Weg, das Hauptfenster füllt oft den Bildschirm.
"""

import logging
import tempfile
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QGroupBox, QLabel, QLineEdit, QVBoxLayout,
)

from .. import nachruesten as kern
from . import farben
from .fliesstext import Fliesstext

logger = logging.getLogger(__name__)

#: Wie oft nachgesehen wird, ob das Terminal fertig ist.
TAKT_MS = 500

#: Abstand des Terminals vom Dialog, in Bildpunkten.
VERSATZ = 40


class Nachruestdialog(QDialog):
    """Fehlendes nachinstallieren, ohne Terminal von Hand."""

    def __init__(self, bausteine, eltern=None):
        super().__init__(eltern)
        self.bausteine = list(bausteine)
        self.fertigmarke = None
        self.prozess = None
        self.uhr = None

        self.setWindowTitle("Fehlendes nachrüsten")
        aufbau = QVBoxLayout(self)

        aufbau.addWidget(Fliesstext(self._einleitung()))

        kasten = QGroupBox("Dieser Befehl wird ausgeführt")
        innen = QVBoxLayout(kasten)
        self.befehlsfeld = QLineEdit(kern.zum_abtippen(self.bausteine))
        self.befehlsfeld.setReadOnly(True)
        self.befehlsfeld.setFont(
            QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.befehlsfeld.setMinimumWidth(farben.feldbreite(
            self.befehlsfeld.fontMetrics(), self.befehlsfeld.text()))
        self.befehlsfeld.setCursorPosition(0)
        innen.addWidget(self.befehlsfeld)
        aufbau.addWidget(kasten)

        self.hinweis = Fliesstext("")
        aufbau.addWidget(self.hinweis)

        self.knoepfe = QDialogButtonBox()
        self.starten = self.knoepfe.addButton(
            "Jetzt nachrüsten", QDialogButtonBox.AcceptRole)
        self.schliessen = self.knoepfe.addButton(
            "Schließen", QDialogButtonBox.RejectRole)
        aufbau.addWidget(self.knoepfe)

        self.starten.clicked.connect(self._starten)
        self.schliessen.clicked.connect(self.reject)

        grund = kern.warum_nicht()
        if grund or not kern.befehl(self.bausteine):
            self.starten.setEnabled(False)
            self._sage(grund or
                       "Für dieses System ist kein Paketname hinterlegt.",
                       gut=False)
        else:
            self._sage("Dabei wird nach dem Verwalterpasswort gefragt. "
                       "Das Terminal bleibt sichtbar, damit Sie "
                       "mitlesen können.")

    def _einleitung(self):
        zeilen = ["Dafür fehlt noch etwas:", "<ul>"]
        for baustein in self.bausteine:
            zeilen.append("<li><b>%s</b> — %s</li>"
                          % (baustein.name, baustein.wofuer))
        zeilen.append("</ul>")
        return "".join(zeilen)

    def _sage(self, text, gut=None):
        self.hinweis.setText(text)
        self.hinweis.setStyleSheet(farben.stil(gut))

    # ----------------------------------------------------------- Ablauf

    def _terminalposition(self):
        """Neben dem Dialog, damit die Passwortabfrage sichtbar ist."""
        punkt = self.frameGeometry().topRight()
        return punkt.x() + VERSATZ, punkt.y()

    def _starten(self):
        ordner = tempfile.mkdtemp(prefix="scansuite-nachruesten-")
        self.fertigmarke = Path(ordner) / "fertig"

        self.prozess = kern.im_terminal(
            self.bausteine, self.fertigmarke,
            position=self._terminalposition())

        if self.prozess is None:
            self.starten.setEnabled(False)
            self._sage("Das Terminal ließ sich nicht starten. Der Befehl "
                       "oben lässt sich von Hand ausführen.", gut=False)
            return

        self.starten.setEnabled(False)
        self._sage("Das Terminal ist offen. Bitte dort das Passwort "
                   "eingeben; dieses Fenster meldet sich, wenn es "
                   "durch ist.")

        self.uhr = QTimer(self)
        self.uhr.timeout.connect(self._nachsehen)
        self.uhr.start(TAKT_MS)

    def _nachsehen(self):
        """Ist das Terminal durch?"""
        if self.fertigmarke is None or not self.fertigmarke.exists():
            return
        self.uhr.stop()

        # **Nachgesehen, nicht geglaubt.** apt-get meldet auch dann
        # Erfolg, wenn es nichts zu tun fand, und der Anwender kann die
        # Passwortabfrage weggeklickt haben.
        geschafft, text = kern.ergebnis(self.bausteine)
        self._sage(text, gut=geschafft)
        if geschafft:
            self.schliessen.setText("Weiter")
        else:
            self.starten.setEnabled(True)
            self.starten.setText("Noch einmal versuchen")

    def reject(self):
        if self.uhr is not None:
            self.uhr.stop()
        super().reject()


def fehlendes_nachruesten(eltern=None):
    """Den Dialog zeigen, wenn etwas fehlt.

    Gibt True zurück, wenn hinterher alles da ist.
    """
    fehlt = kern.fehlendes()
    if not fehlt:
        return True
    dialog = Nachruestdialog(fehlt, eltern)
    dialog.exec()
    return not kern.fehlendes()
