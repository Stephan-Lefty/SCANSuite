"""Prüft den zweiten Weg: auf einen Tastendruck warten über SANE.

**Für Geräte, die ihre Tasten nicht von selbst melden.** SCANSuite
lauscht sonst am USB-Interrupt-Endpunkt; drei Anwender mit `genesys`-
und Epson-Geräten haben am 04.12.2026 gemeldet, dass dort nie etwas
ankommt. Manche Treiber bieten stattdessen eine Option, die den Scan
selbst warten lässt.

Geprüft wird gegen eine Attrappe. Ein echtes Gerät hier anzusprechen
hieße, den Testlauf von Millisekunden auf Minuten zu bringen und ihn
von Hardware abhängig zu machen, die auf dem Bauserver nicht steckt.
"""

import logging
import unittest

from scansuite import tastenwarten as modul


class _Option:
    def __init__(self, setzbar=True, inaktiv=False):
        self.setzbar = setzbar
        self.inaktiv = inaktiv


class _Geraet:
    """So viel von einem offenen SANE-Gerät, wie gebraucht wird."""

    def __init__(self, optionen=None, setzen_scheitert=False):
        self._optionen = optionen if optionen is not None else {}
        self._setzen_scheitert = setzen_scheitert
        self.werte = {}

    def optionen(self):
        return self._optionen

    def setze(self, name, wert):
        if self._setzen_scheitert:
            raise RuntimeError("Das Gerät mag nicht")
        self.werte[name] = wert
        return wert

    def lies(self, name):
        return self.werte.get(name)


class TestWarteoption(unittest.TestCase):

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_pixma_nennt_sie_button_controlled(self):
        """Am eigenen Gerät gemessen (CanoScan LiDE 400)."""
        geraet = _Geraet({"button-controlled": _Option()})
        self.assertEqual(modul.warteoption(geraet), "button-controlled")

    def test_epson_nennt_sie_anders(self):
        """**SANE schreibt keinen Namen vor.** Für Tasten gibt es dort
        überhaupt keinen Standard; jedes Backend erfindet seinen
        eigenen."""
        geraet = _Geraet({"wait-for-button": _Option()})
        self.assertEqual(modul.warteoption(geraet), "wait-for-button")

    def test_ohne_passende_option_nichts(self):
        geraet = _Geraet({"resolution": _Option(), "mode": _Option()})
        self.assertIsNone(modul.warteoption(geraet))
        self.assertFalse(modul.kann_warten(geraet))

    def test_eine_inaktive_option_zaehlt_nicht(self):
        """**Vorhanden heißt nicht benutzbar.** Ein Treiber darf die
        Option je nach Quelle oder Modus abschalten; eine inaktive ist
        dasselbe wie keine."""
        geraet = _Geraet({"button-controlled": _Option(setzbar=False,
                                                       inaktiv=True)})
        self.assertIsNone(modul.warteoption(geraet))

    def test_unlesbare_optionen_werfen_nicht(self):
        """Ein Gerät, das seine Optionen nicht hergibt, darf den
        Aufrufer nicht mitreißen."""
        class Stur:
            def optionen(self):
                raise RuntimeError("nein")

        self.assertIsNone(modul.warteoption(Stur()))


class TestEinUndAusschalten(unittest.TestCase):

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_einschalten_setzt_die_option(self):
        geraet = _Geraet({"button-controlled": _Option()})
        self.assertEqual(modul.einschalten(geraet), "button-controlled")
        self.assertIs(geraet.werte["button-controlled"], True)

    def test_ohne_option_wird_nichts_vorgetaeuscht(self):
        """**Stillschweigend sofort zu scannen wäre das Schlimmste.**
        Wer auf einen Tastendruck wartet, hätte auf einmal ein Blatt
        eingezogen, ohne etwas getan zu haben."""
        geraet = _Geraet({"resolution": _Option()})
        self.assertIsNone(modul.einschalten(geraet))
        self.assertEqual(geraet.werte, {})

    def test_ein_scheiterndes_setzen_gibt_none(self):
        geraet = _Geraet({"button-controlled": _Option()},
                         setzen_scheitert=True)
        self.assertIsNone(modul.einschalten(geraet))

    def test_ausschalten_setzt_zurueck(self):
        """**Sonst wartet auch der nächste Scan.** Wer im Fenster auf
        »Testscan« klickt, will nicht erst zum Gerät laufen müssen."""
        geraet = _Geraet({"button-controlled": _Option()})
        modul.einschalten(geraet)
        modul.ausschalten(geraet, "button-controlled")
        self.assertIs(geraet.werte["button-controlled"], False)

    def test_ausschalten_ohne_namen_tut_nichts(self):
        geraet = _Geraet({"button-controlled": _Option()})
        modul.ausschalten(geraet, None)
        self.assertEqual(geraet.werte, {})

    def test_ein_scheiterndes_ausschalten_wirft_nicht(self):
        """Am Ende eines Scans ist ein Fehler beim Aufräumen kein
        Grund, das Bild zu verlieren."""
        geraet = _Geraet({"button-controlled": _Option()},
                         setzen_scheitert=True)
        modul.ausschalten(geraet, "button-controlled")


class TestAbbrechen(unittest.TestCase):
    """**Ohne Abbruch bleibt das Gerät blockiert.**

    Am 05.12.2026 beim Erproben gesehen: Ein Wartescan, dessen
    Aufrufer vorher starb, hinterließ das Gerät so, dass der nächste
    Versuch sofort mit »Error during device I/O« endete — nach null
    Sekunden, ohne dass eine Taste im Spiel war.
    """

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_ruft_sane_cancel(self):
        gerufen = []

        class Lib:
            def sane_cancel(self, handle):
                gerufen.append(handle)

        class Sitzung:
            lib = Lib()

        class Offen:
            _s = Sitzung()
            _handle = "griff"

        modul.abbrechen(Offen())
        self.assertEqual(gerufen, ["griff"])

    def test_ein_scheiterndes_cancel_wirft_nicht(self):
        """Beim Aufräumen darf nichts mehr hochgehen — sonst
        verliert der Aufrufer die Ausnahme, die ihn hergeführt hat."""
        class Kaputt:
            @property
            def _s(self):
                raise RuntimeError("weg")

        modul.abbrechen(Kaputt())


class TestWasDasModulVerspricht(unittest.TestCase):

    def test_die_reihenfolge_ist_festgelegt(self):
        """Ein Gerät, das beide Optionen anbietet, soll immer
        dieselbe bekommen — sonst hängt das Verhalten davon ab, in
        welcher Reihenfolge SANE die Optionen aufzählt."""
        geraet = _Geraet({"wait-for-button": _Option(),
                          "button-controlled": _Option()})
        self.assertEqual(modul.warteoption(geraet),
                         modul.WARTEOPTIONEN[0])

    def test_der_weg_unterscheidet_keine_tasten(self):
        """**Die Grenze gehört dokumentiert, nicht versteckt.** Welche
        Taste gedrückt wurde, erfährt man auf diesem Weg nicht — nur
        dass gedrückt wurde."""
        self.assertIn("unterscheidet keine Tasten", modul.__doc__)


if __name__ == "__main__":
    unittest.main()
