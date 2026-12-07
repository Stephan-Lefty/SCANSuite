"""Die geführte Einrichtung.

Acht Schritte: Voraussetzungen — Scanner suchen — Tasten erkennen —
Tasten zuordnen — Ablage — Cloud — Auflösung — Testscan.

Sieben davon sind Stephans Vorgabe vom 01.12.2026; die Cloud kam am
selben Tag dazu und ist der einzige Schritt, den man ohne jede Eingabe
überspringen kann.

**Die Ersteinrichtung ist der Moment, in dem Vertrauen entsteht.**
Deshalb hier lieber ausführlich als knapp, kein Fachjargon, und nichts
behaupten, was die Oberfläche nicht auch zeigt.

Der dritte Schritt ist der eigentliche Grund für diesen Assistenten:
Bei einem bekannten Gerät zeigt er nur, was er gefunden hat. Bei einem
unbekannten lernt er die Tasten an — und erst das macht SCANSuite zu
einem Programm für alle Scanner statt für die, die wir kennen.
"""

import logging
from dataclasses import replace

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea,
    QVBoxLayout, QWizard, QWizardPage,
)

from .. import aktionen as aktionen_modul
from .. import betriebsart
from .. import anlernen as anlern_modul
from .. import einstellungen as einstellungen_modul
from .. import eigeneprofile as eigeneprofile_modul
from .. import namen as namen_modul
from .. import nachruesten as nachruest_modul
from .. import texterkennung
from ..tasten import profile as profile_modul
from ..tasten.geraete import Scanner, finde_scanner
from ..tasten.usb import UsbFehler
from . import farben
from . import hilfe as hilfe_modul
from .arbeit import Scanfaden, Tastenfaenger, sofort_weiter
from .cloudseite import Cloudseite
from .fenster import AUFLOESUNGEN, MODI, auswahlfeld
from .fliesstext import Fliesstext

logger = logging.getLogger(__name__)

#: Wie groß die Vorschau des Testscans höchstens wird.
VORSCHAUBREITE = 360

#: Wie breit und hoch der Assistent mindestens aufgeht — **in Zeichen
#: und Zeilen, nicht in Bildpunkten.**
#:
#: Eine feste Pixelzahl sitzt falsch, sobald jemand die Schrift ändert.
#: Gemessen am 01.12.2026: Bei 16 pt verlangte die Scanseite 530 Punkte
#: Breite, während das Fenster mit 524 aufging — rechts fehlte das Ende
#: jeder Zeile. Das trifft ausgerechnet die, die die Schrift vergrößert
#: haben, um besser zu lesen.
#:
#: 78 Zeichen sind zugleich eine gute Zeilenlänge für Fließtext; alles
#: darüber liest sich schlechter, nicht besser.
BREITE_ZEICHEN = 78
HOEHE_ZEILEN = 28

#: Wie viel vom Bildschirm der Assistent höchstens einnehmen darf.
#: Ohne diesen Deckel wächst er bei sehr großer Schrift über den Rand
#: hinaus — und dann sind die Knöpfe unten nicht mehr erreichbar.
HOECHSTANTEIL = 0.9


def auf_inhalt_begrenzen(liste, mindestens=3):
    """Gibt einer Liste die Höhe ihrer Einträge, nicht die des Layouts.

    Qt lässt ein QListWidget wachsen, soweit Platz da ist. Bei drei
    Einträgen steht dann der Platz für zehn leer — und ein halbleeres
    Fenster liest sich wie ein kaputtes.

    `mindestens` hält etwas Luft frei, damit die Liste nicht bei jedem
    neuen Eintrag springt.
    """
    zeilen = max(liste.count(), mindestens)
    hoehe = liste.sizeHintForRow(0) if liste.count() else \
        liste.fontMetrics().height() + 6
    rahmen = 2 * liste.frameWidth() + 4
    liste.setFixedHeight(hoehe * zeilen + rahmen)


class Seite(QWizardPage):
    """Gemeinsames für alle Seiten."""

    def __init__(self, assistent, titel, untertitel=""):
        super().__init__()
        self.assistent = assistent
        self.setTitle(titel)
        if untertitel:
            self.setSubTitle(untertitel)


# --------------------------------------------------------- 1. Voraussetzungen


class VoraussetzungsSeite(Seite):
    """Was da ist und was fehlt — bevor irgendetwas anderes passiert."""

    def __init__(self, assistent):
        super().__init__(
            assistent, "Willkommen bei SCANSuite",
            "Zuerst sehe ich nach, ob alles da ist.")
        aufbau = QVBoxLayout(self)
        aufbau.addWidget(Fliesstext(
            "SCANSuite belegt die Tasten Ihres Scanners mit "
            "Funktionen: scannen und ablegen, ein mehrseitiges PDF "
            "sammeln, kopieren oder als Anhang verschicken."))

        self.liste = QListWidget()
        aufbau.addWidget(self.liste)

        self.nachruestknopf = QPushButton("Fehlendes nachrüsten …")
        self.nachruestknopf.clicked.connect(self._nachruesten)
        aufbau.addWidget(self.nachruestknopf)

        self.hinweis = Fliesstext("")
        aufbau.addWidget(self.hinweis)

    def initializePage(self):
        self._pruefen()

    def _eintrag(self, gut, text, nebensatz=""):
        zeichen = "✓" if gut else "○"
        eintrag = QListWidgetItem("%s  %s" % (zeichen, text))
        if nebensatz:
            eintrag.setToolTip(nebensatz)
        if not gut:
            eintrag.setForeground(Qt.GlobalColor.gray)
        self.liste.addItem(eintrag)

    def _pruefen(self):
        self.liste.clear()
        lage = texterkennung.pruefe()

        # Ohne libusb keine Tasten, ohne libsane kein Scan - beides
        # zeigt sich erst beim Laden.
        usb_da, usb_grund = self._bibliothek("tasten")
        sane_da, sane_grund = self._bibliothek("scannen")

        self._eintrag(usb_da, "Zugriff auf die Scannertasten (libusb)",
                      usb_grund)
        self._eintrag(sane_da, "Scannen (libsane)", sane_grund)
        self._eintrag(lage.bereit, "Texterkennung (freiwillig)",
                      lage.meldung)

        fehlt = nachruest_modul.fehlendes()
        self.nachruestknopf.setVisible(bool(fehlt)
                                       and not nachruest_modul.warum_nicht())

        if not usb_da or not sane_da:
            self.hinweis.setText(
                "Ohne diese Bibliotheken kann SCANSuite nicht arbeiten. "
                "Sie gehören zu jedem Linux, auf dem gescannt wird.")
            self.hinweis.setStyleSheet(farben.stil(False))
        elif fehlt:
            self.hinweis.setText(
                "Die Texterkennung ist freiwillig — alles andere "
                "arbeitet auch ohne sie. Sie lässt sich jederzeit "
                "nachrüsten.")
            self.hinweis.setStyleSheet("")
        else:
            self.hinweis.setText("Alles da.")
            self.hinweis.setStyleSheet(farben.stil(True))

        auf_inhalt_begrenzen(self.liste)
        self._bereit = usb_da and sane_da
        self.completeChanged.emit()

    @staticmethod
    def _bibliothek(welche):
        try:
            if welche == "tasten":
                from ..tasten.usb import lade_libusb
                _, pfad = lade_libusb()
            else:
                from ..scannen.sane import lade_libsane
                _, pfad = lade_libsane()
            return True, pfad
        except Exception as fehler:
            return False, str(fehler)

    def _nachruesten(self):
        from .nachruesten import fehlendes_nachruesten

        fehlendes_nachruesten(self)
        self._pruefen()

    def isComplete(self):
        return getattr(self, "_bereit", False)


