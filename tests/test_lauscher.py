"""Prüft den Lauscher gegen eine Attrappe — ohne Scanner.

Geprüft werden vor allem die unangenehmen Fälle: Zeitüberschreitungen,
Lesefehler, ein abgezogenes Gerät und eine Aktion, die selbst abstürzt.
Am echten Gerät sind die schwer herbeizuführen.
"""

import logging
import unittest

from scansuite.tasten import profile
from scansuite.tasten.lauscher import (FEHLER_HINTEREINANDER_MAX,
                                       Tastenlauscher)
from scansuite.tasten.usb import GeraetVerschwunden, UsbFehler

PAKET_COPY = bytes.fromhex(
    "00 00 00 00 01 00 00 00 00 00 00 00 00 00 00 00"
    "00 00 00 01 00 00 00 00 00 00 00 00 00 00 00 00")
PAKET_SEND = bytes.fromhex(
    "00 00 00 00 01 00 00 00 00 00 00 00 00 00 00 00"
    "00 00 00 03 00 00 00 00 00 00 00 00 00 00 00 00")


class GeraeteAttrappe:
    """Liefert eine vorgegebene Folge ab.

    Ein Eintrag ist entweder ein Bytepaket, None für eine
    Zeitüberschreitung, oder eine Ausnahme, die geworfen wird.
    """

    def __init__(self, folge):
        self.folge = list(folge)
        self.gelesen = 0
        self.endpunkte = []

    def lies_interrupt(self, endpunkt, laenge=64, zeitlimit_ms=1000):
        self.endpunkte.append(endpunkt)
        if self.gelesen >= len(self.folge):
            raise AssertionError(
                "Der Lauscher hat öfter gelesen als vorgesehen (%d mal)"
                % (self.gelesen + 1))
        eintrag = self.folge[self.gelesen]
        self.gelesen += 1
        if isinstance(eintrag, Exception):
            raise eintrag
        return eintrag


class Abbruchschalter:
    """Setzt sich nach einer vorgegebenen Zahl von Abfragen selbst."""

    def __init__(self, nach):
        self.nach = nach
        self.gefragt = 0

    def is_set(self):
        self.gefragt += 1
        return self.gefragt > self.nach


class LauscherTestBasis(unittest.TestCase):

    def setUp(self):
        self.profil = profile.profil_fuer(0x1912)
        self.gesehen = []
        # Protokollrauschen aus den Testläufen heraushalten
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def merke(self, ereignis):
        self.gesehen.append(ereignis)

    def lausche(self, folge, abbruch_nach=None, rueckruf=None):
        attrappe = GeraeteAttrappe(folge)
        lauscher = Tastenlauscher(attrappe, self.profil)
        abbruch = (Abbruchschalter(abbruch_nach)
                   if abbruch_nach is not None
                   else Abbruchschalter(len(folge)))
        zaehlwerk = lauscher.lausche(rueckruf or self.merke, abbruch=abbruch)
        return attrappe, zaehlwerk


class TestNormalbetrieb(LauscherTestBasis):

    def test_tastendruck_loest_rueckruf_aus(self):
        _, zaehlwerk = self.lausche([PAKET_COPY])
        self.assertEqual(len(self.gesehen), 1)
        self.assertEqual(self.gesehen[0].name, "COPY")
        self.assertEqual(zaehlwerk.ereignisse, 1)
        self.assertEqual(zaehlwerk.pakete, 1)

    def test_mehrere_druecke_nacheinander(self):
        """Genau das, woran das SANE-Backend scheitert."""
        _, zaehlwerk = self.lausche([PAKET_COPY, PAKET_SEND, PAKET_COPY])
        self.assertEqual([e.name for e in self.gesehen],
                         ["COPY", "SEND", "COPY"])
        self.assertEqual(zaehlwerk.ereignisse, 3)

    def test_zeitueberschreitung_ist_kein_fehler(self):
        _, zaehlwerk = self.lausche([None, None, PAKET_COPY])
        self.assertEqual(zaehlwerk.zeitueberschreitungen, 2)
        self.assertEqual(zaehlwerk.fehler, 0)
        self.assertEqual(zaehlwerk.ereignisse, 1)

    def test_leeres_paket_loest_nichts_aus(self):
        _, zaehlwerk = self.lausche([bytes(32)])
        self.assertEqual(self.gesehen, [])
        self.assertEqual(zaehlwerk.pakete, 1)
        self.assertEqual(zaehlwerk.ereignisse, 0)

    def test_lauscht_am_endpunkt_des_profils(self):
        attrappe, _ = self.lausche([PAKET_COPY])
        self.assertEqual(attrappe.endpunkte, [self.profil.endpunkt])

    def test_abbruch_wirkt_sofort(self):
        attrappe = GeraeteAttrappe([PAKET_COPY] * 5)
        lauscher = Tastenlauscher(attrappe, self.profil)
        lauscher.lausche(self.merke, abbruch=Abbruchschalter(2))
        self.assertEqual(attrappe.gelesen, 2)
        self.assertEqual(len(self.gesehen), 2)


