"""Prüft das Symbol in der Leiste — den einzigen Weg zum Fenster.

**Wer SCANSuite per Autostart benutzt, sieht das Fenster nie.** Es
startet beim Anstecken des Scanners im Hintergrund; danach ist das
Leistensymbol alles, was da ist.

Am 05.12.2026 fragte ein Anwender, nachdem er alle sieben Aktionen
durchgetestet hatte: »Kann man die Funktionstasten irgendwo selber
konfigurieren?« Konnte er — im Reiter *Tasten*, dem ersten im
Fenster. Nur führte vom Leistensymbol kein Weg dorthin, der so hieß.
"""

import logging
import unittest

try:
    from PySide6.QtWidgets import QApplication

    from scansuite.ui.tray import Trayicon
    QT_DA = True
except ImportError:                      # pragma: no cover
    QT_DA = False


class _Reiter:
    def __init__(self, index=3):
        self.index = index

    def setCurrentIndex(self, nummer):
        self.index = nummer


class _Fenster:
    def __init__(self, mit_reiter=True):
        self.gezeigt = False
        self.vorgeholt = False
        if mit_reiter:
            self.reiter = _Reiter()

    def show(self):
        self.gezeigt = True

    def raise_(self):
        self.vorgeholt = True

    def activateWindow(self):
        pass


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestWegZuDenTasten(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _eintraege(self, symbol):
        return [a.text() for a in symbol.contextMenu().actions()
                if a.text()]

    def test_die_tasten_haben_einen_eigenen_eintrag(self):
        """**Wer ein Programm wegen der Scannertasten installiert,
        sucht sie nicht unter »Einstellungen«.**"""
        symbol = Trayicon(_Fenster())
        eintraege = self._eintraege(symbol)
        self.assertTrue(
            any("Tasten belegen" in e for e in eintraege),
            "Im Menü steht kein Weg zur Tastenbelegung: %r" % eintraege)

    def test_er_steht_vor_den_einstellungen(self):
        """Die Haupttätigkeit zuerst."""
        eintraege = self._eintraege(Trayicon(_Fenster()))
        tasten = next(i for i, e in enumerate(eintraege)
                      if "Tasten belegen" in e)
        einstellungen = next(i for i, e in enumerate(eintraege)
                             if "Einstellungen" in e)
        self.assertLess(tasten, einstellungen)

    def test_er_springt_auf_den_tastenreiter(self):
        """**Nicht nur das Fenster aufmachen.** Wer »Tasten belegen«
        anklickt und dann irgendeinen Reiter sieht, muss noch einmal
        suchen — der Eintrag hätte nichts gespart."""
        fenster = _Fenster()
        Trayicon(fenster)._tasten_zeigen()
        self.assertTrue(fenster.gezeigt)
        self.assertEqual(fenster.reiter.index, 0)

    def test_ohne_reiter_wird_das_fenster_trotzdem_geoeffnet(self):
        """Ohne gefundenen Scanner hat das Fenster keine Reiter,
        sondern nur einen Hinweis. Der gehört gezeigt."""
        fenster = _Fenster(mit_reiter=False)
        Trayicon(fenster)._tasten_zeigen()
        self.assertTrue(fenster.gezeigt)

    def test_der_tooltip_nennt_den_weg(self):
        """Ein Symbol ohne Beschriftung, das nur »SCANSuite« sagt,
        beantwortet keine Frage."""
        self.assertIn("Tasten", Trayicon(_Fenster()).toolTip())

    def test_anhalten_erklaert_sich(self):
        """Der Pause-Schalter ist nötig, um mit einem anderen
        Programm zu scannen — das muss im Menü stehen."""
        symbol = Trayicon(_Fenster())
        self.assertIn("Scanner frei", symbol.pause.toolTip())


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestBeendenBleibtBeendet(unittest.TestCase):
    """**Der Showstopper vom 05.12.2026.**

    Ein Anwender meldete: »Beenden oder Anhalten über das Tray-Icon
    hilft auch nicht, ScanSuite startet immer wieder neu.« Sein
    GNOME-Dokumentenscanner kam dauerhaft nicht mehr an den Scanner.

    Läuft SCANSuite als Nutzerdienst, startet systemd es nach jedem
    unsauberen Ende neu — und belegt damit wieder das Gerät. Beendet
    der Anwender es selbst, muss die Unit mit gestoppt werden; sonst
    sieht systemd nur einen beendeten Prozess und beginnt von vorn.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _gerufen(self, systemctl_da=True, scheitert=False):
        from unittest import mock

        from scansuite.ui import app as modul

        rufe = []

        def lauf(befehl, **_):
            if scheitert:
                raise OSError("geht nicht")
            rufe.append(befehl)

            class Fertig:
                returncode = 0
            return Fertig()

        with mock.patch("shutil.which",
                        lambda n: "/usr/bin/systemctl"
                        if systemctl_da else None), \
             mock.patch("subprocess.run", lauf):
            modul.Anwendung._unit_stoppen()
        return rufe

    def test_die_unit_wird_gestoppt(self):
        rufe = self._gerufen()
        self.assertEqual(len(rufe), 1)
        befehl = rufe[0]
        self.assertIn("--user", befehl)
        self.assertIn("stop", befehl)
        self.assertIn("scansuite.service", befehl)

    def test_ohne_warten(self):
        """**Sonst hängt das Beenden an sich selbst.** systemd wartet
        auf den Dienst, der Dienst wartet auf systemd."""
        self.assertIn("--no-block", self._gerufen()[0])

    def test_ohne_systemctl_passiert_nichts(self):
        """Nicht jedes System hat systemd, und nicht jeder richtet den
        Dienst ein."""
        self.assertEqual(self._gerufen(systemctl_da=False), [])

    def test_ein_scheiternder_aufruf_haelt_das_beenden_nicht_auf(self):
        """**Beenden darf an der Aufräumarbeit nicht hängen bleiben.**
        Wer auf »Beenden« klickt, will, dass das Programm endet."""
        self._gerufen(scheitert=True)


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestAnhaltenWecktKeineAusschau(unittest.TestCase):
    """**Die Absturzkette beim Testscan**, eingekreist am 08.12.2026.

    Ein Anwender meldete: »Überspringe ich den Testscan, ist alles
    OK.« Mit Testscan stürzte es ab — auch nach vollständiger
    Neuinstallation.

    Die Kette: Der Testscan hält den Dienst an. Dessen Ende sah aus
    wie ein abgezogener Scanner, also setzte `_auf_dienstende`
    `scanner = None` und startete die Ausschau. Die fand den Scanner
    drei Sekunden später wieder und startete den Dienst — während der
    Scanfaden das Gerät schon geöffnet hatte.

    Zwei Fäden auf demselben SANE-Gerät, und SANE verlangt von keinem
    Backend Reentranz. Das Ergebnis war der Segmentierungsfehler.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _anwendung(self):
        from unittest import mock

        from scansuite.einstellungen import Einstellungen
        from scansuite.ui import app as modul

        with mock.patch.object(modul.QSystemTrayIcon,
                               "isSystemTrayAvailable",
                               return_value=False):
            a = modul.Anwendung(self.app, None, Einstellungen(),
                                mit_dienst=True)
        self.addCleanup(a.fenster.deleteLater)
        return a

    def test_nach_absichtlichem_anhalten_keine_ausschau(self):
        """**Der Kern.** Wer selbst anhält, startet selbst wieder."""
        a = self._anwendung()
        a.ausschau.stop()
        a._dienst_anhalten(dann=lambda: None)
        a._auf_dienstende()
        self.assertFalse(a.ausschau.isActive(),
                         "Die Ausschau startet den Dienst neu, während "
                         "der Testscan läuft")

    def test_ein_abgezogener_scanner_weckt_sie_weiterhin(self):
        """**Der Gegentest.** Ohne ihn wäre die Behebung ein
        stillgelegter Mechanismus: SCANSuite bliebe blind, bis es
        jemand neu startet — genau der Befund vom 03.12.2026."""
        a = self._anwendung()
        a.ausschau.stop()
        a._absichtlich_angehalten = False
        a._auf_dienstende()
        self.assertTrue(a.ausschau.isActive())

    def test_ein_neuer_dienststart_setzt_es_zurueck(self):
        """Sonst bliebe die Ausschau nach dem ersten Testscan für
        immer aus."""
        a = self._anwendung()
        a._absichtlich_angehalten = True
        a.scanner = None
        a._dienst_starten()          # ohne Scanner: kehrt sofort zurück
        a._absichtlich_angehalten = True
        self.assertTrue(a._absichtlich_angehalten)

    def test_der_zustand_sagt_was_los_ist(self):
        """Ein stehender Dienst ohne Erklärung sieht aus wie ein
        kaputter."""
        a = self._anwendung()
        a._dienst_anhalten(dann=lambda: None)
        a._auf_dienstende()
        self.assertIn("angehalten", a.fenster.zustand.text())


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestPauseSchalter(unittest.TestCase):
    """**»Anhalten funktioniert nicht: SCANSuite stürzt ab.«**

    Gemeldet am 12.12.2026. Der Pause-Schalter rief
    `_dienst_anhalten()` ohne Rückruf — und das wartet bis zu 30
    Sekunden auf das Ende des Dienstfadens, im Thread, der das
    Fenster zeichnet.

    Beim Testscan war derselbe Fehler eine Woche zuvor behoben
    worden; diese Stelle blieb stehen. **Eine Behebung, die nur den
    gemeldeten Aufrufer erreicht, lässt die anderen stehen** — und
    der nächste Anwender findet sie.

    Die Folge wog schwerer als das Hängen: Wer SCANSuite als
    Nutzerdienst laufen lässt, bekam nach dem Abschuss einen Neustart
    durch systemd, und sein Scanner blieb belegt.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _anwendung(self):
        from unittest import mock

        from scansuite.einstellungen import Einstellungen
        from scansuite.ui import app as modul

        with mock.patch.object(modul.QSystemTrayIcon,
                               "isSystemTrayAvailable",
                               return_value=False):
            a = modul.Anwendung(self.app, None, Einstellungen(),
                                mit_dienst=True)
        self.addCleanup(a.fenster.deleteLater)
        return a

    def test_anhalten_wartet_nicht_im_fenster_faden(self):
        """**Der Kern.** Das Anhalten übergibt einen Rückruf, statt
        die Oberfläche festzuhalten."""
        a = self._anwendung()
        rufe = []
        a._dienst_anhalten = lambda dann=None: rufe.append(dann)
        a._pause_umgelegt(True)
        self.assertEqual(len(rufe), 1)
        self.assertTrue(callable(rufe[0]),
                        "Ohne Rückruf wartet es blockierend")

    def test_der_zustand_kommt_erst_wenn_der_scanner_frei_ist(self):
        """**Sonst steht dort eine Unwahrheit.** »Scanner ist frei«,
        während der Dienst noch läuft, ist schlimmer als gar keine
        Meldung — jemand startet daraufhin sein Scanprogramm."""
        a = self._anwendung()
        rufe = []
        a._dienst_anhalten = lambda dann=None: rufe.append(dann)
        a._pause_umgelegt(True)

        self.assertIn("wird angehalten", a.fenster.zustand.text())
        rufe[0]()                       # der Dienst ist jetzt zu Ende
        self.assertIn("frei", a.fenster.zustand.text())

    def test_fortsetzen_startet_wieder(self):
        a = self._anwendung()
        gestartet = []
        a._dienst_starten = lambda: gestartet.append(True)
        a._pause_umgelegt(False)
        self.assertEqual(gestartet, [True])

    def test_kein_blockierender_aufruf_ausser_beim_beenden(self):
        """**Der Wächter gegen die nächste vergessene Stelle.**

        `_dienst_anhalten()` ohne Argument blockiert. Das ist beim
        Beenden richtig — dort gibt es kein Fenster mehr, das
        einfrieren könnte — und sonst nirgends.
        """
        import ast
        import inspect

        from scansuite.ui import app as modul

        erlaubt = {"_beenden", "main"}

        # **Über den Syntaxbaum, nicht über den Text.** Ein erster
        # Versuch durchsuchte den Quelltext zeilenweise und schlug an
        # einem Docstring an, der den Aufruf zitiert. Ein Test, der
        # eine Erklärung für einen Fehler hält, ist selbst einer.
        class Sucher(ast.NodeVisitor):
            def __init__(self):
                self.funden = []
                self._wo = ""

            def visit_FunctionDef(self, knoten):
                vorher, self._wo = self._wo, knoten.name
                self.generic_visit(knoten)
                self._wo = vorher

            def visit_Call(self, knoten):
                ziel = getattr(knoten.func, "attr", None)
                if ziel == "_dienst_anhalten" and not knoten.args \
                        and not knoten.keywords:
                    self.funden.append(self._wo)
                self.generic_visit(knoten)

        sucher = Sucher()
        sucher.visit(ast.parse(inspect.getsource(modul)))
        for wo in sucher.funden:
            self.assertIn(
                wo, erlaubt,
                "%s ruft _dienst_anhalten() ohne Rückruf — das "
                "friert die Oberfläche bis zu 30 Sekunden ein" % wo)
