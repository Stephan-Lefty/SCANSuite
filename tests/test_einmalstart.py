"""Prüft, dass SCANSuite nur einmal läuft.

**Warum das einen Test wert ist:** Am 01.12.2026 liefen vier Instanzen
gleichzeitig, weil das Fenster beim Schließen nur ins Tray geht. Die
erste hielt das USB-Interface, die vierte konnte deshalb nicht
scannen — und die Fehlermeldung (»Invalid argument«) zeigte in eine
ganz andere Richtung.

Der Test braucht Qt. Fehlt es, wird übersprungen statt rot zu werden:
Der Kern von SCANSuite läuft auch ohne Oberfläche.
"""

import unittest

try:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from scansuite.ui.einmalstart import Einmalwache
    QT_DA = True
except ImportError:                      # pragma: no cover
    QT_DA = False


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestEinmalwache(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        self.wachen = []

    def tearDown(self):
        for wache in self.wachen:
            wache.schliessen()

    def _wache(self):
        wache = Einmalwache()
        # Jeder Test bekommt einen eigenen Namen, sonst stolpern sie
        # übereinander - und eine laufende SCANSuite ebenfalls.
        wache.name = "scansuite-test-%d-%s" % (id(self), self._testMethodName)
        self.wachen.append(wache)
        return wache

    def test_die_erste_findet_niemanden(self):
        self.assertFalse(self._wache().schon_da())

    def test_die_zweite_findet_die_erste(self):
        erste = self._wache()
        erste.schon_da()
        self.assertTrue(erste.bewachen())

        zweite = self._wache()
        zweite.name = erste.name
        self.assertTrue(zweite.schon_da())

    def test_die_erste_wird_benachrichtigt(self):
        """Sonst passiert beim zweiten Start scheinbar gar nichts."""
        erste = self._wache()
        erste.schon_da()
        erste.bewachen()

        gerufen = []
        erste.wieder_gerufen.connect(lambda: gerufen.append(True))

        zweite = self._wache()
        zweite.name = erste.name
        zweite.schon_da()

        QTimer.singleShot(300, self.app.quit)
        self.app.exec()
        self.assertTrue(gerufen)

    def test_nach_dem_schliessen_ist_der_platz_frei(self):
        erste = self._wache()
        erste.schon_da()
        erste.bewachen()
        erste.schliessen()

        zweite = self._wache()
        zweite.name = erste.name
        self.assertFalse(zweite.schon_da())

    def test_verwaiste_steckdose_sperrt_nicht_aus(self):
        """Stürzt SCANSuite ab, bleibt die Datei liegen. Ohne Aufräumen
        ließe sich das Programm danach nie wieder starten."""
        from PySide6.QtNetwork import QLocalServer

        wache = self._wache()
        # Eine Leiche hinterlassen, wie nach einem Absturz.
        leiche = QLocalServer()
        leiche.listen(wache.name)
        leiche.close()          # ohne removeServer - genau der Fall

        self.assertFalse(wache.schon_da())
        self.assertTrue(wache.bewachen())

    def test_der_name_haengt_am_benutzer(self):
        """Zwei Anwender auf einem Rechner dürfen sich nicht aussperren."""
        import getpass
        self.assertIn(getpass.getuser(), Einmalwache().name)


if __name__ == "__main__":
    unittest.main()
