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


class TestUdevregel(unittest.TestCase):
    """Die Regel liegt bei, wird aber nicht aktiv installiert.

    systemd regelt den Zugriff über 70-uaccess.rules von selbst,
    sobald SANE das Gerät erkennt — am 01.12.2026 nachgesehen. Eine
    Regel, die ungefragt Rechte vergibt, obwohl sie überflüssig ist,
    gehört nicht in ein Paket.
    """

    def setUp(self):
        self.regel = _lies("udev/70-scansuite.rules")

    def test_die_regel_liegt_bei(self):
        self.assertTrue(self.regel)

    def test_sie_sagt_dass_man_sie_meist_nicht_braucht(self):
        self.assertIn("BRAUCHEN DIE MEISTEN NICHT", self.regel)

    def test_sie_nennt_die_systemd_regel(self):
        self.assertIn("70-uaccess.rules", self.regel)

    def test_sie_wird_nicht_nach_lib_udev_installiert(self):
        for datei in ("debian/rules", "paketierung/arch/PKGBUILD"):
            with self.subTest(datei=datei):
                inhalt = _lies(datei)
                # Der PKGBUILD schreibt $pkgname statt scansuite.
                self.assertRegex(
                    inhalt, r"doc/(scansuite|\$pkgname)/70-scansuite\.rules")
                self.assertNotIn("udev/rules.d/70-scansuite", inhalt)

    def test_nur_geraete_die_wir_kennen(self):
        """Eine Liste, die vorsorglich jeden Scanner aufnimmt, vergibt
        Rechte für Geräte, die davon nichts haben."""
        import re
        from scansuite.tasten import profile

        bekannt = {"%04x" % p for pr in profile.ALLE_PROFILE
                   for p in pr.produkte}
        # In udev heißt es ATTRS{idProduct}=="1912" - die schließende
        # Klammer gehört ins Muster. Ohne das assertTrue darunter wäre
        # dieser Test bei einem falschen Muster grün geblieben: Eine
        # leere Menge ist in jeder Menge enthalten.
        in_regel = set(re.findall(r'idProduct\}=="([0-9a-f]{4})"',
                                  self.regel))
        self.assertTrue(in_regel, "Das Muster findet keine Geräte - "
                                  "dann prüft dieser Test nichts.")
        self.assertTrue(in_regel <= bekannt,
                        "unbekannte Geräte in der Regel: %s"
                        % (in_regel - bekannt))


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


class TestSystemddienst(unittest.TestCase):
    """SCANSuite soll nur laufen, wenn ein Scanner da ist."""

    def setUp(self):
        self.unit = _lies("systemd/scansuite.service")
        self.regel = _lies("udev/70-scansuite.rules")
        # **Eingelesen, nicht im Text gesucht.** Der erste Entwurf
        # suchte »[Install]« im Dateitext und fand es im Kommentar,
        # der erklärt, warum es keinen gibt. Ein Wächtertest, der auf
        # einen Wortlaut zeigt, hält den Wortlaut fest und nicht
        # seinen Sinn.
        import configparser
        # interpolation=None: systemd kennt %h für das
        # Benutzerverzeichnis, configparser hielte das für seine
        # eigene Platzhaltersyntax und bricht ab.
        self.cfg = configparser.ConfigParser(strict=False,
                                             interpolation=None)
        self.cfg.read_string(self.unit)

    def test_die_unit_liegt_bei(self):
        self.assertTrue(self.unit)

    def test_kein_install_abschnitt(self):
        """Mit [Install] ließe sie sich dauerhaft aktivieren — und
        liefe dann bei jeder Anmeldung, also genau das, was dieser
        Weg vermeiden soll."""
        self.assertNotIn("Install", self.cfg.sections())

    def test_startgrenzen_stehen_in_unit_nicht_in_service(self):
        """In [Service] werden sie stillschweigend übergangen, und das
        Limit gälte nie. `systemd-analyze verify` hat das gemeldet."""
        for schluessel in ("StartLimitBurst", "StartLimitIntervalSec"):
            with self.subTest(schluessel=schluessel):
                self.assertTrue(self.cfg.has_option("Unit", schluessel))
                self.assertFalse(
                    self.cfg.has_option("Service", schluessel),
                    "%s steht in [Service] und wirkt dort nicht"
                    % schluessel)

    def test_startet_ohne_fenster(self):
        """Der Dienst soll lauschen, nicht sich zeigen."""
        self.assertIn("--versteckt", self.cfg.get("Service", "ExecStart"))

    def test_die_udev_regel_startet_die_unit(self):
        self.assertIn('SYSTEMD_USER_WANTS}+="scansuite.service"',
                      self.regel)

    def test_sie_sagt_dass_ein_tastendruck_nicht_starten_kann(self):
        """Die naheliegende Erwartung, und sie ist falsch: Wer nicht
        läuft, hört auch nichts."""
        for text in (self.unit, self.regel):
            self.assertIn("Tastendruck", text)

    def test_install_sh_kennt_beide_wege(self):
        skript = _lies("install.sh")
        self.assertIn("--mit-autostart", skript)
        self.assertIn("--nur-mit-scanner", skript)


class TestStartmenueEintrag(unittest.TestCase):
    """**»Ich vermisse einen Starter«** — gemeldet am 12.12.2026.

    Der Eintrag war da. Nur stand in der Exec-Zeile der blanke Befehl
    `scansuite-fenster`, und der liegt bei dieser Installationsart in
    `~/.local/bin` — in vielen Arbeitsumgebungen **nicht im
    Suchpfad**: Die Sitzung startet, bevor `~/.profile` gelesen wird,
    oder das Verzeichnis existierte beim Anmelden noch nicht.

    Für die Distributionspakete ist der kurze Name richtig; dort
    liegt der Befehl in `/usr/bin`. Deshalb wird er nicht in der
    Vorlage geändert, sondern beim Ablegen ersetzt.
    """

    def _install(self):
        return _lies("install.sh")

    def test_der_startmenue_eintrag_bekommt_den_vollen_pfad(self):
        quelle = self._install()
        self.assertIn('sed "s|^Exec=scansuite-fenster$|Exec=$BIN/', quelle)

    def test_der_autostart_eintrag_auch(self):
        quelle = self._install()
        self.assertIn('sed "s|^Exec=scansuite-fenster|Exec=$BIN/', quelle)

    def test_die_vorlagen_bleiben_ohne_pfad(self):
        """**Für das Paket ist der kurze Name richtig.** Ein fester
        Pfad auf `~/.local/bin` stünde dort falsch."""
        for datei in ("org.scansuite.SCANSuite.desktop",
                      "scansuite-autostart.desktop"):
            with self.subTest(datei=datei):
                inhalt = _lies("scansuite/paketdaten/%s" % datei)
                self.assertIn("Exec=scansuite-fenster", inhalt)
                self.assertNotIn("/.local/bin", inhalt)
