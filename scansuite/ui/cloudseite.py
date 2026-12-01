"""Die Cloud einrichten — Zugang, Prüfung und Ordnerauswahl.

**Jede Serverabfrage läuft in einem eigenen Faden.** Eine PROPFIND
darf dreißig Sekunden brauchen; im Hauptfaden wäre das Fenster so
lange eingefroren, und ein eingefrorenes Fenster hält jeder für
abgestürzt. Deshalb fragt hier ein `ServerFaden`, und die Knöpfe
werden solange abgeschaltet.

**Der Ordner wird vom Server geholt, nicht getippt.** Wer einen Pfad
eintippt, vertippt sich — und merkt es erst beim ersten Scan, der dann
in einem neu angelegten Ordner »Dokumente/Rechnugen« landet. Die
Auswahl zeigt, was es wirklich gibt.
"""

import logging

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .. import cloud as cloud_modul
from . import farben
from .fliesstext import Fliesstext

logger = logging.getLogger(__name__)


def auswahlfeld():
    """Wie in fenster.py — ein Auswahlfeld im einheitlichen Stil."""
    from .fenster import auswahlfeld as echtes
    return echtes()


class ServerFaden(QThread):
    """Eine einzelne Serverabfrage, ohne das Fenster anzuhalten."""

    #: Ordnerliste und der Pfad, zu dem sie gehört.
    ordner_da = Signal(list, str)

    #: Ein Satz, der sich anzeigen lässt.
    geprueft = Signal(str)

    #: Ein Ordner ist entstanden — der Pfad.
    angelegt = Signal(str)

    gescheitert = Signal(str)

    #: Was dieser Faden tun soll.
    LISTEN = "listen"
    PRUEFEN = "pruefen"
    ANLEGEN = "anlegen"

    def __init__(self, server, benutzer, passwort, pfad="",
                 auftrag=LISTEN, eltern=None):
        super().__init__(eltern)
        self.server = server
        self.benutzer = benutzer
        self.passwort = passwort
        self.pfad = pfad
        self.auftrag = auftrag

    def run(self):
        try:
            if self.auftrag == self.PRUEFEN:
                self.geprueft.emit(cloud_modul.webdav_pruefen(
                    self.server, self.benutzer, self.passwort, self.pfad))
                return
            if self.auftrag == self.ANLEGEN:
                self.angelegt.emit(cloud_modul.webdav_anlegen(
                    self.server, self.benutzer, self.passwort, self.pfad))
                return
            self.ordner_da.emit(
                cloud_modul.webdav_ordner(self.server, self.benutzer,
                                          self.passwort, self.pfad),
                self.pfad)
        except cloud_modul.CloudFehler as fehler:
            self.gescheitert.emit(str(fehler))
        except Exception as fehler:            # pragma: no cover
            logger.exception("Serverabfrage abgestürzt")
            self.gescheitert.emit(str(fehler))