# ------------------------------------------------------------ 2. Scanner


class ScannerSeite(Seite):
    """Welches Gerät."""

    def __init__(self, assistent):
        super().__init__(assistent, "Scanner suchen",
                         "Welches Gerät soll SCANSuite bedienen?")
        aufbau = QVBoxLayout(self)
        self.text = Fliesstext("")
        aufbau.addWidget(self.text)

        self.liste = QListWidget()
        self.liste.currentRowChanged.connect(self._gewaehlt)
        aufbau.addWidget(self.liste)

        self.nochmal = QPushButton("Noch einmal suchen")
        self.nochmal.clicked.connect(self._suchen)
        aufbau.addWidget(self.nochmal)

        self.gefunden = []

    def initializePage(self):
        self._suchen()

    def _suchen(self):
        self.liste.clear()
        try:
            # Ohne Interrupt-Endpunkt gibt es keine Tasten zu hören —
            # ein solches Gerät kann SCANSuite nicht bedienen.
            self.gefunden = [s for s in finde_scanner() if s.meldet_tasten]
        except UsbFehler as fehler:
            self.gefunden = []
            self.text.setText("Die Suche ist gescheitert: %s" % fehler)
            self.text.setStyleSheet(farben.stil(False))
            self.completeChanged.emit()
            return

        if not self.gefunden:
            self.text.setText(
                "Kein Scanner mit Tasten gefunden.<br><br>"
                "Hängt das Gerät am USB und ist es eingeschaltet? "
                "Wenn ja, reichen vermutlich die Rechte nicht — unter "
                "Linux gehört der Scanner je nach Distribution der "
                "Gruppe <tt>lp</tt>, <tt>scanner</tt> oder "
                "<tt>plugdev</tt>. Nach einer Änderung daran müssen "
                "Sie sich einmal ab- und wieder anmelden.")
            self.text.setStyleSheet(farben.stil(False))
        else:
            self.text.setText(
                "Gefunden. Bei mehreren Geräten wählen Sie bitte eines.")
            self.text.setStyleSheet("")
            for scanner in self.gefunden:
                self.liste.addItem("%s  (%s)"
                                   % (scanner.name, self._einordnung(scanner)))
            self.liste.setCurrentRow(0)
        auf_inhalt_begrenzen(self.liste, mindestens=2)
        self.completeChanged.emit()

    @staticmethod
    def _einordnung(scanner):
        """In welchem der drei Fälle dieses Gerät steht.

        **Drei, nicht zwei.** Seit die Suche nicht mehr nur nach
        Canon fragt, stehen hier auch Geräte, die nur den
        Klassenfilter überstanden haben — eine Kamera etwa. Die als
        »unbekannter Scanner« auszugeben wäre eine Behauptung; wer
        darauf klickt und anlernt, wartet auf Tastendrücke, die nie
        kommen.
        """
        if scanner.profil.bestaetigt:
            return "bekanntes Gerät"
        if scanner.sicher_erkannt:
            return ("bekanntes Gerät, Profil ungeprüft — bitte melden, "
                    "ob die Tasten stimmen")
        return ("unbekannt — könnte ein Scanner sein; die Tasten "
                "werden gleich angelernt")

    def _gewaehlt(self, zeile):
        if 0 <= zeile < len(self.gefunden):
            self.assistent.scanner = self.gefunden[zeile]
        self.completeChanged.emit()

    def isComplete(self):
        return self.assistent.scanner is not None


# -------------------------------------------------------------- 3. Tasten


