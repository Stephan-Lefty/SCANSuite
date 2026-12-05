"""Das Fenster von SCANSuite: Tastenbelegung und Einstellungen.

Aufbau nach dem Vorbild von MailBurg — Kopfbereich mit Kante darunter,
Reiter für die Bereiche, Statuszeile mit der einen Angabe, die immer
stimmen muss. Farben kommen aus der Systempalette, nicht von hier.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLayout, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QStatusBar, QTabWidget, QVBoxLayout, QWidget,
)

from .. import aktionen as aktionen_modul
from .. import einstellungen as einstellungen_modul
from .. import namen
from .. import texterkennung
from . import farben
from . import hilfe as hilfe_modul
from .cloudseite import Cloudseite
from .arbeit import sofort_weiter
from .fliesstext import Fliesstext

#: Auflösungen, die jeder Flachbettscanner kann. Die Liste wird beim
#: Erkennen eines Geräts durch dessen eigene ersetzt.
AUFLOESUNGEN = (75, 150, 300, 600, 1200)

MODI = (
    ("Color", "Farbe"),
    ("Gray", "Graustufen"),
    ("Lineart", "Strichzeichnung"),
)


def auswahlfeld():
    """Ein Auswahlfeld, das so breit wird wie sein längster Eintrag.

    Qt macht eine QComboBox sonst so breit, wie das Layout ihr Platz
    gibt, und schneidet längere Einträge ab — und zwar genau dann, wenn
    man sie lesen will. In MailBurg waren davon alle vierzehn
    Auswahlfelder betroffen; hier wird es gleich an einer Stelle
    erledigt, damit das fünfte, das später dazukommt, es auch bekommt.
    """
    feld = QComboBox()
    feld.setSizeAdjustPolicy(QComboBox.AdjustToContents)
    return feld


class Tastenseite(QWidget):
    """Je Taste ein Auswahlfeld mit der Aktion dahinter."""

    def __init__(self, scanner, einstellungen, eltern=None):
        super().__init__(eltern)
        self.einstellungen = einstellungen
        self.felder = {}

        aufbau = QVBoxLayout(self)

        if scanner is None:
            aufbau.addWidget(Fliesstext(
                "<b>Kein Scanner gefunden.</b><br><br>"
                "Hängt das Gerät am USB und ist es eingeschaltet? "
                "Wenn ja, reichen vermutlich die Rechte nicht — unter "
                "Linux gehört der Scanner je nach Distribution der "
                "Gruppe <tt>lp</tt>, <tt>scanner</tt> oder "
                "<tt>plugdev</tt>."))
            aufbau.addStretch(1)
            return

        aufbau.addWidget(Fliesstext(
            "Jede Taste am Gerät lässt sich frei belegen. "
            "Die Vorgabe richtet sich nach der Aufschrift — was "
            "<i>COPY</i> heißt, kopiert.<br><br>"
            "<b>Die Tasten stehen in der Reihenfolge, in der sie am "
            "Gerät sitzen: von links nach rechts.</b>"))

        kasten = QGroupBox("Die Tasten von %s" % scanner.name)
        formular = QFormLayout(kasten)
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        for nummer, taste in enumerate(scanner.profil.tasten, 1):
            feld = auswahlfeld()
            for aktion in aktionen_modul.ALLE:
                feld.addItem(aktion.name, aktion.kennung)
            gewaehlt = einstellungen.aktion_fuer(taste.code)
            stelle = feld.findData(gewaehlt)
            feld.setCurrentIndex(stelle if stelle >= 0 else 0)
            feld.setToolTip(
                aktionen_modul.aktion_fuer(gewaehlt).erklaerung)
            feld.currentIndexChanged.connect(
                lambda _, f=feld: f.setToolTip(
                    aktionen_modul.aktion_fuer(f.currentData()).erklaerung))
            self.felder[taste.code] = feld
            formular.addRow("%d.  %s" % (nummer, taste.name), feld)

        aufbau.addWidget(kasten)

        if not scanner.profil.bestaetigt:
            hinweis = Fliesstext(
                "<b>Hinweis:</b> Dieses Geräteprofil stammt aus dem "
                "Quelltext des SANE-Treibers und wurde an keinem Gerät "
                "überprüft. Melden Sie gern, ob die Tasten richtig "
                "erkannt werden.")
            hinweis.setStyleSheet(farben.stil(False))
            aufbau.addWidget(hinweis)

        # **Nur bei einem selbst angelernten Gerät.** Ein mitgeliefertes
        # Profil beizusteuern hätte keinen Wert — es ist schon da.
        self.scanner = scanner
        if self._ist_angelernt(scanner):
            self.beisteuern = QPushButton("Profil beisteuern …")
            self.beisteuern.setToolTip(
                "Ihr angelerntes Profil anderen zur Verfügung stellen. "
                "SCANSuite verschickt nichts von selbst — Sie sehen "
                "vorher, was hinausginge.")
            self.beisteuern.clicked.connect(self._beisteuern)
            aufbau.addWidget(self.beisteuern)

        aufbau.addStretch(1)

    @staticmethod
    def _ist_angelernt(scanner):
        """Stammt das Profil vom Benutzer, nicht aus der Mitlieferung?"""
        from .. import eigeneprofile
        eigene = eigeneprofile.lade()
        schluessel = (scanner.geraet.hersteller_id, scanner.geraet.produkt_id)
        return schluessel in eigene

    def _beisteuern(self):
        from .. import eigeneprofile
        from .beisteuern import profil_beisteuern

        schluessel = (self.scanner.geraet.hersteller_id,
                      self.scanner.geraet.produkt_id)
        profil = eigeneprofile.lade().get(schluessel)
        daten = (eigeneprofile._als_dict(profil, schluessel[1], schluessel[0])
                 if profil else None)
        profil_beisteuern(daten, self)

    def uebernehmen(self):
        for code, feld in self.felder.items():
            self.einstellungen.belege(code, feld.currentData())


def _rollbar(seite):
    """Eine Seite in eine Rollfläche setzen.

    **Weil eine Seite wachsen kann.** Der Reiter »Scannen« braucht
    282 px, mit der Benennung »Aus dem Dokument« aber 513 — der Kasten
    für die eigene Anschrift und sein Hinweis kommen dazu. Auf einem
    Laptop mit 768 px Bildschirmhöhe wäre der untere Teil
    abgeschnitten, und zwar ohne Andeutung: Qt schneidet still ab.

    Genau das ist am 02.12.2026 bei der Cloud-Seite im Assistenten
    passiert, 141 px zu niedrig. Dort wurde es nachträglich behoben;
    hier steht es vorher da.
    """
    rolle = QScrollArea()
    rolle.setWidget(seite)
    rolle.setWidgetResizable(True)
    rolle.setFrameShape(QScrollArea.NoFrame)
    # Waagerecht nie: Text soll umbrechen, nicht seitlich weglaufen.
    rolle.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return rolle


class Scanseite(QWidget):
    """Auflösung, Farbmodus und wohin die Dateien kommen."""

    def __init__(self, einstellungen, eltern=None):
        super().__init__(eltern)
        self.einstellungen = einstellungen

        aufbau = QVBoxLayout(self)

        kasten = QGroupBox("Wie gescannt wird")
        formular = QFormLayout(kasten)
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.aufloesung = auswahlfeld()
        for dpi in AUFLOESUNGEN:
            self.aufloesung.addItem("%d dpi" % dpi, dpi)
        stelle = self.aufloesung.findData(einstellungen.scan.aufloesung)
        self.aufloesung.setCurrentIndex(stelle if stelle >= 0 else 2)
        formular.addRow("Auflösung", self.aufloesung)

        self.modus = auswahlfeld()
        for wert, name in MODI:
            self.modus.addItem(name, wert)
        stelle = self.modus.findData(einstellungen.scan.modus)
        self.modus.setCurrentIndex(stelle if stelle >= 0 else 0)
        formular.addRow("Farbe", self.modus)

        # **Der Drucker war nur in der Einstellungsdatei erreichbar.**
        # Am 05.12.2026 gemeldet: »Copy sendet irgendwas an
        # /usr/bin/lp.« Welcher Drucker das ist, stand nirgends in der
        # Oberfläche — und wer keinen hat, erfuhr es erst beim
        # Tastendruck.
        self.drucker = auswahlfeld()
        self._drucker_fuellen(einstellungen.drucker)
        formular.addRow("Drucker", self.drucker)

        aufbau.addWidget(kasten)

        ablage = QGroupBox("Wohin die Dateien kommen")
        ablageaufbau = QFormLayout(ablage)
        ablageaufbau.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        zeile = QWidget()
        nebeneinander = QHBoxLayout(zeile)
        nebeneinander.setContentsMargins(0, 0, 0, 0)
        self.ordner = QLineEdit(str(einstellungen.ziel_pfad))
        self.ordner.setMinimumWidth(farben.feldbreite(
            self.ordner.fontMetrics(), self.ordner.text()))
        nebeneinander.addWidget(self.ordner, 1)
        self.suchen = QPushButton("Durchsuchen …")
        self.suchen.clicked.connect(self._ordner_waehlen)
        nebeneinander.addWidget(self.suchen)
        ablageaufbau.addRow("Zielordner", zeile)

        self.schema = auswahlfeld()
        for kennung, bezeichnung, _beispiel, erklaerung in namen.SCHEMATA:
            self.schema.addItem(bezeichnung, kennung)
            self.schema.setItemData(self.schema.count() - 1, erklaerung,
                                    Qt.ToolTipRole)
        stelle = self.schema.findData(einstellungen.namensschema)
        self.schema.setCurrentIndex(stelle if stelle >= 0 else 0)
        self.schema.currentIndexChanged.connect(self._vorschau_erneuern)
        ablageaufbau.addRow("Benennung", self.schema)

        self.eigener_name = QLineEdit(einstellungen.eigener_name)
        self.eigener_name.setPlaceholderText("zum Beispiel Rechnung")
        self.eigener_name.textChanged.connect(self._vorschau_erneuern)
        ablageaufbau.addRow("Eigener Name", self.eigener_name)

        self.vorschau = QLabel()
        self.vorschau.setTextInteractionFlags(Qt.TextSelectableByMouse)
        ablageaufbau.addRow("Heißt dann", self.vorschau)

        aufbau.addWidget(ablage)

        # ------------------------------------------- eigene Anschrift
        #
        # **Eigener Kasten, nicht als Zeile ins Formular.** Das Feld
        # gehört nur zu einem von fünf Schemata und braucht drei Zeilen
        # Erklärung; zwischen »Eigener Name« und »Heißt dann« gelesen
        # sähe es aus wie eine Angabe, die immer gilt.
        self.anschriftkasten = QGroupBox("Meine Anschrift (meist nicht nötig)")
        anschriftaufbau = QVBoxLayout(self.anschriftkasten)
        anschriftaufbau.addWidget(Fliesstext(
            "SCANSuite erkennt den Empfänger an seiner Lage im Brief: "
            "Das Anschriftenfeld steht nach DIN 5008 an einem festen "
            "Platz, und wer dort steht, bekommt den Brief. Das gilt "
            "auch für Post, die Sie für andere verwalten.\n\n"
            "Diese Angabe ist nur der Rückfall, wenn sich die Lage "
            "nicht ermitteln lässt — etwa bei einem PDF ohne "
            "Textebene. Eine Zeile je Angabe: Name, Straße, Ort. Sie "
            "bleibt auf diesem Rechner."))
        self.eigene_anschrift = QPlainTextEdit(
            "\n".join(einstellungen.eigene_anschrift))
        self.eigene_anschrift.setPlaceholderText(
            "Vorname Nachname\nStraße und Hausnummer\nPLZ Ort")
        # Vier Zeilen hoch: Name, Straße, Ort und eine zum Weiterschreiben.
        self.eigene_anschrift.setFixedHeight(
            4 * self.eigene_anschrift.fontMetrics().lineSpacing() + 16)
        anschriftaufbau.addWidget(self.eigene_anschrift)
        aufbau.addWidget(self.anschriftkasten)

        self.texthinweis = Fliesstext("")
        aufbau.addWidget(self.texthinweis)

        aufbau.addStretch(1)
        self._vorschau_erneuern()

    def _ordner_waehlen(self):
        gewaehlt = QFileDialog.getExistingDirectory(
            self, "Wohin sollen die Scans?", self.ordner.text() or
            str(Path.home()))
        if gewaehlt:
            self.ordner.setText(gewaehlt)

    def _vorschau_erneuern(self):
        """Zeigt, wie die nächste Datei heißen wird.

        Ein Beispiel sagt mehr als jede Erklärung — und es verhindert,
        dass jemand erst nach dem Scannen merkt, dass der Name nicht
        der ist, den er wollte.
        """
        schema = self.schema.currentData()
        # Bei der Vorgabe ist der eigene Name ohne Wirkung — und beim
        # Lesen aus dem Dokument auch, dort kommt er aus dem Brief. Das
        # Feld auszugrauen sagt das deutlicher als jeder Hinweistext.
        braucht_namen = schema not in (namen.STANDARD,
                                       namen.AUS_DEM_DOKUMENT)
        self.eigener_name.setEnabled(braucht_namen)

        # Umgekehrt beim Anschriftenkasten: Er wirkt nur bei diesem
        # einen Schema.
        aus_dem_dokument = schema == namen.AUS_DEM_DOKUMENT
        self.anschriftkasten.setVisible(aus_dem_dokument)

        beispiel = "<tt>%s.png</tt>" % namen.beispiel(
            schema, self.eigener_name.text())
        if aus_dem_dokument:
            # **Als Beispiel kennzeichnen, nicht als Zusage.** Was
            # wirklich herauskommt, hängt am Brief; wer hier einen
            # festen Namen liest, hält ihn für ausgerechnet.
            beispiel += "  — so etwa, je nach Brief."
        self.vorschau.setText(beispiel)
        self._texthinweis_erneuern(aus_dem_dokument)

    def _texthinweis_erneuern(self, aus_dem_dokument):
        """Sagen, dass dieses Schema die Texterkennung braucht.

        **Sonst scheitert es stumm.** Ohne erkannten Text gibt es
        nichts zu lesen, und jede Datei hieße weiter wie in der
        Vorgabe — wer den Zusammenhang nicht kennt, hält die
        Einstellung für wirkungslos.
        """
        if not aus_dem_dokument:
            self.texthinweis.hide()
            return

        if not texterkennung.pruefe().bereit:
            self.texthinweis.setText(
                "Dafür fehlt die Texterkennung. Ohne sie bleibt es bei "
                "der Vorgabe »Scan-Datum-Uhrzeit«. Nachrüsten lässt "
                "sie sich im Reiter »Texterkennung«.")
            self.texthinweis.setStyleSheet(farben.stil(False))
        elif not self.einstellungen.texterkennung:
            self.texthinweis.setText(
                "Dafür muss die Texterkennung eingeschaltet sein — im "
                "Reiter »Texterkennung«. Solange sie aus ist, bleibt "
                "es bei der Vorgabe »Scan-Datum-Uhrzeit«.")
            self.texthinweis.setStyleSheet(farben.stil(False))
        else:
            self.texthinweis.setText(
                "Wird in einem Scan kein Absender oder kein Datum "
                "erkannt, behält die Datei den Namen aus der Vorgabe. "
                "Das ist kein Fehler: Ein Lieferschein oder eine "
                "Zeichnung hat keinen Briefkopf.")
            self.texthinweis.setStyleSheet("")
        self.texthinweis.show()

    def _drucker_fuellen(self, eingestellt):
        """Das Auswahlfeld mit den Druckern aus CUPS füllen.

        **Der erste Eintrag ist der Standarddrucker**, nicht ein
        leeres Feld: Wer sich nie damit befasst hat, soll das auch
        nicht müssen — CUPS weiß, welcher gemeint ist.

        Ist keiner eingerichtet, steht das im Feld und nicht als
        Fehler beim Tastendruck. Die Aktion »Kopie an den Drucker«
        erklärt dann, was zu tun ist.
        """
        from ..ausfuehrung import drucker_liste

        self.drucker.addItem("Standarddrucker von CUPS", "")
        gefunden = drucker_liste()
        for name in gefunden:
            self.drucker.addItem(name, name)

        if not gefunden:
            self.drucker.clear()
            self.drucker.addItem("Kein Drucker eingerichtet", "")
            self.drucker.setEnabled(False)
            self.drucker.setToolTip(
                "SCANSuite schickt Scans an CUPS, die "
                "Druckerverwaltung Ihres Systems. Dort ist kein "
                "Drucker angelegt — das geht in den "
                "Systemeinstellungen oder unter localhost:631.")
            return

        stelle = self.drucker.findData(eingestellt)
        self.drucker.setCurrentIndex(stelle if stelle >= 0 else 0)

    def uebernehmen(self):
        self.einstellungen.scan.aufloesung = self.aufloesung.currentData()
        self.einstellungen.scan.modus = self.modus.currentData()
        self.einstellungen.drucker = self.drucker.currentData() or ""
        self.einstellungen.zielordner = self.ordner.text().strip()
        self.einstellungen.namensschema = self.schema.currentData()
        self.einstellungen.eigener_name = namen.saeubere(
            self.eigener_name.text())
        self.einstellungen.eigene_anschrift = [
            zeile.strip()
            for zeile in self.eigene_anschrift.toPlainText().splitlines()
            if zeile.strip()]


class Texterkennungsseite(QWidget):
    """Texterkennung — optional, und das steht auch da."""

    def __init__(self, einstellungen, lage, eltern=None):
        super().__init__(eltern)
        self.einstellungen = einstellungen

        aufbau = QVBoxLayout(self)
        aufbau.addWidget(Fliesstext(
            "Die Texterkennung legt den erkannten Text als unsichtbare "
            "Ebene in das PDF. Das Bild bleibt unverändert — das "
            "Dokument wird nur durchsuchbar.<br><br>"
            "<b>Sie wirkt nur bei PDF.</b> Also bei den Tasten "
            "<i>PDF abschließen</i> und <i>Als Anhang an "
            "Thunderbird</i>. Wer <i>Scannen und ablegen</i> benutzt, "
            "bekommt eine Bilddatei — die kann keinen Text tragen."))

        kasten = QGroupBox("Texterkennung")
        formular = QFormLayout(kasten)
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.an = QCheckBox("Gescannte PDF durchsuchbar machen")
        self.an.setChecked(einstellungen.texterkennung and lage.bereit)
        self.an.setEnabled(lage.bereit)
        formular.addRow(self.an)

        self.sprache = auswahlfeld()
        for kuerzel, name in lage.sprachen:
            self.sprache.addItem(name, kuerzel)
        stelle = self.sprache.findData(einstellungen.texterkennung_sprache)
        if stelle >= 0:
            self.sprache.setCurrentIndex(stelle)
        self.sprache.setEnabled(lage.bereit)
        formular.addRow("Sprache", self.sprache)

        aufbau.addWidget(kasten)

        self.zustand = Fliesstext(lage.meldung)
        self.zustand.setStyleSheet(farben.stil(lage.bereit))
        aufbau.addWidget(self.zustand)

        # **Ein Knopf, kein Befehl zum Abtippen.** Wer SCANSuite auf
        # einem fertigen System vorfindet, soll nicht erst ein Terminal
        # suchen müssen — das ist die Stelle, an der jemand aufhört.
        knopfzeile = QHBoxLayout()
        self.nachruesten = QPushButton("Fehlendes nachrüsten …")
        self.nachruesten.clicked.connect(self._nachruesten)
        knopfzeile.addWidget(self.nachruesten)

        self.entfernen = QPushButton("Texterkennung entfernen …")
        self.entfernen.setToolTip(
            "Entfernt nur, was SCANSuite selbst geholt hat. "
            "Systempakete bleiben unangetastet.")
        self.entfernen.clicked.connect(self._entfernen)
        knopfzeile.addWidget(self.entfernen)
        knopfzeile.addStretch(1)
        aufbau.addLayout(knopfzeile)

        self._knoepfe_richten(lage)
        aufbau.addStretch(1)

    def _knoepfe_richten(self, lage):
        """Nachrüsten zeigen, wenn etwas fehlt; Entfernen, wenn etwas
        von uns da ist. Beides kann gleichzeitig zutreffen."""
        from .. import nachruesten as nachruest_modul

        self.nachruesten.setVisible(not lage.bereit)
        self.entfernen.setVisible(
            bool(nachruest_modul.entfernbar(nachruest_modul.ALLE)))

    def _nachruesten(self):
        from .nachruesten import fehlendes_nachruesten

        fehlendes_nachruesten(self)
        self._neu_erheben()

    def _entfernen(self):
        from .nachruesten import texterkennung_entfernen

        texterkennung_entfernen(self)
        self._neu_erheben()

    def _neu_erheben(self):
        """Die Lage neu feststellen — nachgesehen, nicht geglaubt."""
        lage = texterkennung.pruefe()
        self.zustand.setText(lage.meldung)
        self.zustand.setStyleSheet(farben.stil(lage.bereit))
        self._knoepfe_richten(lage)
        self.an.setEnabled(lage.bereit)
        self.sprache.setEnabled(lage.bereit)
        if not lage.bereit:
            self.an.setChecked(False)
        if lage.bereit and self.sprache.count() == 0:
            for kuerzel, name in lage.sprachen:
                self.sprache.addItem(name, kuerzel)

    def uebernehmen(self):
        self.einstellungen.texterkennung = self.an.isChecked()
        if self.sprache.currentData():
            self.einstellungen.texterkennung_sprache = \
                self.sprache.currentData()


class Hauptfenster(QMainWindow):
    """Das Fenster von SCANSuite."""

    def __init__(self, scanner, einstellungen, ocr_lage, eltern=None):
        super().__init__(eltern)
        self.scanner = scanner
        self.einstellungen = einstellungen

        self.setWindowTitle("SCANSuite")

        # Werden von `ui/app.py` gesetzt, sobald es einen Dienst gibt.
        # Ohne Dienst bleiben sie wirkungslos - dann hält auch niemand
        # den Scanner fest.
        self.dienst_anhalten = sofort_weiter
        """Wird von `ui.app` überschrieben. Die Vorgabe nimmt ein
        Argument, weil der Assistent einen Rückruf übergibt — siehe
        `app.Anwendung._dienst_anhalten`."""
        self.dienst_starten = lambda: None
        # Wird von `ui/app.py` gesetzt. Ohne Tray beendet das Schließen
        # das Programm, dann wäre der Hinweis schlicht falsch.
        self._laeuft_im_tray = False

        mitte = QWidget()
        aufbau = QVBoxLayout(mitte)
        aufbau.setContentsMargins(0, 0, 0, 0)
        aufbau.setSpacing(0)

        aufbau.addWidget(self._kopf(scanner))

        inhalt = QWidget()
        innen = QVBoxLayout(inhalt)

        self.reiter = QTabWidget()
        self.tastenseite = Tastenseite(scanner, einstellungen)
        self.scanseite = Scanseite(einstellungen)
        self.cloudseite = Cloudseite(einstellungen)
        self.ocrseite = Texterkennungsseite(einstellungen, ocr_lage)
        self.reiter.addTab(self.tastenseite, "Tasten")
        self.reiter.addTab(_rollbar(self.scanseite), "Scannen")
        self.reiter.addTab(self.cloudseite, "Cloud")
        self.reiter.addTab(self.ocrseite, "Texterkennung")
        innen.addWidget(self.reiter)

        knoepfe = QHBoxLayout()
        self.hilfe = QPushButton("Hilfe")
        self.hilfe.setToolTip("Das Handbuch — auch mit F1")
        self.hilfe.clicked.connect(self._hilfe)
        knoepfe.addWidget(self.hilfe)

        self.einrichten = QPushButton("Einrichtung wiederholen …")
        self.einrichten.setToolTip(
            "Führt Schritt für Schritt durch alle Einstellungen, "
            "mit Testscan am Ende.")
        self.einrichten.clicked.connect(self._einrichten)
        knoepfe.addWidget(self.einrichten)
        knoepfe.addStretch(1)
        self.schliessen = QPushButton("Schließen")
        self.speichern = QPushButton("Speichern")
        self.speichern.setDefault(True)
        knoepfe.addWidget(self.schliessen)
        knoepfe.addWidget(self.speichern)
        innen.addLayout(knoepfe)

        aufbau.addWidget(inhalt, 1)
        self.setCentralWidget(mitte)

        leiste = QStatusBar()
        leiste.showMessage(self._zustandstext(scanner))
        self.setStatusBar(leiste)

        self.speichern.clicked.connect(self._speichern)
        self.schliessen.clicked.connect(self.close)

        # Bindet die Mindestgröße dauerhaft ans Layout: Wächst der Text,
        # weil jemand die Schrift vergrößert, wächst das Fenster mit.
        aufbau.setSizeConstraint(QLayout.SetMinimumSize)

        # Am Fenster festhalten: Ein QShortcut, auf den niemand mehr
        # zeigt, wird weggeräumt - und dann tut F1 nichts mehr.
        self._f1 = hilfe_modul.f1_verbinden(self)

    def _kopf(self, scanner):
        kopf = QWidget()
        kopf.setObjectName("kopfbereich")
        aufbau = QHBoxLayout(kopf)

        if scanner is None:
            titel = QLabel("<b>Kein Scanner gefunden</b>")
        else:
            titel = QLabel("<b>%s</b>" % scanner.name)
            titel.setToolTip(scanner.kennung)
        aufbau.addWidget(titel)
        aufbau.addStretch(1)

        self.zustand = QLabel(
            "lauscht auf Tasten" if scanner else "kein Gerät")
        self.zustand.setStyleSheet(farben.stil(scanner is not None))
        aufbau.addWidget(self.zustand)
        return kopf

    @staticmethod
    def _zustandstext(scanner):
        if scanner is None:
            return "Kein Gerät — Einstellungen lassen sich trotzdem ändern."
        anzahl = len(scanner.profil.tasten)
        return "%d Tasten erkannt · Profil %s%s" % (
            anzahl, scanner.profil.kennung,
            "" if scanner.profil.bestaetigt else " (ungeprüft)")

    def _hilfe(self):
        """Das Kapitel zeigen, das zum offenen Reiter passt.

        Wer auf der Texterkennungsseite nicht weiterkommt, sucht nicht
        das Inhaltsverzeichnis, sondern diesen einen Abschnitt.
        """
        hilfe_modul.hilfe_zeigen(self, kapitel=self._kapitel_zum_reiter())

    def _kapitel_zum_reiter(self):
        return {0: 1, 1: 2, 2: 4, 3: 3}.get(self.reiter.currentIndex(), 0)

    def _einrichten(self):
        from .assistent import Einrichtungsassistent

        assistent = Einrichtungsassistent(
            self.einstellungen, self,
            dienst_anhalten=self.dienst_anhalten,
            dienst_starten=self.dienst_starten)
        if assistent.exec():
            self.statusBar().showMessage(
                "Einrichtung gespeichert. Für die neue Tastenbelegung "
                "SCANSuite bitte neu starten.", 0)

    def closeEvent(self, ereignis):
        """Beim ersten Schließen erklären, dass das nicht beendet.

        **Sonst entstehen unbemerkt mehrere Instanzen.** Am 01.12.2026
        liefen vier gleichzeitig, weil jedes »neu starten« eine weitere
        erzeugte — das Fenster war ja scheinbar zu. Die erste hielt
        dabei den Scanner fest, und der Fehler zeigte sich an ganz
        anderer Stelle.

        Seitdem verhindert die Einmalwache die zweite Instanz. Der
        Hinweis bleibt trotzdem: Wer das Fenster schließt und glaubt,
        das Programm sei beendet, wundert sich sonst, warum die Tasten
        weiter scannen.
        """
        if not self.einstellungen.schliesshinweis_gezeigt:
            QMessageBox.information(self, *self._schliesshinweis())
            self.einstellungen.schliesshinweis_gezeigt = True
            try:
                einstellungen_modul.speichere(self.einstellungen)
            except OSError:
                # Ein nicht gemerkter Hinweis ist kein Grund, das
                # Schließen zu verhindern.
                pass
        super().closeEvent(ereignis)

    def _schliesshinweis(self):
        """Titel und Text — je nachdem, was das Schließen bewirkt.

        **Ohne Symbolablage beendet das Schließen das Programm**, und
        damit den Tastendienst. GNOME hat ohne Erweiterung keine; wer
        dort das Fenster zuklickt, stünde vor einem Scanner, dessen
        Tasten plötzlich nichts mehr tun — ohne ein Wort dazu.

        Bis zum 03.12.2026 kam der Hinweis **nur** mit Tray. Also
        genau dort nicht, wo er gebraucht wird: Mit Tray läuft es ja
        weiter, ohne Tray ist es weg.
        """
        if self._laeuft_im_tray:
            return ("SCANSuite läuft weiter",
                    "SCANSuite läuft im Hintergrund weiter und hört auf "
                    "die Tasten Ihres Scanners — dafür ist es da.\n\n"
                    "Sie erreichen es über das Symbol in der Leiste. "
                    "Dort lässt es sich auch anhalten (damit ein "
                    "anderes Scanprogramm an das Gerät kommt) oder "
                    "beenden.\n\n"
                    "Dieser Hinweis kommt nur dieses eine Mal.")
        return ("SCANSuite wird beendet",
                "Ihre Arbeitsumgebung hat keine Ablage für Symbole — "
                "unter GNOME ist das der Normalfall. SCANSuite kann "
                "sich dort nicht verstecken, und deshalb **beendet "
                "das Schließen dieses Fensters das Programm**.\n\n"
                "Die Tasten Ihres Scanners reagieren dann nicht mehr.\n\n"
                "Soll SCANSuite im Hintergrund laufen, richten Sie es "
                "als Dienst ein — im Quellverzeichnis:\n\n"
                "    ./install.sh --nur-mit-scanner\n\n"
                "Dann startet es von selbst, sobald ein Scanner "
                "angesteckt wird, und läuft ohne Fenster weiter.\n\n"
                "Dieser Hinweis kommt nur dieses eine Mal.")

    def _speichern(self):
        for seite in (self.tastenseite, self.scanseite, self.cloudseite,
                      self.ocrseite):
            seite.uebernehmen()
        ziel = einstellungen_modul.speichere(self.einstellungen)
        self.statusBar().showMessage("Gespeichert in %s" % ziel, 5000)
