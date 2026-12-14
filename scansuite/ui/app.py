"""Einstiegspunkt der Oberfläche.

    python3 -m scansuite.ui              Fenster und Tray, Dienst läuft
    python3 -m scansuite.ui --nur-fenster   nur die Einstellungen
"""

import argparse
import logging
import time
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


#: Wie lange ein Dienstlauf mindestens dauern muss, um als geglückt
#: zu gelten.
#:
#: **Darunter hat er nicht gearbeitet, sondern ist gescheitert.** Ein
#: Dienst, der lauscht, läuft stundenlang; einer, der das
#: USB-Interface nicht belegen kann, endet in Bruchteilen einer
#: Sekunde.
MINDESTLAUFZEIT_S = 5

#: Nach wie vielen Fehlstarts ein Gerät in Ruhe gelassen wird.
#:
#: Einmal darf es schiefgehen — ein anderes Programm gibt den Scanner
#: vielleicht gleich frei. Beim zweiten Mal ist klar, dass es nicht an
#: einem Augenblick liegt.
HOECHSTE_FEHLSTARTS = 2


def _scanner_suchen(ausser=()):
    """Den ersten Scanner finden, oder None.

    Ohne Gerät soll das Fenster trotzdem aufgehen — Einstellungen
    ändern will man auch, wenn der Scanner nicht angesteckt ist.

    `ausser` sind Kennungen, die übergangen werden: Geräte, an denen
    der Dienst schon gescheitert ist.
    """
    try:
        gefunden = finde_scanner()
    except UsbFehler as fehler:
        logger.warning("Suche nach Scannern gescheitert: %s", fehler)
        return None
    for scanner in gefunden:
        if scanner.kennung not in ausser:
            return scanner
    return None


def _angesteckte_kennungen():
    """Welche Geräte gerade am USB hängen — für die Sperrliste.

    Ein Gerät, das abgezogen wurde, bekommt beim nächsten Anstecken
    eine neue Chance. Sonst müsste man SCANSuite neu starten, nachdem
    man das störende Programm beendet hat.
    """
    try:
        return {s.kennung for s in finde_scanner()}
    except UsbFehler:
        return set()


