"""Prüft, was SCANSuite für einen Scanner hält.

**Zwei Fehler waren hier möglich, und beide hat die alte Suche
gemacht.** Sie fragte libusb nur nach Canon-Geräten:

*Zu eng* — ein Epson- oder HP-Scanner wurde nie gefunden, obwohl das
Anlernen genau für unbekannte Geräte gebaut ist.

*Zu weit* — jedes Canon-Gerät galt als Scanner, und ohne den
Herstellerfilter stünden Mäuse, Tastaturen und USB-Verteiler in der
Liste. Die melden alle Interrupt-Ereignisse.

Geprüft wird deshalb mit nachgestellten Geräten: Am eigenen Rechner
hängt nur eine Handvoll, und die falschen Fälle lassen sich dort
nicht herbeiführen.
"""

import unittest
from unittest import mock

from scansuite.tasten import geraete as modul
from scansuite.tasten.geraete import (KEIN_SCANNER, Scanner, finde_scanner,
                                      sicher_kein_scanner, warum_kein_scanner)
from scansuite.tasten.usb import GefundenesGeraet, Lauschstelle


def geraet(hersteller=0x04A9, produkt=0x1912, klassen=(255,),
           mit_tasten=True, modell="", serie=""):
    return GefundenesGeraet(
        hersteller_id=hersteller, produkt_id=produkt, bus=1, adresse=2,
        modell=modell, seriennummer=serie,
        lauschstelle=Lauschstelle(schnittstelle=0, endpunkt=0x81,
                                  paketgroesse=16) if mit_tasten else None,
        klassen=frozenset(klassen))


class TestWasKeinScannerIst(unittest.TestCase):

    def test_eine_maus_faellt_weg(self):
        """Mäuse melden Interrupt-Ereignisse — für SCANSuite sehen sie
        zunächst aus wie eine Tastenleiste."""
        self.assertTrue(sicher_kein_scanner(geraet(klassen=(3,))))

    def test_ein_usb_verteiler_faellt_weg(self):
        """Am Arbeitsrechner waren es sieben Stück."""
        self.assertTrue(sicher_kein_scanner(geraet(klassen=(9,))))

    def test_eine_festplatte_faellt_weg(self):
        self.assertTrue(sicher_kein_scanner(geraet(klassen=(8,))))

    def test_eine_webcam_faellt_weg(self):
        self.assertTrue(sicher_kein_scanner(geraet(klassen=(1, 14))))

    def test_ein_scanner_bleibt(self):
        """Die meisten melden sich als »herstellereigen« (255)."""
        self.assertFalse(sicher_kein_scanner(geraet(klassen=(255,))))

    def test_ein_bildgeraet_bleibt(self):
        self.assertFalse(sicher_kein_scanner(geraet(klassen=(6,))))

    def test_ein_multifunktionsdrucker_bleibt(self):
        """**Der wichtige Fall.** Er meldet Drucker *und*
        herstellereigen — und soll nicht an seiner Druckerhälfte
        scheitern. Ausgeschlossen wird nur, wenn *alle* Interfaces
        in der Liste stehen."""
        self.assertFalse(sicher_kein_scanner(geraet(klassen=(7, 255))))

    def test_unlesbare_klassen_schliessen_nicht_aus(self):
        """**Im Zweifel für das Gerät.** Ohne passende Rechte lässt
        sich die Beschreibung nicht lesen; dann lieber eines zu viel
        zur Auswahl stellen als den Scanner des Anwenders
        verschweigen."""
        self.assertFalse(sicher_kein_scanner(geraet(klassen=())))

    def test_der_grund_steht_im_klartext(self):
        self.assertEqual(warum_kein_scanner(geraet(klassen=(3,))),
                         "Eingabegerät")
        self.assertIn(" und ", warum_kein_scanner(geraet(klassen=(1, 14))))

    def test_die_liste_ist_eine_ausschlussliste(self):
        """**Keine Einschlussliste.** Scanner melden sich zu
        unterschiedlich; eine Liste der erlaubten Klassen würde das
        nächste Modell aussperren."""
        self.assertNotIn(255, KEIN_SCANNER)
        self.assertNotIn(6, KEIN_SCANNER)
        self.assertNotIn(7, KEIN_SCANNER)


