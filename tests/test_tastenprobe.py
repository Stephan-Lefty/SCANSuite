"""Prüft das eigenständige Diagnoseskript `werkzeuge/tastenprobe.py`.

**Warum das Skript die Prüfung doppelt enthält.** Es soll laufen,
ohne dass SCANSuite installiert ist: Anwender sollen messen können,
während im README steht, dass sie mit der Installation warten sollen.
Deshalb bringt es seine eigene SANE-Anbindung mit und importiert
nichts aus `scansuite`.

**Der Preis dafür ist der Grund für diese Datei.** Zwei
Implementierungen derselben Entscheidung driften auseinander. Driften
sie hier, dann messen die Anwender etwas anderes, als SCANSuite später
tut — und eine Rückmeldung »funktioniert« oder »funktioniert nicht«
wäre wertlos. Die Tests unten vergleichen beide Fassungen Fahne für
Fahne.
"""

import importlib.util
import pathlib
import unittest

from scansuite import tastensensor
from scansuite.scannen import sane

SKRIPT = (pathlib.Path(__file__).resolve().parent.parent
          / "werkzeuge" / "tastenprobe.py")


def _lade_skript():
    spec = importlib.util.spec_from_file_location("tastenprobe", SKRIPT)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class _Option:
    def __init__(self, name, typ, cap, titel=""):
        self.name = name
        self.typ = typ
        self.faehigkeiten = cap
        self.titel = titel


class TestDasSkriptLaedt(unittest.TestCase):

    def test_es_ist_da_und_ausfuehrbar(self):
        self.assertTrue(SKRIPT.exists())
        self.assertTrue(SKRIPT.stat().st_mode & 0o111,
                        "Das Skript soll sich direkt starten lassen")

    def test_es_laedt_ohne_scansuite(self):
        """**Die eigentliche Zusage an die Anwender.** Wenn hier ein
        Import aus `scansuite` hineingerät, scheitert das Skript bei
        allen, die nichts installiert haben."""
        quelle = SKRIPT.read_text()
        self.assertNotIn("from scansuite", quelle)
        self.assertNotIn("import scansuite", quelle)

    def test_es_scannt_nicht(self):
        """Ein Diagnoseskript, das ein Blatt einzieht, überrascht den
        Anwender — und bei einem Flachbettscanner mit Lampe fährt der
        Wagen los."""
        quelle = SKRIPT.read_text()
        self.assertNotIn("sane_start", quelle)
        self.assertNotIn("sane_read", quelle)

    def test_es_veraendert_keine_einstellung(self):
        """Nur lesen. Wer sein Gerät für eine Messung hergibt, soll es
        unverändert zurückbekommen."""
        quelle = SKRIPT.read_text()
        self.assertNotIn("AKTION_SETZEN", quelle)
        self.assertNotIn(", 1,", quelle.replace("AKTION_LESEN", ""))


