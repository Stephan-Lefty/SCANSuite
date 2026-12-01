"""Kontraste nachrechnen statt ansehen.

Solche Werte sieht man nicht, man rechnet sie. In MailBurg ist genau so
aufgefallen, dass ein Grauton auf hellem Grund nur 2,48 erreichte — beim
Hinsehen war nichts zu bemerken.

WCAG 2.1 AA verlangt 4,5 für Fließtext und 3,0 für große Schrift.
"""

import unittest

from scansuite import farben
from scansuite import nachruesten

#: Die Hintergründe, gegen die gerechnet wird.
HELL = farben.WEISS
PAPIER = farben.GRAU_PAPIER
#: Das übliche Breeze-Dunkel, gegen das MailBurg ebenfalls rechnet.
DUNKEL = "#232629"

FLIESSTEXT = 4.5
GROSSE_SCHRIFT = 3.0


class TestSignalfarben(unittest.TestCase):
    """»Hat geklappt« und »ist schiefgegangen« müssen lesbar sein —
    gerade die Fehlermeldung darf nicht die schlechteste Zeile sein."""

    def test_helle_signalfarben_auf_weiss(self):
        for name, farbe in (("Grün", farben.GRUEN), ("Rot", farben.ROT)):
            with self.subTest(farbe=name):
                self.assertGreaterEqual(
                    farben.kontrast(farbe, HELL), FLIESSTEXT)

    def test_dunkle_signalfarben_auf_dunklem_grund(self):
        for name, farbe in (("Grün", farben.GRUEN_HELL),
                            ("Rot", farben.ROT_HELL)):
            with self.subTest(farbe=name):
                self.assertGreaterEqual(
                    farben.kontrast(farbe, DUNKEL), FLIESSTEXT)

    def test_helle_signalfarben_taugen_auf_dunklem_grund_nicht(self):
        """Der Grund, warum es überhaupt zwei Sätze gibt."""
        self.assertLess(farben.kontrast(farben.ROT, DUNKEL), FLIESSTEXT)


class TestSchrift(unittest.TestCase):

    def test_fliesstext_auf_hellem_grund(self):
        self.assertGreaterEqual(
            farben.kontrast(farben.GRAU, PAPIER), FLIESSTEXT)

    def test_ueberschriften_auf_hellem_grund(self):
        self.assertGreaterEqual(
            farben.kontrast(farben.GRAU_DUNKEL, PAPIER), FLIESSTEXT)

    def test_zurueckgenommener_text_auf_hellem_grund(self):
        self.assertGreaterEqual(
            farben.kontrast(farben.GRAU_LEISE, PAPIER), FLIESSTEXT)

    def test_grau_mitte_taugt_auf_hellem_grund_nicht(self):
        """Der dokumentierte Grund für GRAU_LEISE — verfehlt sogar die
        3,0 für große Schrift."""
        self.assertLess(
            farben.kontrast(farben.GRAU_MITTE, PAPIER), GROSSE_SCHRIFT)

    def test_zurueckgenommener_text_auf_dunklem_grund(self):
        self.assertGreaterEqual(
            farben.kontrast(farben.GRAU_MITTE, farben.GRAU_NACHT),
            FLIESSTEXT)


class TestLeitfarbe(unittest.TestCase):

    def test_weisse_schrift_auf_blau(self):
        """Knöpfe und Flächen tragen weiße Schrift."""
        self.assertGreaterEqual(
            farben.kontrast(farben.WEISS, farben.BLAU), FLIESSTEXT)

    def test_leuchtblau_auf_dunklem_grund(self):
        self.assertGreaterEqual(
            farben.kontrast(farben.BLAU_LEUCHT, DUNKEL), FLIESSTEXT)


class TestPalette(unittest.TestCase):

    def test_jede_farbe_ist_eine_farbe(self):
        namen = [n for n in dir(farben)
                 if n.isupper() and isinstance(getattr(farben, n), str)]
        self.assertGreater(len(namen), 10)
        for name in namen:
            with self.subTest(farbe=name):
                r, g, b = farben.rgb(getattr(farben, name))
                for kanal in (r, g, b):
                    self.assertTrue(0 <= kanal <= 255)

    def test_kurzform_wird_verstanden(self):
        self.assertEqual(farben.rgb("#fff"), (255, 255, 255))

    def test_unsinn_wird_gemeldet(self):
        with self.assertRaises(ValueError):
            farben.rgb("blau")


class TestNachruestbefehle(unittest.TestCase):
    """Die Komma-Falle aus MailBurg: In der Meldung stand »…
    tesseract-ocr-deu, unter Arch: …«, das Komma wurde mitkopiert und
    die Installation scheiterte an einem Paket, das es nicht gibt."""

    def test_kein_paketname_traegt_ein_satzzeichen(self):
        for baustein in nachruesten.ALLE:
            for verwaltung, name in baustein.pakete.items():
                with self.subTest(baustein=baustein.kennung,
                                  verwaltung=verwaltung):
                    self.assertFalse(
                        name.rstrip().endswith((",", ".", ";", ":")),
                        "Paketname endet mit einem Satzzeichen: %r" % name)

    def test_kein_leerzeichen_im_paketnamen(self):
        """Ein Leerzeichen zerlegte den Namen in zwei Pakete."""
        for baustein in nachruesten.ALLE:
            for verwaltung, name in baustein.pakete.items():
                with self.subTest(baustein=baustein.kennung,
                                  verwaltung=verwaltung):
                    self.assertNotIn(" ", name)
                    self.assertNotIn("\n", name)


if __name__ == "__main__":
    unittest.main()
