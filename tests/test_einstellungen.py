"""Einstellungen: laden, speichern, und was bei kaputten Dateien passiert."""

import json
import logging
import tempfile
import unittest
from pathlib import Path

from scansuite import aktionen, einstellungen as e
from scansuite.tasten import profile


class TestLaden(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.datei = Path(self.ordner.name) / "einstellungen.json"
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)
        self.ordner.cleanup()

    def test_fehlende_datei_gibt_vorgaben(self):
        gelesen = e.lade(self.datei)
        self.assertEqual(gelesen.scan.aufloesung, 300)
        self.assertEqual(gelesen.tastenbelegung, {})

    def test_rundreise(self):
        vorher = e.Einstellungen(zielordner="/tmp/scans")
        vorher.scan.aufloesung = 600
        vorher.scan.modus = "Gray"
        vorher.belege(0x05, "pdf_anhaengen")
        e.speichere(vorher, self.datei)

        nachher = e.lade(self.datei)
        self.assertEqual(nachher.zielordner, "/tmp/scans")
        self.assertEqual(nachher.scan.aufloesung, 600)
        self.assertEqual(nachher.scan.modus, "Gray")
        self.assertEqual(nachher.aktion_fuer(0x05), "pdf_anhaengen")

    def test_kaputte_datei_wird_beiseitegelegt(self):
        """Eine unlesbare Datei darf den Start nicht verhindern — und sie
        darf auch nicht stillschweigend überschrieben werden."""
        self.datei.write_text("{kein json", encoding="utf-8")
        gelesen = e.lade(self.datei)
        self.assertEqual(gelesen.scan.aufloesung, 300)
        self.assertFalse(self.datei.exists())
        self.assertTrue(self.datei.with_suffix(".json.kaputt").exists())

    def test_fremde_felder_werden_uebergangen(self):
        """Eine Datei aus einer neueren Fassung soll nicht abstürzen."""
        self.datei.write_text(json.dumps({
            "zielordner": "/tmp/x",
            "voellig_unbekannt": 42,
            "scan": {"aufloesung": 150, "quatsch": True},
        }), encoding="utf-8")
        gelesen = e.lade(self.datei)
        self.assertEqual(gelesen.zielordner, "/tmp/x")
        self.assertEqual(gelesen.scan.aufloesung, 150)

    def test_liste_statt_objekt_gibt_vorgaben(self):
        self.datei.write_text("[1, 2, 3]", encoding="utf-8")
        self.assertEqual(e.lade(self.datei).scan.aufloesung, 300)

    def test_speichern_laesst_keine_reste_liegen(self):
        e.speichere(e.Einstellungen(), self.datei)
        uebrig = [p.name for p in self.datei.parent.iterdir()
                  if p.name.startswith(".einstellungen-")]
        self.assertEqual(uebrig, [])

    def test_speichern_legt_das_verzeichnis_an(self):
        tief = Path(self.ordner.name) / "a" / "b" / "einstellungen.json"
        e.speichere(e.Einstellungen(), tief)
        self.assertTrue(tief.exists())


class TestBelegung(unittest.TestCase):

    def test_schluessel_ist_lesbar(self):
        """Die Datei soll man von Hand lesen können."""
        self.assertEqual(e.schluessel_fuer(0x05), "0x05")
        self.assertEqual(e.schluessel_fuer(0x1A), "0x1a")

    def test_unbelegte_taste_tut_nichts(self):
        self.assertEqual(e.Einstellungen().aktion_fuer(0x05), "nichts")

    def test_standardbelegung_richtet_sich_nach_der_aufschrift(self):
        belegung = e.standardbelegung(profile.LIDE400)
        self.assertEqual(belegung["0x01"], "kopie_drucken")      # COPY
        # SEND sagt nicht, wohin — also wird gefragt.
        self.assertEqual(belegung["0x03"], "senden_fragen")
        self.assertEqual(belegung["0x05"], "pdf_anhaengen")      # PDF
        self.assertEqual(belegung["0x06"], "pdf_abschliessen")
        self.assertEqual(belegung["0x02"], "scan_datei")         # AUTO SCAN

    def test_standardbelegung_nennt_nur_bekannte_aktionen(self):
        for profil in profile.ALLE_PROFILE:
            for kennung in e.standardbelegung(profil).values():
                with self.subTest(profil=profil.kennung, aktion=kennung):
                    self.assertIn(kennung, aktionen.NACH_KENNUNG)

    def test_jede_taste_bekommt_eine_belegung(self):
        belegung = e.standardbelegung(profile.LIDE400)
        self.assertEqual(len(belegung), len(profile.LIDE400.tasten))


class TestZielordner(unittest.TestCase):

    def test_leerer_zielordner_fuehrt_zu_einer_vorgabe(self):
        pfad = e.Einstellungen().ziel_pfad
        self.assertTrue(pfad.is_absolute())
        self.assertEqual(pfad.name, "Scans")

    def test_gesetzter_zielordner_gilt(self):
        self.assertEqual(
            e.Einstellungen(zielordner="/tmp/eigen").ziel_pfad,
            Path("/tmp/eigen"))




class TestSchliesshinweis(unittest.TestCase):
    """Der Hinweis »SCANSuite läuft weiter« kommt genau einmal.

    Ein Hinweis, der bei jedem Schließen kommt, wird nach einer Woche
    blind weggeklickt — und dann liest ihn auch nicht mehr, wer ihn
    bräuchte.
    """

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.datei = Path(self.ordner.name) / "einstellungen.json"

    def tearDown(self):
        self.ordner.cleanup()

    def test_anfangs_noch_nicht_gezeigt(self):
        self.assertFalse(e.Einstellungen().schliesshinweis_gezeigt)

    def test_ueberlebt_das_speichern(self):
        vorher = e.Einstellungen()
        vorher.schliesshinweis_gezeigt = True
        e.speichere(vorher, self.datei)
        self.assertTrue(e.lade(self.datei).schliesshinweis_gezeigt)


if __name__ == "__main__":
    unittest.main()
