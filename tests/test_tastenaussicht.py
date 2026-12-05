"""Prüft die Auskunft, ob die Tasten eines Geräts ankommen können.

**Die Frage, die SCANSuite bis zum 04.12.2026 nicht gestellt hat.** Es
bot das Anlernen jedem Gerät an, und wenn nichts kam, stand der
Anwender vor einem Fenster, das auf einen Tastendruck wartete, der nie
ankommt. Drei von vier Anwendern ist genau das passiert, und jeder
hielt zuerst sich oder seine Installation für die Ursache.
"""

import unittest

from scansuite import tastenaussicht as modul


class _Geraet:
    """So viel von einem USB-Gerät, wie die Zuordnung braucht."""

    def __init__(self, hersteller=0x04A9, produkt=0x1912, bus=1,
                 adresse=3):
        self.hersteller_id = hersteller
        self.produkt_id = produkt
        self.bus = bus
        self.adresse = adresse


class TestTreibernamen(unittest.TestCase):

    def test_aus_dem_sane_namen(self):
        for name, erwartet in (
                ("pixma:04A91912", "pixma"),
                ("pixma:04A91912_ABCDEF", "pixma"),
                ("genesys:libusb:001:003", "genesys"),
                ("epson2:libusb:002:004", "epson2"),
                ("v4l:/dev/video0", "v4l")):
            with self.subTest(name=name):
                self.assertEqual(modul.treiber_aus_sane_name(name),
                                 erwartet)

    def test_ohne_doppelpunkt_kein_treiber(self):
        self.assertIsNone(modul.treiber_aus_sane_name("irgendwas"))
        self.assertIsNone(modul.treiber_aus_sane_name(""))
        self.assertIsNone(modul.treiber_aus_sane_name(None))

    def test_die_stelle_am_bus(self):
        """**Für Treiber, die keine USB-Kennung in den Namen
        schreiben.** `pixma` tut es, `genesys` nicht — dort steht nur
        die Stelle am Bus."""
        self.assertEqual(
            modul.bus_und_adresse("genesys:libusb:001:003"), (1, 3))
        self.assertIsNone(modul.bus_und_adresse("pixma:04A91912"))


class TestUrteil(unittest.TestCase):

    def test_pixma_ist_belegt(self):
        """An der CanoScan LiDE 400 gemessen — und die Dokumentation
        des Backends nennt den Interrupt-Weg selbst."""
        urteil, _ = modul.aussicht("pixma")
        self.assertEqual(urteil, modul.BELEGT)

    def test_genesys_ist_belegt_ueber_sane(self):
        """**Dieser Test stand vorher auf dem Kopf.** Bis zum
        05.12.2026 galt `genesys` als »voraussichtlich nicht«, weil am
        Interrupt-Endpunkt nichts ankam. Dann hat ein Anwender seine
        CanoScan LiDE 35 über SANE-Optionen gemessen: 25 Tastendrücke
        in 60 Sekunden, alle vier Tasten einzeln.

        Für den Anwender ist das dasselbe Ergebnis wie bei `pixma` —
        seine Tasten funktionieren. Nur der Weg dorthin ist ein
        anderer.
        """
        urteil, grund = modul.aussicht("genesys")
        self.assertEqual(urteil, modul.BELEGT)
        self.assertIn("LiDE 35", grund)

    def test_epson_voraussichtlich_nicht(self):
        """Der letzte Treiber, für den eine Rückmeldung ohne Erfolg
        vorliegt: ein Epson 1240U, bei dem keine Taste gefunden
        wurde."""
        urteil, grund = modul.aussicht("epson")
        self.assertEqual(urteil, modul.VORAUSSICHTLICH_NICHT)
        self.assertIn("1240U", grund)

    def test_fremder_treiber_ist_unbekannt(self):
        """**»Unbekannt« ist eine ehrliche Auskunft.** »Geht nicht«
        wäre eine Behauptung über Geräte, die niemand geprüft hat —
        und genau solche Behauptungen haben diese Woche dreimal Zeit
        gekostet."""
        for treiber in ("plustek", "fujitsu", "hp5590", "snapscan"):
            with self.subTest(treiber=treiber):
                self.assertEqual(modul.aussicht(treiber)[0],
                                 modul.UNBEKANNT)

    def test_ohne_treiber_auch_unbekannt(self):
        """Nicht jedes Gerät, das SANE nicht kennt, ist tastenlos."""
        self.assertEqual(modul.aussicht(None)[0], modul.UNBEKANNT)

    def test_grossschreibung_ist_egal(self):
        self.assertEqual(modul.aussicht("PIXMA")[0], modul.BELEGT)

    def test_jeder_fall_hat_eine_begruendung(self):
        """Ein Urteil ohne Grund ist für den Anwender wertlos."""
        for treiber in ("pixma", "genesys", "plustek", None):
            with self.subTest(treiber=treiber):
                _, grund = modul.aussicht(treiber)
                self.assertGreater(len(grund), 20)


