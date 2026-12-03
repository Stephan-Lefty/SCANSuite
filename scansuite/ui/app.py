"""Einstiegspunkt der Oberfläche.

    python3 -m scansuite.ui              Fenster und Tray, Dienst läuft
    python3 -m scansuite.ui --nur-fenster   nur die Einstellungen
"""

import argparse
import logging
import sys

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import (QApplication, QDialog, QMessageBox,
                               QSystemTrayIcon)

from .. import bilder
from .. import einstellungen as einstellungen_modul
from .. import texterkennung
from ..melden import Benachrichtiger
from ..tasten.geraete import finde_scanner
from ..tasten.usb import UsbFehler
from . import farben
from .arbeit import DienstFaden
from .einmalstart import Einmalwache
from .fenster import Hauptfenster
from .sendefrage import Sendefrage
from .tray import Trayicon, symbol

logger = logging.getLogger(__name__)

#: Wie oft nach einem Scanner gesehen wird, solange keiner da ist.
#:
#: Drei Sekunden sind ein Kompromiss: schnell genug, dass das
#: Anstecken sich wie eine Reaktion anfühlt, selten genug, dass die
#: USB-Abfrage nicht auffällt. Sie kostet auf dem Arbeitsrechner mit
#: siebzehn Geräten rund zwei Millisekunden.
#:
#: **Gesucht wird nur, solange nichts da ist.** Wer ein Gerät hat,
#: bekommt keine Abfrage im Hintergrund.
AUSSCHAU_MS = 3000


def _scanner_suchen():
    """Den ersten Scanner finden, oder None.

    Ohne Gerät soll das Fenster trotzdem aufgehen — Einstellungen
    ändern will man auch, wenn der Scanner nicht angesteckt ist.
    """
    try:
        gefunden = finde_scanner()
    except UsbFehler as fehler:
        logger.warning("Suche nach Scannern gescheitert: %s", fehler)
        return None
    return gefunden[0] if gefunden else None