class TestSuche(unittest.TestCase):

    def _suche(self, *geraete, **felder):
        class Kontext:
            def geraete(self, hersteller_id=None):
                return list(geraete)

            def schliessen(self):
                pass

        with mock.patch("scansuite.eigeneprofile.lade", return_value={}):
            return finde_scanner(Kontext(), **felder)

    def test_die_maus_steht_nicht_in_der_liste(self):
        gefunden = self._suche(geraet(klassen=(3,), modell="USB Receiver"),
                               geraet(klassen=(255,), modell="LiDE 400"))
        self.assertEqual([s.name for s in gefunden], ["LiDE 400"])

    def test_fremde_hersteller_werden_gefunden(self):
        """**Die eigentliche Erweiterung.** Vorher fragte die Suche
        nur nach Canon — ein Epson-Scanner existierte für SCANSuite
        nicht, obwohl man ihn hätte anlernen können."""
        epson = geraet(hersteller=0x04B8, produkt=0x0142,
                       modell="Epson Perfection")
        self.assertEqual([s.name for s in self._suche(epson)],
                         ["Epson Perfection"])

    def test_nur_bekannte_laesst_fremde_weg(self):
        epson = geraet(hersteller=0x04B8, produkt=0x0142, modell="Epson")
        lide = geraet(produkt=0x1912, modell="LiDE 400")
        gefunden = self._suche(epson, lide, nur_bekannte=True)
        self.assertEqual([s.name for s in gefunden], ["LiDE 400"])

    def test_bekannte_stehen_oben(self):
        """Wer sein Gerät in der Liste sucht, soll es oben finden und
        nicht zwischen Kandidaten."""
        fremd = geraet(hersteller=0x04B8, produkt=0x0142, modell="Aaa Fremd")
        lide = geraet(produkt=0x1912, modell="Zzz LiDE 400")
        gefunden = self._suche(fremd, lide)
        self.assertEqual([s.name for s in gefunden],
                         ["Zzz LiDE 400", "Aaa Fremd"])

    def test_geraete_ohne_tasten_stehen_hinten(self):
        stumm = geraet(hersteller=0x04B8, produkt=0x1, modell="Aaa stumm",
                       mit_tasten=False)
        laut = geraet(hersteller=0x04B8, produkt=0x2, modell="Zzz mit Tasten")
        self.assertEqual([s.name for s in self._suche(stumm, laut)],
                         ["Zzz mit Tasten", "Aaa stumm"])

    def test_ohne_geraete_eine_leere_liste(self):
        self.assertEqual(self._suche(), [])


class TestScannerAuskunft(unittest.TestCase):
    """Was die Oberfläche über ein gefundenes Gerät sagen kann."""

    def _scanner(self, **felder):
        from scansuite.tasten import profile
        g = geraet(**felder)
        return Scanner(geraet=g,
                       profil=profile.profil_fuer(g.produkt_id,
                                                  g.hersteller_id))

    def test_ein_bekanntes_geraet_ist_sicher_erkannt(self):
        self.assertTrue(self._scanner(produkt=0x1912).sicher_erkannt)

    def test_ein_fremdes_nicht(self):
        """Der Unterschied gehört in die Oberfläche — wer beides
        gleich darstellt, lässt den Anwender raten."""
        self.assertFalse(
            self._scanner(hersteller=0x04B8, produkt=0x9999).sicher_erkannt)

    def test_ohne_interrupt_endpunkt_keine_tasten(self):
        """Scannen ginge, die Tasten blieben stumm. Das soll die
        Oberfläche sagen können, statt den Anwender auf einen
        Tastendruck warten zu lassen, der nie ankommt."""
        self.assertFalse(self._scanner(mit_tasten=False).meldet_tasten)

    def test_mit_endpunkt_schon(self):
        self.assertTrue(self._scanner().meldet_tasten)


if __name__ == "__main__":
    unittest.main()


