"""Prüft, dass SCANSuite einen später angesteckten Scanner bemerkt.

**Der Befund vom 03.12.2026, von Stephan:** »Die Suite hat den
Scanner erst erkannt, als ich sie noch mal geschlossen und neu
gestartet habe.« Gesucht wurde genau einmal, beim Start in `main()`.
Danach nie wieder.

Die udev-Regel löst das nicht: Sie startet SCANSuite beim Anstecken,
aber eine laufende Instanz beendet den zweiten Start sofort wieder —
die Einmalwache sorgt dafür, und das ist auch richtig so. Für den
Anwender sah es aus, als möge das Programm sein Gerät nicht.
"""

import logging
import unittest
from unittest import mock

try:
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon

    from scansuite.einstellungen import Einstellungen
    from scansuite.ui import app as modul
    QT_DA = True
except ImportError:                      # pragma: no cover
    QT_DA = False


class _Scanner:
    """Ein gefundener Scanner, so weit die Anwendung ihn braucht."""

    def __init__(self, name="LiDE 400"):
        from scansuite.tasten import profile
        from scansuite.tasten.usb import GefundenesGeraet, Lauschstelle
        self.name = name
        self.profil = profile.LIDE400
        self.kennung = "04a9:1912"
        self.geraet = GefundenesGeraet(
            hersteller_id=0x04A9, produkt_id=0x1912, bus=1, adresse=2,
            modell=name,
            lauschstelle=Lauschstelle(schnittstelle=0, endpunkt=0x89,
                                      paketgroesse=32),
            klassen=frozenset({7, 255}))

    sane_modell = ""

    def mit_sane_modell(self, modell):
        """Wie beim echten `Scanner`: eine Kopie mit dem SANE-Namen.

        Die Attrappe ändert sich an Ort und Stelle statt zu kopieren —
        für den Test genügt das, und es hält ihn kurz.
        """
        if modell:
            self.sane_modell = modell.strip()
        return self


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestAusschau(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _anwendung(self, scanner=None, mit_dienst=True):
        with mock.patch.object(modul.QSystemTrayIcon,
                               "isSystemTrayAvailable", return_value=False), \
             mock.patch.object(modul, "DienstFaden") as faden:
            f = modul.Anwendung(self.app, scanner, Einstellungen(),
                                mit_dienst=mit_dienst)
        f._dienstfaden_attrappe = faden
        self.addCleanup(f.ausschau.stop)
        self.addCleanup(f.fenster.deleteLater)
        return f

    # ----------------------------------------------------- Wann gesucht wird

    def test_ohne_scanner_wird_ausschau_gehalten(self):
        """**Der Kern.** Vorher wartete SCANSuite passiv, bis jemand
        es neu startete."""
        self.assertTrue(self._anwendung().ausschau.isActive())

    def test_mit_scanner_nicht(self):
        """Wer ein Gerät hat, braucht keine Abfrage im Hintergrund."""
        self.assertFalse(self._anwendung(_Scanner()).ausschau.isActive())

    def test_ohne_dienst_auch_nicht(self):
        """`--nur-fenster` soll nichts im Hintergrund tun."""
        f = self._anwendung(mit_dienst=False)
        self.assertFalse(f.ausschau.isActive())

    # ------------------------------------------------- Was beim Finden passiert

    def test_ein_angesteckter_scanner_wird_uebernommen(self):
        f = self._anwendung()
        with mock.patch.object(modul, "_scanner_suchen",
                               return_value=_Scanner()), \
             mock.patch.object(modul, "DienstFaden"):
            f._nach_scanner_sehen()
        self.assertIsNotNone(f.scanner)
        self.assertEqual(f.scanner.name, "LiDE 400")

    def test_danach_wird_nicht_weiter_gesucht(self):
        f = self._anwendung()
        with mock.patch.object(modul, "_scanner_suchen",
                               return_value=_Scanner()), \
             mock.patch.object(modul, "DienstFaden"):
            f._nach_scanner_sehen()
        self.assertFalse(f.ausschau.isActive())

    def test_das_fenster_zeigt_dann_das_geraet(self):
        """**Sonst stünde dort weiter »Kein Scanner gefunden«** — mit
        leerer Tastenseite, obwohl das Gerät da ist."""
        f = self._anwendung()
        altes = f.fenster
        with mock.patch.object(modul, "_scanner_suchen",
                               return_value=_Scanner()), \
             mock.patch.object(modul, "DienstFaden"):
            f._nach_scanner_sehen()
        self.assertIsNot(f.fenster, altes)
        self.assertIsNotNone(f.fenster.scanner)

    def test_die_tastenbelegung_wird_vorbelegt(self):
        """Ein frisch angestecktes Gerät ohne Belegung wäre stumm."""
        f = self._anwendung()
        self.assertFalse(f.einstellungen.tastenbelegung)
        with mock.patch.object(modul, "_scanner_suchen",
                               return_value=_Scanner()), \
             mock.patch.object(modul, "DienstFaden"):
            f._nach_scanner_sehen()
        self.assertTrue(f.einstellungen.tastenbelegung)

    def test_ohne_fund_bleibt_alles_wie_es_war(self):
        f = self._anwendung()
        altes = f.fenster
        with mock.patch.object(modul, "_scanner_suchen", return_value=None):
            f._nach_scanner_sehen()
        self.assertIsNone(f.scanner)
        self.assertIs(f.fenster, altes)
        self.assertTrue(f.ausschau.isActive())

    # ------------------------------------------------------- Nach dem Abziehen

    def test_nach_dem_abziehen_wird_wieder_gesucht(self):
        """Sonst bliebe SCANSuite blind, bis jemand es neu startet —
        genau der Zustand, der den Befund ausgelöst hat."""
        f = self._anwendung(_Scanner())
        self.assertFalse(f.ausschau.isActive())
        f._auf_dienstende()
        self.assertIsNone(f.scanner)
        self.assertTrue(f.ausschau.isActive())

    def test_beim_anhalten_wird_nicht_gesucht(self):
        """Wer von Hand anhält, will den Scanner freigeben — nicht,
        dass SCANSuite ihn gleich wieder greift."""
        f = self._anwendung(_Scanner())
        f.tray = mock.Mock()
        f.tray.pause.isChecked.return_value = True
        f._auf_dienstende()
        self.assertFalse(f.ausschau.isActive())

    def test_der_takt_ist_nicht_zu_hektisch(self):
        """Eine USB-Abfrage je Sekunde wäre Unruhe ohne Gewinn."""
        self.assertGreaterEqual(modul.AUSSCHAU_MS, 2000)
        self.assertLessEqual(modul.AUSSCHAU_MS, 10000)


class _Handy(_Scanner):
    """Ein Gerät, das wie ein Scanner aussieht und keiner ist.

    Am 03.12.2026 am eigenen Rechner: ein per USB angestecktes
    Android-Handy. Es meldet sich als »herstellereigen« und hat einen
    Interrupt-Endpunkt — beides trifft auf Scanner zu. Sein Interface
    lässt es aber nicht belegen, weil es für den Dateizugriff
    festgehalten wird.
    """

    def __init__(self):
        super().__init__(name="Beispielhandy X1")
        self.kennung = "1234:5678"


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestStartschleife(unittest.TestCase):
    """**Die Kehrseite der Ausschau, und sie war schlimmer als das
    Problem, das sie löste.**

    Scheitert der Dienst sofort, gilt der Scanner als weg; die
    Ausschau findet ihn drei Sekunden später wieder und startet neu.
    Dabei wird jedes Mal das Fenster neu aufgebaut — es ging im
    Sieben-Sekunden-Takt auf und zu, solange das Handy am Kabel hing.

    Das Journal zeigte es Zeile für Zeile:

        Lausche an Beispielhandy X1.
        Zugriff gescheitert: Interface 0 nicht zu belegen: Resource busy
        Scanner angesteckt: Beispielhandy X1
        Lausche an Beispielhandy X1.
        …
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _anwendung(self, scanner=None):
        with mock.patch.object(modul.QSystemTrayIcon,
                               "isSystemTrayAvailable", return_value=False), \
             mock.patch.object(modul, "DienstFaden"):
            f = modul.Anwendung(self.app, scanner, Einstellungen())
        self.addCleanup(f.ausschau.stop)
        self.addCleanup(f.fenster.deleteLater)
        return f

    def _dienst_scheitert(self, f):
        """Einen Lauf nachstellen, der sofort endet."""
        f._gestartet_um = modul.time.monotonic() - 0.1
        with mock.patch.object(modul, "_angesteckte_kennungen",
                               return_value={"1234:5678"}):
            f._auf_dienstende()

    def test_ein_fehlstart_wird_gezaehlt(self):
        f = self._anwendung(_Handy())
        self._dienst_scheitert(f)
        self.assertEqual(f._fehlstarts.get("1234:5678"), 1)

    def test_ein_langer_lauf_zaehlt_nicht(self):
        """Ein abgezogener Scanner nach Stunden Betrieb ist kein
        Fehlstart — sonst setzte ein ganz normales Abziehen das Gerät
        auf die Sperrliste."""
        f = self._anwendung(_Scanner())
        f._fehlstarts.clear()
        f._gestartet_um = modul.time.monotonic() - 3600
        f._auf_dienstende()
        self.assertEqual(f._fehlstarts, {})

    def test_nach_zwei_fehlstarts_wird_aufgegeben(self):
        """**Hier endet die Schleife.**"""
        f = self._anwendung(_Handy())
        self._dienst_scheitert(f)
        f.scanner = _Handy()
        self._dienst_scheitert(f)
        self.assertTrue(f._aufgegeben("1234:5678"))
        self.assertFalse(f.ausschau.isActive())

    def test_danach_wird_der_dienst_nicht_mehr_gestartet(self):
        f = self._anwendung(_Handy())
        f._fehlstarts["1234:5678"] = modul.HOECHSTE_FEHLSTARTS
        f.faden = None
        with mock.patch.object(modul, "DienstFaden") as faden:
            f._dienst_starten()
        faden.assert_not_called()

    def test_die_ausschau_uebergeht_das_geraet(self):
        """Sonst würde es beim nächsten Durchgang wieder aufgegriffen
        — und das Fenster baute sich erneut auf."""
        f = self._anwendung()
        f._fehlstarts["1234:5678"] = modul.HOECHSTE_FEHLSTARTS
        gesehen = {}

        def suchen(ausser=()):
            gesehen["ausser"] = set(ausser)
            return None

        with mock.patch.object(modul, "_scanner_suchen", suchen), \
             mock.patch.object(modul, "_angesteckte_kennungen",
                               return_value={"1234:5678"}):
            f._nach_scanner_sehen()
        self.assertIn("1234:5678", gesehen["ausser"])

    def test_es_wird_gesagt_warum(self):
        """**Sonst sieht es aus, als täte SCANSuite nichts mehr.** Wer
        das Fenster offen hat, soll lesen können, woran es liegt — und
        dass ein Handy am USB dafür der Normalfall ist."""
        f = self._anwendung(_Handy())
        gemeldet = []
        f._auf_meldung = lambda text, gut: gemeldet.append((text, gut))
        self._dienst_scheitert(f)
        f.scanner = _Handy()
        self._dienst_scheitert(f)
        self.assertTrue(gemeldet)
        text, gut = gemeldet[-1]
        self.assertFalse(gut)
        self.assertIn("Handy", text)

    def test_abgezogen_gibt_eine_neue_chance(self):
        """Sonst müsste man SCANSuite neu starten, nachdem man das
        störende Programm beendet oder das Handy abgesteckt hat."""
        f = self._anwendung()
        f._fehlstarts["1234:5678"] = modul.HOECHSTE_FEHLSTARTS
        with mock.patch.object(modul, "_scanner_suchen",
                               return_value=None), \
             mock.patch.object(modul, "_angesteckte_kennungen",
                               return_value=set()):
            f._nach_scanner_sehen()
        self.assertEqual(f._fehlstarts, {})

    def test_ein_anderes_geraet_wird_trotzdem_genommen(self):
        """**Die Sperre gilt dem einen Gerät, nicht der Suche.** Wer
        neben dem Handy einen echten Scanner ansteckt, soll ihn
        bekommen."""
        f = self._anwendung()
        f._fehlstarts["1234:5678"] = modul.HOECHSTE_FEHLSTARTS
        with mock.patch.object(
                 modul, "_scanner_suchen",
                 side_effect=lambda ausser=(): _Scanner()), \
             mock.patch.object(modul, "_angesteckte_kennungen",
                               return_value={"1234:5678", "04a9:1912"}), \
             mock.patch.object(modul, "DienstFaden"):
            f._nach_scanner_sehen()
        self.assertEqual(f.scanner.kennung, "04a9:1912")

    def test_die_grenzen_sind_vernuenftig(self):
        """Ein Dienst, der lauscht, läuft stundenlang; einer, der das
        Interface nicht belegen kann, endet in Bruchteilen einer
        Sekunde. Dazwischen ist viel Luft."""
        self.assertGreaterEqual(modul.MINDESTLAUFZEIT_S, 2)
        self.assertLessEqual(modul.MINDESTLAUFZEIT_S, 30)
        self.assertGreaterEqual(modul.HOECHSTE_FEHLSTARTS, 2)


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestOrdentlichBeenden(unittest.TestCase):
    """**Der Faden muss angehalten werden, egal wie beendet wird.**

    Über das Tray-Menü geschah das schon; über ein SIGTERM von
    systemd nicht. Dann zerstört Qt einen laufenden `QThread`, und das
    endet in `QThread::~QThread` mit einem Abbruch — am 03.12.2026 in
    einer Rückverfolgung gesehen:

        QThread::~QThread → QMessageLogger::fatal → abort

    Schlimmer als der Abbruch ist, was er hinterlässt: Das
    USB-Interface wird nicht freigegeben. Das nächste Programm — auch
    SCANSuite selbst beim Neustart — findet den Scanner belegt.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_beim_beenden_wird_der_faden_angehalten(self):
        """`aboutToQuit` greift bei jedem Beenden-Weg, auch bei denen,
        die es noch nicht gibt."""
        with mock.patch.object(modul.QSystemTrayIcon,
                               "isSystemTrayAvailable", return_value=False), \
             mock.patch.object(modul, "DienstFaden"):
            f = modul.Anwendung(self.app, _Scanner(), Einstellungen())
        self.addCleanup(f.fenster.deleteLater)
        self.addCleanup(f.ausschau.stop)

        angehalten = []
        f._dienst_anhalten = lambda: angehalten.append(1)
        # Nicht die echte Anwendung beenden — nur das Signal auslösen,
        # an dem das Anhalten hängt.
        self.app.aboutToQuit.emit()
        self.assertTrue(angehalten)

    def test_sigterm_wird_eingehaengt(self):
        """Ohne das endet der Prozess mitten in der Ereignisschleife,
        und `aboutToQuit` läuft nie."""
        import signal
        vorher = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, vorher)
        wecker = modul._auf_abschuss_hoeren(self.app)
        self.addCleanup(wecker.stop)
        self.assertIsNot(signal.getsignal(signal.SIGTERM), vorher)

    def test_ein_wecker_laeuft_mit(self):
        """**Der Umweg ist nötig.** Ein Python-Signalhandler läuft
        erst, wenn der Interpreter wieder an die Reihe kommt — und in
        Qts Ereignisschleife tut er das sonst nicht. Ein Zeitgeber,
        der nichts tut, gibt ihm regelmäßig die Gelegenheit."""
        import signal
        vorher = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, vorher)
        wecker = modul._auf_abschuss_hoeren(self.app)
        self.addCleanup(wecker.stop)
        self.assertTrue(wecker.isActive())
        self.assertLessEqual(wecker.interval(), 1000)


if __name__ == "__main__":
    unittest.main()