class TastenSeite(Seite):
    """Welche Tasten das Gerät hat — bekannt oder angelernt."""

    def __init__(self, assistent):
        super().__init__(assistent, "Die Tasten Ihres Scanners",
                         "Welche Tasten hat das Gerät?")
        aufbau = QVBoxLayout(self)
        self.text = Fliesstext("")
        aufbau.addWidget(self.text)

        self.liste = QListWidget()
        aufbau.addWidget(self.liste)

        zeile = QHBoxLayout()
        self.namensfeld = QLineEdit()
        self.namensfeld.setPlaceholderText(
            "Aufschrift der Taste, zum Beispiel COPY")
        zeile.addWidget(self.namensfeld, 1)
        self.lernknopf = QPushButton("Taste aufnehmen")
        self.lernknopf.clicked.connect(self._aufnehmen)
        zeile.addWidget(self.lernknopf)
        aufbau.addLayout(zeile)

        self.stand = Fliesstext("")
        aufbau.addWidget(self.stand)

        # **Vor dem ersten Tastendruck, nicht danach.** Siehe
        # `_aussicht_zeigen`.
        self.aussicht = Fliesstext("")
        self.aussicht.setVisible(False)
        aufbau.addWidget(self.aussicht)

        # **Der Weg für alle, deren Gerät schon jemand gemessen hat.**
        # Anlernen ist das Mittel der Wahl für ein unbekanntes Gerät —
        # aber wer dasselbe Modell wie ein anderer hat, soll die Arbeit
        # nicht wiederholen müssen. Die USB-Kennung trifft nicht immer:
        # Manche Hersteller vergeben für dieselbe Mechanik mehrere.
        self.fertigkasten = QGroupBox("Oder: Ein geprüftes Profil nehmen")
        innen = QVBoxLayout(self.fertigkasten)
        innen.addWidget(Fliesstext(
            "Diese Geräte hat jemand an echter Hardware nachgemessen. "
            "Steht Ihr Modell dabei, können Sie das Profil übernehmen, "
            "statt die Tasten einzeln anzulernen."))

        zeile2 = QHBoxLayout()
        self.fertigfeld = auswahlfeld()
        self._fertige_fuellen()
        zeile2.addWidget(self.fertigfeld, 1)
        self.fertigknopf = QPushButton("Übernehmen")
        self.fertigknopf.clicked.connect(self._fertiges_uebernehmen)
        zeile2.addWidget(self.fertigknopf)
        innen.addLayout(zeile2)
        aufbau.addWidget(self.fertigkasten)

        self.faenger = None
        self.proben = []

    def _fertige_fuellen(self):
        """Die geprüften Profile eintragen, nach Hersteller gruppiert.

        Die Hersteller stehen als nicht wählbare Zwischenzeile darin —
        eine flache Liste aus zwanzig Modellen liest sich sonst wie
        eine Fehlermeldung.
        """
        from PySide6.QtGui import QStandardItem

        self.fertigfeld.addItem("— bitte wählen —", None)
        for hersteller, profile in profile_modul.nach_hersteller():
            self.fertigfeld.addItem(hersteller, None)
            stelle = self.fertigfeld.count() - 1
            eintrag = self.fertigfeld.model().item(stelle)
            if isinstance(eintrag, QStandardItem):
                eintrag.setEnabled(False)
            for profil in profile:
                self.fertigfeld.addItem("    %s" % profil.typ, profil.kennung)
                self.fertigfeld.setItemData(
                    self.fertigfeld.count() - 1,
                    "%d Tasten: %s" % (len(profil.tasten),
                                       ", ".join(t.name for t in profil.tasten)),
                    Qt.ToolTipRole)

    def _fertiges_uebernehmen(self):
        """Das gewählte Profil für dieses Gerät festhalten.

        **Gespeichert wird es unter der echten USB-Kennung dieses
        Geräts**, nicht unter der des Vorbilds. Sonst griffe es beim
        nächsten Start nicht.
        """
        kennung = self.fertigfeld.currentData()
        if not kennung:
            self.stand.setText("Bitte erst ein Modell auswählen.")
            self.stand.setStyleSheet(farben.stil(False))
            return

        vorbild = next((p for p in profile_modul.ALLE_PROFILE
                        if p.kennung == kennung), None)
        if vorbild is None:            # pragma: no cover
            return

        scanner = self.assistent.scanner
        uebernommen = replace(
            vorbild,
            produkte=(scanner.geraet.produkt_id,),
            # **Nicht als bestätigt ausgeben.** Gemessen wurde an einem
            # anderen Exemplar; ob es hier trägt, zeigt erst der
            # Testscan am Ende.
            bestaetigt=False,
            anmerkung=(vorbild.anmerkung + " Übernommen vom Profil »%s«."
                       % vorbild.bezeichnung).strip())
        scanner.profil = uebernommen
        eigeneprofile_modul.speichere(uebernommen,
                                      scanner.geraet.hersteller_id,
                                      scanner.geraet.produkt_id)
        self.initializePage()
        self.stand.setText(
            "Profil »%s« übernommen. Ob es trägt, zeigt der Testscan "
            "am Ende — und die Tasten im nächsten Schritt."
            % vorbild.bezeichnung)
        self.stand.setStyleSheet(farben.stil(True))
        self.completeChanged.emit()

    def initializePage(self):
        """**Vier Fälle, und jeder bekommt eine eigene Seite.**

        Bis zum 05.12.2026 gab es zwei: bekanntes Profil oder
        anlernen. Wer ein Gerät hatte, das seine Tasten nicht am
        USB-Endpunkt meldet, landete beim Anlernen und wartete dort
        auf Pakete, die nie kommen — drei von vier Anwendern ging es
        so.

        Jetzt wird **zuerst gemessen**, was das Gerät hergibt, und
        danach entschieden. Das kostet ein Öffnen des Geräts und ist
        es wert: Die Alternative ist, den Anwender zehn Minuten lang
        Tasten drücken zu lassen, die nichts auslösen können.
        """
        scanner = self.assistent.scanner
        self.liste.clear()
        self.proben = []

        art, tasten, gemessen = self._betriebsart_messen(scanner)
        self.assistent.betriebsart = art
        self.assistent.betriebsart_gemessen = gemessen

        if art == betriebsart.SENSORTASTEN:
            self._zeige_sensortasten(scanner, tasten)
        elif art == betriebsart.OHNE_TASTEN and gemessen:
            self._zeige_ohne_tasten(scanner)
        elif art == betriebsart.OHNE_TASTEN:
            self._zeige_nicht_messbar(scanner)
        elif scanner.profil.tasten and scanner.profil.bestaetigt:
            self._zeige_bekannte(scanner)
        else:
            self._zeige_anlernen(scanner)
        self._aussicht_zeigen(scanner)

    def _betriebsart_messen(self, scanner):
        """Was dieses Gerät hergibt — am Gerät gefragt, nicht geraten.

        Gibt `(betriebsart, tasten, gemessen)` zurück. `tasten` ist nur
        bei `SENSORTASTEN` gefüllt.

        **`gemessen` ist der wichtigste Rückgabewert.** Er
        unterscheidet »nachgesehen, es gibt keinen Weg« von »konnte
        nicht nachsehen«. Ohne ihn sagte die Seite in beiden Fällen
        »Ihr Scanner gibt seine Tasten nicht her« — eine Behauptung
        über ein Gerät, das gar nicht gefragt wurde. Aufgefallen am
        05.12.2026 beim Durchspielen der Seite, als ein Gerätename
        nicht zuzuordnen war.

        **Ein Fehler hier darf die Einrichtung nicht aufhalten.**
        Antwortet SANE nicht — etwa weil der Dienst gerade läuft und
        das Gerät hält —, bleibt es beim bisherigen Verhalten: Wer
        einen Interrupt-Endpunkt hat, lernt an.
        """
        from .. import tastensensor
        from ..scannen import sane as sanemodul
        from ..tastenaussicht import sane_name_fuer_geraet

        try:
            with sanemodul.SaneSitzung() as sitzung:
                name = sane_name_fuer_geraet(scanner.geraet,
                                             sitzung.geraete())
                if not name:
                    raise RuntimeError("SANE kennt dieses Gerät nicht")

                # Den Namen nachtragen, den SANE kennt — siehe
                # `Scanner.name`.
                from ..tastenaussicht import sane_modell_fuer
                self.assistent.scanner = scanner.mit_sane_modell(
                    sane_modell_fuer(scanner.geraet, sitzung.geraete()))
                scanner = self.assistent.scanner
                with sitzung.oeffne(name) as offen:
                    wege = betriebsart.moeglich_im_dienst(
                        scanner.geraet, offen)
                    tasten = (tastensensor.als_tasten(offen)
                              if wege[0] == betriebsart.SENSORTASTEN
                              else ())
                    return wege[0], tasten, True
        except Exception:
            logger.info("Betriebsart nicht messbar", exc_info=True)
            wege = betriebsart.moeglich_im_dienst(
                scanner.geraet, None)
            return wege[0], (), False

    def _zeige_sensortasten(self, scanner, tasten):
        """Die Tasten, die der Treiber selbst nennt.

        **Hier gibt es nichts anzulernen.** Der Treiber führt jede
        Taste als eigene Option, mit Namen und Beschriftung — das
        Raten entfällt, und der Anwender muss nichts drücken.

        Am 05.12.2026 an einer CanoScan LiDE 35 belegt: vier Tasten,
        25 Tastendrücke, alle einzeln erkannt.
        """
        self.assistent.erkannte_tasten = tasten
        self.text.setText(
            "<b>Ihr Scanner meldet seine Tasten über den "
            "Treiber.</b> SCANSuite hat sie dort gefunden — anlernen "
            "müssen Sie nichts.<br><br>"
            "Im nächsten Schritt legen Sie fest, was jede Taste tun "
            "soll.<br><br>"
            "<b>Eines sollten Sie wissen:</b> Auf diesem Weg hält "
            "SCANSuite den Scanner belegt, solange es auf Tasten "
            "wartet. Wollen Sie mit einem anderen Programm scannen, "
            "halten Sie SCANSuite über das Symbol in der Leiste kurz "
            "an.")
        self.text.setStyleSheet(farben.stil(True))
        for nummer, taste in enumerate(tasten, 1):
            self.liste.addItem("%d.  %s  (Option »%s«)"
                               % (nummer, taste.name, taste.code))
        auf_inhalt_begrenzen(self.liste)
        self.namensfeld.setVisible(False)
        self.lernknopf.setVisible(False)
        self.fertigkasten.setVisible(False)
        self.stand.setText(
            "%d Tasten gefunden." % len(tasten) if tasten else "")
        self.completeChanged.emit()

    def _zeige_nicht_messbar(self, scanner):
        """Wenn SCANSuite das Gerät nicht fragen konnte.

        **Der Unterschied zu `_zeige_ohne_tasten` ist wichtig.** Dort
        steht »Ihr Gerät gibt seine Tasten nicht her« — eine Aussage
        über das Gerät. Hier ist nicht das Gerät das Problem, sondern
        dass SCANSuite nicht herankam; das zu vermischen hieße, dem
        Anwender etwas über seine Hardware zu erzählen, was niemand
        geprüft hat.

        Der häufigste Grund steht gleich dabei: SCANSuite läuft schon
        und hält den Scanner.
        """
        self.assistent.erkannte_tasten = ()
        self.text.setText(
            "<b>SCANSuite konnte Ihren Scanner nicht fragen</b>, auf "
            "welchem Weg er seine Tasten meldet.<br><br>"
            "Der häufigste Grund: Ein anderes Programm hält das Gerät "
            "gerade — oft SCANSuite selbst, wenn es im Hintergrund "
            "läuft. Beenden Sie es über das Symbol in der Leiste und "
            "gehen Sie einen Schritt zurück und wieder vor.<br><br>"
            "<b>Das ist keine Aussage über Ihren Scanner.</b> Die "
            "Einrichtung läuft weiter; wenn Ihr Gerät seine Tasten "
            "über USB meldet, lässt sich das unten anlernen.")
        self.text.setStyleSheet(farben.stil(False))
        self.namensfeld.setVisible(True)
        self.lernknopf.setVisible(True)
        self.fertigkasten.setVisible(False)
        self.stand.setText("")
        self.completeChanged.emit()

    def _zeige_ohne_tasten(self, scanner):
        """Wenn das Gerät seine Tasten nicht hergibt.

        **Der Fall, der bisher gefehlt hat** — und der drei Anwender
        zwei Tage gekostet hat. Sie standen vor dem Anlernen und
        drückten Tasten, die nicht ankommen konnten.

        Wichtig ist, was hier **nicht** steht: keine
        Fehlermeldung, kein »Ihr Gerät wird nicht unterstützt«.
        Scannen geht vollständig, und zwar mit allem drum herum. Nur
        der Teil, der dem Programm seinen Namen gibt, bleibt
        ungenutzt.
        """
        self.assistent.erkannte_tasten = ()
        self.text.setText(
            "<b>Ihr Scanner gibt seine Tasten nicht her</b> — weder "
            "von selbst über USB noch über den Treiber. Daran lässt "
            "sich von hier aus nichts ändern; es liegt nicht an Ihrer "
            "Installation und nicht an Ihrem Gerät.<br><br>"
            "<b>Scannen können Sie trotzdem, mit allem drum herum:</b> "
            "Auflösung und Farbmodus, mehrseitige PDF, Texterkennung, "
            "Ablage in die Cloud und die Benennung nach Absender und "
            "Datum. Nur ausgelöst wird es über das Fenster statt über "
            "eine Taste.<br><br>"
            "Die Einrichtung läuft normal weiter — den nächsten "
            "Schritt (Tasten belegen) überspringt SCANSuite.")
        self.text.setStyleSheet(farben.stil(False))
        self.namensfeld.setVisible(False)
        self.lernknopf.setVisible(False)
        self.fertigkasten.setVisible(False)
        self.stand.setText("")
        self.completeChanged.emit()

    def _aussicht_zeigen(self, scanner):
        """Sagen, ob die Tasten dieses Geräts überhaupt ankommen.

        **Hier sitzt der Anwender und drückt.** Kam nichts, hatte er
        bisher keinen Anhaltspunkt, woran es liegt — drei von vier
        Anwendern ging es am 04.12.2026 so, und jeder hielt zuerst
        sich oder seine Installation für die Ursache.

        Die Auskunft steht **vor** dem ersten Tastendruck, nicht
        hinterher: Wer weiß, dass sein Treiber keine Tasten meldet,
        probiert es einmal und hört auf — statt zehn Minuten lang
        jede Taste durchzuprobieren.
        """
        from .. import tastenaussicht
        self.aussicht.setVisible(False)
        try:
            from ..scannen.sane import gefundene_geraete
            treiber = tastenaussicht.treiber_fuer_geraet(
                scanner.geraet, gefundene_geraete())
        except Exception:
            # **Eine Auskunft darf die Einrichtung nicht aufhalten.**
            # Antwortet SANE nicht, bleibt der Hinweis eben weg.
            logger.info("Treiber nicht zu ermitteln", exc_info=True)
            return

        urteil, _ = tastenaussicht.aussicht(treiber)
        if urteil == tastenaussicht.BELEGT:
            return

        text = tastenaussicht.satz_fuer(treiber)
        # Der Text kommt mit Markdown-Hervorhebung; hier wird HTML
        # gezeigt.
        text = text.replace("**", "").replace("\n\n", "<br><br>")
        self.aussicht.setText(text)
        self.aussicht.setStyleSheet(
            farben.stil(urteil != tastenaussicht.VORAUSSICHTLICH_NICHT))
        self.aussicht.setVisible(True)

    def _zeige_bekannte(self, scanner):
        self.text.setText(
            "Dieses Gerät ist bekannt. SCANSuite hat diese Tasten "
            "hinterlegt — im nächsten Schritt legen Sie fest, was "
            "jede davon tun soll.<br><br>"
            "<b>Die Tasten stehen in der Reihenfolge, in der sie am "
            "Gerät sitzen: von links nach rechts.</b> Stimmt das bei "
            "Ihnen nicht, melden Sie es bitte — dann ist das Profil "
            "falsch herum.")
        self.text.setStyleSheet("")
        for nummer, taste in enumerate(scanner.profil.tasten, 1):
            self.liste.addItem("%d.  %s  (Code %s)"
                               % (nummer, taste.name, taste.codetext))
        auf_inhalt_begrenzen(self.liste)
        self.namensfeld.setVisible(False)
        self.lernknopf.setVisible(False)
        self.fertigkasten.setVisible(False)
        self.stand.setText("")

    def _zeige_anlernen(self, scanner):
        self.text.setText(
            "Dieses Gerät kennt SCANSuite noch nicht — das ist kein "
            "Fehler, es gibt sehr viele Scannermodelle.<br><br>"
            "<b>Die Tasten lassen sich anlernen:</b> Tragen Sie die "
            "Aufschrift einer Taste ein, klicken Sie auf "
            "<i>Taste aufnehmen</i> und drücken Sie diese Taste am "
            "Gerät. Wiederholen Sie das für jede Taste. Zwei genügen, "
            "damit SCANSuite sie auseinanderhalten kann.<br><br>"
            "<b>Bitte der Reihe nach von links nach rechts.</b> "
            "SCANSuite nummeriert die Tasten später in dieser "
            "Reihenfolge durch — das ist die einzige Hilfe, die ein "
            "Benutzer hat, um unter mehreren gleich aussehenden "
            "Knöpfen den gemeinten zu finden.")
        self.text.setStyleSheet("")
        self.namensfeld.setVisible(True)
        self.lernknopf.setVisible(True)
        # Nur anbieten, wenn es überhaupt etwas zu wählen gibt.
        self.fertigkasten.setVisible(bool(profile_modul.geprueft()))
        self.stand.setText("")

    def _aufnehmen(self):
        name = self.namensfeld.text().strip()
        if not name:
            self._sage("Bitte zuerst die Aufschrift der Taste eintragen.",
                       False)
            return

        scanner = self.assistent.scanner
        self.lernknopf.setEnabled(False)
        self._sage("Bitte jetzt die Taste <b>%s</b> am Gerät drücken …"
                   % name)

        self.faenger = Tastenfaenger(scanner,
                                     scanner.geraet.lauschstelle, self)
        self._offener_name = name
        self.faenger.fertig.connect(self._aufgenommen)
        self.faenger.gescheitert.connect(self._lernfehler)
        self.faenger.start()

    def _aufgenommen(self, pakete):
        self.lernknopf.setEnabled(True)
        if not pakete:
            self._sage("Es kam nichts an. Noch einmal versuchen?", False)
            return

        self.proben.append(anlern_modul.Probe(self._offener_name,
                                              list(pakete)))
        self.liste.addItem("%d.  %s  (%d Paket(e) empfangen)"
                           % (len(self.proben), self._offener_name,
                              len(pakete)))
        self.namensfeld.clear()
        self._auswerten()

    def _lernfehler(self, text):
        self.lernknopf.setEnabled(True)
        self._sage("Das hat nicht geklappt: %s" % text, False)

    def _auswerten(self):
        if len(self.proben) < 1:
            return
        try:
            profil, stelle = anlern_modul.auswerten(
                self.proben,
                kennung="angelernt-%04x" %
                        self.assistent.scanner.geraet.produkt_id,
                bezeichnung=self.assistent.scanner.name,
                lauschstelle=self.assistent.scanner.geraet.lauschstelle)
        except anlern_modul.AnlernFehler as fehler:
            self._sage(str(fehler), False)
            return

        # Das angelernte Profil tritt an die Stelle des generischen.
        self.assistent.scanner = Scanner(
            geraet=self.assistent.scanner.geraet, profil=profil)
        self._sage("Erkannt: %d Taste(n). %s"
                   % (len(self.proben),
                      anlern_modul.beschreibe(self.proben, stelle)
                      .splitlines()[0]),
                   True)
        self.completeChanged.emit()

    def _sage(self, text, gut=None):
        self.stand.setText(text)
        self.stand.setStyleSheet(farben.stil(gut))

    def cleanupPage(self):
        if self.faenger is not None and self.faenger.isRunning():
            self.faenger.abbrechen()
            self.faenger.wait(3000)

    def isComplete(self):
        """Wann es weitergehen darf — **und das ist fast immer.**

        Bis zum 05.12.2026 hing diese Bedingung allein an
        `profil.tasten`. Wer ein Gerät hatte, das seine Tasten nicht
        hergibt, kam hier nicht weiter und damit nie zu Ablage, Cloud,
        Auflösung und Testscan — also nicht an die Teile, die bei ihm
        sehr wohl funktionieren.

        Blockiert wird nur noch der eine Fall, in dem Warten wirklich
        hilft: Ein Gerät **mit** Interrupt-Endpunkt, dessen Tasten noch
        nicht angelernt sind. Dort steht der Anwender vor einer
        Aufgabe, die er lösen kann.

        Beim Durchspielen am 05.12.2026 aufgefallen: Ein Gerät, das
        sich nicht befragen ließ **und** keinen Endpunkt hat, saß
        fest — es gab nichts anzulernen und kein Weiter.
        """
        if self.assistent.tasten():
            return True
        scanner = self.assistent.scanner
        if scanner is None:
            return False
        # Nur wo es etwas zu lernen gibt, lohnt das Warten.
        return scanner.geraet.lauschstelle is None

    def nextId(self):
        """Ohne Tasten gibt es nichts zuzuordnen.

        **Sonst stünde der Anwender vor einer leeren Seite** mit der
        Überschrift »Was die Tasten tun sollen«. Übersprungen wird nur
        dieser eine Schritt; Ablage, Cloud, Auflösung und Testscan
        kommen wie immer, weil sie bei ihm funktionieren.

        Die Bedingung hängt an den **Tasten** und nicht an der
        Betriebsart: Es ist gleichgültig, warum keine da sind — eine
        leere Zuordnungsseite hilft in keinem Fall.
        """
        if not self.assistent.tasten():
            return self.assistent.seite_ablage
        return super().nextId()