class TestKlassennamen(unittest.TestCase):
    """Wie die Klassen in der Übersicht heißen."""

    def test_jede_ausgeschlossene_klasse_hat_einen_namen(self):
        from scansuite.tasten.geraete import KLASSENNAMEN
        for nummer, name in KEIN_SCANNER.items():
            with self.subTest(klasse=nummer):
                self.assertEqual(KLASSENNAMEN.get(nummer), name)

    def test_die_scannerklassen_haben_auch_namen(self):
        """**Gerade die.** Ohne sie stand in der Geräteübersicht
        »Klasse 7, Klasse 255« ausgerechnet bei dem Gerät, um das es
        geht — am 03.12.2026 bei Stephans LiDE 400 gesehen."""
        from scansuite.tasten.geraete import KLASSENNAMEN
        self.assertEqual(KLASSENNAMEN.get(7), "Drucker")
        self.assertEqual(KLASSENNAMEN.get(255), "herstellereigen")
        self.assertEqual(KLASSENNAMEN.get(6), "Bildgerät")


class TestGeraeteUebersicht(unittest.TestCase):
    """`scansuite --geraete` — das Werkzeug für den Fall, dass ein
    Scanner nicht gefunden wird.

    **Es darf nicht an derselben Hürde scheitern** wie die Suche:
    Deshalb läuft es vor ihr und kommt ohne gefundenes Gerät aus.
    """

    def _ausgabe(self, *geraete):
        import io
        from contextlib import redirect_stdout
        from scansuite import __main__ as modul

        class Kontext:
            def geraete(self, hersteller_id=None):
                return list(geraete)

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        puffer = io.StringIO()
        # **SANE nicht wirklich fragen.** Die Abfrage dauert vier
        # Sekunden; bei fünf Tests waren das zwanzig, und der ganze
        # Lauf wuchs von fünf auf fünfundzwanzig Sekunden. Geprüft
        # wird hier die USB-Seite — die SANE-Seite hat eigene Tests.
        with mock.patch("scansuite.tasten.usb.UsbKontext",
                        return_value=Kontext()), \
             mock.patch("scansuite.scannen.sane.gefundene_geraete",
                        return_value=[]), redirect_stdout(puffer):
            rueckgabe = modul.geraete_zeigen()
        return rueckgabe, puffer.getvalue()

    def test_ein_scanner_wird_als_kandidat_gezeigt(self):
        rueckgabe, text = self._ausgabe(
            geraet(klassen=(7, 255), modell="LiDE 400"))
        self.assertEqual(rueckgabe, 0)
        self.assertIn("LiDE 400", text)
        self.assertIn("Kandidat", text)
        self.assertIn("1 Kandidat", text)

    def test_der_grund_steht_bei_jedem_geraet(self):
        _r, text = self._ausgabe(geraet(klassen=(3,), modell="Maus"))
        self.assertIn("kein Scanner (Eingabegerät)", text)

    def test_die_klassen_stehen_im_klartext(self):
        _r, text = self._ausgabe(geraet(klassen=(7, 255)))
        self.assertIn("Drucker", text)
        self.assertIn("herstellereigen", text)
        self.assertNotIn("Klasse 255", text)

    def test_ein_geraet_ohne_tasten_wird_benannt(self):
        """Scannen ginge, die Tasten blieben stumm."""
        _r, text = self._ausgabe(
            geraet(klassen=(255,), mit_tasten=False, modell="Stumm"))
        self.assertIn("keine Tasten", text)

    def test_ohne_kandidaten_steht_da_was_zu_tun_ist(self):
        _r, text = self._ausgabe(geraet(klassen=(9,)))
        self.assertIn("0 Kandidat", text)
        self.assertIn("eingeschaltet", text)

    def test_das_modul_laedt(self):
        """**Der Importfehler vom 03.12.2026.** `dict(KEIN_SCANNER,
        **{0: ...})` wirft »keywords must be strings« — und zwar
        beim Laden, also für jeden Aufruf des Programms."""
        import importlib
        from scansuite.tasten import geraete
        importlib.reload(geraete)
        self.assertTrue(geraete.KLASSENNAMEN)
