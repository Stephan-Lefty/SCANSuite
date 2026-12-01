"""Prüft die Brücke zwischen Dienstfaden und Dialog.

**Warum das einen Test wert ist:** Hier treffen zwei Fäden aufeinander,
und beide Fehler, die dabei möglich sind, sind unangenehm. Entsteht der
Dialog im falschen Faden, lässt er sich noch verschieben, ist innen
aber tot — in MailBurg hat genau das einen Abend gekostet. Wird das
Ereignis nicht gesetzt, hängt der Dienstfaden darin und SCANSuite hört
zwei Minuten lang keine Taste mehr.

Geprüft wird deshalb **nicht die Optik**, sondern: In welchem Faden
entsteht der Dialog, und kommt der Wartende immer wieder los — auch
wenn der Dialog abstürzt.
"""

import logging
import sys
import threading
import unittest
from pathlib import Path

try:
    from PySide6.QtCore import QThread
    from PySide6.QtWidgets import QApplication

    from scansuite.ausfuehrung import IN_DIE_CLOUD, NUR_ABLEGEN, PER_MAIL
    from scansuite.einstellungen import Einstellungen
    from scansuite.ui import sendefrage as modul
    QT_DA = True
except ImportError:                      # pragma: no cover
    QT_DA = False


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestBruecke(unittest.TestCase):
    """Der Dialog wird durch eine Attrappe ersetzt.

    Ein echter Dialog würde auf einen Klick warten, den im Test niemand
    macht. Was hier geprüft wird, ist die Brücke — nicht das Fenster.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        self.frage = modul.Sendefrage(Einstellungen(), wartezeit_s=2)
        self.faden_des_dialogs = []
        self.antwort_aus_dem_faden = []
        # **Still.** Zwei dieser Tests lösen absichtlich einen Fehler
        # aus; ihre Tracebacks im Testlauf würden einen echten
        # verdecken. Qt gibt Ausnahmen aus Slots über den excepthook
        # aus, nicht über das Protokoll — darum beides.
        logging.disable(logging.CRITICAL)
        self._hook, sys.excepthook = sys.excepthook, lambda *_: None

    def tearDown(self):
        logging.disable(logging.NOTSET)
        sys.excepthook = self._hook

    def _attrappe(self, antwort=NUR_ABLEGEN, kracht=False):
        """Ersetzt `_zeigen` durch etwas, das sofort antwortet."""
        def zeigen(zettel):
            self.faden_des_dialogs.append(QThread.currentThread())
            try:
                if kracht:
                    raise RuntimeError("Der Dialog ist zerbrochen")
                zettel.antwort = antwort
            finally:
                zettel.fertig.set()
        return zeigen

    def _aus_dem_faden(self, frage_aufrufen):
        """`frage()` in einem anderen Faden rufen und warten."""
        fertig = threading.Event()

        def arbeiten():
            try:
                self.antwort_aus_dem_faden.append(frage_aufrufen())
            finally:
                fertig.set()

        arbeiter = threading.Thread(target=arbeiten, daemon=True)
        arbeiter.start()
        # Die Ereignisschleife muss laufen, sonst wird das Signal nie
        # zugestellt und der Arbeiter wartet bis zum Zeitablauf.
        while not fertig.is_set():
            self.app.processEvents()
        arbeiter.join(5)
        return self.antwort_aus_dem_faden[0]

    # ------------------------------------------------------------- Faden

    def test_der_dialog_entsteht_im_hauptfaden(self):
        """**Der Kern.** Im Arbeitsfaden wäre das Fenster innen tot."""
        self.frage._zeigen = self._attrappe()
        self.frage._zu_fragen.disconnect()
        self.frage._zu_fragen.connect(self.frage._zeigen)

        hauptfaden = QThread.currentThread()
        self._aus_dem_faden(lambda: self.frage.frage(Path("/x/Scan.pdf")))
        self.assertEqual(self.faden_des_dialogs, [hauptfaden])

    def test_antwort_kommt_im_fragenden_faden_an(self):
        self.frage._zeigen = self._attrappe(PER_MAIL)
        self.frage._zu_fragen.disconnect()
        self.frage._zu_fragen.connect(self.frage._zeigen)
        self.assertEqual(
            self._aus_dem_faden(lambda: self.frage.frage(Path("/x/S.pdf"))),
            PER_MAIL)

    def test_aus_dem_hauptfaden_geht_es_auch(self):
        """Dann verbindet Qt direkt — ohne Signalzustellung."""
        self.frage._zeigen = self._attrappe(IN_DIE_CLOUD)
        self.frage._zu_fragen.disconnect()
        self.frage._zu_fragen.connect(self.frage._zeigen)
        self.assertEqual(self.frage.frage(Path("/x/S.pdf")), IN_DIE_CLOUD)

    # ------------------------------------------------------------ Fehler

    def test_ein_zerbrochener_dialog_laesst_den_wartenden_los(self):
        """Sonst steckt der Dienstfaden die ganze Wartezeit darin."""
        self.frage._zeigen = self._attrappe(kracht=True)
        self.frage._zu_fragen.disconnect()
        self.frage._zu_fragen.connect(self.frage._zeigen)
        self.assertEqual(
            self._aus_dem_faden(lambda: self.frage.frage(Path("/x/S.pdf"))),
            NUR_ABLEGEN)

    def test_echtes_zeigen_setzt_das_ereignis_auch_im_fehlerfall(self):
        """`_zeigen` unverändert, aber ohne brauchbaren Zettel.

        Prüft das `finally` im echten Code, nicht in der Attrappe.
        """
        class KaputterZettel:
            datei = None            # löst beim .name einen Fehler aus

            def __init__(self):
                self.antwort = None
                self.fertig = threading.Event()

        zettel = KaputterZettel()
        self.frage._zeigen(zettel)
        self.assertTrue(zettel.fertig.is_set())
        self.assertEqual(zettel.antwort, NUR_ABLEGEN)

    def test_ohne_antwort_wird_abgelegt(self):
        """Niemand ist am Rechner — der Scan liegt im Zielordner."""
        def schweigen(_zettel):
            pass                    # setzt das Ereignis nie

        kurz = modul.Sendefrage(Einstellungen(), wartezeit_s=0)
        kurz._zu_fragen.disconnect()
        kurz._zu_fragen.connect(schweigen)
        # Mit wartezeit_s=0 sind es die 5 Sekunden Zuschlag.
        kurz.wartezeit_s = -4
        self.assertEqual(kurz.frage(Path("/x/S.pdf")), NUR_ABLEGEN)


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestDialog(unittest.TestCase):
    """Der Dialog selbst — was er anbietet und was nicht."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def _dialog(self, einstellungen=None, finde=None):
        from unittest import mock
        # Ohne Vorgabe gilt, was auf diesem Rechner wirklich da ist -
        # außer bei den Tests, die es ausdrücklich festlegen.
        if finde is None:
            finde = lambda _name: None          # noqa: E731
        with mock.patch.object(modul, "finde", finde):
            return modul.Sendedialog("Scan-1.pdf",
                                     einstellungen or Einstellungen(),
                                     wartezeit_s=99)

    def test_ohne_cloud_ist_der_wolkenknopf_aus(self):
        """Ein Knopf, der in eine Fehlermeldung führt, ist schlechter
        als ein abgeschalteter."""
        dialog = self._dialog()
        self.assertFalse(dialog.wolke.isEnabled())

    def test_ohne_thunderbird_ist_der_mailknopf_aus(self):
        dialog = self._dialog()
        self.assertFalse(dialog.mail.isEnabled())

    def test_mit_thunderbird_ist_der_mailknopf_an(self):
        dialog = self._dialog(finde=lambda _name: "/usr/bin/thunderbird")
        self.assertTrue(dialog.mail.isEnabled())

    def test_ablegen_ist_immer_moeglich(self):
        """Der Weg, der ohne Netz und ohne Fremdprogramm auskommt."""
        dialog = self._dialog()
        self.assertTrue(dialog.ablegen.isEnabled())

    def test_wegklicken_heisst_ablegen(self):
        """Nicht None: Der Aufrufer würde sonst nicht wissen, was tun."""
        dialog = self._dialog()
        dialog.reject()
        self.assertEqual(dialog.antwort, NUR_ABLEGEN)

    def test_die_vorbelegung_verschickt_nichts(self):
        """Wer blind die Eingabetaste drückt, soll nichts abschicken."""
        dialog = self._dialog(finde=lambda _n: "/usr/bin/thunderbird")
        self.assertTrue(dialog.ablegen.isDefault())
        self.assertFalse(dialog.mail.isDefault())

    def test_der_dateiname_steht_drin(self):
        """Wer zwei Scans hintereinander macht, muss sie auseinander
        halten können."""
        dialog = self._dialog()
        texte = [k.text() for k in dialog.findChildren(type(dialog.uhr))]
        self.assertTrue(any("Scan-1.pdf" in t for t in texte))

    def test_der_knopf_waehlt_die_richtige_antwort(self):
        dialog = self._dialog(finde=lambda _n: "/usr/bin/thunderbird")
        dialog.mail.click()
        self.assertEqual(dialog.antwort, PER_MAIL)

    def test_die_uhr_zaehlt_herunter(self):
        """Ein Dialog, der von selbst verschwindet, sieht ohne diese
        Zeile nach einem Absturz aus."""
        dialog = self._dialog()
        self.assertIn("99", dialog.uhr.text())

    def test_fehlende_cloud_wird_erklaert(self):
        dialog = self._dialog()
        texte = [k.text() for k in dialog.findChildren(modul.Fliesstext)]
        self.assertTrue(any("keine Cloud eingerichtet" in t for t in texte))

    def test_eingerichtete_cloud_wird_angeboten(self):
        """Ein Ordner, den es gibt, ist ohne Netz benutzbar."""
        import tempfile
        from scansuite import cloud as cloud_modul
        with tempfile.TemporaryDirectory() as ordner:
            e = Einstellungen(cloud_art=cloud_modul.ORDNER,
                              cloud_ordner=ordner)
            dialog = self._dialog(e)
        self.assertTrue(dialog.wolke.isEnabled())


if __name__ == "__main__":
    unittest.main()