# ----------------------------------------------------------- 4. Zuordnung


class ZuordnungsSeite(Seite):
    """Was jede Taste auslösen soll."""

    def __init__(self, assistent):
        super().__init__(assistent, "Was die Tasten tun sollen",
                         "Für jede Taste eine Funktion.")
        self.aufbau = QVBoxLayout(self)
        self.aufbau.addWidget(Fliesstext(
            "Die Vorgabe richtet sich nach der Aufschrift — was "
            "<i>COPY</i> heißt, kopiert. Ändern lässt sich das hier "
            "und später jederzeit in den Einstellungen.<br><br>"
            "Die Nummern sind die Lage am Gerät, von links nach "
            "rechts."))
        self.kasten = None
        self.felder = {}

    def initializePage(self):
        if self.kasten is not None:
            self.kasten.setParent(None)
        self.felder = {}

        scanner = self.assistent.scanner
        einstellungen = self.assistent.einstellungen
        if not einstellungen.tastenbelegung:
            einstellungen.tastenbelegung = \
                einstellungen_modul.standardbelegung(scanner.profil)

        self.kasten = QGroupBox("Die Tasten von %s" % scanner.name)
        formular = QFormLayout(self.kasten)
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        for nummer, taste in enumerate(self.assistent.tasten(), 1):
            feld = auswahlfeld()
            for aktion in aktionen_modul.ALLE:
                feld.addItem(aktion.name, aktion.kennung)
                feld.setItemData(feld.count() - 1, aktion.erklaerung,
                                 Qt.ToolTipRole)
            stelle = feld.findData(einstellungen.aktion_fuer(taste.code))
            feld.setCurrentIndex(stelle if stelle >= 0 else 0)
            self.felder[taste.code] = feld
            formular.addRow("%d.  %s" % (nummer, taste.name), feld)

        self.aufbau.insertWidget(1, self.kasten)

    def validatePage(self):
        for code, feld in self.felder.items():
            self.assistent.einstellungen.belege(code, feld.currentData())
        return True