class Ordnerwaehler(QDialog):
    """Durch die Ordner des Servers gehen und einen wählen.

    Eine Ebene je Abfrage, statt den ganzen Baum vorzuladen: Auf einem
    gut gefüllten Konto wären das hunderte Anfragen für eine Auswahl,
    bei der am Ende ein Ordner herauskommt.
    """

    def __init__(self, server, benutzer, passwort, pfad="", eltern=None):
        super().__init__(eltern)
        self.setWindowTitle("Ordner auf dem Server")
        self.server = server
        self.benutzer = benutzer
        self.passwort = passwort
        self.pfad = pfad.strip("/")
        self.faden = None

        aufbau = QVBoxLayout(self)
        aufbau.addWidget(Fliesstext(
            "Doppelklick geht in einen Ordner hinein. Gewählt wird der "
            "Ordner, der oben steht."))

        self.wo = QLabel()
        self.wo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        aufbau.addWidget(self.wo)

        self.liste = QListWidget()
        self.liste.itemDoubleClicked.connect(self._hinein)
        self.liste.setMinimumWidth(360)
        aufbau.addWidget(self.liste, 1)

        self.hinweis = Fliesstext("")
        aufbau.addWidget(self.hinweis)

        self.knoepfe = QDialogButtonBox()
        self.hoch = self.knoepfe.addButton("Eine Ebene höher",
                                           QDialogButtonBox.ResetRole)
        self.hoch.clicked.connect(self._hoch)
        self.neu = self.knoepfe.addButton("Neuer Ordner …",
                                          QDialogButtonBox.ActionRole)
        self.neu.setToolTip("Legt einen Ordner im angezeigten Ordner an")
        self.neu.clicked.connect(self._anlegen)
        self.knoepfe.addButton("Diesen Ordner nehmen",
                               QDialogButtonBox.AcceptRole)
        self.knoepfe.addButton("Abbrechen", QDialogButtonBox.RejectRole)
        self.knoepfe.accepted.connect(self.accept)
        self.knoepfe.rejected.connect(self.reject)
        aufbau.addWidget(self.knoepfe)

        self._laden()

    # ------------------------------------------------------------- Laden

    def _laden(self):
        if self._beschaeftigt():
            return
        self.wo.setText("<b>%s</b>" % (self.pfad or "Hauptordner"))
        self.hoch.setEnabled(bool(self.pfad))
        self.liste.clear()
        self._sage("Wird geladen …")
        # Der vorige ist durch (sonst hätte _beschaeftigt abgelehnt).
        # Ohne das bleibt bei jedem Schritt durch die Ordner ein
        # QThread-Objekt am Dialog hängen.
        if self.faden is not None:
            self.faden.deleteLater()
        self.faden = ServerFaden(self.server, self.benutzer, self.passwort,
                                 self.pfad, eltern=self)
        self.faden.ordner_da.connect(self._eingetragen)
        self.faden.gescheitert.connect(self._gescheitert)
        self.faden.start()

    def _beschaeftigt(self):
        """Läuft gerade eine Abfrage?

        Zwei gleichzeitige würden sich in dieselbe Liste schreiben, und
        es käme auf die Reihenfolge der Antworten an, was am Ende
        dasteht.
        """
        return self.faden is not None and self.faden.isRunning()

    def _eingetragen(self, ordner, _pfad):
        self.liste.addItems(ordner)
        if ordner:
            self._sage("%d Unterordner." % len(ordner))
        else:
            self._sage("Hier liegen keine Unterordner. Mit »Diesen Ordner "
                       "nehmen« landen die Scans hier.")

    def _gescheitert(self, text):
        self._sage(text, gut=False)

    # ----------------------------------------------------------- Anlegen

    def _anlegen(self):
        """Einen Ordner im angezeigten Ordner anlegen."""
        if self._beschaeftigt():
            return
        name, bestaetigt = QInputDialog.getText(
            self, "Neuer Ordner",
            "Name des neuen Ordners in »%s«:" % (self.pfad or "Hauptordner"))
        if not bestaetigt:
            return
        name = name.strip()

        # **Vor der Anfrage prüfen.** Der Server beantwortet einen
        # unmöglichen Namen mit einer Nummer, aus der niemand liest,
        # was falsch war.
        grund = cloud_modul.ordnername_pruefen(name)
        if grund:
            self._sage(grund, gut=False)
            return

        self.neu.setEnabled(False)
        self._sage("»%s« wird angelegt …" % name)
        self._neuer_name = name
        self.faden = ServerFaden(
            self.server, self.benutzer, self.passwort,
            "%s/%s" % (self.pfad, name) if self.pfad else name,
            auftrag=ServerFaden.ANLEGEN, eltern=self)
        self.faden.angelegt.connect(self._ist_angelegt)
        self.faden.gescheitert.connect(self._anlegen_gescheitert)
        self.faden.finished.connect(self._anlegen_fertig)
        self.faden.start()

    def _ist_angelegt(self, pfad):
        # **Hineingehen, nicht nur melden.** Wer einen Ordner anlegt,
        # will ihn benutzen; sonst muss er ihn in der neu geladenen
        # Liste noch einmal suchen.
        self.pfad = pfad
        self._sage("»%s« ist angelegt." % pfad, gut=True)

    def _anlegen_gescheitert(self, text):
        self._sage(text, gut=False)

    def _anlegen_fertig(self):
        self.neu.setEnabled(True)
        # Der anlegende Faden ist durch; erst jetzt darf der nächste.
        # Qt räumt ihn ab, sobald die Ereignisschleife wieder dran ist.
        self.faden.deleteLater()
        self.faden = None
        self._laden()

    def _sage(self, text, gut=None):
        self.hinweis.setText(text)
        self.hinweis.setStyleSheet(farben.stil(gut) if gut is not None
                                   else "")

    # ----------------------------------------------------------- Bewegen

    def _hinein(self, eintrag):
        self.pfad = "%s/%s" % (self.pfad, eintrag.text()) if self.pfad \
            else eintrag.text()
        self._laden()

    def _hoch(self):
        self.pfad = self.pfad.rsplit("/", 1)[0] if "/" in self.pfad else ""
        self._laden()

    def reject(self):
        self._faden_abwarten()
        super().reject()

    def accept(self):
        self._faden_abwarten()
        super().accept()

    def closeEvent(self, ereignis):
        """Auch über den Fensterknopf, nicht nur über die Knöpfe."""
        self._faden_abwarten()
        super().closeEvent(ereignis)

    def _faden_abwarten(self):
        """Erst wenn die Abfrage durch ist, darf der Dialog weg.

        **Sonst stürzt das Programm ab.** Stirbt das QThread-Objekt
        unter einem laufenden Faden, beendet Qt den Prozess — am
        02.12.2026 im Test als Speicherauszug aufgetreten, ohne jede
        Fehlermeldung. Zwei Sekunden sind großzügig: Die Abfrage läuft
        dann schon, es fehlt nur noch die Antwort.
        """
        if self.faden is not None and self.faden.isRunning():
            self.faden.wait(2000)


