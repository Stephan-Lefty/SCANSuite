"""Prüft die Verweise zwischen den Dokumenten.

**Ein toter Verweis in einer Navigationsleiste ist schlimmer als
keine Leiste.** Sie steht auf jeder Seite, also fällt ein Fehler
überall auf — und wer darauf klickt, landet bei GitHubs
404-Seite statt bei der Anleitung.

Geprüft werden nur Verweise auf Dateien im Repo; Internetadressen
hängen von der Leitung ab und gehören nicht in einen Test.
"""

import re
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent

#: Die Dateien, die eine Navigationsleiste tragen sollen.
MIT_LEISTE = (
    "README.md", "README.en.md", "CHANGELOG.md", "TODO.md",
    "DATENSCHUTZ.md", "docs/README.md", "paketierung/README.md",
    "forschung/messprotokoll.md", "scansuite/geraeteprofile/README.md",
)

#: Markdown-Verweise, ohne Bilder (die fangen mit ! an).
VERWEIS = re.compile(r"(?<!\!)\[([^\]]+)\]\(([^)]+)\)")


def _markdown():
    for pfad in sorted(WURZEL.rglob("*.md")):
        if any(teil in (".git", "build", "node_modules")
               for teil in pfad.parts):
            continue
        yield pfad


class TestVerweise(unittest.TestCase):

    def test_kein_verweis_zeigt_ins_leere(self):
        for datei in _markdown():
            text = datei.read_text(encoding="utf-8")
            for name, ziel in VERWEIS.findall(text):
                if ziel.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                ziel = ziel.split("#", 1)[0]
                if not ziel:
                    continue
                with self.subTest(datei=str(datei.relative_to(WURZEL)),
                                  verweis=name):
                    self.assertTrue(
                        (datei.parent / ziel).exists(),
                        "»%s« zeigt auf %s — das gibt es nicht" % (name, ziel))

    def test_jede_hauptseite_hat_eine_leiste(self):
        """Sie steht in Zeile 1, wie in MailBurg."""
        for name in MIT_LEISTE:
            datei = WURZEL / name
            with self.subTest(datei=name):
                self.assertTrue(datei.is_file(), "%s fehlt" % name)
                erste = datei.read_text(encoding="utf-8").splitlines()[0]
                self.assertGreaterEqual(
                    len(VERWEIS.findall(erste)), 4,
                    "Zeile 1 von %s trägt keine Navigationsleiste" % name)

    def test_die_leiste_verweist_nicht_auf_sich_selbst_ins_leere(self):
        """Eine Leiste mit einem Verweis auf eine fehlende Datei
        schleppt den Fehler durch jede Seite."""
        for name in MIT_LEISTE:
            datei = WURZEL / name
            erste = datei.read_text(encoding="utf-8").splitlines()[0]
            for beschriftung, ziel in VERWEIS.findall(erste):
                with self.subTest(datei=name, verweis=beschriftung):
                    self.assertTrue((datei.parent / ziel).exists())


class TestDatenschutz(unittest.TestCase):
    """Was dort steht, muss stimmen — es ist eine Zusage."""

    def setUp(self):
        self.text = (WURZEL / "DATENSCHUTZ.md").read_text(encoding="utf-8")

    def test_nennt_den_schluesselbund(self):
        self.assertIn("Schlüsselbund", self.text)

    def test_sagt_dass_die_einstellungsdatei_klartext_ist(self):
        self.assertIn("Klartext", self.text)

    def test_sagt_dass_die_texterkennung_lokal_laeuft(self):
        """Die häufigste Sorge bei Texterkennung: Geht mein Dokument
        zu einem Dienst? Nein."""
        self.assertIn("lokal", self.text)

    def test_nennt_was_beim_beisteuern_hinausgeht(self):
        for stichwort in ("Seriennummer", "Tastennamen", "Erlaubnisliste"):
            self.assertIn(stichwort, self.text)
