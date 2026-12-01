"""Prüft das Nachrüsten — ohne etwas zu installieren.

Geprüft wird, was gesagt und was aufgerufen *würde*. Ein Test, der
wirklich Pakete installiert, hätte in einer CI nichts verloren.
"""

import unittest
from unittest import mock

from scansuite import nachruesten


class TestPaketverwaltung(unittest.TestCase):

    def _mit(self, vorhandene):
        return lambda name: "/usr/bin/" + name if name in vorhandene else None

    def test_apt_wird_erkannt(self):
        with mock.patch("shutil.which", self._mit({"apt-get"})):
            self.assertEqual(nachruesten.paketverwaltung(), "apt")

    def test_pacman_wird_erkannt(self):
        with mock.patch("shutil.which", self._mit({"pacman"})):
            self.assertEqual(nachruesten.paketverwaltung(), "pacman")

    def test_ohne_bekannte_verwaltung_kommt_nichts(self):
        with mock.patch("shutil.which", self._mit(set())):
            self.assertIsNone(nachruesten.paketverwaltung())

    def test_nicht_linux_hat_keine(self):
        with mock.patch("sys.platform", "darwin"):
            self.assertIsNone(nachruesten.paketverwaltung())


class TestBefehl(unittest.TestCase):

    def test_apt(self):
        self.assertEqual(
            nachruesten.befehl([nachruesten.OCRMYPDF], "apt"),
            ["sudo", "apt-get", "install", "-y", "ocrmypdf"])

    def test_pacman_nimmt_needed(self):
        """Sonst baut pacman vorhandene Pakete neu."""
        self.assertIn(
            "--needed",
            nachruesten.befehl([nachruesten.OCRMYPDF], "pacman"))

    def test_beide_bausteine_in_einem_aufruf(self):
        befehl = nachruesten.befehl(
            [nachruesten.OCRMYPDF, nachruesten.SPRACHDATEN], "apt")
        self.assertIn("ocrmypdf", befehl)
        self.assertIn("tesseract-ocr-deu", befehl)

    def test_jede_verwaltung_kennt_jeden_baustein(self):
        for verwaltung in ("apt", "pacman", "dnf", "zypper"):
            for baustein in nachruesten.ALLE:
                with self.subTest(verwaltung=verwaltung,
                                  baustein=baustein.kennung):
                    self.assertIn(verwaltung, baustein.pakete)
                    self.assertTrue(baustein.pakete[verwaltung])

    def test_unbekannte_verwaltung_gibt_keinen_befehl(self):
        self.assertEqual(
            nachruesten.befehl([nachruesten.OCRMYPDF], "guixsd"), [])

    def test_ohne_bausteine_kein_befehl(self):
        self.assertEqual(nachruesten.befehl([], "apt"), [])

    def test_keine_doppelten_pakete(self):
        doppelt = [nachruesten.OCRMYPDF, nachruesten.OCRMYPDF]
        self.assertEqual(nachruesten.paketnamen(doppelt, "apt"), ["ocrmypdf"])


class TestAbtippen(unittest.TestCase):
    """Die Komma-Falle aus MailBurg: Ein Satzzeichen hinter dem Befehl
    wird mitkopiert, und dann gibt es das Paket nicht."""

    def test_kein_satzzeichen_am_ende(self):
        for verwaltung in ("apt", "pacman", "dnf", "zypper"):
            zeile = nachruesten.zum_abtippen(nachruesten.ALLE, verwaltung)
            with self.subTest(verwaltung=verwaltung):
                self.assertTrue(zeile)
                self.assertFalse(zeile.rstrip().endswith((",", ".", ";")))

    def test_eine_einzige_zeile(self):
        zeile = nachruesten.zum_abtippen(nachruesten.ALLE, "apt")
        self.assertNotIn("\n", zeile)