class Anwendung(QObject):
    """Hält Fenster, Tray und den Dienstfaden zusammen."""

    def __init__(self, anwendung, scanner, einstellungen, mit_dienst=True):
        super().__init__()
        self.anwendung = anwendung
        self.scanner = scanner
        self.einstellungen = einstellungen
        self.faden = None

        self.fenster = Hauptfenster(scanner, einstellungen,
                                    texterkennung.pruefe())

        # **Die einzige Rückmeldung im Normalfall.** Fenster zu, Taste
        # am Gerät gedrückt — ohne das passiert für den Anwender
        # scheinbar nichts.
        self.benachrichtiger = Benachrichtiger()

        # **Hier erzeugt, nicht im Dienstfaden.** Qt stellt das Signal
        # dieses Objekts dem Faden zu, in dem es entstanden ist - und
        # nur im Hauptfaden darf ein Dialog aufgehen.
        self.sendefrage = Sendefrage(einstellungen, eltern=self.fenster)

        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = Trayicon(self.fenster)
            # **Methoden, keine Lambdas.** Siehe arbeit.py.
            self.tray.pause.toggled.connect(self._pause_umgelegt)
            self.tray.beenden.triggered.connect(self._beenden)
            self.tray.show()
        else:
            logger.info("Keine Ablage für Symbole in dieser "
                        "Arbeitsumgebung — SCANSuite läuft ohne Tray.")

        # Der Assistent braucht den Scanner für seinen Testscan, und
        # der Dienst hält ihn fest. Hier hängen die beiden zusammen.
        self.fenster.dienst_anhalten = self._dienst_anhalten
        self.fenster.dienst_starten = self._dienst_starten
        self.fenster._laeuft_im_tray = self.tray is not None

        # **Nach dem Scanner sehen, nicht nur einmal beim Start.**
        # Am 03.12.2026 von Stephan gefunden: Er steckte das Gerät an,
        # während SCANSuite lief — und nichts geschah. Erst Schließen
        # und neu Starten half. Gesucht wurde genau einmal, in main().
        #
        # Die udev-Regel löst das nicht: Sie startet SCANSuite beim
        # Anstecken, aber eine laufende Instanz beendet den zweiten
        # Start sofort wieder. Für den Anwender sieht es aus, als
        # würde das Programm sein Gerät nicht mögen.
        self.mit_dienst = mit_dienst
        self.ausschau = QTimer(self)
        self.ausschau.setInterval(AUSSCHAU_MS)
        self.ausschau.timeout.connect(self._nach_scanner_sehen)

        if mit_dienst and scanner is not None:
            self._dienst_starten()
        elif mit_dienst:
            self.ausschau.start()

    # ------------------------------------------------------------ Dienst

    def _dienst_starten(self):
        if self.scanner is None:
            return
        if self.tray is not None and self.tray.pause.isChecked():
            # Wer von Hand angehalten hat, soll nicht durch einen
            # beendeten Assistenten wieder gestartet bekommen.
            return
        if self.faden is not None and self.faden.isRunning():
            return
        self.faden = DienstFaden(self.scanner, self.einstellungen,
                                 frage_senden=self.sendefrage.frage)
        self.faden.gemeldet.connect(self._auf_meldung)
        self.faden.beendet.connect(self._auf_dienstende)
        self.faden.start()

    def _dienst_anhalten(self):
        if self.faden is None or not self.faden.isRunning():
            return
        self.faden.anhalten()
        # Ein laufender Scan braucht seine Zeit; danach kehrt die
        # Schleife zurück. Wir warten, damit das Gerät wirklich frei
        # ist, bevor jemand ein anderes Programm startet.
        if not self.faden.wait(30000):
            logger.warning("Der Dienstfaden endet nicht, er wird "
                           "liegen gelassen")

    def _pause_umgelegt(self, angehalten):
        if angehalten:
            self._setze_zustand("wird angehalten …")
            self._dienst_anhalten()
            self._setze_zustand("angehalten — Scanner ist frei")
        else:
            self._dienst_starten()
            self._setze_zustand("lauscht auf Tasten")

    # ----------------------------------------------------------- Meldungen

    #: Wie lang eine Meldung in der Benachrichtigung höchstens wird.
    #: Eine WebDAV-Adresse ist schnell 120 Zeichen lang und sprengt
    #: jede Blase; im Protokoll steht sie vollständig.
    MELDUNGSLAENGE = 140

    def _auf_meldung(self, text, gut):
        """Läuft im Hauptfaden, weil es eine Methode ist.

        **Drei Orte, und das ist keiner zu viel.** Das Protokoll ist
        das Gedächtnis: Läuft SCANSuite als Dienst, will man auch
        morgen noch nachlesen können, was geschehen ist. Die
        Statusleiste erreicht nur, wer das Fenster offen hat. Und die
        Benachrichtigung ist die einzige Rückmeldung für den Fall,
        der der Normalfall ist — Fenster zu, Taste am Gerät gedrückt.

        **Am 01.12.2026 von Stephan gefunden:** Der erste echte
        Upload lief sauber durch, mit Textebene, in die Cloud. »Aber
        es kam keine Rückmeldung.« Der `Benachrichtiger` war gebaut,
        wurde aber nur vom Dienst *ohne* Oberfläche gerufen — und
        gerade die Fassung mit Fenster läuft als Dienst.
        """
        if gut:
            logger.info("%s", text)
        else:
            logger.warning("%s", text)
        self.fenster.statusBar().showMessage(text, 0 if not gut else 15000)
        self.fenster.zustand.setText(text)
        self.fenster.zustand.setStyleSheet(farben.stil(gut))

        # **Immer, auch bei offenem Fenster.** Hier stand eine
        # Bedingung — keine Blase, wenn das Fenster vorn ist —, und
        # sie war der nächste Fehlschlag: Stephan drückte am
        # 01.12.2026 SEND, das Fenster stand zufällig im Vordergrund,
        # und wieder kam nichts auf den Bildschirm.
        #
        # Der Denkfehler: Wer eine Taste **am Gerät** drückt, schaut
        # auf das Papier und nicht auf eine Statusleiste. Ob das
        # Fenster gerade vorn ist, sagt nichts darüber, ob jemand
        # hinsieht. Eine Blase zu viel ist harmlos; eine fehlende
        # Rückmeldung hat uns heute zweimal aufgehalten.
        kurz = text
        if len(kurz) > self.MELDUNGSLAENGE:
            kurz = kurz[:self.MELDUNGSLAENGE - 1].rstrip() + "…"
        try:
            self.benachrichtiger.melde(kurz, dringend=not gut)
        except Exception:
            # Eine fehlende Benachrichtigung darf nichts mitreißen —
            # die Auskunft steht schon in Statusleiste und Protokoll.
            #
            # **Aber sie darf nicht stumm bleiben.** Hier stand
            # `logger.debug`, und der Dienst protokolliert auf INFO:
            # Wäre hier etwas schiefgegangen, hätte es im `journalctl`
            # nicht eine Zeile gegeben. Genau diese Blindheit hat am
            # 01.12.2026 die Suche nach der ausbleibenden Blase
            # aufgehalten.
            logger.warning("Die Benachrichtigung ließ sich nicht "
                           "abschicken", exc_info=True)

    def _nach_scanner_sehen(self):
        """Ist inzwischen ein Scanner da?

        Läuft nur, solange keiner gefunden ist — wer ein Gerät hat,
        braucht keine Suche im Hintergrund. Beim Abziehen springt sie
        wieder an.
        """
        if self.scanner is not None:
            self.ausschau.stop()
            return
        gefunden = _scanner_suchen()
        if gefunden is None:
            return

        self.ausschau.stop()
        self.scanner = gefunden
        logger.info("Scanner angesteckt: %s", gefunden.name)

        if not self.einstellungen.tastenbelegung:
            self.einstellungen.tastenbelegung = \
                einstellungen_modul.standardbelegung(gefunden.profil)

        # **Das Fenster neu aufbauen.** Es wurde ohne Gerät erzeugt
        # und zeigt »Kein Scanner gefunden«; die Tastenseite ist leer.
        # Nachrüsten ließe sich das nur an einem halben Dutzend
        # Stellen, und eine davon vergisst man.
        self._fenster_erneuern()
        self._dienst_starten()
        self._auf_meldung("Scanner angesteckt: %s" % gefunden.name, True)

    def _fenster_erneuern(self):
        """Das Hauptfenster mit dem neuen Gerät neu aufbauen."""
        altes = self.fenster
        sichtbar = altes.isVisible()
        self.fenster = Hauptfenster(self.scanner, self.einstellungen,
                                    texterkennung.pruefe())
        self.fenster.dienst_anhalten = self._dienst_anhalten
        self.fenster.dienst_starten = self._dienst_starten
        self.fenster._laeuft_im_tray = self.tray is not None
        self.sendefrage.setParent(self.fenster)
        if self.tray is not None:
            self.tray.setParent(self.fenster)
        if sichtbar:
            self.fenster.show()
        altes.hide()
        altes.deleteLater()

    def _auf_dienstende(self):
        if self.tray is not None and self.tray.pause.isChecked():
            return
        self._setze_zustand("Dienst beendet")
        # **Beim Abziehen wieder Ausschau halten.** Sonst bliebe
        # SCANSuite blind, bis es jemand neu startet — genau der
        # Zustand, der den Befund ausgelöst hat.
        if self.mit_dienst and not (self.tray is not None
                                    and self.tray.pause.isChecked()):
            self.scanner = None
            self.ausschau.start()

    def _setze_zustand(self, text):
        if self.tray is not None:
            self.tray.zustand_setzen(text)
        self.fenster.zustand.setText(text)

    def nach_vorn(self):
        """Das Fenster zeigen — ein zweiter Start hat danach gefragt."""
        self.fenster.show()
        self.fenster.setWindowState(
            self.fenster.windowState() & ~Qt.WindowMinimized)
        self.fenster.raise_()
        self.fenster.activateWindow()

    # ------------------------------------------------------------ Beenden

    def _beenden(self):
        self._dienst_anhalten()
        self.anwendung.quit()


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m scansuite.ui")
    p.add_argument("--nur-fenster", action="store_true",
                   help="den Dienst nicht starten")
    p.add_argument("--versteckt", action="store_true",
                   help="nur ins Tray starten, ohne Fenster")
    args, qt_argv = p.parse_known_args(
        (argv if argv is not None else sys.argv)[1:])

    # **INFO, nicht WARNING.** Als Dienst ist das Protokoll die
    # einzige Spur, die bleibt; ein Dienst, der nur bei Fehlern
    # spricht, lässt sich nicht nachvollziehen. Die Meldungen sind
    # eine Zeile je Tastendruck, kein Rauschen.
    logging.basicConfig(level=logging.INFO,
                        format="%(message)s" if args.versteckt
                        else "%(levelname)s %(name)s: %(message)s")

    anwendung = QApplication([sys.argv[0]] + qt_argv)
    anwendung.setApplicationName("SCANSuite")

    # **Nur einmal.** Weil das Fenster beim Schließen ins Tray geht,
    # erzeugte jeder weitere Start eine neue Instanz - am 01.12.2026
    # liefen vier, und die erste hielt das USB-Interface, während die
    # vierte vergeblich zu scannen versuchte.
    wache = Einmalwache()
    # Ein versteckter Start kommt vom Dienst oder vom Autostart. Dann
    # soll kein Fenster aufgehen - weder ein neues noch das der
    # laufenden Instanz.
    if wache.schon_da(zeigen=not args.versteckt):
        # **Kein Fehler, und das gehört dazugesagt.** Wird SCANSuite
        # von udev gestartet, während schon eine Instanz läuft, endet
        # dieser Start sofort - im systemd-Status steht dann
        # »inactive (dead)«, was nach einem Fehlschlag aussieht.
        print("SCANSuite läuft bereits — das vorhandene Fenster wird "
              "nach vorn geholt.\n"
              "Dieser Start wird nicht gebraucht und endet hier. "
              "Das ist kein Fehler.")
        return 0
    wache.bewachen()
    anwendung.setApplicationDisplayName("SCANSuite")
    anwendung.setDesktopFileName("org.scansuite.SCANSuite")
    anwendung.setWindowIcon(symbol())

    # Erst das Stylesheet, dann alles andere - so herum wie in MailBurg.
    anwendung.setStyleSheet(farben.bereichsrahmen())
    farben.platzhalter_aufhellen(anwendung)

    # **Beim ersten Start führt der Assistent.** Woran der erste Start
    # erkannt wird: Es gibt noch keine Einstellungsdatei. Nicht an einer
    # leeren Tastenbelegung - die wäre auch dann leer, wenn jemand
    # bewusst alle Tasten auf »nichts« gesetzt hat.
    erstmals = not einstellungen_modul.pfad().exists()
    einstellungen = einstellungen_modul.lade()

    if erstmals and not args.nur_fenster:
        from .assistent import Einrichtungsassistent
        assistent = Einrichtungsassistent(einstellungen)
        if assistent.exec() != QDialog.Accepted:
            # Wer abbricht, bekommt trotzdem ein brauchbares Programm -
            # nur eben mit den Vorgaben.
            logger.info("Einrichtung abgebrochen, es gelten die Vorgaben")
        einstellungen = assistent.einstellungen

    scanner = _scanner_suchen()
    if scanner is not None and not einstellungen.tastenbelegung:
        einstellungen.tastenbelegung = einstellungen_modul.standardbelegung(
            scanner.profil)

    fuehrung = Anwendung(anwendung, scanner, einstellungen,
                         mit_dienst=not args.nur_fenster)
    # Ein zweiter Start holt dieses Fenster nach vorn, statt dass
    # scheinbar nichts passiert.
    wache.wieder_gerufen.connect(fuehrung.nach_vorn)

    versteckt = args.versteckt and fuehrung.tray is not None
    if not versteckt:
        fuehrung.fenster.show()

    # Ohne Tray darf das Schließen des Fensters das Programm beenden -
    # sonst liefe ein Dienst weiter, den niemand mehr erreichen kann.
    anwendung.setQuitOnLastWindowClosed(fuehrung.tray is None)

    if scanner is None and not args.nur_fenster:
        QMessageBox.information(
            fuehrung.fenster, "Kein Scanner",
            "Es wurde kein Scanner gefunden. Die Einstellungen lassen "
            "sich trotzdem ändern; der Tastendienst startet erst, wenn "
            "ein Gerät da ist.")

    ergebnis = anwendung.exec()
    fuehrung._dienst_anhalten()
    wache.schliessen()
    return ergebnis


if __name__ == "__main__":
    sys.exit(main())
