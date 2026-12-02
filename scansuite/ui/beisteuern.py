"""Der Dialog, mit dem ein angelerntes Profil hinausgeht.

**Vier Wege, und keiner davon im Hintergrund.** Der Text steht sichtbar
im Fenster, bevor irgendetwas passiert:

*Per Mail schicken* öffnet das Mailprogramm mit fertigem Betreff und
Text. **Der Weg ohne GitHub-Konto** — und deshalb steht er zuerst:
Die meisten, die einen Scanner anlernen, haben keines.

*Im Browser melden* öffnet ein vorbereitetes Issue. Schneller für
alle, die ohnehin ein Konto haben.

*In die Zwischenablage* für alle, die den Text woanders einfügen
wollen — Forum, eigene Mail, was auch immer.

*Als Datei speichern* für den Fall, dass gar nichts davon passt. Ohne
diesen Ausgang endete der Dialog für manche in einer Sackgasse.
"""

import logging

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QMessageBox, QPlainTextEdit,
    QVBoxLayout,
)

from .. import __version__
from .. import beisteuern as kern
from . import farben
from .fliesstext import Fliesstext

logger = logging.getLogger(__name__)


class Beisteuerndialog(QDialog):
    """Zeigt die Meldung und bietet vier Wege nach draußen."""

    def __init__(self, daten, eltern=None):
        super().__init__(eltern)
        self.setWindowTitle("Profil beisteuern")
        self.daten = daten

        aufbau = QVBoxLayout(self)
        aufbau.addWidget(Fliesstext(
            "Sie haben Ihren Scanner angelernt — damit kennt SCANSuite "
            "ein Gerät mehr. Wenn Sie das beisteuern, muss es der "
            "Nächste mit demselben Scanner nicht noch einmal tun."))

        aufbau.addWidget(Fliesstext(
            "<b>Hier steht alles, was hinausgehen würde.</b> Keine "
            "Seriennummer, kein Name, kein Pfad — die Kennungen "
            "darin trägt jedes Gerät dieses Typs. SCANSuite verschickt "
            "nichts von selbst; Sie drücken ab."))

        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        aufbau.addWidget(self.text, 1)

        self.hinweis = Fliesstext("")
        aufbau.addWidget(self.hinweis)

        self.knoepfe = QDialogButtonBox()
        # **Die Mail zuerst.** Sie braucht kein Konto; alles andere
        # schon oder ist Handarbeit.
        self.mail = self.knoepfe.addButton("Per Mail schicken …",
                                           QDialogButtonBox.ActionRole)
        self.mail.setToolTip("Öffnet Ihr Mailprogramm mit fertigem "
                             "Betreff und Text — ohne GitHub-Konto")
        self.mail.clicked.connect(self._per_mail)

        self.browser = self.knoepfe.addButton("Im Browser melden …",
                                              QDialogButtonBox.ActionRole)
        self.browser.setToolTip("Öffnet ein vorbereitetes Issue auf "
                                "GitHub — dafür brauchen Sie ein Konto")
        self.browser.clicked.connect(self._im_browser)

        self.kopieren = self.knoepfe.addButton("In die Zwischenablage",
                                               QDialogButtonBox.ActionRole)
        self.kopieren.clicked.connect(self._kopieren)

        self.speichern = self.knoepfe.addButton("Als Datei speichern …",
                                                QDialogButtonBox.ActionRole)
        self.speichern.setToolTip(
            "Zum Anhängen an eine eigene Mail oder für ein Forum")
        self.speichern.clicked.connect(self._speichern)

        self.knoepfe.addButton("Schließen", QDialogButtonBox.RejectRole)
        self.knoepfe.rejected.connect(self.reject)
        aufbau.addWidget(self.knoepfe)

        self._fuellen()

    # ------------------------------------------------------------ Inhalt

    def _fuellen(self):
        """Den Text aufbauen — oder sagen, warum nicht."""
        try:
            self.meldung = kern.rumpf(self.daten, __version__)
        except kern.NichtUnbedenklich as fehler:
            # **Nicht stillschweigend säubern.** Was hier entfernt
            # würde, wüsste der Benutzer sonst nicht — und es ist
            # seine Entscheidung, nicht unsere.
            self.meldung = ""
            self.text.setPlainText(str(fehler))
            self._sage("Dieses Profil geht so nicht hinaus. Bitte die "
                       "genannten Stellen in den Einstellungen ändern.",
                       gut=False)
            for knopf in (self.mail, self.browser, self.kopieren,
                          self.speichern):
                knopf.setEnabled(False)
            return

        self.text.setPlainText(self.meldung)
        if not kern.mail_adresse(self.daten, __version__):
            self.mail.setEnabled(False)
            self.mail.setToolTip(
                "Die Meldung ist zu lang für eine Mailadresse. Bitte "
                "als Datei speichern und von Hand anhängen.")
        adresse = kern.issue_adresse(self.daten, __version__)
        if not adresse:
            # Lieber kein Knopf als einer, der eine abgeschnittene
            # Meldung öffnet.
            self.browser.setEnabled(False)
            self.browser.setToolTip(
                "Die Meldung ist zu lang für eine Adresse. Bitte den "
                "Text kopieren und von Hand einfügen.")
        self._sage("")

    def _sage(self, text, gut=None):
        self.hinweis.setText(text)
        self.hinweis.setStyleSheet(farben.stil(gut) if gut is not None
                                   else "")

    # ------------------------------------------------------------- Wege

    def _per_mail(self):
        adresse = kern.mail_adresse(self.daten, __version__)
        if not adresse:
            return
        if QDesktopServices.openUrl(QUrl(adresse)):
            self._sage("Ihr Mailprogramm ist geöffnet. Abgeschickt wird "
                       "erst dort — bis dahin ist nichts passiert.",
                       gut=True)
        else:
            self._sage(
                "Es ließ sich kein Mailprogramm öffnen. Sie können den "
                "Text kopieren und an %s schicken, Betreff »%s«."
                % (kern.MAILADRESSE, kern.MAILBETREFF), gut=False)

    def _im_browser(self):
        adresse = kern.issue_adresse(self.daten, __version__)
        if not adresse:
            return
        if QDesktopServices.openUrl(QUrl(adresse)):
            self._sage("Der Browser ist geöffnet. Abgeschickt wird erst "
                       "dort — bis dahin ist nichts passiert.", gut=True)
        else:
            self._sage("Der Browser ließ sich nicht öffnen. Bitte den "
                       "Text kopieren.", gut=False)

    def _kopieren(self):
        ablage = QGuiApplication.clipboard()
        if ablage is None:            # pragma: no cover
            self._sage("Es gibt keine Zwischenablage.", gut=False)
            return
        ablage.setText(self.meldung)
        self._sage("Kopiert. Sie können den Text jetzt überall "
                   "einfügen.", gut=True)

    def _speichern(self):
        gewaehlt, _filter = QFileDialog.getSaveFileName(
            self, "Profil speichern", kern.dateiname(self.daten),
            "Profile (*.json);;Alle Dateien (*)")
        if not gewaehlt:
            return
        try:
            with open(gewaehlt, "w", encoding="utf-8") as datei:
                datei.write(kern.als_text(self.daten) + "\n")
        except OSError as fehler:
            self._sage("Speichern gescheitert: %s" % fehler, gut=False)
            return
        self._sage("Gespeichert als %s. Diese Datei können Sie "
                   "weitergeben, wie es Ihnen passt." % gewaehlt, gut=True)


def profil_beisteuern(daten, eltern=None):
    """Den Dialog zeigen. Gibt zurück, ob etwas gezeigt wurde."""
    if not daten:
        QMessageBox.information(
            eltern, "Kein eigenes Profil",
            "Beisteuern lässt sich nur ein Profil, das Sie selbst "
            "angelernt haben. Ihr Gerät ist SCANSuite bereits "
            "bekannt — da gibt es nichts nachzutragen.")
        return False
    Beisteuerndialog(daten, eltern).exec()
    return True