class Anwendung(QObject):
    """Hält Fenster, Tray und den Dienstfaden zusammen."""

    def __init__(self, anwendung, scanner, einstellungen, mit_dienst=True):
        super().__init__()
        self.anwendung = anwendung
        self.scanner = scanner
        self.einstellungen = einstellungen
        self.faden = None
        self._absichtlich_angehalten = False
        """Ob der Dienst auf Zuruf endete statt durch ein Ereignis.

        **Der Unterschied entscheidet, ob neu gestartet wird.** Ein
        abgezogener Scanner soll die Ausschau wecken; ein Testscan,
        für den gerade angehalten wurde, darf das nicht."""

        self._fehlstarts = {}
        """Kennung → wie oft der Dienst dort sofort geendet hat.

        **Gegen eine Startschleife.** Am 03.12.2026 am eigenen Rechner
        gesehen: Ein per USB angestecktes Handy gilt als Scanner-
        Kandidat (es meldet sich als »herstellereigen« und hat einen
        Interrupt-Endpunkt), lässt sein Interface aber nicht belegen —
        gvfs hält es für MTP fest. Der Dienst scheiterte, das Gerät
        galt als weg, die Ausschau fand es drei Sekunden später
        wieder, und das Fenster baute sich im Sieben-Sekunden-Takt
        neu auf.

        Gezählt wird **unabhängig vom Grund**: »Resource busy« ist
        nur einer von vielen, und die anderen kenne ich noch nicht.
        """
        self._gestartet_um = None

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

        # **Den Faden beim Beenden anhalten — auf jedem Weg dorthin.**
        # Über das Tray-Menü geschah das schon; über ein SIGTERM von
        # systemd nicht. Dann zerstört Qt einen laufenden `QThread`,
        # und das endet in `QThread::~QThread` mit einem Abbruch:
        # »Destroyed while thread is still running«. Am 03.12.2026 in
        # einer Rückverfolgung gesehen.
        #
        # Schlimmer als der Abbruch ist, was er hinterlässt: Das
        # USB-Interface wird nicht freigegeben. Das nächste Programm —
        # auch SCANSuite selbst beim Neustart — findet den Scanner
        # belegt.
        #
        # `aboutToQuit` greift bei jedem Beenden-Weg, auch bei denen,
        # die es noch nicht gibt.
        anwendung.aboutToQuit.connect(self._dienst_anhalten)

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
        if self._aufgegeben(self.scanner.kennung):
            return
        # **Der alte Faden wird nicht einfach überschrieben.**
        #
        # `self.faden = DienstFaden(...)` ließ die letzte
        # Python-Referenz auf den vorigen fallen. Ist der noch nicht
        # vollständig abgebaut — Qt stellt nach dem Ende von `run()`
        # noch Signale zu —, wird ein lebendiges QThread-Objekt
        # freigegeben. Das endet je nach Qt-Fassung mit einem
        # Segmentierungsfehler.
        #
        # Zwei Anwender haben am 05./06.12.2026 genau solche gemeldet,
        # jeweils rund um das Ende des Dienstfadens. Hier reproduzieren
        # ließ sich keiner; das ist ein begründeter Verdacht und kein
        # Beweis. `deleteLater()` ist aber in jedem Fall richtig: Es
        # überlässt Qt den Zeitpunkt, statt ihn zu erzwingen.
        if self.faden is not None:
            self.faden.deleteLater()

        # **Mit Eltern.** Dann hält Qt selbst eine Referenz, und die
        # Lebensdauer hängt nicht mehr allein an dieser einen
        # Zuweisung.
        self._absichtlich_angehalten = False
        self.faden = DienstFaden(self.scanner, self.einstellungen,
                                 frage_senden=self.sendefrage.frage,
                                 eltern=self.fenster)
        self.faden.gemeldet.connect(self._auf_meldung)
        self.faden.beendet.connect(self._auf_dienstende)
        self._gestartet_um = time.monotonic()
        self.faden.start()

    def _aufgegeben(self, kennung):
        return self._fehlstarts.get(kennung, 0) >= HOECHSTE_FEHLSTARTS

    def _dienst_anhalten(self, dann=None):
        """Den Tastendienst beenden, damit der Scanner frei wird.

        **Mit `dann` wird nicht gewartet, sondern zurückgerufen.**

        Bis zum 05.12.2026 wartete diese Methode immer — bis zu 30
        Sekunden, und zwar im Thread, der das Fenster zeichnet. Ein
        Anwender meldete »Absturz beim Start eines Testausdrucks,
        Einrichtung muss wiederholt werden«: Das Fenster reagierte
        nicht mehr, die Arbeitsumgebung legte ihre »Programm antwortet
        nicht«-Frage darüber, und ein Klick auf »Beenden erzwingen«
        sah aus wie ein Absturz.

        Der Dienst merkt den Abbruch »spätestens nach einer Sekunde —
        oder nach einem laufenden Scan«. Letzterer dauert mit
        Texterkennung gut und gern zwanzig Sekunden.

        **Ohne `dann` wird weiter gewartet, und das ist richtig:** Beim
        Programmende muss das Gerät frei sein, bevor der Prozess
        endet. Dort gibt es kein Fenster mehr, das einfrieren könnte.
        """
        # **Merken, dass das Anhalten gewollt war.** Sonst hält
        # `_auf_dienstende` es für ein abgezogenes Gerät, setzt
        # `self.scanner = None` und startet die Ausschau — die den
        # Scanner sofort wiederfindet und den Dienst neu startet.
        #
        # Beim Testscan traf das zusammen: Der neue Dienst öffnete
        # SANE, während der Scanfaden dasselbe tat. Zwei Fäden auf
        # demselben Gerät, und das Ergebnis war ein
        # Segmentierungsfehler. Ein Anwender hat das am 08.12.2026
        # eingekreist — »überspringe ich den Testscan, ist alles OK«.
        self._absichtlich_angehalten = True

        if self.faden is None or not self.faden.isRunning():
            if dann is not None:
                dann()
            return

        if dann is not None:
            # **Einmalig.** Ohne `SingleShotConnection` sammelt sich
            # bei jedem Testscan eine weitere Verbindung an, und beim
            # fünften Mal startet der Scan fünfmal.
            self.faden.finished.connect(
                dann, Qt.ConnectionType.SingleShotConnection)
            self.faden.anhalten()
            return

        self.faden.anhalten()
        if not self.faden.wait(30000):
            logger.warning("Der Dienstfaden endet nicht, er wird "
                           "liegen gelassen")

    def _pause_umgelegt(self, angehalten):
        """Den Pause-Schalter im Leistenmenü umlegen.

        **Mit Rückruf, nicht blockierend.** Hier stand
        `self._dienst_anhalten()` ohne Argument — und das wartet bis
        zu 30 Sekunden auf das Ende des Dienstfadens, im Thread, der
        das Fenster zeichnet.

        Beim Testscan war derselbe Fehler am 05.12.2026 schon
        behoben; diese Stelle blieb stehen. Ein Anwender meldete am
        12.12.2026: »Anhalten ohne das Programm zu beenden
        funktioniert nicht: SCANSuite stürzt in dem Fall ab (und ist
        damit auch beendet).«

        Das Schlimmste daran ist die Folge: Wer SCANSuite als
        Nutzerdienst laufen lässt, bekommt nach dem Abschuss einen
        Neustart durch systemd — und sein Scanner bleibt belegt.
        """
        if angehalten:
            self._setze_zustand("wird angehalten …")
            self._dienst_anhalten(dann=self._jetzt_angehalten)
        else:
            self._dienst_starten()
            self._setze_zustand("lauscht auf Tasten")

    def _jetzt_angehalten(self):
        """Der Dienst ist wirklich zu Ende — jetzt ist der Scanner frei."""
        self._setze_zustand("angehalten — Scanner ist frei")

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

        # **Abgezogene Geräte bekommen eine neue Chance.** Sonst
        # müsste man SCANSuite neu starten, nachdem man das störende
        # Programm beendet oder das Handy abgesteckt hat.
        if self._fehlstarts:
            angesteckt = _angesteckte_kennungen()
            for kennung in list(self._fehlstarts):
                if kennung not in angesteckt:
                    logger.info("%s ist abgezogen — wird wieder "
                                "versucht", kennung)
                    del self._fehlstarts[kennung]

        gefunden = _scanner_suchen(
            ausser={k for k in self._fehlstarts if self._aufgegeben(k)})
        if gefunden is None:
            return

        self.ausschau.stop()
        self.scanner = gefunden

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

        if self._absichtlich_angehalten:
            # Wer selbst angehalten hat, startet selbst wieder — über
            # den Pause-Schalter oder nach dem Testscan.
            self._setze_zustand("angehalten — Scanner ist frei")
            return

        # **Hat der Dienst überhaupt gearbeitet?** Einer, der lauscht,
        # läuft stundenlang; einer, der das USB-Interface nicht
        # belegen kann, endet in Bruchteilen einer Sekunde. Ohne diese
        # Unterscheidung wird ein Gerät, das sich nie belegen lässt,
        # endlos neu probiert.
        gescheitert = (self._gestartet_um is not None
                       and time.monotonic() - self._gestartet_um
                       < MINDESTLAUFZEIT_S)
        kennung = self.scanner.kennung if self.scanner else None
        if gescheitert and kennung:
            self._fehlstarts[kennung] = self._fehlstarts.get(kennung, 0) + 1

        if kennung and self._aufgegeben(kennung):
            # **Hier endet die Schleife.** Nicht mehr neu starten und
            # nicht weiter Ausschau halten — und sagen, warum, denn
            # sonst sieht es aus, als täte SCANSuite nichts mehr.
            name = self.scanner.name
            logger.warning(
                "%s wird nicht mehr versucht: Der Dienst endete "
                "%d-mal sofort.", name, self._fehlstarts[kennung])
            self.ausschau.stop()
            self._setze_zustand("%s lässt sich nicht belegen" % name)
            self._auf_meldung(
                "%s ließ sich nicht belegen und wird nicht weiter "
                "versucht. Hält ein anderes Programm das Gerät? Bei "
                "einem Handy am USB ist das normal — es wird für den "
                "Dateizugriff festgehalten." % name, False)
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
        """Auf Zuruf des Anwenders enden — und zwar endgültig.

        **Der Showstopper vom 05.12.2026.** Läuft SCANSuite als
        Nutzerdienst (`install.sh --nur-mit-scanner`), startet systemd
        es nach jedem unsauberen Ende neu. Ein Anwender meldete:
        »Beenden oder Anhalten über das Tray-Icon hilft auch nicht,
        ScanSuite startet immer wieder neu« — und sein
        GNOME-Dokumentenscanner kam nicht mehr an das Gerät.

        Deshalb wird die Unit mit gestoppt, bevor der Prozess endet.
        `systemctl --user stop` merkt sich den Wunsch; ohne das sieht
        systemd nur einen beendeten Prozess und beginnt von vorn.

        Scheitert der Aufruf — kein systemd, Dienst gar nicht
        eingerichtet, `systemctl` nicht da —, wird trotzdem beendet.
        Das Beenden darf an der Aufräumarbeit nicht hängen bleiben.
        """
        self._dienst_anhalten()
        self._unit_stoppen()
        self.anwendung.quit()

    @staticmethod
    def _unit_stoppen():
        """Den Nutzerdienst anhalten, falls SCANSuite als solcher läuft."""
        import shutil
        import subprocess

        programm = shutil.which("systemctl")
        if programm is None:
            return
        try:
            # `--no-block`: Wir warten nicht auf systemd, sonst hängt
            # das Beenden an einem Dienst, der sich gerade selbst
            # beendet — er wartet auf uns, wir auf ihn.
            subprocess.run([programm, "--user", "stop", "--no-block",
                            "scansuite.service"],
                           capture_output=True, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError) as fehler:
            logger.info("Der Nutzerdienst ließ sich nicht anhalten: %s",
                        fehler)