class TestWarumNicht(unittest.TestCase):

    def test_im_flatpak_gibt_es_keinen_knopf(self):
        with mock.patch("scansuite.nachruesten._im_flatpak",
                        return_value=True):
            grund = nachruesten.warum_nicht()
        self.assertIn("Flatpak", grund)

    def test_ohne_paketverwaltung_steht_der_grund_da(self):
        with mock.patch("scansuite.nachruesten.paketverwaltung",
                        return_value=None), \
             mock.patch("scansuite.nachruesten._im_flatpak",
                        return_value=False), \
             mock.patch("sys.platform", "linux"):
            grund = nachruesten.warum_nicht()
        self.assertIn("Paketverwaltung", grund)

    def test_der_grund_ist_ein_satz_keine_nummer(self):
        """Er landet unverändert im Fenster."""
        with mock.patch("sys.platform", "darwin"):
            grund = nachruesten.warum_nicht()
        self.assertGreater(len(grund), 20)
        self.assertTrue(grund[0].isupper())


class TestTerminal(unittest.TestCase):

    def test_findet_das_erste_vorhandene(self):
        with mock.patch("shutil.which",
                        lambda n: "/usr/bin/konsole" if n == "konsole"
                        else None):
            self.assertEqual(nachruesten.terminal(),
                             ("/usr/bin/konsole", "-e"))

    def test_ohne_terminal_kommt_nichts(self):
        with mock.patch("shutil.which", return_value=None):
            self.assertIsNone(nachruesten.terminal())

    def test_geometrieschalter_kommt_aus_der_hilfe(self):
        """Geraten wäre teuer: Ein Terminal, das sein erstes Argument
        nicht versteht, startet gar nicht."""
        fertig = mock.Mock(stdout=b"--qwindowgeometry <geometry>",
                           stderr=b"")
        with mock.patch("subprocess.run", return_value=fertig):
            self.assertEqual(
                nachruesten.geometrieschalter("/usr/bin/konsole"),
                "--qwindowgeometry")

    def test_ohne_passenden_schalter_kommt_nichts(self):
        fertig = mock.Mock(stdout=b"nichts dergleichen", stderr=b"")
        with mock.patch("subprocess.run", return_value=fertig):
            self.assertIsNone(
                nachruesten.geometrieschalter("/usr/bin/foot"))

    def test_terminal_ohne_hilfe_bricht_nicht_ab(self):
        with mock.patch("subprocess.run", side_effect=OSError("weg")):
            self.assertIsNone(
                nachruesten.geometrieschalter("/usr/bin/kaputt"))


class TestTerminalaufruf(unittest.TestCase):
    """Was aufgerufen *würde* — nichts wird gestartet."""

    def _starte(self, ueber="systempaket", **mocks):
        gemerkt = {}

        def merke(aufruf, *rest, **kwargs):
            gemerkt["aufruf"] = aufruf
            return mock.Mock()

        bausteine = [nachruesten.OCRMYPDF]
        plan = ((bausteine, [], []) if ueber == "systempaket"
                else ([], bausteine, []))

        with mock.patch("subprocess.Popen", merke), \
             mock.patch("scansuite.nachruesten.terminal",
                        return_value=("/usr/bin/konsole", "-e")), \
             mock.patch("scansuite.nachruesten.paketverwaltung",
                        return_value="apt"), \
             mock.patch("scansuite.nachruesten.plan", return_value=plan), \
             mock.patch("scansuite.nachruesten.geometrieschalter",
                        return_value=mocks.get("schalter")):
            nachruesten.im_terminal(
                bausteine, "/tmp/marke", position=mocks.get("position"))
        return gemerkt.get("aufruf", [])

    def test_der_befehl_steckt_im_aufruf(self):
        aufruf = self._starte()
        self.assertIn("sudo apt-get install -y ocrmypdf", " ".join(aufruf))

    def test_die_fertigmarke_wird_gesetzt(self):
        self.assertIn("touch", " ".join(self._starte()))

    def test_ohne_schalter_keine_position(self):
        aufruf = self._starte(position=(100, 50), schalter=None)
        self.assertNotIn("+100+50", " ".join(aufruf))

    def test_mit_schalter_nur_die_lage(self):
        """Keine Größe: In »80x24+0+0« zählen die ersten Zahlen bei
        gnome-terminal Zeichen, bei Qt Bildpunkte."""
        aufruf = self._starte(position=(100, 50),
                              schalter="--qwindowgeometry")
        self.assertIn("+100+50", aufruf)
        self.assertNotIn("80x24+100+50", " ".join(aufruf))

    def test_pfad_mit_leerzeichen_wird_geschuetzt(self):
        self.assertEqual(nachruesten._geschuetzt("/tmp/mit raum/marke"),
                         "'/tmp/mit raum/marke'")

    def test_hochkomma_im_pfad_wird_geschuetzt(self):
        self.assertIn("'\\''",
                      nachruesten._geschuetzt("/tmp/Stephan's/marke"))