# -------------------------------------------------------------- 5. Ablage


class AblageSeite(Seite):
    """Wohin und unter welchem Namen."""

    def __init__(self, assistent):
        super().__init__(assistent, "Wohin die Scans kommen",
                         "Ordner und Dateiname.")
        aufbau = QVBoxLayout(self)
        formular = QFormLayout()
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        zeile = QHBoxLayout()
        self.ordner = QLineEdit()
        zeile.addWidget(self.ordner, 1)
        knopf = QPushButton("Durchsuchen …")
        knopf.clicked.connect(self._waehlen)
        zeile.addWidget(knopf)
        huelle = QLabel()
        formular.addRow("Ordner", self._als_widget(zeile))

        self.schema = auswahlfeld()
        for kennung, bezeichnung, _b, erklaerung in namen_modul.SCHEMATA:
            self.schema.addItem(bezeichnung, kennung)
            self.schema.setItemData(self.schema.count() - 1, erklaerung,
                                    Qt.ToolTipRole)
        self.schema.currentIndexChanged.connect(self._vorschau)
        formular.addRow("Benennung", self.schema)

        self.eigener = QLineEdit()
        self.eigener.setPlaceholderText("zum Beispiel Rechnung")
        self.eigener.textChanged.connect(self._vorschau)
        formular.addRow("Eigener Name", self.eigener)

        self.beispiel = QLabel()
        formular.addRow("Heißt dann", self.beispiel)

        aufbau.addLayout(formular)
        aufbau.addWidget(Fliesstext(
            "Der Ordner wird angelegt, falls es ihn noch nicht gibt. "
            "Eine vorhandene Datei wird nie überschrieben — SCANSuite "
            "zählt dann hoch."))

        # **Nur zu »Aus dem Dokument«**, deshalb ein eigener Kasten,
        # der auch nur dann zu sehen ist. Als feste Zeile im Formular
        # wäre es eine Frage, die vier von fünf Anwendern nichts
        # angeht — und in der Einrichtung ist jede überflüssige Frage
        # eine Hürde.
        self.anschriftkasten = QGroupBox("Meine Anschrift (meist nicht nötig)")
        anschriftaufbau = QVBoxLayout(self.anschriftkasten)
        anschriftaufbau.addWidget(Fliesstext(
            "Können Sie leer lassen. SCANSuite erkennt den Empfänger "
            "an seiner Lage im Brief — das Anschriftenfeld steht nach "
            "DIN 5008 an einem festen Platz. Eine Angabe hier hilft "
            "nur, wenn sich die Lage nicht ermitteln lässt; sie bleibt "
            "auf diesem Rechner."))
        self.eigene_anschrift = QPlainTextEdit()
        self.eigene_anschrift.setPlaceholderText(
            "Vorname Nachname\nStraße und Hausnummer\nPLZ Ort")
        self.eigene_anschrift.setFixedHeight(
            4 * self.eigene_anschrift.fontMetrics().lineSpacing() + 16)
        anschriftaufbau.addWidget(self.eigene_anschrift)
        aufbau.addWidget(self.anschriftkasten)

        self.texthinweis = Fliesstext("")
        aufbau.addWidget(self.texthinweis)
        huelle.hide()

    @staticmethod
    def _als_widget(aufbau):
        from PySide6.QtWidgets import QWidget
        huelle = QWidget()
        aufbau.setContentsMargins(0, 0, 0, 0)
        huelle.setLayout(aufbau)
        return huelle

    def initializePage(self):
        e = self.assistent.einstellungen
        self.ordner.setText(str(e.ziel_pfad))
        stelle = self.schema.findData(e.namensschema)
        self.schema.setCurrentIndex(stelle if stelle >= 0 else 0)
        self.eigener.setText(e.eigener_name)
        self.eigene_anschrift.setPlainText("\n".join(e.eigene_anschrift))
        # **Erst hier prüfen, nicht beim Bauen.** Wer auf der ersten
        # Seite nachgerüstet hat, soll nicht den Stand von vorher
        # vorgesetzt bekommen.
        self._lage = texterkennung.pruefe()
        self._vorschau()

    def _waehlen(self):
        from pathlib import Path

        from PySide6.QtWidgets import QFileDialog
        gewaehlt = QFileDialog.getExistingDirectory(
            self, "Wohin sollen die Scans?",
            self.ordner.text() or str(Path.home()))
        if gewaehlt:
            self.ordner.setText(gewaehlt)

    def _vorschau(self):
        schema = self.schema.currentData()
        aus_dem_dokument = schema == namen_modul.AUS_DEM_DOKUMENT
        self.eigener.setEnabled(
            schema not in (namen_modul.STANDARD,
                           namen_modul.AUS_DEM_DOKUMENT))
        self.anschriftkasten.setVisible(aus_dem_dokument)

        beispiel = "<tt>%s.png</tt>" % namen_modul.beispiel(
            schema, self.eigener.text())
        if aus_dem_dokument:
            beispiel += "  — so etwa, je nach Brief."
        self.beispiel.setText(beispiel)

        # **Das Fenster muss mitwachsen.** Der Assistent bemisst sich
        # beim Seitenwechsel; der Kasten erscheint aber erst, wenn hier
        # das Schema umgestellt wird — danach feuert `currentIdChanged`
        # nicht mehr. Ohne diesen Anstoß wäre der Kasten abgeschnitten,
        # und zwar ohne Andeutung: Qt schneidet still ab.
        nachrechnen = getattr(self.assistent, "_nachrechnen", None)
        if callable(nachrechnen):
            nachrechnen()

        if not aus_dem_dokument:
            self.texthinweis.hide()
            return

        bereit = getattr(self, "_lage", None) and self._lage.bereit
        if bereit:
            self.texthinweis.setText(
                "Dafür wird die Texterkennung gebraucht — SCANSuite "
                "schaltet sie mit ein. Wird in einem Scan kein Absender "
                "oder kein Datum erkannt, behält die Datei den Namen "
                "aus der Vorgabe. Das ist kein Fehler: Ein Lieferschein "
                "oder eine Zeichnung hat keinen Briefkopf.")
            self.texthinweis.setStyleSheet("")
        else:
            # **Kein stummes Scheitern.** Ohne Texterkennung gibt es
            # keinen Text, aus dem ein Name werden könnte — und jede
            # Datei hieße weiter wie in der Vorgabe. Wer das nicht
            # liest, hält die Einstellung für wirkungslos.
            self.texthinweis.setText(
                "Dafür fehlt noch die Texterkennung. Ohne sie bleibt es "
                "bei der Vorgabe »Scan-Datum-Uhrzeit«. Auf der ersten "
                "Seite der Einrichtung lässt sie sich nachrüsten.")
            self.texthinweis.setStyleSheet(farben.stil(False))
        self.texthinweis.show()

    def validatePage(self):
        e = self.assistent.einstellungen
        e.zielordner = self.ordner.text().strip()
        e.namensschema = self.schema.currentData()
        e.eigener_name = namen_modul.saeubere(self.eigener.text())
        e.eigene_anschrift = [
            zeile.strip()
            for zeile in self.eigene_anschrift.toPlainText().splitlines()
            if zeile.strip()]
        # **Die Texterkennung mit einschalten.** Sie ist die Bedingung
        # für dieses Schema; sie getrennt verlangen hieße, den Anwender
        # mit einer Einstellung allein zu lassen, die nicht wirkt.
        if (e.namensschema == namen_modul.AUS_DEM_DOKUMENT
                and getattr(self, "_lage", None) and self._lage.bereit):
            e.texterkennung = True
        return True


