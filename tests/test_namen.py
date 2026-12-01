"""Prüft die Dateinamen — die Stelle, an der man eine Vorlage verlieren
kann, ohne es zu merken."""

import tempfile
import time
import unittest
from pathlib import Path

from scansuite import namen

#: Ein fester Zeitpunkt, damit die Tests nicht um Mitternacht kippen.
ZEITPUNKT = time.strptime("2026-12-01 10:30:45", "%Y-%m-%d %H:%M:%S")


class TestSaeubern(unittest.TestCase):

    def test_schraegstrich_fliegt_raus(self):
        """Sonst machte der Name ein Verzeichnis auf."""
        self.assertEqual(namen.saeubere("Rechnung/2026"), "Rechnung2026")

    def test_windows_sonderzeichen_fliegen_raus(self):
        self.assertEqual(namen.saeubere('a:b*c?d"e<f>g|h'), "abcdefgh")

    def test_fuehrender_punkt_fliegt_raus(self):
        """Sonst wäre die Datei versteckt."""
        self.assertEqual(namen.saeubere(".geheim"), "geheim")

    def test_leerer_name_bekommt_ersatz(self):
        for eingabe in ("", "   ", None, "///", "..."):
            with self.subTest(eingabe=eingabe):
                self.assertEqual(namen.saeubere(eingabe), namen.ERSATZNAME)

    def test_umlaute_bleiben(self):
        self.assertEqual(namen.saeubere("Überweisung"), "Überweisung")

    def test_leerzeichen_in_der_mitte_bleiben(self):
        self.assertEqual(namen.saeubere("Meine Rechnung"), "Meine Rechnung")


class TestSchemata(unittest.TestCase):

    def test_standard(self):
        self.assertEqual(
            namen.stamm(namen.STANDARD, "egal", ZEITPUNKT),
            "Scan-20261201-103045")

    def test_standard_ignoriert_den_eigenen_namen(self):
        ohne = namen.stamm(namen.STANDARD, "", ZEITPUNKT)
        mit = namen.stamm(namen.STANDARD, "Rechnung", ZEITPUNKT)
        self.assertEqual(ohne, mit)

    def test_name_datum_zeit(self):
        self.assertEqual(
            namen.stamm(namen.NAME_DATUM_ZEIT, "Rechnung", ZEITPUNKT),
            "Rechnung-20261201-103045")

    def test_unbekanntes_schema_faellt_auf_standard_zurueck(self):
        self.assertEqual(
            namen.stamm("aus-der-zukunft", "Rechnung", ZEITPUNKT),
            "Scan-20261201-103045")

    def test_jedes_schema_in_der_tabelle_funktioniert(self):
        for kennung, bezeichnung, beispiel, erklaerung in namen.SCHEMATA:
            with self.subTest(schema=kennung):
                ergebnis = namen.stamm(kennung, "Rechnung", ZEITPUNKT)
                self.assertTrue(ergebnis)
                self.assertNotIn("/", ergebnis)
                self.assertTrue(bezeichnung and beispiel and erklaerung)


class TestNummern(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.pfad = Path(self.ordner.name)

    def tearDown(self):
        self.ordner.cleanup()

    def test_leerer_ordner_beginnt_bei_eins(self):
        self.assertEqual(
            namen.stamm(namen.NAME_NUMMER, "Rechnung", ZEITPUNKT,
                        ordner=self.pfad),
            "Rechnung-000001")

    def test_zaehlt_ab_der_hoechsten_vorhandenen(self):
        for n in (1, 2, 7):
            (self.pfad / ("Rechnung-%06d.png" % n)).touch()
        self.assertEqual(
            namen.stamm(namen.NAME_NUMMER, "Rechnung", ZEITPUNKT,
                        ordner=self.pfad),
            "Rechnung-000008")

    def test_luecken_werden_nicht_gefuellt(self):
        """Sonst bekämen zwei Vorgänge denselben Namen, sobald jemand
        eine Datei dazwischen löscht."""
        (self.pfad / "Rechnung-000005.png").touch()
        self.assertEqual(
            namen.stamm(namen.NAME_NUMMER, "Rechnung", ZEITPUNKT,
                        ordner=self.pfad),
            "Rechnung-000006")

    def test_andere_endung_zaehlt_eigenstaendig(self):
        (self.pfad / "Rechnung-000004.png").touch()
        self.assertEqual(
            namen.stamm(namen.NAME_NUMMER, "Rechnung", ZEITPUNKT,
                        ordner=self.pfad, endung=".pdf"),
            "Rechnung-000001")

    def test_fremde_dateien_stoeren_nicht(self):
        for fremd in ("Notiz.png", "Rechnung.png", "Rechnung-abc.png",
                      "AndererName-000099.png"):
            (self.pfad / fremd).touch()
        self.assertEqual(
            namen.stamm(namen.NAME_NUMMER, "Rechnung", ZEITPUNKT,
                        ordner=self.pfad),
            "Rechnung-000001")

    def test_datum_und_nummer(self):
        (self.pfad / "Rechnung-20261201-000001.png").touch()
        self.assertEqual(
            namen.stamm(namen.NAME_DATUM_NUMMER, "Rechnung", ZEITPUNKT,
                        ordner=self.pfad),
            "Rechnung-20261201-000002")

    def test_datum_und_nummer_beginnt_je_tag_von_vorn(self):
        (self.pfad / "Rechnung-20261130-000009.png").touch()
        self.assertEqual(
            namen.stamm(namen.NAME_DATUM_NUMMER, "Rechnung", ZEITPUNKT,
                        ordner=self.pfad),
            "Rechnung-20261201-000001")

    def test_fehlender_ordner_beginnt_bei_eins(self):
        self.assertEqual(
            namen.naechste_nummer(self.pfad / "gibt-es-nicht",
                                  "Rechnung", ".png"),
            1)

    def test_mehr_als_sechs_stellen_werden_gelesen(self):
        """Wer eine Million Scans hat, soll nicht bei eins neu anfangen."""
        (self.pfad / "Rechnung-1000000.png").touch()
        self.assertEqual(
            namen.naechste_nummer(self.pfad, "Rechnung", ".png"),
            1000001)


class TestVorschau(unittest.TestCase):
    """Das Beispiel in der Oberfläche muss zum echten Namen passen."""

    def test_beispiel_passt_zum_echten_namen(self):
        for schema in (namen.STANDARD, namen.NAME_DATUM_ZEIT):
            with self.subTest(schema=schema):
                self.assertEqual(
                    namen.beispiel(schema, "Rechnung", ZEITPUNKT),
                    namen.stamm(schema, "Rechnung", ZEITPUNKT))

    def test_beispiel_mit_nummer_sieht_in_keinen_ordner(self):
        self.assertEqual(
            namen.beispiel(namen.NAME_NUMMER, "Rechnung", ZEITPUNKT),
            "Rechnung-000001")

    def test_beispiel_saeubert_auch(self):
        self.assertNotIn("/", namen.beispiel(namen.NAME_NUMMER, "a/b"))


if __name__ == "__main__":
    unittest.main()
