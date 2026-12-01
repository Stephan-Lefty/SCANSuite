"""Prüft die Paketdekodierung — ohne Scanner.

Die Pakete der LiDE 400 sind keine erfundenen Beispiele, sondern die am
01.12.2026 um 07:41 am Gerät mitgeschnittenen Bytes. Siehe
`forschung/usb_zuordnung2.log`.
"""

import unittest

from scansuite.tasten import profile
from scansuite.tasten.dekoder import PaketZuKurz, Tastenereignis, dekodiere


def paket_aus_hex(text):
    return bytes.fromhex(text)


# Am Gerät mitgeschnitten, 01.12.2026
PAKET_PDF = paket_aus_hex(
    "00 00 00 00 01 00 00 00 00 00 00 00 00 00 00 00"
    "00 00 00 05 00 00 00 00 00 00 00 00 00 00 00 00")
PAKET_AUTOSCAN = paket_aus_hex(
    "00 00 00 00 01 00 00 00 00 00 00 00 00 00 00 00"
    "00 00 00 02 00 00 00 00 00 00 00 00 00 00 00 00")
PAKET_COPY = paket_aus_hex(
    "00 00 00 00 01 00 00 00 00 00 00 00 00 00 00 00"
    "00 00 00 01 00 00 00 00 00 00 00 00 00 00 00 00")
PAKET_SEND = paket_aus_hex(
    "00 00 00 00 01 00 00 00 00 00 00 00 00 00 00 00"
    "00 00 00 03 00 00 00 00 00 00 00 00 00 00 00 00")

# Nicht mitgeschnitten, nach dem Muster der anderen gebildet.
PAKET_PDF_ABSCHLUSS = paket_aus_hex(
    "00 00 00 00 01 00 00 00 00 00 00 00 00 00 00 00"
    "00 00 00 06 00 00 00 00 00 00 00 00 00 00 00 00")

PAKET_LEER = bytes(32)


class TestProfilwahl(unittest.TestCase):

    def test_lide400_wird_erkannt(self):
        p = profile.profil_fuer(0x1912)
        self.assertEqual(p.kennung, "lide400")
        self.assertTrue(p.bestaetigt)

    def test_lide300_wird_erkannt(self):
        self.assertEqual(profile.profil_fuer(0x1913).kennung, "lide300")

    def test_unbekanntes_canon_geraet_faellt_auf_generisch(self):
        self.assertEqual(profile.profil_fuer(0xFFFF).kennung, "generisch")

    def test_fremder_hersteller_faellt_auf_generisch(self):
        p = profile.profil_fuer(0x1912, hersteller_id=0x1234)
        self.assertEqual(p.kennung, "generisch")

    def test_jedes_produkt_gehoert_nur_zu_einem_profil(self):
        gesehen = {}
        for p in profile.ALLE_PROFILE:
            for pid in p.produkte:
                self.assertNotIn(
                    pid, gesehen,
                    "0x%04x steht in %s und in %s"
                    % (pid, gesehen.get(pid), p.kennung))
                gesehen[pid] = p.kennung

    def test_nur_die_lide400_gilt_als_bestaetigt(self):
        bestaetigt = [p.kennung for p in profile.ALLE_PROFILE if p.bestaetigt]
        self.assertEqual(bestaetigt, ["lide400"])


class TestLide400(unittest.TestCase):

    def setUp(self):
        self.profil = profile.profil_fuer(0x1912)

    def test_alle_fuenf_tasten(self):
        erwartet = [
            (PAKET_PDF, 0x05, "PDF", 1),
            (PAKET_PDF_ABSCHLUSS, 0x06, "PDF-Abschluss", 2),
            (PAKET_AUTOSCAN, 0x02, "AUTO SCAN", 1),
            (PAKET_COPY, 0x01, "COPY", 1),
            (PAKET_SEND, 0x03, "SEND", 1),
        ]
        for paket, code, name, knopf in erwartet:
            with self.subTest(name=name):
                e = dekodiere(paket, self.profil)
                self.assertIsNotNone(e)
                self.assertEqual(e.code, code)
                self.assertEqual(e.name, name)
                self.assertEqual(e.knopf, knopf)
                self.assertTrue(e.bekannt)

    def test_nur_der_pdf_abschluss_ist_knopf_zwei(self):
        """Genau eine Taste meldet sich als Button-2 — daran scheiterte SANE."""
        knopf_zwei = [t for t in self.profil.tasten if t.knopf == 2]
        self.assertEqual([t.name for t in knopf_zwei], ["PDF-Abschluss"])

    def test_leeres_paket_ist_kein_tastendruck(self):
        self.assertIsNone(dekodiere(PAKET_LEER, self.profil))

    def test_rohdaten_bleiben_erhalten(self):
        e = dekodiere(PAKET_COPY, self.profil)
        self.assertEqual(e.roh, PAKET_COPY)

    def test_unbekannter_code_wird_durchgereicht_statt_verworfen(self):
        paket = bytearray(PAKET_LEER)
        paket[0x13] = 0x0C
        e = dekodiere(bytes(paket), self.profil)
        self.assertIsNotNone(e)
        self.assertFalse(e.bekannt)
        self.assertEqual(e.code, 0x0C)
        self.assertIn("0x0c", e.name)

    def test_zu_kurzes_paket_wird_gemeldet(self):
        with self.assertRaises(PaketZuKurz):
            dekodiere(bytes(8), self.profil)