# --------------------------------------------------------------- 6. Cloud


class CloudSeite(Seite):
    """Optional: ein Ziel in der Cloud.

    **Überspringbar, und das steht auch da.** Wer keine Cloud benutzt,
    soll nicht das Gefühl haben, hier etwas ausfüllen zu müssen — der
    Weiter-Knopf führt ohne Eingabe zum nächsten Schritt.

    Die Seite selbst wird nicht nachgebaut: Es ist dieselbe
    `Cloudseite` wie im Hauptfenster. Zwei Formulare für dieselbe
    Sache laufen über kurz oder lang auseinander.
    """

    def __init__(self, assistent):
        super().__init__(
            assistent, "Scans in die Cloud",
            "Freiwillig — ohne Angabe geht es einfach weiter.")
        aufbau = QVBoxLayout(self)
        aufbau.addWidget(Fliesstext(
            "Eine Taste kann einen Scan hochladen, und die Sendetaste "
            "kann beim Druck fragen, ob die Datei ans Mailprogramm "
            "oder in die Cloud geht. Wer das nicht braucht, geht "
            "weiter — die übrigen Tasten sind davon nicht betroffen."))

        self.seite = Cloudseite(assistent.einstellungen,
                                mit_einleitung=False)
        # **In eine Bildlaufleiste.** Der Assistent hat für alle
        # Schritte dieselbe Höhe; der WebDAV-Zugang ist der längste
        # Inhalt und passte bei normaler Schrift schon 141 Punkte
        # nicht hinein — die Zeilen überlagen sich und der Hinweis zum
        # App-Passwort war halb verdeckt. Mit Bildlauf stimmt es bei
        # jeder Schriftgröße, statt bei einer bestimmten.
        rolle = QScrollArea()
        rolle.setWidget(self.seite)
        rolle.setWidgetResizable(True)
        rolle.setFrameShape(QScrollArea.NoFrame)
        # Waagerecht nie: Text soll umbrechen, nicht seitlich
        # weglaufen.
        rolle.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        aufbau.addWidget(rolle, 1)

    def validatePage(self):
        self.seite.uebernehmen()
        return True