class TestDieselbeEntscheidung(unittest.TestCase):
    """**Der Kern dieser Datei: Skript und Modul müssen gleich urteilen.**"""

    @classmethod
    def setUpClass(cls):
        cls.skript = _lade_skript()

    def _beide(self, name, typ, cap):
        hier = self.skript.ist_taste(name, typ, cap)
        dort = tastensensor.ist_taste(_Option(name, typ, cap))
        return hier, dort

    def test_die_fahnenwerte_stimmen_ueberein(self):
        """Ein vertauschtes Bit wäre der teuerste Fehler hier: Die
        Messung liefe durch und sagte das Falsche."""
        self.assertEqual(self.skript.CAP_HARD_SELECT, sane.CAP_HARD_SELECT)
        self.assertEqual(self.skript.CAP_SOFT_DETECT, sane.CAP_SOFT_DETECT)
        self.assertEqual(self.skript.CAP_SOFT_SELECT, sane.CAP_SOFT_SELECT)
        self.assertEqual(self.skript.CAP_INACTIVE, sane.CAP_INACTIVE)
        self.assertEqual(self.skript.TYP_BOOL, sane.TYP_BOOL)
        self.assertEqual(self.skript.TYP_INT, sane.TYP_INT)

    def test_die_ausschlussliste_ist_dieselbe(self):
        self.assertEqual(set(self.skript.KEINE_TASTEN),
                         set(tastensensor.KEINE_TASTEN))

    def test_die_vier_tasten_der_lide_35(self):
        """Fahnen aus der echten Ausgabe eines Forum-Anwenders
        (05.12.2026): `--scan[=(yes|no)] [no] [hardware]`."""
        cap = sane.CAP_HARD_SELECT | sane.CAP_SOFT_DETECT
        for name in ("scan", "file", "email", "copy"):
            with self.subTest(name=name):
                hier, dort = self._beide(name, sane.TYP_BOOL, cap)
                self.assertTrue(hier)
                self.assertEqual(hier, dort)

    def test_pixma_in_beiden_fassungen_nein(self):
        """cap 68 am eigenen Gerät gemessen: advanced | soft-detect,
        ohne die Hardware-Fahne."""
        hier, dort = self._beide("button-1", sane.TYP_INT, 68)
        self.assertFalse(hier)
        self.assertEqual(hier, dort)

    def test_alle_fahnenkombinationen_geben_dasselbe(self):
        """**Erschöpfend statt stichprobenhaft.** Sechs Fahnen, zwei
        Typen, vier Namen — und keine einzige Kombination, in der die
        beiden Fassungen verschieden urteilen dürfen."""
        namen = ("scan", "copy", "page-loaded", "need-calibration")
        typen = (sane.TYP_BOOL, sane.TYP_INT, sane.TYP_STRING,
                 sane.TYP_KNOPF, sane.TYP_GRUPPE)
        for name in namen:
            for typ in typen:
                for cap in range(64):
                    hier, dort = self._beide(name, typ, cap)
                    if hier != dort:
                        self.fail(
                            "Skript und Modul urteilen verschieden über "
                            "name=%r typ=%d cap=%d: Skript sagt %s, "
                            "Modul sagt %s" % (name, typ, cap, hier, dort))

    def test_ein_leerer_name_ist_keine_taste(self):
        """`sane_get_option_descriptor` liefert für Gruppen einen
        leeren Namen."""
        cap = sane.CAP_HARD_SELECT | sane.CAP_SOFT_DETECT
        self.assertFalse(self.skript.ist_taste("", sane.TYP_BOOL, cap))


class TestWasDerAnwenderLiest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.quelle = SKRIPT.read_text()

    def test_es_sagt_warum_scanimage_nicht_reicht(self):
        """**Sonst fragt zu Recht jemand, wozu das Skript gut ist.**
        `scanimage -A` öffnet und schließt das Gerät je Aufruf; ein
        Treiber, der den Tastenstand beim Öffnen zurücksetzt, zeigt
        damit nie einen Unterschied."""
        self.assertIn("scanimage -A", self.quelle)
        self.assertIn("zurück", self.quelle)

    def test_bei_null_treffern_steht_die_zweite_moeglichkeit_da(self):
        """**Nicht gedrückt zu haben ist die häufigere Erklärung als
        ein Treiberfehler.** Wer das nicht liest, meldet »geht nicht«,
        und die Messung ist verbrannt."""
        self.assertIn("keine Taste gedrückt", self.quelle)

    def test_es_nennt_die_pakete_bei_fehlender_bibliothek(self):
        """Drei Distributionen, drei Paketnamen — und der Anwender
        sitzt vor einem Skript, das nicht startet."""
        for paket in ("libsane1", "sane-backends-libs", "Arch"):
            with self.subTest(paket=paket):
                self.assertIn(paket, self.quelle)

    def test_es_erklaert_ein_belegtes_geraet(self):
        """Am 05.12.2026 selbst hineingelaufen: SCANSuite lief im
        Hintergrund und hielt den Scanner. Status 3 allein hätte
        niemandem geholfen."""
        self.assertIn("anderes Scanprogramm", self.quelle)


if __name__ == "__main__":
    unittest.main()
