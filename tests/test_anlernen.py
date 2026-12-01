"""Prüft das Anlernen unbekannter Scanner — ohne Scanner.

Hier lassen sich Geräte nachstellen, die niemand hier hat: eines, das
einen Zähler mitschickt, eines mit nur einer Taste, eines, das alle
Tasten gleich meldet.
"""

import unittest

from scansuite.anlernen import (AnlernFehler, Probe, auswerten, beschreibe,
                                unterscheidende_stellen, werte_an)
from scansuite.tasten.dekoder import dekodiere
from scansuite.tasten.usb import Lauschstelle


def paket(laenge=32, **stellen):
    roh = bytearray(laenge)
    for stelle, wert in stellen.items():
        roh[int(stelle)] = wert
    return bytes(roh)


class TestStellensuche(unittest.TestCase):

    def test_findet_die_unterscheidende_stelle(self):
        proben = [
            Probe("COPY", [paket(**{"19": 0x01})]),
            Probe("SEND", [paket(**{"19": 0x03})]),
        ]
        self.assertEqual(unterscheidende_stellen(proben), [19])

    def test_gleichbleibende_stellen_zaehlen_nicht(self):
        """Byte 4 ist bei allen die Druckmarke — kein Tastencode."""
        proben = [
            Probe("A", [paket(**{"4": 0x01, "19": 0x01})]),
            Probe("B", [paket(**{"4": 0x01, "19": 0x02})]),
        ]
        self.assertEqual(unterscheidende_stellen(proben), [19])

    def test_schwankende_stelle_zaehlt_nicht(self):
        """Ein Zähler ändert sich schon bei derselben Taste."""
        proben = [
            Probe("A", [paket(**{"2": 1, "19": 0x01}),
                        paket(**{"2": 2, "19": 0x01})]),
            Probe("B", [paket(**{"2": 3, "19": 0x02}),
                        paket(**{"2": 4, "19": 0x02})]),
        ]
        self.assertEqual(unterscheidende_stellen(proben), [19])

    def test_eine_probe_ergibt_keine_stelle(self):
        self.assertEqual(
            unterscheidende_stellen([Probe("A", [paket()])]), [])

    def test_werte_an_der_stelle(self):
        proben = [
            Probe("COPY", [paket(**{"19": 0x01})]),
            Probe("SEND", [paket(**{"19": 0x03})]),
        ]
        self.assertEqual(werte_an(proben, 19),
                         {"COPY": 0x01, "SEND": 0x03})


class TestAuswertung(unittest.TestCase):

    def _lide400_artig(self):
        return [
            Probe("PDF", [paket(**{"4": 0x01, "19": 0x05})]),
            Probe("PDF-Abschluss", [paket(**{"4": 0x01, "19": 0x06})]),
            Probe("AUTO SCAN", [paket(**{"4": 0x01, "19": 0x02})]),
            Probe("COPY", [paket(**{"4": 0x01, "19": 0x01})]),
            Probe("SEND", [paket(**{"4": 0x01, "19": 0x03})]),
        ]

    def test_findet_dasselbe_wie_der_treiberquelltext(self):
        """Gegenprobe: Angelernt muss herauskommen, was bei der
        LiDE 400 im Quelltext steht — Byte 0x13."""
        profil, stelle = auswerten(self._lide400_artig())
        self.assertEqual(stelle, 0x13)
        self.assertEqual(len(profil.tasten), 5)
        nach_namen = {t.name: t.code for t in profil.tasten}
        self.assertEqual(nach_namen["PDF"], 0x05)
        self.assertEqual(nach_namen["COPY"], 0x01)
        self.assertEqual(nach_namen["SEND"], 0x03)

    def test_angelerntes_profil_funktioniert_im_dekoder(self):
        """Der eigentliche Beweis: Das Ergebnis ist benutzbar."""
        profil, _ = auswerten(self._lide400_artig())
        ereignis = dekodiere(paket(**{"4": 0x01, "19": 0x05}), profil)
        self.assertIsNotNone(ereignis)
        self.assertEqual(ereignis.name, "PDF")
        self.assertTrue(ereignis.bekannt)

    def test_angelerntes_profil_gilt_nie_als_bestaetigt(self):
        profil, _ = auswerten(self._lide400_artig())
        self.assertFalse(profil.bestaetigt)

    def test_die_gefundene_stelle_steht_in_der_anmerkung(self):
        profil, _ = auswerten(self._lide400_artig())
        self.assertIn("0x13", profil.anmerkung)

    def test_lauschstelle_wird_uebernommen(self):
        stelle = Lauschstelle(schnittstelle=2, endpunkt=0x83,
                              paketgroesse=16)
        profil, _ = auswerten(self._lide400_artig(), lauschstelle=stelle)
        self.assertEqual(profil.endpunkt, 0x83)
        self.assertEqual(profil.schnittstelle, 2)

    def test_eine_einzige_taste_wird_zur_druckmarke(self):
        profil, stelle = auswerten([Probe("SCAN", [paket(**{"4": 0x01})])])
        self.assertEqual(profil.art, "druckmarke")
        self.assertIsNone(stelle)
        ereignis = dekodiere(paket(**{"4": 0x01}), profil)
        self.assertEqual(ereignis.name, "SCAN")

    def test_ohne_pakete_wird_gemeldet(self):
        with self.assertRaises(AnlernFehler) as gefangen:
            auswerten([Probe("A", []), Probe("B", [])])
        self.assertIn("kein einziges Paket", str(gefangen.exception))

    def test_ununterscheidbare_tasten_werden_gemeldet(self):
        """Raten wäre hier schlimmer als zugeben."""
        gleich = paket(**{"4": 0x01})
        with self.assertRaises(AnlernFehler) as gefangen:
            auswerten([Probe("A", [gleich]), Probe("B", [gleich])])
        self.assertIn("dasselbe Paket", str(gefangen.exception))

    def test_leere_proben_werden_uebergangen(self):
        proben = self._lide400_artig() + [Probe("Nie gedrückt", [])]
        profil, _ = auswerten(proben)
        self.assertEqual(len(profil.tasten), 5)


class TestBeschreibung(unittest.TestCase):

    def test_nennt_stelle_und_werte(self):
        proben = [
            Probe("COPY", [paket(**{"19": 0x01})]),
            Probe("SEND", [paket(**{"19": 0x03})]),
        ]
        text = beschreibe(proben, 19)
        self.assertIn("0x13", text)
        self.assertIn("COPY", text)
        self.assertIn("0x01", text)

    def test_einzeltaste_wird_erklaert(self):
        text = beschreibe([Probe("SCAN", [paket()])], None)
        self.assertIn("eine Taste", text)


if __name__ == "__main__":
    unittest.main()
