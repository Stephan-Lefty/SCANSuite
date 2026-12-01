"""Wächter über die Paketdaten.

Diese Tests prüfen keinen Rechenweg, sondern Zusagen, die an mehreren
Stellen stehen und auseinanderlaufen können. In MailBurg ist genau das
teuer geworden: Eine Korrektur lag in der Datei, die nichts mehr tut,
vier Tests prüften sie, und beim Anwender kam nichts an.
"""

import re
import unittest
from pathlib import Path

import scansuite

WURZEL = Path(__file__).resolve().parent.parent


def _lies(name):
    pfad = WURZEL / name
    return pfad.read_text(encoding="utf-8") if pfad.is_file() else ""


class TestFassung(unittest.TestCase):
    """Die Fassungsnummer steht an mehreren Orten und muss überall
    dieselbe sein."""

    def test_changelog_nennt_dieselbe_fassung(self):
        erste = _lies("debian/changelog").splitlines()[0]
        treffer = re.match(r"scansuite \(([^)]+)\)", erste)
        self.assertIsNotNone(treffer, "debian/changelog fängt falsch an")
        self.assertEqual(treffer.group(1), scansuite.__version__)

    def test_appstream_nennt_dieselbe_fassung(self):
        xml = _lies("scansuite/paketdaten/"
                    "org.scansuite.SCANSuite.metainfo.xml")
        self.assertIn('version="%s"' % scansuite.__version__, xml)

    def test_changelog_md_nennt_dieselbe_fassung(self):
        self.assertIn("[%s]" % scansuite.__version__, _lies("CHANGELOG.md"))

    def test_pyproject_liest_die_fassung_aus_dem_paket(self):
        """Sonst gäbe es zwei Zahlen, die auseinanderlaufen."""
        toml = _lies("pyproject.toml")
        self.assertIn('dynamic = ["version"]', toml)
        self.assertIn('attr = "scansuite.__version__"', toml)


class TestDebianpaket(unittest.TestCase):

    def setUp(self):
        self.control = _lies("debian/control")

    def test_qt_steht_unter_depends(self):
        """**Die Lehre aus MailBurg.** Grafische Paketinstaller ziehen
        Recommends nicht mit; wer SCANSuite vorfindet, bekäme sonst ein
        Programm ohne Fenster."""
        depends = self.control.split("Depends:", 1)[1].split("Recommends:")[0]
        self.assertIn("python3-pyside6.qtwidgets", depends)

    def test_was_zum_zweck_gehoert_steht_unter_depends(self):
        depends = self.control.split("Depends:", 1)[1].split("Recommends:")[0]
        for paket in ("libusb-1.0-0", "libsane1", "python3-pil"):
            with self.subTest(paket=paket):
                self.assertIn(paket, depends)

    def test_texterkennung_steht_nur_unter_recommends(self):
        """Sie ist ausdrücklich freiwillig — alles andere arbeitet ohne
        sie unverändert weiter."""
        depends = self.control.split("Depends:", 1)[1].split("Recommends:")[0]
        self.assertNotIn("ocrmypdf", depends)
        self.assertIn("ocrmypdf", self.control.split("Recommends:", 1)[1])

    def test_nichts_steht_zugleich_unter_depends_und_recommends(self):
        """Ein Wächter gegen halbe Korrekturen: Was erforderlich ist,
        darf nicht daneben noch empfohlen werden."""
        def pakete(abschnitt, bis):
            if abschnitt not in self.control:
                return set()
            teil = self.control.split(abschnitt, 1)[1]
            for ende in bis:
                teil = teil.split(ende)[0]
            return {z.strip().strip(",")
                    for z in teil.splitlines()
                    if z.strip() and not z.strip().startswith("#")}

        erforderlich = pakete("Depends:", ("Recommends:", "Description:"))
        empfohlen = pakete("Recommends:", ("Suggests:", "Description:"))
        self.assertEqual(erforderlich & empfohlen, set())

    def test_rules_legt_die_appstream_datei_richtig_ab(self):
        """In MailBurg lag sie im Paket, aber an der falschen Stelle —
        und das Programm erschien in keiner Software-Verwaltung."""
        self.assertIn("usr/share/metainfo/", _lies("debian/rules"))

    def test_rules_legt_das_startmenue_an(self):
        self.assertIn("usr/share/applications/", _lies("debian/rules"))

    def test_rules_legt_die_symbole_an(self):
        self.assertIn("usr/share/icons/hicolor/", _lies("debian/rules"))


class TestAppStream(unittest.TestCase):

    def setUp(self):
        self.xml = _lies("scansuite/paketdaten/"
                         "org.scansuite.SCANSuite.metainfo.xml")

    def test_pkgname_ist_da(self):
        """Ohne ihn weiß GNOME Software nicht, welches Paket zur
        Anwendung gehört — und zeigt sie gar nicht erst."""
        self.assertIn("<pkgname>scansuite</pkgname>", self.xml)

    def test_zeigt_auf_die_desktop_datei(self):
        self.assertIn("org.scansuite.SCANSuite.desktop", self.xml)

    def test_nennt_eine_homepage(self):
        self.assertIn('<url type="homepage">', self.xml)


class TestDesktopdatei(unittest.TestCase):

    def setUp(self):
        self.text = _lies("scansuite/paketdaten/"
                          "org.scansuite.SCANSuite.desktop")

    def test_nur_eine_hauptkategorie(self):
        """Zwei Hauptkategorien lassen das Programm zweimal im
        Startmenü erscheinen."""
        zeile = [z for z in self.text.splitlines()
                 if z.startswith("Categories=")][0]
        kategorien = set(zeile.split("=", 1)[1].strip(";").split(";"))
        haupt = {"AudioVideo", "Audio", "Video", "Development", "Education",
                 "Game", "Graphics", "Network", "Office", "Science",
                 "Settings", "System", "Utility"}
        self.assertEqual(len(kategorien & haupt), 1,
                         "genau eine Hauptkategorie erwartet, gefunden: %s"
                         % (kategorien & haupt))

    def test_startet_die_oberflaeche(self):
        self.assertIn("Exec=scansuite-fenster", self.text)

    def test_kein_terminal(self):
        self.assertIn("Terminal=false", self.text)


if __name__ == "__main__":
    unittest.main()
