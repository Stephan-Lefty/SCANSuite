"""Prüft die Aktionen — ohne Scanner, ohne Drucker, ohne Thunderbird.

Gerade die unangenehmen Fälle: ein Abschluss ohne gesammelte Seiten,
zwei Scans in derselben Sekunde, ein Zielordner ohne Schreibrecht, ein
fehlendes Fremdprogramm und eine Texterkennung, die stolpert.
"""

import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from scansuite.ausfuehrung import AktionGescheitert, Werkstatt
from scansuite.einstellungen import Einstellungen


def seite(farbe=(255, 255, 255)):
    return Image.new("RGB", (40, 60), farbe)


class WerkstattTest(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.einstellungen = Einstellungen(zielordner=self.ordner.name)
        self.gescannt = 0
        self.gedruckt = []
        self.gemailt = []
        self.erkannt = []
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)
        self.ordner.cleanup()

    def _scanne(self):
        self.gescannt += 1
        return seite()

    def werkstatt(self, scanne=None):
        return Werkstatt(
            self.einstellungen,
            scanne=scanne or self._scanne,
            drucke=lambda pfad, drucker="": self.gedruckt.append(
                (Path(pfad).name, drucker)),
            maile=lambda pfad: self.gemailt.append(Path(pfad).name),
            texterkennung=lambda pfad, sprache: self.erkannt.append(
                (Path(pfad).name, sprache)) or True,
        )

    @property
    def dateien(self):
        return sorted(p.name for p in Path(self.ordner.name).iterdir())


class TestScanDatei(WerkstattTest):

    def test_legt_eine_datei_an(self):
        w = self.werkstatt()
        ergebnis = w.fuehre_aus("scan_datei")
        self.assertEqual(self.gescannt, 1)
        self.assertEqual(len(self.dateien), 1)
        self.assertTrue(self.dateien[0].endswith(".png"))
        self.assertTrue(ergebnis.datei.exists())

    def test_zweiter_scan_ueberschreibt_nicht(self):
        """Zwei Scans in derselben Sekunde sind selten, aber möglich —
        und eine überschriebene Vorlage ist nicht wiederherstellbar."""
        w = self.werkstatt()
        with mock.patch("scansuite.namen.stamm",
                        return_value="Scan-immer-gleich"):
            w.fuehre_aus("scan_datei")
            w.fuehre_aus("scan_datei")
        self.assertEqual(self.dateien,
                         ["Scan-immer-gleich-2.png", "Scan-immer-gleich.png"])

    def test_fortlaufende_nummer_zaehlt_hoch(self):
        from scansuite import namen
        self.einstellungen.namensschema = namen.NAME_NUMMER
        self.einstellungen.eigener_name = "Rechnung"
        w = self.werkstatt()
        for _ in range(3):
            w.fuehre_aus("scan_datei")
        self.assertEqual(self.dateien, ["Rechnung-000001.png",
                                        "Rechnung-000002.png",
                                        "Rechnung-000003.png"])

    def test_kein_bild_wird_gemeldet(self):
        w = self.werkstatt(scanne=lambda: None)
        with self.assertRaises(AktionGescheitert):
            w.fuehre_aus("scan_datei")

    def test_unbeschreibbarer_zielordner_wird_gemeldet(self):
        self.einstellungen.zielordner = "/proc/geht-nicht/scans"
        w = self.werkstatt()
        with self.assertRaises(AktionGescheitert):
            w.fuehre_aus("scan_datei")