class TestLide300(unittest.TestCase):

    def test_send_ist_hier_knopf_zwei(self):
        """Anders als bei der 400 — deshalb gehört das ins Profil, nicht in
        eine feste Regel im Code."""
        p = profile.profil_fuer(0x1913)
        e = dekodiere(PAKET_SEND, p)
        self.assertEqual(e.name, "SEND")
        self.assertEqual(e.knopf, 2)

    def test_kein_pdf_abschluss(self):
        p = profile.profil_fuer(0x1913)
        self.assertIsNone(profile.taste_fuer(p, 0x06))


class TestEinzeltaste(unittest.TestCase):

    def setUp(self):
        self.profil = profile.profil_fuer(0x1746)  # MP280

    def test_druckmarke_gesetzt(self):
        paket = bytearray(32)
        paket[4] = 0x01
        e = dekodiere(bytes(paket), self.profil)
        self.assertIsNotNone(e)
        self.assertEqual(e.name, "SCAN")

    def test_ohne_druckmarke_kein_ereignis(self):
        self.assertIsNone(dekodiere(bytes(32), self.profil))


class TestFormatpaket(unittest.TestCase):

    def setUp(self):
        self.profil = profile.profil_fuer(0x1754)  # MG5300

    def _paket(self, taste, groesse, format_, dpi):
        p = bytearray(32)
        p[7] = taste
        p[10] = groesse
        p[11] = format_
        p[12] = dpi
        return bytes(p)

    def test_farbscan_mit_begleitangaben(self):
        e = dekodiere(self._paket(0x01, 0x01, 0x03, 0x03), self.profil)
        self.assertEqual(e.knopf, 1)
        self.assertEqual(e.format, "PDF")
        self.assertEqual(e.papiergroesse, "A4")
        self.assertEqual(e.aufloesung, 300)

    def test_schwarzweissscan_ist_knopf_zwei(self):
        e = dekodiere(self._paket(0x02, 0x0B, 0x01, 0x04), self.profil)
        self.assertEqual(e.knopf, 2)
        self.assertEqual(e.format, "JPEG")
        self.assertEqual(e.papiergroesse, "automatisch")
        self.assertEqual(e.aufloesung, 600)

    def test_ohne_taste_kein_ereignis(self):
        self.assertIsNone(dekodiere(self._paket(0x00, 0x01, 0x03, 0x03),
                                    self.profil))


class TestGenerisch(unittest.TestCase):

    def setUp(self):
        self.profil = profile.GENERISCH

    def test_farbe_setzt_knopf_eins(self):
        e = dekodiere(bytes([0x01, 0x02] + [0] * 30), self.profil)
        self.assertEqual(e.knopf, 1)
        self.assertEqual(e.code, 0x02)
        self.assertFalse(e.bekannt)

    def test_schwarzweiss_setzt_knopf_zwei(self):
        e = dekodiere(bytes([0x02, 0x03] + [0] * 30), self.profil)
        self.assertEqual(e.knopf, 2)

    def test_ohne_fahne_kein_ereignis(self):
        self.assertIsNone(dekodiere(bytes(32), self.profil))

    def test_zu_kurzes_paket_wird_gemeldet(self):
        with self.assertRaises(PaketZuKurz):
            dekodiere(bytes([0x01]), self.profil)


class TestEreignis(unittest.TestCase):

    def test_ereignis_ist_unveraenderlich(self):
        e = Tastenereignis(code=1, name="COPY", knopf=1, bekannt=True)
        with self.assertRaises(Exception):
            e.code = 2


if __name__ == "__main__":
    unittest.main()
