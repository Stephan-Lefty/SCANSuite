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


if __name__ == "__main__":
    unittest.main()