class TestStoerungen(LauscherTestBasis):

    def test_abgezogenes_geraet_wird_durchgereicht(self):
        attrappe = GeraeteAttrappe([GeraetVerschwunden("abgezogen", -4)])
        lauscher = Tastenlauscher(attrappe, self.profil)
        with self.assertRaises(GeraetVerschwunden):
            lauscher.lausche(self.merke, abbruch=Abbruchschalter(5))

    def test_einzelner_lesefehler_bricht_nicht_ab(self):
        _, zaehlwerk = self.lausche(
            [UsbFehler("Störung", -1), PAKET_COPY])
        self.assertEqual(zaehlwerk.fehler, 1)
        self.assertEqual(len(self.gesehen), 1)

    def test_dauerstoerung_bricht_ab(self):
        folge = [UsbFehler("Störung", -1)] * (FEHLER_HINTEREINANDER_MAX + 5)
        attrappe = GeraeteAttrappe(folge)
        lauscher = Tastenlauscher(attrappe, self.profil)
        with self.assertRaises(UsbFehler):
            lauscher.lausche(self.merke,
                             abbruch=Abbruchschalter(len(folge)))
        self.assertEqual(attrappe.gelesen, FEHLER_HINTEREINANDER_MAX)

    def test_fehlerzaehler_wird_zurueckgesetzt(self):
        """Verstreute Fehler dürfen sich nicht zum Abbruch aufsummieren."""
        folge = []
        for _ in range(FEHLER_HINTEREINANDER_MAX + 5):
            folge.append(UsbFehler("Störung", -1))
            folge.append(PAKET_COPY)
        _, zaehlwerk = self.lausche(folge)
        self.assertEqual(zaehlwerk.fehler, FEHLER_HINTEREINANDER_MAX + 5)
        self.assertEqual(len(self.gesehen), FEHLER_HINTEREINANDER_MAX + 5)

    def test_zu_kurzes_paket_wird_uebergangen(self):
        _, zaehlwerk = self.lausche([bytes(8), PAKET_COPY])
        self.assertEqual(zaehlwerk.zu_kurze_pakete, 1)
        self.assertEqual(zaehlwerk.fehler, 0)
        self.assertEqual(len(self.gesehen), 1)

    def test_absturz_der_aktion_legt_den_dienst_nicht_lahm(self):
        """Eine kaputte Tastenaktion darf das Lauschen nicht beenden."""
        versuche = []

        def kaputt(ereignis):
            versuche.append(ereignis.name)
            raise RuntimeError("Drucker brennt")

        _, zaehlwerk = self.lausche([PAKET_COPY, PAKET_SEND],
                                    rueckruf=kaputt)
        self.assertEqual(versuche, ["COPY", "SEND"])
        self.assertEqual(zaehlwerk.ereignisse, 2)

    def test_unbekannter_code_wird_gezaehlt_und_gemeldet(self):
        paket = bytearray(32)
        paket[0x13] = 0x0D
        _, zaehlwerk = self.lausche([bytes(paket)])
        self.assertEqual(zaehlwerk.unbekannte_codes, 1)
        self.assertEqual(len(self.gesehen), 1)
        self.assertFalse(self.gesehen[0].bekannt)


class TestZaehlwerk(LauscherTestBasis):

    def test_zaehlwerk_beginnt_bei_jedem_lauf_neu(self):
        attrappe = GeraeteAttrappe([PAKET_COPY, PAKET_COPY])
        lauscher = Tastenlauscher(attrappe, self.profil)
        lauscher.lausche(self.merke, abbruch=Abbruchschalter(1))
        self.assertEqual(lauscher.zaehlwerk.ereignisse, 1)
        lauscher.lausche(self.merke, abbruch=Abbruchschalter(1))
        self.assertEqual(lauscher.zaehlwerk.ereignisse, 1)

    def test_text_nennt_die_wichtigen_zahlen(self):
        _, zaehlwerk = self.lausche([PAKET_COPY, None])
        text = str(zaehlwerk)
        self.assertIn("Pakete 1", text)
        self.assertIn("Ereignisse 1", text)
        self.assertIn("Zeitüberschreitungen 1", text)


if __name__ == "__main__":
    unittest.main()