class Cloudseite(QWidget):
    """Wohin ein Scan hochgeladen wird — Weg, Ziel und Zugang."""

    def __init__(self, einstellungen, eltern=None, mit_einleitung=True):
        super().__init__(eltern)
        self.einstellungen = einstellungen
        self.faden = None

        aufbau = QVBoxLayout(self)
        # Im Assistenten steht die Einleitung schon über der Seite.
        # Zweimal fast derselbe Absatz liest sich wie ein Fehler — und
        # kostet genau den Platz, der unten fehlt.
        if mit_einleitung:
            aufbau.addWidget(Fliesstext(
                "Eine Taste kann einen Scan direkt hochladen — und die "
                "Sendetaste kann beim Druck fragen, ob die Datei ans "
                "Mailprogramm oder in die Cloud geht. Welcher Weg dafür "
                "benutzt wird, steht hier."))

        kasten = QGroupBox("Weg in die Cloud")
        formular = QFormLayout(kasten)
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.art = auswahlfeld()
        self.art.addItem("Keine Cloud eingerichtet", "")
        for kennung, name, erklaerung in cloud_modul.ARTEN:
            self.art.addItem(name, kennung)
            self.art.setItemData(self.art.count() - 1, erklaerung,
                                 Qt.ToolTipRole)
        stelle = self.art.findData(einstellungen.cloud_art)
        self.art.setCurrentIndex(stelle if stelle >= 0 else 0)
        self.art.currentIndexChanged.connect(self._art_gewechselt)
        formular.addRow("Weg", self.art)

        self.erklaerung = Fliesstext("")
        formular.addRow("", self.erklaerung)
        aufbau.addWidget(kasten)

        # Je Weg eine eigene Seite. Ein Formular, in dem die Hälfte der
        # Felder ausgegraut ist, liest sich wie ein defektes.
        self.seiten = QStackedWidget()
        self.seiten.addWidget(self._leer_seite())
        self.seiten.addWidget(self._ordner_seite())
        self.seiten.addWidget(self._webdav_seite())
        self.seiten.addWidget(self._rclone_seite())
        aufbau.addWidget(self.seiten)

        self.hinweis = Fliesstext("")
        aufbau.addWidget(self.hinweis)
        aufbau.addStretch(1)

        self._art_gewechselt()

    # ------------------------------------------------------------ Seiten

    def _leer_seite(self):
        seite = QWidget()
        innen = QVBoxLayout(seite)
        innen.setContentsMargins(0, 0, 0, 0)
        innen.addWidget(Fliesstext(
            "Ohne eingerichtete Cloud bleibt die Cloud-Aktion ohne "
            "Wirkung und sagt das auch. Die übrigen Tasten sind davon "
            "nicht betroffen."))
        return seite

    def _ordner_seite(self):
        seite = QWidget()
        formular = QFormLayout(seite)
        formular.setContentsMargins(0, 0, 0, 0)
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        zeile = QWidget()
        nebeneinander = QHBoxLayout(zeile)
        nebeneinander.setContentsMargins(0, 0, 0, 0)
        self.ordner = QLineEdit(self.einstellungen.cloud_ordner)
        nebeneinander.addWidget(self.ordner, 1)
        suchen = QPushButton("Durchsuchen …")
        suchen.clicked.connect(self._ordner_waehlen)
        nebeneinander.addWidget(suchen)
        formular.addRow("Ordner", zeile)

        # **Zum Anklicken, nicht zum Abtippen.** Und mit der Herkunft:
        # Ein Ordner aus der Einrichtung des Clients ist belastbar, ein
        # nach dem Namen gefundener ist geraten.
        for pfad, dienst in cloud_modul.ordner_vorschlaege():
            knopf = QPushButton(str(pfad))
            knopf.setToolTip(
                "Aus der Einrichtung von %s — dieser Ordner wird "
                "wirklich synchronisiert." % dienst if dienst else
                "Nach dem Namen gefunden. Ob er wirklich "
                "synchronisiert wird, weiß SCANSuite nicht.")
            # Methode statt Lambda wäre hier nicht nötig (kein
            # Fadenwechsel), aber partial hält den Pfad sauber fest.
            from functools import partial
            knopf.clicked.connect(partial(self._vorschlag_nehmen, pfad))
            formular.addRow(
                "Gefunden" if dienst else "Vielleicht", knopf)
        return seite

    def _vorschlag_nehmen(self, pfad):
        self.ordner.setText(str(pfad))

    def _webdav_seite(self):
        seite = QWidget()
        formular = QFormLayout(seite)
        formular.setContentsMargins(0, 0, 0, 0)
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.server = QLineEdit(self.einstellungen.cloud_server)
        self.server.setPlaceholderText("https://wolke.beispiel.de")
        formular.addRow("Server", self.server)

        self.benutzer = QLineEdit(self.einstellungen.cloud_benutzer)
        formular.addRow("Benutzer", self.benutzer)

        self.passwort = QLineEdit()
        self.passwort.setEchoMode(QLineEdit.Password)
        self.passwort.setPlaceholderText(
            "App-Passwort" if not self._passwort_liegt_schon_da()
            else "liegt im Schlüsselbund — nur bei Änderung ausfüllen")
        formular.addRow("Passwort", self.passwort)

        formular.addRow("", Fliesstext(
            "<b>Bitte ein App-Passwort</b>, nicht das eigene. Bei "
            "Nextcloud: Einstellungen, Sicherheit, »Neues App-Passwort "
            "erstellen«. Es lässt sich einzeln widerrufen und taugt "
            "nicht zum Anmelden an der Weboberfläche. SCANSuite legt es "
            "im Schlüsselbund ab, nicht in der Einstellungsdatei."))

        zeile = QWidget()
        nebeneinander = QHBoxLayout(zeile)
        nebeneinander.setContentsMargins(0, 0, 0, 0)
        self.serverordner = QLineEdit(self.einstellungen.cloud_unterordner)
        self.serverordner.setPlaceholderText("Hauptordner")
        nebeneinander.addWidget(self.serverordner, 1)
        self.waehlen = QPushButton("Vom Server holen …")
        self.waehlen.clicked.connect(self._serverordner_waehlen)
        nebeneinander.addWidget(self.waehlen)
        formular.addRow("Ordner", zeile)

        self.pruefen = QPushButton("Zugang prüfen")
        self.pruefen.clicked.connect(self._pruefen)
        formular.addRow("", self.pruefen)

        # **Kein Zugang ohne Schlüsselbund.** Das Passwort in die
        # Einstellungsdatei zu schreiben wäre der falsche Ausweg: Sie
        # ist Klartext und landet in jeder Sicherung.
        self._webdav_felder = (self.server, self.benutzer, self.passwort,
                               self.serverordner, self.waehlen, self.pruefen)
        self.schluesselbund_fehlt = Fliesstext("")
        self.nachruesten = QPushButton("Anbindung nachrüsten …")
        self.nachruesten.clicked.connect(self._schluesselbund_holen)
        formular.addRow("", self.schluesselbund_fehlt)
        formular.addRow("", self.nachruesten)
        self._schluesselbund_pruefen()
        return seite

    def _schluesselbund_pruefen(self):
        """Felder sperren oder freigeben — und sagen, woran es liegt.

        **»Kein Schlüsselbund« wäre die falsche Auskunft.** KDE hat
        KWallet, GNOME hat die Passwortverwaltung; was fehlt, ist die
        Anbindung von Python daran. Wer das verwechselt, sucht an der
        falschen Stelle.
        """
        name = cloud_modul.schluesselbund_name()
        for feld in self._webdav_felder:
            feld.setEnabled(bool(name))
        if name:
            self.schluesselbund_fehlt.setText(
                "Das Passwort wird abgelegt in: <b>%s</b>" % name)
        else:
            self.schluesselbund_fehlt.setText(
                "Ihr Schreibtisch hat einen Schlüsselbund — KDE die "
                "Passwortverwaltung KWallet, GNOME seine eigene. Was "
                "fehlt, ist die Anbindung von SCANSuite daran: das "
                "Paket <tt>keyring</tt>. Solange die fehlt, gibt es "
                "keinen sicheren Ort für das Passwort, und dieser Weg "
                "bleibt zu.")
        self.schluesselbund_fehlt.setVisible(True)
        self.nachruesten.setVisible(not name)

    def _schluesselbund_holen(self):
        from .nachruesten import schluesselbund_nachruesten
        if schluesselbund_nachruesten(self):
            self._schluesselbund_pruefen()
            self._sage("Der Schlüsselbund ist da — der Zugang lässt sich "
                       "jetzt eintragen.", gut=True)
        else:
            self._sage("Die Anbindung an den Schlüsselbund fehlt weiter.",
                       gut=False)

    def _rclone_seite(self):
        seite = QWidget()
        formular = QFormLayout(seite)
        formular.setContentsMargins(0, 0, 0, 0)
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.rclone = auswahlfeld()
        self.rclone.setEditable(True)
        ziele = cloud_modul.rclone_ziele()
        for ziel in ziele:
            self.rclone.addItem(ziel)
        self.rclone.setCurrentText(self.einstellungen.cloud_rclone)
        formular.addRow("Ziel", self.rclone)

        if ziele:
            formular.addRow("", Fliesstext(
                "Hinter den Doppelpunkt kann ein Ordner: "
                "<tt>%s/Scans</tt>" % ziele[0].rstrip("/")))
        else:
            formular.addRow("", Fliesstext(
                "Es ist kein rclone-Ziel eingerichtet. Das geschieht "
                "einmalig mit <tt>rclone config</tt> im Terminal; "
                "SCANSuite kann das nicht übernehmen, weil dabei eine "
                "Anmeldung im Browser stattfindet."))
        return seite

    # ----------------------------------------------------------- Wechsel

    def _passwort_liegt_schon_da(self):
        return bool(self.einstellungen.cloud_server) and \
            cloud_modul.passwort_holen(
                self.einstellungen.cloud_server,
                self.einstellungen.cloud_benutzer) is not None

    def _art_gewechselt(self):
        art = self.art.currentData()
        reihenfolge = {"": 0, cloud_modul.ORDNER: 1, cloud_modul.WEBDAV: 2,
                       cloud_modul.RCLONE: 3}
        self.seiten.setCurrentIndex(reihenfolge.get(art, 0))
        self.erklaerung.setText(
            next((e for k, _n, e in cloud_modul.ARTEN if k == art), ""))
        self._sage("")

    def _sage(self, text, gut=None):
        self.hinweis.setText(text)
        self.hinweis.setStyleSheet(farben.stil(gut) if gut is not None
                                   else "")

    # ------------------------------------------------------------ Knöpfe

    def _ordner_waehlen(self):
        from pathlib import Path
        gewaehlt = QFileDialog.getExistingDirectory(
            self, "Welcher Ordner wird synchronisiert?",
            self.ordner.text() or str(Path.home()))
        if gewaehlt:
            self.ordner.setText(gewaehlt)

    def _zugangsdaten(self):
        """Server, Benutzer und Passwort aus den Feldern.

        Das Passwort steht im Feld nur, wenn es gerade eingegeben wurde;
        sonst kommt es aus dem Schlüsselbund. Gibt `None` zurück, wenn
        etwas fehlt — mit einem Hinweis im Fenster.
        """
        server = self.server.text().strip()
        benutzer = self.benutzer.text().strip()
        if not server or not benutzer:
            self._sage("Es fehlen Serveradresse oder Benutzername.",
                       gut=False)
            return None
        passwort = self.passwort.text()
        if not passwort:
            passwort = cloud_modul.passwort_holen(server, benutzer)
        if not passwort:
            self._sage("Es fehlt das Passwort.", gut=False)
            return None
        return server, benutzer, passwort

    def _serverordner_waehlen(self):
        daten = self._zugangsdaten()
        if daten is None:
            return
        server, benutzer, passwort = daten
        dialog = Ordnerwaehler(server, benutzer, passwort,
                              self.serverordner.text(), eltern=self)
        if dialog.exec() == QDialog.Accepted:
            self.serverordner.setText(dialog.pfad)
            self._sage("Ordner übernommen: %s"
                       % (dialog.pfad or "Hauptordner"), gut=True)

    def _pruefen(self):
        daten = self._zugangsdaten()
        if daten is None:
            return
        server, benutzer, passwort = daten
        if self.faden is not None and self.faden.isRunning():
            return
        self.pruefen.setEnabled(False)
        self._sage("Wird geprüft …")
        if self.faden is not None:
            self.faden.deleteLater()
        self.faden = ServerFaden(server, benutzer, passwort,
                                 self.serverordner.text().strip("/"),
                                 auftrag=ServerFaden.PRUEFEN, eltern=self)
        self.faden.geprueft.connect(self._geprueft)
        self.faden.gescheitert.connect(self._pruefung_gescheitert)
        self.faden.finished.connect(self._pruefung_fertig)
        self.faden.start()

    def _geprueft(self, text):
        self._sage(text, gut=True)

    def _pruefung_gescheitert(self, text):
        self._sage(text, gut=False)

    def _pruefung_fertig(self):
        self.pruefen.setEnabled(True)

    # --------------------------------------------------------- Speichern

    def uebernehmen(self):
        """Die Felder in die Einstellungen schreiben.

        Das Passwort wandert dabei in den Schlüsselbund. Scheitert das,
        wird der WebDAV-Weg **nicht** gespeichert: Eine Einstellung, die
        beim ersten Tastendruck an einem fehlenden Passwort scheitert,
        ist schlechter als keine.
        """
        art = self.art.currentData()
        self.einstellungen.cloud_ordner = self.ordner.text().strip()
        self.einstellungen.cloud_rclone = self.rclone.currentText().strip()

        if art != cloud_modul.WEBDAV:
            self.einstellungen.cloud_art = art
            return

        server = self.server.text().strip()
        benutzer = self.benutzer.text().strip()
        passwort = self.passwort.text()
        if passwort:
            try:
                cloud_modul.passwort_merken(server, benutzer, passwort)
            except cloud_modul.CloudFehler as fehler:
                self._sage("%s Der Zugang wurde nicht gespeichert."
                           % fehler, gut=False)
                return
            # Nicht im Feld stehen lassen: Wer die Einstellungen noch
            # einmal öffnet, soll kein Passwort im Klartext vorfinden.
            self.passwort.clear()
            self.passwort.setPlaceholderText(
                "liegt im Schlüsselbund — nur bei Änderung ausfüllen")

        self.einstellungen.cloud_art = art
        self.einstellungen.cloud_server = server
        self.einstellungen.cloud_benutzer = benutzer
        self.einstellungen.cloud_unterordner = \
            self.serverordner.text().strip("/")
