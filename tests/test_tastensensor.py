"""Prüft Weg D: Tasten als SANE-Sensoroptionen.

**Die Attrappe ist an einer echten Ausgabe gebaut.** Am 05.12.2026 hat
ein Anwender aus dem Forum die vollständige Optionsliste seiner
CanoScan LiDE 35 geschickt (Treiber `genesys`, LMDE/Debian):

      Sensors:
        --scan[=(yes|no)] [no] [hardware]
            Scan button
        --file[=(yes|no)] [no] [hardware]
            File button
        --email[=(yes|no)] [no] [hardware]
            Email button
        --copy[=(yes|no)] [no] [hardware]
            Copy button

`[hardware]` ist `SANE_CAP_HARD_SELECT`. Vier Tasten, Typ bool, lesbar
— genau das, worauf dieses Modul prüft. Die Fahnen in den Attrappen
unten sind daraus abgeleitet und nicht erdacht.

Zum Vergleich dieselbe Gruppe bei `pixma` am eigenen Gerät: Dort steht
`[read-only]` statt `[hardware]`, die Fahne fehlt also. Beide Fälle
stehen in den Tests, weil der Unterschied der ganze Grund für dieses
Modul ist.
"""

import logging
import unittest

from scansuite import tastensensor as modul
from scansuite.scannen import sane


def _option(name, typ=sane.TYP_BOOL, cap=None, titel=""):
    """Eine Option mit genau den Fahnen, die gemessen wurden."""
    if cap is None:
        cap = sane.CAP_HARD_SELECT | sane.CAP_SOFT_DETECT
    class O:
        pass
    o = O()
    o.name = name
    o.typ = typ
    o.faehigkeiten = cap
    o.titel = titel
    return o


#: Die vier Tasten der LiDE 35, mit den Titeln aus dem Treiber.
LIDE_35 = {
    "scan": _option("scan", titel="Scan button"),
    "file": _option("file", titel="File button"),
    "email": _option("email", titel="Email button"),
    "copy": _option("copy", titel="Copy button"),
}

#: Was bei `pixma` in derselben Gruppe steht — ohne die Fahne.
#: cap 68 = CAP_ADVANCED | CAP_SOFT_DETECT, am eigenen Gerät gemessen.
PIXMA = {
    "button-1": _option("button-1", typ=sane.TYP_INT, cap=68, titel="Button 1"),
    "button-2": _option("button-2", typ=sane.TYP_INT, cap=68, titel="Button 2"),
    "button-controlled": _option("button-controlled", cap=5),
}


class _Geraet:
    def __init__(self, optionen, werte=None, unlesbar=()):
        self._optionen = optionen
        self._werte = werte or {}
        self._unlesbar = set(unlesbar)

    def optionen(self):
        return self._optionen

    def lies(self, name):
        if name in self._unlesbar:
            raise RuntimeError("geht nicht")
        return self._werte.get(name, False)


class TestWasEineTasteIst(unittest.TestCase):

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_die_vier_tasten_der_lide_35(self):
        """Die Messung, für die dieses Modul gebaut wurde."""
        gefunden = modul.tasten(_Geraet(LIDE_35))
        self.assertEqual(sorted(gefunden), ["copy", "email", "file", "scan"])

    def test_pixma_hat_keine(self):
        """**Der Unterschied, um den es geht.** `pixma` führt ähnliche
        Optionen, aber ohne `CAP_HARD_SELECT` — und sie melden am
        echten Gerät konstant Null."""
        self.assertEqual(modul.tasten(_Geraet(PIXMA)), {})
        self.assertFalse(modul.kann_sensoren(_Geraet(PIXMA)))

    def test_der_papiersensor_ist_keine_taste(self):
        """**`page-loaded` würde bei jedem eingelegten Blatt
        auslösen.** Es meldet, dass Papier liegt, nicht dass jemand
        gedrückt hat — `genesys` führt es in derselben Gruppe."""
        geraet = _Geraet({**LIDE_35, "page-loaded": _option("page-loaded")})
        self.assertNotIn("page-loaded", modul.tasten(geraet))

    def test_kalibrierwunsch_ist_keine_taste(self):
        geraet = _Geraet({"need-calibration": _option("need-calibration")})
        self.assertEqual(modul.tasten(geraet), {})

    def test_eine_inaktive_taste_zaehlt_nicht(self):
        """**Vorhanden heißt nicht benutzbar.** Ein Treiber darf eine
        Option je nach Quelle oder Betriebsmodus abschalten.

        Dieser Fall fehlte im Modul und stand nur im Diagnoseskript.
        Gefunden hat ihn am 05.12.2026 der Test, der beide Fassungen
        über alle 64 Fahnenkombinationen vergleicht — `cap=38` wäre
        von Hand niemandem eingefallen.
        """
        o = _option("scan", cap=(sane.CAP_HARD_SELECT
                                 | sane.CAP_SOFT_DETECT
                                 | sane.CAP_INACTIVE))
        self.assertFalse(modul.ist_taste(o))
        self.assertEqual(o.faehigkeiten, 38, "der gefundene Fall")

    def test_ohne_lesbarkeit_keine_taste(self):
        """Eine Taste, deren Stand sich nicht abfragen lässt, nützt
        nichts — auch wenn die Hardware-Fahne sitzt."""
        o = _option("scan", cap=sane.CAP_HARD_SELECT)
        self.assertFalse(modul.ist_taste(o))

    def test_ein_softwareknopf_ist_keine_taste(self):
        """`TYP_KNOPF` ist das Gegenteil: Den drückt die Software.
        `genesys` führt davon drei in der Gruppe »Buttons« —
        clear-calibration, force-calibration,
        ignore-internal-offsets."""
        o = _option("clear-calibration", typ=sane.TYP_KNOPF)
        self.assertFalse(modul.ist_taste(o))

    def test_die_gruppe_buttons_ist_nicht_die_mit_den_tasten(self):
        """**Eine Falle in der Benennung.** Bei `genesys` heißt die
        Gruppe mit den echten Tasten »Sensors«; die Gruppe »Buttons«
        enthält Kalibrierbefehle für die Software. Wer nach dem Wort
        »Button« sucht, findet das Falsche."""
        geraet = _Geraet({
            "clear-calibration": _option("clear-calibration",
                                         typ=sane.TYP_KNOPF),
            "force-calibration": _option("force-calibration",
                                         typ=sane.TYP_KNOPF),
            **LIDE_35,
        })
        self.assertEqual(sorted(modul.tasten(geraet)),
                         ["copy", "email", "file", "scan"])

    def test_unlesbare_optionen_werfen_nicht(self):
        class Stur:
            def optionen(self):
                raise RuntimeError("nein")
        self.assertEqual(modul.tasten(Stur()), {})


