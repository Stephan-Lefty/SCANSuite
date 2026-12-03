"""Prüft, wie SCANSuite über Geräte im Netz Auskunft gibt.

**Die häufigste Verwirrung überhaupt:** »scanimage findet mein Gerät,
SCANSuite nicht.« Am 03.12.2026 von zwei Anwendern aus dem Forum
gemeldet — einer mit einem Canon DR-M1060II am USB (das war ein
Fehler, behoben), einer mit einem Ricoh MP 307 im Netz (das ist
keiner).

Der Unterschied gehört benannt: Über USB lauscht SCANSuite am
Interrupt-Endpunkt. Ein Gerät im Netz hat keinen, und die Protokolle
dafür — eSCL und AirScan — kennen gar kein Tastenereignis. Das Gerät
kann dem Rechner nicht sagen, dass jemand an seinem Bedienfeld
gedrückt hat.

Geprüft wird mit nachgestellten SANE-Antworten: Am Entwicklungsrechner
hängt nur ein USB-Scanner, ein Netzgerät gibt es nicht.
"""

import unittest
from unittest import mock

from scansuite.scannen.sane import (ist_netzwerkgeraet,
                                    usb_kennung_aus_sane_name)


class TestNetzErkennung(unittest.TestCase):

    def test_escl_ist_netz(self):
        self.assertTrue(ist_netzwerkgeraet("escl:http://192.168.1.5:80"))

    def test_airscan_ist_netz(self):
        """So meldet sich ein Ricoh MP 307 unter sane-airscan."""
        self.assertTrue(ist_netzwerkgeraet("airscan:e0:Ricoh MP 307"))

    def test_saned_ist_netz(self):
        """Ein Scanner an einem anderen Rechner — auch dort gibt es
        keinen Interrupt-Endpunkt, an dem SCANSuite lauschen könnte."""
        self.assertTrue(ist_netzwerkgeraet("net:scanserver:pixma:04A91912"))

    def test_usb_ist_kein_netz(self):
        self.assertFalse(ist_netzwerkgeraet("pixma:04A91912"))
        self.assertFalse(ist_netzwerkgeraet("genesys:libusb:001:016"))

    def test_eine_kamera_ist_kein_netz(self):
        self.assertFalse(ist_netzwerkgeraet("v4l:/dev/video0"))

    def test_nichts_ist_kein_netz(self):
        self.assertFalse(ist_netzwerkgeraet(""))
        self.assertFalse(ist_netzwerkgeraet(None))


class TestZuordnung(unittest.TestCase):
    """Ein SANE-Gerät einem USB-Gerät zuordnen, ohne beide zu öffnen."""

    def test_die_kennung_steckt_im_namen(self):
        self.assertEqual(usb_kennung_aus_sane_name("pixma:04A91912"),
                         (0x04A9, 0x1912))

    def test_auch_mit_seriennummer_dahinter(self):
        self.assertEqual(
            usb_kennung_aus_sane_name("pixma:04A91912_A1B2C3"),
            (0x04A9, 0x1912))

    def test_ohne_kennung_kommt_nichts(self):
        self.assertIsNone(usb_kennung_aus_sane_name("escl:http://host"))
        self.assertIsNone(usb_kennung_aus_sane_name("v4l:/dev/video0"))
        self.assertIsNone(usb_kennung_aus_sane_name(""))


class TestAuskunft(unittest.TestCase):
    """Was `scansuite --geraete` über SANE-Geräte sagt."""

    def _ausgabe(self, sane_geraete, usb_geraete=()):
        import io
        from contextlib import redirect_stdout
        from scansuite import __main__ as modul

        puffer = io.StringIO()
        with mock.patch("scansuite.scannen.sane.gefundene_geraete",
                        return_value=sane_geraete), redirect_stdout(puffer):
            modul._sane_zeigen(list(usb_geraete))
        return puffer.getvalue()

    def test_ein_netzgeraet_wird_als_solches_benannt(self):
        text = self._ausgabe([{"name": "airscan:e0:Ricoh MP 307",
                               "hersteller": "Ricoh", "modell": "MP 307"}])
        self.assertIn("Ricoh", text)
        self.assertIn("im Netz", text)

    def test_und_warum_die_tasten_nicht_gehen(self):
        """**Ohne diese Erklärung sucht jemand einen Fehler, wo
        keiner ist.** Es ist die Bauart, nicht ein Defekt."""
        text = self._ausgabe([{"name": "escl:http://192.168.1.5",
                               "hersteller": "Ricoh", "modell": "MP 307"}])
        self.assertIn("kein Fehler", text)
        self.assertIn("Interrupt-Endpunkt", text)

    def test_und_womit_es_trotzdem_geht(self):
        """Ein Hinweis auf ein Problem ohne Ausweg ist eine Klage."""
        text = self._ausgabe([{"name": "escl:http://x", "hersteller": "R",
                               "modell": "MP"}])
        self.assertIn("scanimage", text)

    def test_ein_usb_geraet_wird_dem_eintrag_oben_zugeordnet(self):
        from scansuite.tasten.usb import GefundenesGeraet
        usb = GefundenesGeraet(hersteller_id=0x04A9, produkt_id=0x1912,
                               bus=1, adresse=1, modell="LiDE 400")
        text = self._ausgabe([{"name": "pixma:04A91912",
                               "hersteller": "CANON",
                               "modell": "CanoScan LiDE 400"}], [usb])
        self.assertIn("hängt am USB", text)

    def test_ohne_sane_antwort_steht_der_grund_da(self):
        """Hält SCANSuite gerade das Interface, meldet SANE »Invalid
        argument« — das ist der häufigste Grund und kein Defekt."""
        text = self._ausgabe([])
        self.assertIn("Läuft SCANSuite gerade", text)

    def test_ohne_netzgeraet_keine_netzerklaerung(self):
        """Wer keinen Netzscanner hat, braucht den Absatz nicht."""
        text = self._ausgabe([{"name": "pixma:04A91912",
                               "hersteller": "CANON", "modell": "LiDE"}])
        self.assertNotIn("kein Fehler", text)


class TestAusfallsicher(unittest.TestCase):
    """Die Diagnose darf nicht an dem scheitern, was sie untersucht."""

    def test_ein_sane_fehler_gibt_eine_leere_liste(self):
        from scansuite.scannen import sane
        with mock.patch.object(sane, "SaneSitzung",
                               side_effect=sane.SaneFehler("Invalid argument")):
            self.assertEqual(sane.gefundene_geraete(), [])

    def test_auch_ein_unerwarteter_fehler(self):
        from scansuite.scannen import sane
        with mock.patch.object(sane, "SaneSitzung",
                               side_effect=OSError("libsane fehlt")):
            self.assertEqual(sane.gefundene_geraete(), [])


if __name__ == "__main__":
    unittest.main()