class TestPdfSammlung(WerkstattTest):

    def test_anhaengen_schreibt_noch_nichts(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_anhaengen")
        self.assertEqual(len(w.sammlung), 2)
        self.assertEqual(self.dateien, [])

    def test_abschluss_schreibt_alle_seiten(self):
        w = self.werkstatt()
        for _ in range(3):
            w.fuehre_aus("pdf_anhaengen")
        ergebnis = w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(self.dateien), 1)
        self.assertTrue(self.dateien[0].endswith(".pdf"))
        inhalt = ergebnis.datei.read_bytes()
        self.assertTrue(inhalt.startswith(b"%PDF"))
        self.assertGreaterEqual(inhalt.count(b"/Type /Page"), 3)

    def test_sammlung_ist_nach_dem_abschluss_leer(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(w.sammlung, [])

    def test_abschluss_ohne_seiten_ist_kein_fehler(self):
        """Wer versehentlich drückt, soll keine Fehlermeldung bekommen."""
        w = self.werkstatt()
        ergebnis = w.fuehre_aus("pdf_abschliessen")
        self.assertIn("nichts zu tun", str(ergebnis))
        self.assertEqual(self.dateien, [])

    def test_gescheitertes_schreiben_behaelt_die_seiten(self):
        """Sonst sind sie verloren, und die Vorlagen liegen schon weg."""
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_anhaengen")
        with mock.patch("scansuite.ausfuehrung.speichere_pdf",
                        side_effect=OSError("Platte voll")):
            with self.assertRaises(OSError):
                w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(w.sammlung), 2)

    def test_eine_seite_heisst_seite_nicht_seiten(self):
        w = self.werkstatt()
        self.assertIn("1 Seite gesammelt", str(w.fuehre_aus("pdf_anhaengen")))
        self.assertIn("1 Seite gespeichert",
                      str(w.fuehre_aus("pdf_abschliessen")))

    def test_mehrere_seiten_im_plural(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        self.assertIn("2 Seiten gesammelt",
                      str(w.fuehre_aus("pdf_anhaengen")))
        self.assertIn("2 Seiten gespeichert",
                      str(w.fuehre_aus("pdf_abschliessen")))

    def test_zwei_durchgaenge_nacheinander(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(self.dateien), 2)


class TestTexterkennung(WerkstattTest):

    def test_bleibt_aus_wenn_nicht_eingeschaltet(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(self.erkannt, [])

    def test_laeuft_wenn_eingeschaltet(self):
        self.einstellungen.texterkennung = True
        self.einstellungen.texterkennung_sprache = "deu"
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(self.erkannt), 1)
        self.assertEqual(self.erkannt[0][1], "deu")


class TestDrucken(WerkstattTest):

    def test_schickt_ein_pdf_an_den_drucker(self):
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/lp"):
            w = self.werkstatt()
            w.fuehre_aus("kopie_drucken")
        self.assertEqual(len(self.gedruckt), 1)
        self.assertTrue(self.gedruckt[0][0].endswith(".pdf"))

    def test_zwischendatei_bleibt_nicht_liegen(self):
        """Die Kopie landet beim Drucker, nicht im Zielordner."""
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/lp"):
            w = self.werkstatt()
            w.fuehre_aus("kopie_drucken")
        self.assertEqual(self.dateien, [])

    def test_eingestellter_drucker_wird_benutzt(self):
        self.einstellungen.drucker = "Buero"
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/lp"):
            self.werkstatt().fuehre_aus("kopie_drucken")
        self.assertEqual(self.gedruckt[0][1], "Buero")

    def test_fehlendes_lp_wird_verstaendlich_gemeldet(self):
        with mock.patch("scansuite.ausfuehrung.finde", return_value=None):
            w = self.werkstatt()
            with self.assertRaises(AktionGescheitert) as gefangen:
                w.fuehre_aus("kopie_drucken")
        self.assertIn("lp", str(gefangen.exception))
        # Und der Scanner wurde gar nicht erst bemüht.
        self.assertEqual(self.gescannt, 0)


class TestThunderbird(WerkstattTest):

    def test_legt_ein_pdf_an_und_uebergibt_es(self):
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/thunderbird"):
            w = self.werkstatt()
            ergebnis = w.fuehre_aus("an_thunderbird")
        self.assertEqual(len(self.gemailt), 1)
        self.assertTrue(ergebnis.datei.exists())
        self.assertEqual(self.gemailt[0], ergebnis.datei.name)

    def test_fehlendes_thunderbird_wird_gemeldet(self):
        with mock.patch("scansuite.ausfuehrung.finde", return_value=None):
            w = self.werkstatt()
            with self.assertRaises(AktionGescheitert):
                w.fuehre_aus("an_thunderbird")


class TestZuordnung(WerkstattTest):

    def test_nichts_tut_nichts(self):
        w = self.werkstatt()
        w.fuehre_aus("nichts")
        self.assertEqual(self.gescannt, 0)
        self.assertEqual(self.dateien, [])

    def test_unbekannte_kennung_faellt_auf_nichts_zurueck(self):
        """Eine Einstellungsdatei aus einer neueren Fassung darf nicht
        zum Absturz führen."""
        w = self.werkstatt()
        w.fuehre_aus("voellig_neue_aktion")
        self.assertEqual(self.gescannt, 0)

    def test_jede_aktion_hat_einen_ablauf(self):
        from scansuite import aktionen
        w = self.werkstatt()
        for aktion in aktionen.ALLE:
            with self.subTest(aktion=aktion.kennung):
                self.assertTrue(hasattr(w, aktion.kennung),
                                "Für %r fehlt das Verfahren"
                                % aktion.kennung)


if __name__ == "__main__":
    unittest.main()


class TestTexterkennungNurBeiPdf(WerkstattTest):
    """Die Texterkennung wirkt nur dort, wo ein PDF entsteht.

    Stephans Frage am 01.12.2026 — »und dann Auto Scan drücken?« —
    zeigte, dass die Oberfläche das nicht sagte. Wer den Haken setzt,
    darf annehmen, dass er für alles gilt.
    """

    def setUp(self):
        super().setUp()
        self.einstellungen.texterkennung = True

    def test_bilddatei_bekommt_keine_texterkennung(self):
        w = self.werkstatt()
        w.fuehre_aus("scan_datei")
        self.assertEqual(self.erkannt, [])

    def test_pdf_abschluss_bekommt_texterkennung(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(self.erkannt), 1)

    def test_anhang_an_thunderbird_bekommt_texterkennung(self):
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/thunderbird"):
            self.werkstatt().fuehre_aus("an_thunderbird")
        self.assertEqual(len(self.erkannt), 1)

    def test_die_erklaerungen_sagen_es(self):
        from scansuite import aktionen
        self.assertIn("keinen Text tragen",
                      aktionen.SCAN_DATEI.erklaerung)
        self.assertIn("Texterkennung",
                      aktionen.PDF_ABSCHLIESSEN.erklaerung)


class TestTexterkennungMeldetScheitern(WerkstattTest):
    """Ein gescheiterter Erkennungslauf darf nicht als Erfolg
    durchgehen.

    Am 01.12.2026 genau so passiert: ocrmypdf wurde nie aufgerufen,
    weil es nicht im Suchpfad lag — und die Meldung lautete trotzdem
    »1 Seite gespeichert«. Ein PDF ohne Textebene sieht aus wie eines
    mit; wer es nicht erfährt, sucht Monate später vergeblich darin.
    """

    def setUp(self):
        super().setUp()
        self.einstellungen.texterkennung = True

    def test_gelungene_erkennung_steht_in_der_meldung(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        self.assertIn("durchsuchbar",
                      str(w.fuehre_aus("pdf_abschliessen")))

    def test_gescheiterte_erkennung_steht_in_der_meldung(self):
        w = Werkstatt(self.einstellungen, scanne=self._scanne,
                      texterkennung=lambda pfad, sprache: False)
        w.fuehre_aus("pdf_anhaengen")
        meldung = str(w.fuehre_aus("pdf_abschliessen"))
        self.assertIn("gescheitert", meldung)
        # Die Datei ist trotzdem da - das PDF zu verlieren wäre
        # schlimmer als eine fehlende Textebene.
        self.assertEqual(len(self.dateien), 1)

    def test_ohne_texterkennung_schweigt_die_meldung(self):
        self.einstellungen.texterkennung = False
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        meldung = str(w.fuehre_aus("pdf_abschliessen"))
        self.assertNotIn("durchsuchbar", meldung)
        self.assertNotIn("gescheitert", meldung)

    def test_programme_werden_in_der_eigenen_umgebung_gesucht(self):
        """ocrmypdf liegt auf Arch in der venv, nicht im Suchpfad."""
        import scansuite.ausfuehrung as a
        from scansuite.texterkennung import finde
        self.assertIs(a.finde, finde)
