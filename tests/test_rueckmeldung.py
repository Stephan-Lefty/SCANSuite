"""Prüft, dass eine Meldung dort landet, wo jemand hinsieht.

**Warum das einen Test wert ist:** Zweimal ist genau das schiefgegangen.
Am 01.12.2026 schrieb der Dienst nur auf die Standardausgabe — Stephans
Rückmeldung war »habe Auto Scan gedrückt, passiert nix«, obwohl zwölf
Sekunden lang gescannt worden war. Am 01.12.2026 lief der erste echte
Upload in die Cloud sauber durch, mit Textebene: »Aber es kam keine
Rückmeldung.« Der `Benachrichtiger` war gebaut — nur rief ihn
ausgerechnet die Fassung nicht, die als Dienst läuft.

Beide Male war der Code in Ordnung und die Auskunft unsichtbar. Hier
wird deshalb nicht geprüft, ob *gemeldet* wird, sondern **wohin**.
"""

import logging
import os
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
        """**Der zweite Anlauf am 01.12.2026.** Hier stand erst das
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
        """**Der Befund vom 01.12.2026.** Er war gebaut und wurde nur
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


class TestBefehl(unittest.TestCase):
    """Was SCANSuite an `notify-send` übergibt.

    Ohne Arbeitsumgebung: Geprüft wird der Befehl, nicht die Blase.
    """

    def setUp(self):
        logging.disable(logging.CRITICAL)
        # **`SCANSUITE_STILL` muss hier weg.** Der Schalter schaltet
        # genau das ab, was diese Klasse prüft. Am 05.12.2026 lief ein
        # Testlauf mit gesetztem Schalter: vier Tests rot, obwohl am
        # Code nichts fehlte. Auf dem Bauserver ist die Variable nicht
        # gesetzt — es wäre dort also nie aufgefallen, und wer beim
        # Entwickeln still testet, hätte vier Fehlalarme dauerhaft im
        # Lauf.
        still = mock.patch.dict(os.environ, {"SCANSUITE_STILL": "0"})
        still.start()
        self.addCleanup(still.stop)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _gerufen(self, rueckgabe=0, ausgabe=b"42", fehlertext=b"", **felder):
        from scansuite import melden

        class Fertig:
            returncode = rueckgabe
            stdout = ausgabe
            stderr = fehlertext

        with mock.patch.object(melden.shutil, "which",
                               return_value="/usr/bin/notify-send"), \
             mock.patch.object(melden.subprocess, "run",
                               return_value=Fertig()) as lauf:
            b = melden.Benachrichtiger()
            erfolg = b.melde("Eine Meldung", **felder)
        return erfolg, (lauf.call_args[0][0] if lauf.call_args else []), b

    def test_die_desktopdatei_wird_mitgeschickt(self):
        """**Sonst weiß die Arbeitsumgebung nicht, von wem es kommt.**
        Unter KDE taucht SCANSuite dann nicht in der Liste unter
        »Benachrichtigungen« auf — am 01.12.2026 geprüft: In
        plasmanotifyrc stand jede andere Anwendung, SCANSuite nicht."""
        _erfolg, befehl, _b = self._gerufen()
        self.assertIn("string:desktop-entry:org.scansuite.SCANSuite", befehl)

    def test_ein_fehler_ist_dringend_und_steht_laenger(self):
        from scansuite import melden
        _erfolg, befehl, _b = self._gerufen(dringend=True)
        self.assertIn("critical", befehl)
        self.assertIn(str(melden.DAUER_FEHLER), befehl)

    def test_die_naechste_meldung_ersetzt_die_vorige(self):
        """Wer vier Seiten scannt, will nicht acht Blasen wegklicken."""
        from scansuite import melden

        class Fertig:
            returncode = 0
            stdout = b"42"
            stderr = b""

        with mock.patch.object(melden.shutil, "which",
                               return_value="/usr/bin/notify-send"), \
             mock.patch.object(melden.subprocess, "run",
                               return_value=Fertig()) as lauf:
            b = melden.Benachrichtiger()
            b.melde("erste")
            b.melde("zweite")
        self.assertIn("--replace-id", lauf.call_args[0][0])
        self.assertIn("42", lauf.call_args[0][0])

    def test_die_erste_meldung_ersetzt_nichts(self):
        _erfolg, befehl, _b = self._gerufen()
        self.assertNotIn("--replace-id", befehl)

    def test_eine_abgelehnte_meldung_kommt_ins_protokoll(self):
        """**Nicht stumm scheitern.** Bleibt die Blase aus, sucht man
        sonst im eigenen Code nach einem Fehler, der in der
        Arbeitsumgebung liegt."""
        logging.disable(logging.NOTSET)
        with self.assertLogs("scansuite.melden", level="WARNING") as gesehen:
            erfolg, _befehl, _b = self._gerufen(
                rueckgabe=1, fehlertext=b"kein Dienst erreichbar")
        self.assertFalse(erfolg)
        self.assertTrue(any("nicht angenommen" in z for z in gesehen.output))

    def test_ohne_notify_send_passiert_nichts_schlimmes(self):
        from scansuite import melden
        with mock.patch.object(melden.shutil, "which", return_value=None):
            b = melden.Benachrichtiger()
        self.assertFalse(b.verfuegbar)
        self.assertFalse(b.melde("egal"))


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestSchliesshinweis(unittest.TestCase):
    """Was beim Schließen des Fensters gesagt wird.

    **Es kommt darauf an, ob es eine Symbolablage gibt.** Mit Tray
    läuft SCANSuite weiter — ohne Tray ist es weg, und damit der
    Tastendienst. Bis zum 03.12.2026 kam der Hinweis nur im ersten
    Fall. Also genau dort nicht, wo er gebraucht wird.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def _fenster(self, mit_tray):
        from scansuite import texterkennung
        from scansuite.ui.fenster import Hauptfenster
        f = Hauptfenster(None, Einstellungen(), texterkennung.pruefe())
        f._laeuft_im_tray = mit_tray
        self.addCleanup(f.deleteLater)
        return f

    def test_mit_tray_laeuft_es_weiter(self):
        titel, text = self._fenster(True)._schliesshinweis()
        self.assertIn("läuft weiter", titel)
        self.assertIn("Leiste", text)

    def test_ohne_tray_wird_beendet(self):
        """**Der GNOME-Fall.** Wer das Fenster zuklickt, stünde sonst
        vor einem Scanner, dessen Tasten nichts mehr tun."""
        titel, text = self._fenster(False)._schliesshinweis()
        self.assertIn("beendet", titel)
        self.assertIn("reagieren dann nicht mehr", text)

    def test_ohne_tray_steht_der_ausweg_da(self):
        """Ein Hinweis auf ein Problem ohne Lösung ist eine Klage."""
        _titel, text = self._fenster(False)._schliesshinweis()
        self.assertIn("--nur-mit-scanner", text)

    def test_ohne_tray_wird_gnome_genannt(self):
        """Damit niemand einen Fehler sucht, wo keiner ist."""
        _titel, text = self._fenster(False)._schliesshinweis()
        self.assertIn("GNOME", text)

    def test_beide_hinweise_kommen_nur_einmal(self):
        """Ein Hinweis bei jedem Schließen wird nach einer Woche
        blind weggeklickt — und dann liest ihn auch nicht mehr, wer
        ihn bräuchte."""
        for mit_tray in (True, False):
            with self.subTest(tray=mit_tray):
                f = self._fenster(mit_tray)
                self.assertFalse(
                    f.einstellungen.schliesshinweis_gezeigt)