class TestZuordnung(unittest.TestCase):
    """Welcher Treiber bedient welches USB-Gerät?"""

    def test_ueber_die_usb_kennung(self):
        """Der sichere Weg: Die Kennung ist eindeutig."""
        sane = [{"name": "pixma:04A91912_ABCDEF"}]
        self.assertEqual(
            modul.treiber_fuer_geraet(_Geraet(), sane), "pixma")

    def test_ueber_bus_und_adresse(self):
        """**Der Weg für genesys.** Dort steht keine USB-Kennung im
        Namen; ohne diese Zuordnung ließe sich nicht sagen, welcher
        Treiber zu welchem Gerät gehört."""
        sane = [{"name": "genesys:libusb:001:003"}]
        geraet = _Geraet(hersteller=0x04A9, produkt=0x1909, bus=1,
                         adresse=3)
        self.assertEqual(
            modul.treiber_fuer_geraet(geraet, sane), "genesys")

    def test_ein_fremdes_geraet_wird_nicht_zugeordnet(self):
        sane = [{"name": "genesys:libusb:005:009"}]
        self.assertIsNone(modul.treiber_fuer_geraet(_Geraet(), sane))

    def test_ohne_sane_geraete(self):
        self.assertIsNone(modul.treiber_fuer_geraet(_Geraet(), []))
        self.assertIsNone(modul.treiber_fuer_geraet(_Geraet(), None))

    def test_der_ganze_name_ist_abfragbar(self):
        """**Zum Öffnen reicht der Treibername nicht.** Um zu messen,
        was ein Gerät hergibt, muss es geöffnet werden — und dafür
        braucht SANE den vollständigen Namen."""
        sane = [{"name": "pixma:04A91912_ABCDEF"}]
        self.assertEqual(modul.sane_name_fuer_geraet(_Geraet(), sane),
                         "pixma:04A91912_ABCDEF")

    def test_der_ganze_name_auch_ueber_bus_und_adresse(self):
        sane = [{"name": "genesys:libusb:001:003"}]
        geraet = _Geraet(hersteller=0x04A9, produkt=0x1909, bus=1,
                         adresse=3)
        self.assertEqual(modul.sane_name_fuer_geraet(geraet, sane),
                         "genesys:libusb:001:003")

    def test_ohne_treffer_kein_name(self):
        sane = [{"name": "genesys:libusb:005:009"}]
        self.assertIsNone(modul.sane_name_fuer_geraet(_Geraet(), sane))
        self.assertIsNone(modul.sane_name_fuer_geraet(_Geraet(), None))

    def test_beide_funktionen_treffen_dasselbe_geraet(self):
        """`treiber_fuer_geraet` baut auf `sane_name_fuer_geraet` auf.
        Träfen sie verschiedene Geräte, würde SCANSuite die
        Betriebsart des einen am anderen messen."""
        sane = [{"name": "genesys:libusb:001:003"},
                {"name": "pixma:04A91912_ABCDEF"}]
        anderes = _Geraet(hersteller=0x04A9, produkt=0x1909, bus=1,
                          adresse=3)
        for g in (_Geraet(), anderes):
            with self.subTest(geraet=g):
                name = modul.sane_name_fuer_geraet(g, sane)
                treiber = modul.treiber_fuer_geraet(g, sane)
                self.assertTrue(name.startswith(treiber + ":"))


class TestSatzFuerDieOberflaeche(unittest.TestCase):

    def test_bei_voraussichtlich_nicht_steht_da_dass_es_nicht_am_nutzer_liegt(self):
        """**Der wichtigste Satz.** Drei Anwender hielten zuerst sich
        oder ihre Installation für die Ursache."""
        text = modul.satz_fuer("epson")
        self.assertIn("nicht an Ihnen", text)
        self.assertIn("epson", text)

    def test_bei_genesys_steht_keine_warnung_mehr(self):
        """**Sonst steht dort eine Entschuldigung für etwas, das
        funktioniert.** Zwei Anwender mit genesys-Geräten haben zwei
        Tage geglaubt, ihre Scanner könnten es nicht."""
        text = modul.satz_fuer("genesys")
        self.assertNotIn("nicht an Ihnen", text)
        self.assertIn("belegt", text)

    def test_wo_sane_die_tasten_kennt_steht_das_dabei(self):
        """Wer weiß, dass sein Treiber die Tasten grundsätzlich kennt,
        wartet lieber auf eine neue Fassung, als sein Gerät für kaputt
        zu halten."""
        text = modul.satz_fuer("epson2")
        self.assertIn("SANE", text)

    def test_bei_unbekannt_wird_um_rueckmeldung_gebeten(self):
        text = modul.satz_fuer("plustek")
        self.assertIn("Rückmeldung", text)

    def test_bei_belegt_keine_warnung(self):
        text = modul.satz_fuer("pixma")
        self.assertNotIn("nicht an Ihnen", text)
        self.assertIn("belegt", text)


if __name__ == "__main__":
    unittest.main()
