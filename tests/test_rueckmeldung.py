"""Prüft, dass eine Meldung dort landet, wo jemand hinsieht.

**Warum das einen Test wert ist:** Zweimal ist genau das schiefgegangen.
Am 01.12.2026 schrieb der Dienst nur auf die Standardausgabe — Stephans
Rückmeldung war »habe Auto Scan gedrückt, passiert nix«, obwohl zwölf
Sekunden lang gescannt worden war. Am 02.12.2026 lief der erste echte
Upload in die Cloud sauber durch, mit Textebene: »Aber es kam keine
Rückmeldung.« Der `Benachrichtiger` war gebaut — nur rief ihn
ausgerechnet die Fassung nicht, die als Dienst läuft.

Beide Male war der Code in Ordnung und die Auskunft unsichtbar. Hier
wird deshalb nicht geprüft, ob *gemeldet* wird, sondern **wohin**.
"""

import logging
import unittest
from unittest import mock

try:
    from PySide6.QtWidgets import QApplication

    from scansuite.einstellungen import Einstellungen
    from scansuite.ui import app as modul
    QT_DA = True
except ImportError:                      # pragma: no cover
    QT_DA = False


class _Blase:
    """Statt notify-send: merkt sich, was gemeldet wurde."""

    def __init__(self):
        self.meldungen = []

    def melde(self, text, titel="SCANSuite", dringend=False, bleibt=False):
        self.meldungen.append((text, dringend))
        return True


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestRueckmeldung(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)
        # Ohne Dienst und ohne Tray: Geprüft wird die Meldekette, nicht
        # der Scanner.
        with mock.patch.object(modul.QSystemTrayIcon,
                               "isSystemTrayAvailable", return_value=False):
            self.fuehrung = modul.Anwendung(
                self.app, None, Einstellungen(), mit_dienst=False)
        self.blase = _Blase()
        self.fuehrung.benachrichtiger = self.blase
        self.addCleanup(self.fuehrung.fenster.deleteLater)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    # --------------------------------------------------------- Die Blase

    def test_bei_geschlossenem_fenster_kommt_eine_blase(self):
        """**Der Normalfall.** Fenster zu, Taste am Gerät gedrückt —
        ohne Benachrichtigung passiert für den Anwender scheinbar
        nichts."""
        self.fuehrung.fenster.hide()
        self.fuehrung._auf_meldung("SEND: Scan-1.pdf ist in der Cloud", True)
        self.assertEqual(len(self.blase.meldungen), 1)
        self.assertIn("Cloud", self.blase.meldungen[0][0])

    def test_ein_fehler_kommt_dringend(self):
        self.fuehrung.fenster.hide()
        self.fuehrung._auf_meldung("SEND: Hochladen gescheitert", False)
        self.assertTrue(self.blase.meldungen[0][1])

    def test_ein_erfolg_kommt_nicht_dringend(self):
        self.fuehrung.fenster.hide()
        self.fuehrung._auf_meldung("SEND: alles gut", True)
        self.assertFalse(self.blase.meldungen[0][1])

    def test_lange_adressen_sprengen_die_blase_nicht(self):
        """Eine WebDAV-Adresse ist schnell 120 Zeichen lang."""
        self.fuehrung.fenster.hide()
        lang = "Scan.pdf ist in der Cloud: https://x.example/" + "a" * 300
        self.fuehrung._auf_meldung(lang, True)
        kurz = self.blase.meldungen[0][0]
        self.assertLessEqual(len(kurz), modul.Anwendung.MELDUNGSLAENGE)
        self.assertTrue(kurz.endswith("…"))

    def test_kurze_meldungen_bleiben_ganz(self):
        self.fuehrung.fenster.hide()
        self.fuehrung._auf_meldung("SEND: fertig", True)
        self.assertEqual(self.blase.meldungen[0][0], "SEND: fertig")

    # --------------------------------------------------- Auch bei Fokus

    def test_auch_bei_offenem_fenster_kommt_eine_blase(self):
        """**Der zweite Anlauf am 02.12.2026.** Hier stand erst das
        Gegenteil: keine Blase, wenn das Fenster vorn ist. Stephan
        drückte SEND, das Fenster stand zufällig im Vordergrund — und
        wieder kam nichts auf den Bildschirm.

        Wer eine Taste **am Gerät** drückt, schaut auf das Papier.
        Ob das Fenster vorn ist, sagt nichts darüber, ob jemand
        hinsieht."""
        self.fuehrung.fenster.show()
        self.fuehrung.fenster.activateWindow()
        self.app.processEvents()
        self.fuehrung._auf_meldung("SEND: fertig", True)
        self.assertEqual(len(self.blase.meldungen), 1)

    # ------------------------------------------------- Die anderen Orte

    def test_die_statusleiste_bekommt_es_auch(self):
        self.fuehrung.fenster.hide()
        self.fuehrung._auf_meldung("SEND: fertig", True)
        self.assertIn("fertig",
                      self.fuehrung.fenster.statusBar().currentMessage())

    def test_das_protokoll_bekommt_es_auch(self):
        """Das Gedächtnis: Morgen will man nachlesen können, was war."""
        logging.disable(logging.NOTSET)
        self.fuehrung.fenster.hide()
        with self.assertLogs("scansuite.ui.app", level="INFO") as gesehen:
            self.fuehrung._auf_meldung("SEND: fertig", True)
        self.assertTrue(any("fertig" in z for z in gesehen.output))

    def test_fehler_kommen_als_warnung_ins_protokoll(self):
        logging.disable(logging.NOTSET)
        self.fuehrung.fenster.hide()
        with self.assertLogs("scansuite.ui.app", level="WARNING") as gesehen:
            self.fuehrung._auf_meldung("SEND: gescheitert", False)
        self.assertTrue(any("gescheitert" in z for z in gesehen.output))

    # ---------------------------------------------------- Der Anschluss

    def test_die_anwendung_hat_einen_benachrichtiger(self):
        """**Der Befund vom 02.12.2026.** Er war gebaut und wurde nur
        vom Dienst ohne Oberfläche gerufen — gerade die Fassung mit
        Fenster läuft aber als Dienst."""
        with mock.patch.object(modul.QSystemTrayIcon,
                               "isSystemTrayAvailable", return_value=False):
            frisch = modul.Anwendung(self.app, None, Einstellungen(),
                                     mit_dienst=False)
        self.addCleanup(frisch.fenster.deleteLater)
        self.assertIsInstance(frisch.benachrichtiger, modul.Benachrichtiger)

    def test_ein_stolperndes_notify_send_reisst_nichts_mit(self):
        """Eine fehlende Benachrichtigung darf keinen Scan verhindern.

        Und die Auskunft muss trotzdem ankommen — in Statusleiste und
        Protokoll, die ja unabhängig davon sind.
        """
        class Kaputt:
            def melde(self, *_a, **_k):
                raise OSError("notify-send weg")

        self.fuehrung.benachrichtiger = Kaputt()
        self.fuehrung.fenster.hide()
        self.fuehrung._auf_meldung("SEND: fertig", True)
        self.assertIn("fertig",
                      self.fuehrung.fenster.statusBar().currentMessage())


if __name__ == "__main__":
    unittest.main()