def _auf_abschuss_hoeren(anwendung):
    """Auf SIGTERM und SIGINT ordentlich beenden.

    **Sonst merkt Qt vom Abschuss nichts.** `systemctl --user stop`
    schickt SIGTERM; ohne diesen Umweg endet der Prozess mitten in der
    Ereignisschleife, `aboutToQuit` läuft nie, und der Dienstfaden
    wird nicht angehalten.

    Der Umweg über einen Zeitgeber ist nötig: Ein Python-Signalhandler
    läuft erst, wenn der Interpreter wieder an die Reihe kommt — und
    in Qts Ereignisschleife tut er das sonst nicht. Ein Zeitgeber, der
    nichts tut, gibt ihm regelmäßig die Gelegenheit.
    """
    import signal

    def anhalten(*_):
        logger.info("Beendet auf Zuruf des Systems")
        anwendung.quit()

    for zeichen in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(zeichen, anhalten)
        except (OSError, ValueError):
            # Nicht im Hauptfaden, oder das System kennt es nicht.
            logger.info("Signal %s ließ sich nicht einhängen", zeichen)

    wecker = QTimer(anwendung)
    wecker.setInterval(500)
    wecker.timeout.connect(lambda: None)
    wecker.start()
    return wecker


def _absturzspur_einschalten():
    """Bei einem Absturz zeigen, **wo** im Programm er passiert ist.

    **Weil Raten teuer geworden ist.** Zwei Anwender melden seit dem
    05.12.2026 Segmentierungsfehler, die sich hier nicht
    reproduzieren lassen — anderes System, andere Qt-Fassung, anderer
    Scanner. Zweimal habe ich eine Ursache gefunden, behoben, für
    erledigt erklärt — und beide Male lag ich daneben, weil meine
    Reproduktion nur einen Teil abdeckte.

    `faulthandler` schreibt beim Absturz die Aufrufkette **jedes**
    Python-Fadens nach stderr. Das sagt nicht, was in der
    C-Bibliothek schiefging, aber es sagt, welche Zeile SCANSuite
    gerade ausführte — und das ist der Unterschied zwischen einer
    Vermutung und einer Spur.

    Es gehört zur Standardbibliothek, kostet nichts und ist für
    Anwender unsichtbar, solange nichts abstürzt. Mit
    `SCANSUITE_KEINE_ABSTURZSPUR=1` lässt es sich abschalten.
    """
    import faulthandler
    import os

    if os.environ.get("SCANSUITE_KEINE_ABSTURZSPUR", "").strip() \
            not in ("", "0"):
        return
    try:
        faulthandler.enable()
    except Exception:          # pragma: no cover
        # Eine Diagnosehilfe darf den Start nicht verhindern.
        logger.debug("faulthandler ließ sich nicht einschalten",
                     exc_info=True)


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

    _absturzspur_einschalten()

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

    _auf_abschuss_hoeren(anwendung)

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
