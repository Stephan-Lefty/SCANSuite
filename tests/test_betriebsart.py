"""Prüft, wie SCANSuite den Weg zu den Tasten eines Geräts wählt.

**Der Umbau vom einen Weg zur Auswahl.** Bis zum 05.12.2026 las
SCANSuite die Tasten auf genau eine Art — am USB-Interrupt-Endpunkt,
gemessen an einem einzigen Gerät. Drei von vier Anwendern standen
daraufhin vor einem Programm, das auf Tastendrücke wartete, die nie
ankommen.
"""

import unittest

from scansuite import betriebsart as modul


class _Lauschstelle:
    schnittstelle = 0
    endpunkt = 0x89
    paketgroesse = 32


class _Geraet:
    def __init__(self, mit_lauschstelle=True):
        self.lauschstelle = _Lauschstelle() if mit_lauschstelle else None


class _Option:
    setzbar = True
    inaktiv = False


class _SaneGeraet:
    def __init__(self, optionen=None):
        self._optionen = optionen or {}

    def optionen(self):
        return self._optionen


class TestWasMoeglichIst(unittest.TestCase):

    def test_mit_endpunkt_und_warteoption_alle_drei(self):
        """Der Fall der CanoScan LiDE 400 — am Gerät geprüft."""
        wege = modul.moeglich(
            _Geraet(), _SaneGeraet({"button-controlled": _Option()}))
        self.assertEqual(wege, [modul.EINZELNE_TASTEN, modul.EINE_TASTE,
                                modul.OHNE_TASTEN])

    def test_nur_warteoption(self):
        """Der Fall, für den Weg C gebaut wurde: ein Gerät ohne
        brauchbaren Interrupt-Endpunkt, dessen Treiber aber warten
        kann."""
        wege = modul.moeglich(
            _Geraet(mit_lauschstelle=False),
            _SaneGeraet({"wait-for-button": _Option()}))
        self.assertEqual(wege, [modul.EINE_TASTE, modul.OHNE_TASTEN])

    def test_nur_endpunkt(self):
        wege = modul.moeglich(_Geraet(), _SaneGeraet({}))
        self.assertEqual(wege, [modul.EINZELNE_TASTEN, modul.OHNE_TASTEN])

    def test_gar_nichts_ist_auch_eine_betriebsart(self):
        """**Keine Fehlermeldung, sondern eine Betriebsart.** Wer
        seine Tasten nicht nutzen kann, soll trotzdem scannen — mit
        Auflösung, PDF, Texterkennung, Cloud und der Benennung aus
        dem Dokument."""
        wege = modul.moeglich(_Geraet(mit_lauschstelle=False),
                              _SaneGeraet({}))
        self.assertEqual(wege, [modul.OHNE_TASTEN])

    def test_ohne_sane_geraet_bleibt_der_usb_weg(self):
        """SANE antwortet nicht, während SCANSuite das Interface
        hält. Das darf die Auskunft nicht wertlos machen."""
        wege = modul.moeglich(_Geraet(), None)
        self.assertEqual(wege, [modul.EINZELNE_TASTEN, modul.OHNE_TASTEN])

    def test_ohne_alles(self):
        self.assertEqual(modul.moeglich(None, None), [modul.OHNE_TASTEN])

    def test_ohne_tasten_steht_immer_dabei(self):
        """Und immer zuletzt — es ist der Rückfall, nicht die Wahl."""
        for geraet in (_Geraet(), _Geraet(mit_lauschstelle=False), None):
            for sane in (_SaneGeraet({"button-controlled": _Option()}),
                         _SaneGeraet({}), None):
                with self.subTest(geraet=geraet, sane=sane):
                    wege = modul.moeglich(geraet, sane)
                    self.assertEqual(wege[-1], modul.OHNE_TASTEN)


class TestVorschlag(unittest.TestCase):

    def test_die_beste_verfuegbare(self):
        self.assertEqual(
            modul.vorschlag(_Geraet(),
                            _SaneGeraet({"button-controlled": _Option()})),
            modul.EINZELNE_TASTEN)

    def test_ohne_endpunkt_die_warteoption(self):
        self.assertEqual(
            modul.vorschlag(_Geraet(mit_lauschstelle=False),
                            _SaneGeraet({"wait-for-button": _Option()})),
            modul.EINE_TASTE)

    def test_im_zweifel_ohne_tasten(self):
        self.assertEqual(modul.vorschlag(None, None), modul.OHNE_TASTEN)


class TestWasDerAnwenderLiest(unittest.TestCase):

    def test_jede_betriebsart_hat_namen_und_erklaerung(self):
        for art in (modul.EINZELNE_TASTEN, modul.EINE_TASTE,
                    modul.OHNE_TASTEN):
            with self.subTest(art=art):
                self.assertTrue(modul.name(art))
                self.assertGreater(len(modul.erklaerung(art)), 40)

    def test_bei_einer_taste_steht_die_einschraenkung_da(self):
        """**Zwei Dinge, die der Anwender wissen muss**, bevor er sich
        darauf einlässt: Es gibt nur eine Funktion, und der Scanner
        ist belegt, solange gewartet wird."""
        text = modul.erklaerung(modul.EINE_TASTE)
        self.assertIn("nur eine Funktion", text)
        self.assertIn("belegt", text)

    def test_ohne_tasten_wird_nicht_als_fehler_dargestellt(self):
        """Wer hier landet, soll lesen, was trotzdem geht."""
        text = modul.erklaerung(modul.OHNE_TASTEN)
        self.assertIn("Scannen geht trotzdem", text)

    def test_der_verworfene_vierte_weg_ist_dokumentiert(self):
        """**Damit ihn niemand noch einmal baut.** Die SANE-Optionen
        button-1 und button-2 sind im pixma-Backend nach zwei
        Ereignissen tot — genau deshalb entstand SCANSuite mit einem
        eigenen USB-Weg."""
        self.assertIn("button-1", modul.__doc__)
        self.assertIn("update_button_state", modul.__doc__)


if __name__ == "__main__":
    unittest.main()
