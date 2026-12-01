"""Prüft, dass angelernte Profile den Neustart überleben.

Ohne das wäre das Anlernen wertlos — es müsste bei jedem Start
wiederholt werden.
"""

import json
import logging
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scansuite import anlernen, eigeneprofile
from scansuite.tasten.dekoder import dekodiere


def paket(laenge=32, **stellen):
    roh = bytearray(laenge)
    for stelle, wert in stellen.items():
        roh[int(stelle)] = wert
    return bytes(roh)


class ProfilTest(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.datei = Path(self.ordner.name) / "profile.json"
        self.patch = mock.patch("scansuite.eigeneprofile.pfad",
                                return_value=self.datei)
        self.patch.start()
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        self.patch.stop()
        logging.disable(logging.NOTSET)
        self.ordner.cleanup()

    def _angelernt(self):
        proben = [
            anlernen.Probe("COPY", [paket(**{"19": 0x01})]),
            anlernen.Probe("SEND", [paket(**{"19": 0x03})]),
        ]
        profil, _ = anlernen.auswerten(proben)
        return profil


class TestRundreise(ProfilTest):

    def test_ohne_datei_keine_profile(self):
        self.assertEqual(eigeneprofile.lade(), {})

    def test_gespeichertes_profil_kommt_zurueck(self):
        eigeneprofile.speichere(self._angelernt(), 0x04A9, 0x1912)
        zurueck = eigeneprofile.profil_fuer(0x04A9, 0x1912)
        self.assertIsNotNone(zurueck)
        self.assertEqual({t.name for t in zurueck.tasten}, {"COPY", "SEND"})

    def test_gespeichertes_profil_funktioniert_im_dekoder(self):
        """Der eigentliche Beweis: Nach dem Laden ist es benutzbar."""
        eigeneprofile.speichere(self._angelernt(), 0x04A9, 0x1912)
        profil = eigeneprofile.profil_fuer(0x04A9, 0x1912)
        ereignis = dekodiere(paket(**{"19": 0x03}), profil)
        self.assertEqual(ereignis.name, "SEND")
        self.assertTrue(ereignis.bekannt)

    def test_endpunkt_und_schnittstelle_bleiben(self):
        from scansuite.tasten.usb import Lauschstelle
        proben = [
            anlernen.Probe("A", [paket(**{"19": 0x01})]),
            anlernen.Probe("B", [paket(**{"19": 0x02})]),
        ]
        profil, _ = anlernen.auswerten(
            proben, lauschstelle=Lauschstelle(3, 0x84, 16))
        eigeneprofile.speichere(profil, 0x1234, 0x5678)
        zurueck = eigeneprofile.profil_fuer(0x1234, 0x5678)
        self.assertEqual(zurueck.endpunkt, 0x84)
        self.assertEqual(zurueck.schnittstelle, 3)

    def test_angelerntes_gilt_nie_als_bestaetigt(self):
        """Auch nach dem Laden nicht — angelernt heißt vom Benutzer
        gemessen, nicht von uns geprüft."""
        eigeneprofile.speichere(self._angelernt(), 0x04A9, 0x1912)
        self.assertFalse(
            eigeneprofile.profil_fuer(0x04A9, 0x1912).bestaetigt)

    def test_zweites_profil_verdraengt_das_erste_nicht(self):
        eigeneprofile.speichere(self._angelernt(), 0x04A9, 0x1912)
        eigeneprofile.speichere(self._angelernt(), 0x04B8, 0x0100)
        self.assertEqual(len(eigeneprofile.lade()), 2)

    def test_dasselbe_geraet_wird_ersetzt(self):
        eigeneprofile.speichere(self._angelernt(), 0x04A9, 0x1912)
        neu = anlernen.auswerten([
            anlernen.Probe("Nur eine", [paket(**{"4": 0x01})])])[0]
        eigeneprofile.speichere(neu, 0x04A9, 0x1912)
        self.assertEqual(len(eigeneprofile.lade()), 1)
        self.assertEqual(
            eigeneprofile.profil_fuer(0x04A9, 0x1912).tasten[0].name,
            "Nur eine")

    def test_unbekanntes_geraet_hat_kein_profil(self):
        eigeneprofile.speichere(self._angelernt(), 0x04A9, 0x1912)
        self.assertIsNone(eigeneprofile.profil_fuer(0xFFFF, 0xFFFF))


class TestVergessen(ProfilTest):

    def test_loeschen_geht(self):
        eigeneprofile.speichere(self._angelernt(), 0x04A9, 0x1912)
        self.assertTrue(eigeneprofile.vergiss(0x04A9, 0x1912))
        self.assertIsNone(eigeneprofile.profil_fuer(0x04A9, 0x1912))

    def test_loeschen_was_nicht_da_ist(self):
        self.assertFalse(eigeneprofile.vergiss(0x04A9, 0x1912))


class TestKaputteDatei(ProfilTest):

    def test_unlesbare_datei_wird_beiseitegelegt(self):
        """Ein kaputtes Profil darf den Start nicht verhindern."""
        self.datei.write_text("{kein json", encoding="utf-8")
        self.assertEqual(eigeneprofile.lade(), {})
        self.assertFalse(self.datei.exists())
        self.assertTrue(self.datei.with_suffix(".json.kaputt").exists())

    def test_fremde_fassung_wird_uebergangen(self):
        self.datei.write_text(json.dumps({"fassung": 99, "profile": []}),
                              encoding="utf-8")
        self.assertEqual(eigeneprofile.lade(), {})

    def test_ein_kaputter_eintrag_verwirft_nicht_alles(self):
        eigeneprofile.speichere(self._angelernt(), 0x04A9, 0x1912)
        daten = json.loads(self.datei.read_text(encoding="utf-8"))
        daten["profile"].append({"ohne": "pflichtfelder"})
        self.datei.write_text(json.dumps(daten), encoding="utf-8")
        self.assertEqual(len(eigeneprofile.lade()), 1)

    def test_speichern_laesst_keine_reste_liegen(self):
        eigeneprofile.speichere(self._angelernt(), 0x04A9, 0x1912)
        uebrig = [p.name for p in self.datei.parent.iterdir()
                  if p.name.startswith(".profile-")]
        self.assertEqual(uebrig, [])


if __name__ == "__main__":
    unittest.main()
