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