# ------------------------------------------------------------ 7. Qualität


class QualitaetsSeite(Seite):
    """Auflösung und Farbe."""

    def __init__(self, assistent):
        super().__init__(assistent, "Wie gescannt wird",
                         "Auflösung und Farbe.")
        aufbau = QVBoxLayout(self)
        formular = QFormLayout()
        formular.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        self.aufloesung = auswahlfeld()
        for dpi in AUFLOESUNGEN:
            self.aufloesung.addItem("%d dpi" % dpi, dpi)
        formular.addRow("Auflösung", self.aufloesung)

        self.modus = auswahlfeld()
        for wert, name in MODI:
            self.modus.addItem(name, wert)
        formular.addRow("Farbe", self.modus)

        aufbau.addLayout(formular)
        aufbau.addWidget(Fliesstext(
            "<b>300 dpi</b> ist für Papier die übliche Wahl: gut "
            "lesbar, auch für die Texterkennung, und die Datei bleibt "
            "handlich. 600 dpi lohnt sich für Fotos, vervierfacht aber "
            "die Dateigröße. Die Scandauer hängt kaum davon ab — sie "
            "geht fast ganz für die Fahrt des Schlittens drauf."))

    def initializePage(self):
        e = self.assistent.einstellungen
        stelle = self.aufloesung.findData(e.scan.aufloesung)
        self.aufloesung.setCurrentIndex(stelle if stelle >= 0 else 2)
        stelle = self.modus.findData(e.scan.modus)
        self.modus.setCurrentIndex(stelle if stelle >= 0 else 0)

    def validatePage(self):
        e = self.assistent.einstellungen
        e.scan.aufloesung = self.aufloesung.currentData()
        e.scan.modus = self.modus.currentData()
        return True


# ------------------------------------------------------------ 7. Testscan


class TestscanSeite(Seite):
    """Einmal wirklich scannen."""

    def __init__(self, assistent):
        super().__init__(assistent, "Testscan",
                         "Zum Schluss einmal ausprobieren.")
        aufbau = QVBoxLayout(self)
        aufbau.addWidget(Fliesstext(
            "Legen Sie etwas auf den Scanner und klicken Sie auf "
            "<i>Testscan starten</i>. Ein Scan dauert rund zehn "
            "Sekunden."))

        self.knopf = QPushButton("Testscan starten")
        self.knopf.clicked.connect(self._scannen)
        aufbau.addWidget(self.knopf)

        self.stand = Fliesstext("")
        aufbau.addWidget(self.stand)

        self.vorschau = QLabel()
        self.vorschau.setAlignment(Qt.AlignCenter)
        aufbau.addWidget(self.vorschau, 1)

        self.faden = None
        self.geschafft = False

    def initializePage(self):
        self.setButtonText(QWizard.FinishButton, "Fertig")

    def _scannen(self):
        """Den Testscan anstoßen — in zwei Schritten.

        **Erst das Gerät freigeben, dann scannen**, und zwischen
        beidem darf das Fenster nicht einfrieren. Bis zum 05.12.2026
        stand hier ein blockierender Aufruf; ein Anwender meldete
        daraufhin »Absturz beim Start eines Testausdrucks«. Es war
        kein Absturz, sondern bis zu 30 Sekunden Stillstand — und die
        Arbeitsumgebung bot an, das Programm abzuschießen.
        """
        self.knopf.setEnabled(False)
        self._sage("Scanner wird freigegeben … (das kann einen "
                   "Augenblick dauern, wenn gerade gescannt wird)")
        self.assistent.dienst_anhalten(dann=self._jetzt_scannen)

    def _jetzt_scannen(self):
        """Der Scanner ist frei — jetzt wirklich scannen."""
        self._sage("Wird gescannt … bitte warten.")
        self.faden = Scanfaden(self.assistent.scanner,
                               self.assistent.einstellungen, self)
        self.faden.fertig.connect(self._fertig)
        self.faden.gescheitert.connect(self._fehler)
        self.faden.start()

    def _fertig(self, bild):
        self.knopf.setEnabled(True)
        self.knopf.setText("Noch einmal scannen")
        self.geschafft = True
        self._sage("Hat geklappt: %d × %d Bildpunkte."
                   % (bild.size[0], bild.size[1]), True)
        self._zeigen(bild)
        self.completeChanged.emit()

    def _zeigen(self, bild):
        from io import BytesIO

        klein = bild.copy()
        klein.thumbnail((VORSCHAUBREITE, VORSCHAUBREITE))
        puffer = BytesIO()
        klein.convert("RGB").save(puffer, format="PNG")
        karte = QPixmap()
        karte.loadFromData(puffer.getvalue())
        self.vorschau.setPixmap(karte)

    def _fehler(self, text):
        self.knopf.setEnabled(True)
        # Der Text trägt seinen eigenen Satzanfang schon; ihn noch
        # einmal einzupacken ergab »Der Scan ist gescheitert: Der Scan
        # ist gescheitert: …«.
        self._sage(text, False)

    def _sage(self, text, gut=None):
        self.stand.setText(text)
        self.stand.setStyleSheet(farben.stil(gut))

    def cleanupPage(self):
        if self.faden is not None and self.faden.isRunning():
            self.faden.wait(30000)

    def isComplete(self):
        # Weitergehen darf man auch ohne Testscan - wer keinen Scanner
        # zur Hand hat, soll nicht festsitzen.
        return True