class TestStandLesen(unittest.TestCase):

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_liest_alle_vier(self):
        geraet = _Geraet(LIDE_35, werte={"copy": True})
        self.assertEqual(modul.stand(geraet),
                         {"scan": False, "file": False,
                          "email": False, "copy": True})

    def test_eine_widerspenstige_taste_kostet_nicht_die_anderen(self):
        """Bei zehn Sensoren wäre es unverhältnismäßig, wegen eines
        auf alle zu verzichten."""
        geraet = _Geraet(LIDE_35, unlesbar=["email"])
        werte = modul.stand(geraet)
        self.assertNotIn("email", werte)
        self.assertEqual(len(werte), 3)


class TestWannGedrueckt(unittest.TestCase):
    """**Nicht »Wert ist wahr«, sondern »Wert hat sich geändert«.**"""

    def test_eine_taste_geht_an(self):
        self.assertEqual(
            modul.gedrueckt({"copy": False}, {"copy": True}), ["copy"])

    def test_gehalten_loest_nur_einmal_aus(self):
        """**Sonst scannt es endlos.** Wer die Taste hält — oder dessen
        Treiber den Stand bis zum Auslesen behält — bekäme bei jeder
        Abfrage einen Scan."""
        self.assertEqual(modul.gedrueckt({"copy": True}, {"copy": True}), [])

    def test_loslassen_ist_kein_druck(self):
        self.assertEqual(modul.gedrueckt({"copy": True}, {"copy": False}), [])

    def test_ein_zaehler_der_weiterspringt(self):
        """Manche Treiber zählen, statt eine Fahne zu setzen. Eine
        Prüfung auf »ist wahr« hätte bei 3 dauernd ausgelöst."""
        self.assertEqual(modul.gedrueckt({"scan": 3}, {"scan": 4}), ["scan"])

    def test_der_erste_durchgang_loest_nichts_aus(self):
        """**Wer SCANSuite startet, während eine Taste klemmt, bekäme
        sonst sofort einen Scan.** Beim ersten Lesen ist jeder Wert
        neu; das ist der Anfangszustand, kein Ereignis."""
        self.assertEqual(modul.gedrueckt({}, {"copy": True, "scan": False}),
                         [])

    def test_mehrere_gleichzeitig(self):
        los = modul.gedrueckt({"copy": False, "scan": False},
                              {"copy": True, "scan": True})
        self.assertEqual(sorted(los), ["copy", "scan"])


class TestBeschriftung(unittest.TestCase):

    def test_nimmt_den_titel_aus_dem_treiber(self):
        """»Copy button« ist für den Anwender brauchbarer als »copy«
        — und es ist übersetzt, wo das Backend übersetzt ist."""
        self.assertEqual(modul.beschriftung(LIDE_35["copy"]), "Copy button")

    def test_ohne_titel_den_namen(self):
        self.assertEqual(modul.beschriftung(_option("copy")), "copy")


class TestWasDasModulDokumentiert(unittest.TestCase):

    def test_die_korrigierte_behauptung_steht_da(self):
        """**Damit die falsche Notiz nicht zurückkommt.** Dieses
        Projekt hat eine Woche lang behauptet, SANE kenne für Tasten
        keinen Standard, und daraus einen Alleingang begründet."""
        self.assertIn("CAP_HARD_SELECT", modul.__doc__)
        self.assertIn("Namen", modul.__doc__)

    def test_der_preis_steht_da(self):
        """Das Gerät bleibt offen — ein anderes Scanprogramm kommt
        nicht daran. Wer das nicht weiß, sucht den Fehler woanders."""
        self.assertIn("offen", modul.__doc__)

    def test_die_messung_steht_da(self):
        """**Dieser Test stand vorher auf dem Kopf** und verlangte das
        Wort »unerprobt«. Seit dem 05.12.2026 ist der Weg an einer
        CanoScan LiDE 35 belegt — 25 Tastendrücke, vier Tasten
        einzeln. Wer die Datei öffnet, soll das sehen und nicht eine
        Warnung, die nicht mehr stimmt."""
        self.assertIn("25 Tastendrücke", modul.__doc__)
        self.assertIn("LiDE 35", modul.__doc__)

    def test_und_wer_gemessen_hat(self):
        """**Nicht ich.** Hier steht ein `pixma`-Gerät, das die Fahne
        nicht trägt; gemessen hat ein Fremder mit anderer Hardware.
        Das gehört dazu, weil es die Reichweite der Aussage bestimmt."""
        self.assertIn("Fremder", modul.__doc__)


if __name__ == "__main__":
    unittest.main()
