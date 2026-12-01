"""Prüft die Bildumwandlung — ohne Scanner.

Geprüft werden vor allem die Fälle, die am eigenen Gerät kaum herbeizuführen
sind: Strichzeichnung, 16 Bit, aufgefüllte Zeilen, unbekannte Höhe und
abgebrochene Scans.
"""

import logging
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scansuite.scannen.bild import BildFehler, speichere_pdf, zu_bild
from scansuite.scannen.sane import RAHMEN_GRAU, RAHMEN_RGB, SaneParameter


def parameter(format=RAHMEN_RGB, lines=4, pixels=3, depth=8,
              bytes_per_line=None):
    p = SaneParameter()
    p.format = format
    p.last_frame = 1
    p.pixels_per_line = pixels
    p.lines = lines
    p.depth = depth
    if bytes_per_line is None:
        kanaele = 3 if format == RAHMEN_RGB else 1
        if depth == 1:
            bytes_per_line = (pixels + 7) // 8
        else:
            bytes_per_line = pixels * kanaele * (depth // 8)
    p.bytes_per_line = bytes_per_line
    return p


class TestFarbe(unittest.TestCase):

    def test_rgb_acht_bit(self):
        p = parameter(RAHMEN_RGB, lines=2, pixels=2)
        daten = bytes([255, 0, 0,  0, 255, 0,
                       0, 0, 255,  255, 255, 255])
        bild = zu_bild(daten, p)
        self.assertEqual(bild.mode, "RGB")
        self.assertEqual(bild.size, (2, 2))
        self.assertEqual(bild.getpixel((0, 0)), (255, 0, 0))
        self.assertEqual(bild.getpixel((1, 0)), (0, 255, 0))
        self.assertEqual(bild.getpixel((0, 1)), (0, 0, 255))

    def test_aufgefuellte_zeilen_werden_beachtet(self):
        """bytes_per_line ist größer als die Nutzdaten — das Füllmaterial
        darf nicht ins Bild rutschen."""
        p = parameter(RAHMEN_RGB, lines=2, pixels=2, bytes_per_line=8)
        daten = (bytes([255, 0, 0,  0, 255, 0]) + b"\x00\x00"
                 + bytes([0, 0, 255,  255, 255, 255]) + b"\x00\x00")
        bild = zu_bild(daten, p)
        self.assertEqual(bild.size, (2, 2))
        self.assertEqual(bild.getpixel((0, 0)), (255, 0, 0))
        self.assertEqual(bild.getpixel((0, 1)), (0, 0, 255))

    def test_sechzehn_bit_wird_auf_acht_gebracht(self):
        p = parameter(RAHMEN_RGB, lines=1, pixels=1, depth=16)
        daten = bytes([0xFF, 0xFF,  0x00, 0x00,  0x00, 0x00])
        bild = zu_bild(daten, p)
        self.assertEqual(bild.mode, "RGB")
        self.assertEqual(bild.size, (1, 1))

    def test_unbekannte_tiefe_wird_gemeldet(self):
        p = parameter(RAHMEN_RGB, depth=4)
        with self.assertRaises(BildFehler):
            zu_bild(bytes(64), p)


class TestGrau(unittest.TestCase):

    def test_graustufen(self):
        p = parameter(RAHMEN_GRAU, lines=2, pixels=2)
        bild = zu_bild(bytes([0, 128, 200, 255]), p)
        self.assertEqual(bild.mode, "L")
        self.assertEqual(bild.getpixel((0, 0)), 0)
        self.assertEqual(bild.getpixel((1, 1)), 255)

    def test_strichzeichnung(self):
        p = parameter(RAHMEN_GRAU, lines=1, pixels=8, depth=1)
        bild = zu_bild(bytes([0b10101010]), p)
        self.assertEqual(bild.mode, "1")
        self.assertEqual(bild.size, (8, 1))

    def test_grau_sechzehn_bit(self):
        p = parameter(RAHMEN_GRAU, lines=1, pixels=2, depth=16)
        bild = zu_bild(bytes([0x00, 0x00, 0xFF, 0xFF]), p)
        self.assertEqual(bild.mode, "L")
        self.assertEqual(bild.size, (2, 1))


class TestUnvollstaendig(unittest.TestCase):

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_unbekannte_hoehe_wird_errechnet(self):
        """Manche Geräte melden lines = -1."""
        p = parameter(RAHMEN_GRAU, lines=-1, pixels=2)
        bild = zu_bild(bytes(2 * 5), p)
        self.assertEqual(bild.size, (2, 5))

    def test_abgebrochener_scan_behaelt_die_ganzen_zeilen(self):
        p = parameter(RAHMEN_GRAU, lines=10, pixels=4)
        bild = zu_bild(bytes(4 * 3), p)   # nur 3 von 10 Zeilen
        self.assertEqual(bild.size, (4, 3))

    def test_gar_keine_daten_wird_gemeldet(self):
        p = parameter(RAHMEN_GRAU, lines=10, pixels=4)
        with self.assertRaises(BildFehler):
            zu_bild(b"", p)

    def test_breite_null_wird_gemeldet(self):
        p = parameter(RAHMEN_GRAU, lines=4, pixels=0, bytes_per_line=4)
        with self.assertRaises(BildFehler):
            zu_bild(bytes(16), p)

    def test_unbekanntes_format_wird_gemeldet(self):
        p = parameter(RAHMEN_GRAU, lines=2, pixels=2)
        p.format = 3   # RAHMEN_GREEN, ein Mehrfachdurchlauf
        with self.assertRaises(BildFehler):
            zu_bild(bytes(4), p)


class TestPdf(unittest.TestCase):

    def test_mehrere_seiten_in_eine_datei(self):
        seiten = [Image.new("RGB", (20, 30), (255, 0, 0)),
                  Image.new("L", (20, 30), 128),
                  Image.new("RGB", (20, 30), (0, 0, 255))]
        with tempfile.TemporaryDirectory() as ordner:
            ziel = Path(ordner) / "probe.pdf"
            speichere_pdf(seiten, ziel, aufloesung=150, titel="Probe")
            self.assertTrue(ziel.exists())
            inhalt = ziel.read_bytes()
            self.assertTrue(inhalt.startswith(b"%PDF"))
            # Drei Seiten müssen sich im Dokument wiederfinden
            self.assertGreaterEqual(inhalt.count(b"/Type /Page"), 3)

    def test_palettenbild_wird_umgewandelt(self):
        seite = Image.new("P", (10, 10))
        with tempfile.TemporaryDirectory() as ordner:
            ziel = Path(ordner) / "p.pdf"
            speichere_pdf([seite], ziel)
            self.assertTrue(ziel.exists())

    def test_ohne_seite_wird_gemeldet(self):
        with tempfile.TemporaryDirectory() as ordner:
            with self.assertRaises(BildFehler):
                speichere_pdf([], Path(ordner) / "leer.pdf")


if __name__ == "__main__":
    unittest.main()