# ------------------------------------------------------------- Assistent


class Einrichtungsassistent(QWizard):
    """Die geführte Einrichtung von SCANSuite."""

    def __init__(self, einstellungen=None, eltern=None,
                 dienst_anhalten=None, dienst_starten=None):
        super().__init__(eltern)
        # **Ohne das scheitert der Testscan.** Solange der Tastendienst
        # lauscht, hält er das USB-Interface, und SANE kann das Gerät
        # nicht öffnen - mit der irreführenden Meldung »Invalid
        # argument«. Am 01.12.2026 im Betrieb aufgefallen: Der Zyklus
        # abgeben/scannen/zurücknehmen war im Dienst gebaut und im
        # Assistenten vergessen.
        self.dienst_anhalten = dienst_anhalten or sofort_weiter
        """Hält den Tastendienst an und ruft `dann` zurück, sobald der
        Scanner frei ist.

        **Nimmt ein Argument, und das ist wichtig.** Die Vorgabe war
        ein `lambda: None` ohne Parameter; nach dem Umbau auf den
        Rückruf hätte sie mit `TypeError` abgebrochen — und zwar nur
        dort, wo der Assistent ohne laufende Anwendung benutzt wird,
        also im Test und beim ersten Start ohne Dienst."""
        self.dienst_starten = dienst_starten or (lambda: None)
        self.setWindowTitle("SCANSuite einrichten")
        self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoBackButtonOnStartPage, True)

        self.einstellungen = einstellungen or einstellungen_modul.Einstellungen()
        self.scanner = None

        self.betriebsart = None
        """Auf welchem Weg die Tasten kommen — die TastenSeite misst es
        am Gerät und legt es hier ab, damit die folgenden Seiten es
        kennen."""

        self.erkannte_tasten = ()
        """Tasten, die nicht aus dem Geräteprofil stammen, sondern aus
        den Treiberoptionen. Siehe `tastensensor.als_tasten`."""

        self.betriebsart_gemessen = False
        """Ob die Betriebsart am Gerät **gemessen** wurde oder nur
        aus dem ergibt, was ohne SANE erkennbar ist.

        **Der Unterschied entscheidet, ob Schritte übersprungen
        werden.** »Nachgesehen, es gibt keine Tasten« rechtfertigt
        das; »konnte nicht nachsehen« nicht — dort darf der Anwender
        noch anlernen, und dann braucht er die Zuordnung."""

        self.seite_voraussetzungen = self.addPage(VoraussetzungsSeite(self))
        self.seite_scanner = self.addPage(ScannerSeite(self))
        self.seite_tasten = self.addPage(TastenSeite(self))
        self.seite_zuordnung = self.addPage(ZuordnungsSeite(self))
        self.seite_ablage = self.addPage(AblageSeite(self))
        self.addPage(CloudSeite(self))
        self.addPage(QualitaetsSeite(self))
        self.seite_testscan = self.addPage(TestscanSeite(self))

        self.setButtonText(QWizard.NextButton, "Weiter")
        self.setButtonText(QWizard.BackButton, "Zurück")
        self.setButtonText(QWizard.CancelButton, "Abbrechen")
        self.setButtonText(QWizard.FinishButton, "Fertig")

        self._f1 = hilfe_modul.f1_verbinden(self)
        self.resize(self._mindestgroesse())
        # **Beim Seitenwechsel nachrechnen.** Qt bemisst den Assistenten
        # nach der *ersten* Seite und behält diese Größe. Die späteren
        # Seiten tragen aber anderen Inhalt — die Scanseite mehr als die
        # Testscanseite.
        self.currentIdChanged.connect(self._nachrechnen)

    def tasten(self):
        """Die Tasten, die für dieses Gerät gelten.

        **Eine Quelle für alle Seiten.** Sie kommen aus einer von zwei
        Richtungen: aus dem Geräteprofil (Tastencodes vom
        USB-Endpunkt) oder aus den Treiberoptionen (Namen wie
        »copy«). Welche es sind, entscheidet die TastenSeite, indem
        sie das Gerät fragt.

        Ohne diese Methode müsste jede folgende Seite beide Fälle
        kennen — und eine, die es vergisst, zeigt dem Anwender
        stillschweigend die falschen Tasten oder keine.
        """
        if self.erkannte_tasten:
            return self.erkannte_tasten
        if self.scanner is not None:
            return self.scanner.profil.tasten
        return ()

    def _mindestgroesse(self):
        """Mindestgröße aus der Schrift, gedeckelt auf den Bildschirm."""
        masse = self.fontMetrics()
        breite = masse.averageCharWidth() * BREITE_ZEICHEN
        hoehe = masse.height() * HOEHE_ZEILEN

        bildschirm = self.screen() or QGuiApplication.primaryScreen()
        if bildschirm is not None:
            frei = bildschirm.availableGeometry()
            breite = min(breite, int(frei.width() * HOECHSTANTEIL))
            hoehe = min(hoehe, int(frei.height() * HOECHSTANTEIL))
        return QSize(breite, hoehe)

    def _nachrechnen(self, _seiten_id=None):
        """Wachsen, wenn die neue Seite mehr braucht — nie schrumpfen.

        Wer das Fenster von Hand größer gezogen hat, soll das behalten;
        und ein Fenster, das bei jedem Schritt die Größe ändert, ist
        unruhig zu bedienen.
        """
        seite = self.currentPage()
        if seite is None:
            return
        noetig = seite.sizeHint()
        mindestens = self._mindestgroesse()
        self.resize(
            max(self.width(), noetig.width(), mindestens.width()),
            max(self.height(), noetig.height(), mindestens.height()))

    def accept(self):
        einstellungen_modul.speichere(self.einstellungen)
        self._profil_sichern()
        self.dienst_starten()
        super().accept()

    def reject(self):
        # Auch beim Abbrechen: Wer den Assistenten wegklickt, soll
        # keinen stummen Scanner zurückbehalten.
        self.dienst_starten()
        super().reject()

    def _profil_sichern(self):
        """Ein angelerntes Profil aufbewahren.

        Ohne das wäre das Anlernen wertlos — es müsste bei jedem Start
        wiederholt werden. Mitgelieferte Profile werden nicht abgelegt;
        sie stehen ohnehin im Programm.
        """
        from .. import eigeneprofile

        if self.scanner is None or self.scanner.profil.bestaetigt:
            return
        if not self.scanner.profil.kennung.startswith("angelernt"):
            return
        try:
            ziel = eigeneprofile.speichere(
                self.scanner.profil,
                self.scanner.geraet.hersteller_id,
                self.scanner.geraet.produkt_id)
            logger.info("Angelerntes Profil abgelegt: %s", ziel)
        except OSError as fehler:
            logger.error("Das angelernte Profil ließ sich nicht "
                         "speichern: %s", fehler)