class TestBeschaffungsweg(unittest.TestCase):
    """Am 01.12.2026 im Betrieb: `sudo pacman -S ocrmypdf` endete mit
    »Ziel nicht gefunden«. Das Paket gibt es in Arch nicht."""

    def test_unbekanntes_paket_geht_ueber_pip(self):
        with mock.patch("scansuite.nachruesten.paket_bekannt",
                        return_value=False), \
             mock.patch("scansuite.nachruesten.paketverwaltung",
                        return_value="pacman"):
            system, pip, nichts = nachruesten.plan([nachruesten.OCRMYPDF])
        self.assertEqual(system, [])
        self.assertEqual(pip, [nachruesten.OCRMYPDF])
        self.assertEqual(nichts, [])

    def test_bekanntes_paket_kommt_von_der_paketverwaltung(self):
        with mock.patch("scansuite.nachruesten.paket_bekannt",
                        return_value=True), \
             mock.patch("scansuite.nachruesten.paketverwaltung",
                        return_value="pacman"):
            system, pip, nichts = nachruesten.plan([nachruesten.OCRMYPDF])
        self.assertEqual(system, [nachruesten.OCRMYPDF])
        self.assertEqual(pip, [])

    def test_ohne_pypi_und_ohne_paket_bleibt_nichts(self):
        """Die Sprachdaten gibt es nur als Systempaket."""
        with mock.patch("scansuite.nachruesten.paket_bekannt",
                        return_value=False), \
             mock.patch("scansuite.nachruesten.paketverwaltung",
                        return_value="pacman"):
            system, pip, nichts = nachruesten.plan([nachruesten.SPRACHDATEN])
        self.assertEqual(nichts, [nachruesten.SPRACHDATEN])

    def test_pip_befehl_braucht_kein_sudo(self):
        befehl = nachruesten.pip_befehl([nachruesten.OCRMYPDF])
        self.assertNotIn("sudo", befehl)
        self.assertIn("ocrmypdf", befehl)
        self.assertIn("install", befehl)

    def test_pip_befehl_nimmt_die_eigene_umgebung(self):
        """Nicht irgendein python3 im Suchpfad."""
        import sys
        self.assertEqual(
            nachruesten.pip_befehl([nachruesten.OCRMYPDF])[0],
            sys.executable)

    def test_ohne_pypi_kein_pip_befehl(self):
        self.assertEqual(
            nachruesten.pip_befehl([nachruesten.SPRACHDATEN]), [])

    def test_der_plan_wird_in_worten_erklaert(self):
        zeilen = nachruesten.erklaere_plan(
            [nachruesten.SPRACHDATEN], [nachruesten.OCRMYPDF], [])
        self.assertEqual(len(zeilen), 2)
        self.assertIn("Verwalterpasswort", zeilen[0])
        self.assertIn("ohne Verwalterrechte", zeilen[1])


class TestErgebnis(unittest.TestCase):

    def test_nachgesehen_statt_geglaubt(self):
        """apt meldet auch Erfolg, wenn es nichts zu tun fand."""
        with mock.patch("scansuite.nachruesten.fehlendes",
                        return_value=[nachruesten.OCRMYPDF]):
            geschafft, text = nachruesten.ergebnis([nachruesten.OCRMYPDF])
        self.assertFalse(geschafft)
        self.assertIn("Texterkennung", text)

    def test_erledigt_wenn_nichts_mehr_fehlt(self):
        with mock.patch("scansuite.nachruesten.fehlendes", return_value=[]):
            geschafft, _ = nachruesten.ergebnis([nachruesten.OCRMYPDF])
        self.assertTrue(geschafft)


if __name__ == "__main__":
    unittest.main()
