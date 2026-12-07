"""Prüft den Lauscher für Sensortasten — Weg D.

**Er arbeitet anders als der Lauscher am USB-Endpunkt.** Dort meldet
das Gerät von selbst; hier muss gefragt werden, wieder und wieder.
Zwischen zwei Fragen ist SCANSuite blind, und daraus folgt alles
Übrige: der Takt, die Rundenlänge, die Flankenerkennung.

Geprüft gegen Attrappen — es gibt hier kein `genesys`-Gerät, an dem
sich etwas messen ließe.
"""

import logging
import unittest

from scansuite import sensorlauscher as modul
from scansuite.scannen import sane


def _taste(name):
    """Eine Taste mit den Fahnen einer CanoScan LiDE 35."""
    class O:
        pass
    o = O()
    o.name = name
    o.typ = sane.TYP_BOOL
    o.faehigkeiten = sane.CAP_HARD_SELECT | sane.CAP_SOFT_DETECT
    o.titel = "%s button" % name.capitalize()
    return o


class _Geraet:
    """Gibt bei jedem vollständigen Durchgang den nächsten Stand aus."""

    def __init__(self, namen=("scan", "copy"), staende=()):
        self._optionen = {n: _taste(n) for n in namen}
        self._staende = list(staende)
        self._gelesen = 0

    def optionen(self):
        return self._optionen

    def lies(self, name):
        runde = self._gelesen // max(len(self._optionen), 1)
        self._gelesen += 1
        if not self._staende:
            return False
        return self._staende[min(runde, len(self._staende) - 1)].get(
            name, False)


class _Abbruch:
    def __init__(self, nach):
        self.nach = nach
        self.n = 0

    def is_set(self):
        self.n += 1
        return self.n > self.nach


class TestDerTaktIstEinstellbar(unittest.TestCase):
    """**Der Fehler, an dem der erste Testlauf hing.**

    `def __init__(self, takt_s=TAKT_S)` bindet den Wert beim
    *Definieren* der Klasse, nicht beim Aufruf. Die beiden Werte waren
    damit für immer festgeschrieben — zur Laufzeit unveränderbar und
    im Test nicht herunterzudrehen. Der Lauf lief in die
    20-Sekunden-Runde und hing.
    """

    def test_der_takt_laesst_sich_uebergeben(self):
        l = modul.Sensorlauscher(_Geraet(), takt_s=0.01, runde_s=0.05)
        self.assertEqual(l.takt_s, 0.01)
        self.assertEqual(l.runde_s, 0.05)

    def test_ohne_angabe_gelten_die_modulwerte(self):
        l = modul.Sensorlauscher(_Geraet())
        self.assertEqual(l.takt_s, modul.TAKT_S)
        self.assertEqual(l.runde_s, modul.RUNDE_S)

    def test_die_modulwerte_werden_beim_aufruf_gelesen(self):
        """**Sonst wirkt kein Patch und keine Einstellung.** Genau das
        war der Fehler: Wird der Wert beim Definieren gebunden, hilft
        auch ein späteres Überschreiben nichts."""
        alt = modul.TAKT_S
        try:
            modul.TAKT_S = 0.42
            self.assertEqual(modul.Sensorlauscher(_Geraet()).takt_s, 0.42)
        finally:
            modul.TAKT_S = alt

    def test_eine_null_bleibt_eine_null(self):
        """`takt_s or TAKT_S` wäre falsch gewesen — 0 ist ein
        gültiger Wert und kein »nicht angegeben«."""
        self.assertEqual(
            modul.Sensorlauscher(_Geraet(), takt_s=0).takt_s, 0)


class TestLauschen(unittest.TestCase):

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _lausche(self, staende, namen=("scan", "copy"), nach=50):
        gemeldet = []
        l = modul.Sensorlauscher(_Geraet(namen, staende),
                                 takt_s=0, runde_s=5.0)
        zahl = l.lausche(gemeldet.append, abbruch=_Abbruch(nach))
        return gemeldet, zahl

    def test_ein_druck_wird_gemeldet(self):
        gemeldet, zahl = self._lausche([
            {"scan": False, "copy": False},
            {"scan": False, "copy": True},
        ])
        self.assertEqual([e.code for e in gemeldet], ["copy"])
        self.assertEqual(zahl, 1)

    def test_der_anfangszustand_loest_nichts_aus(self):
        """**Wer SCANSuite startet, während eine Taste klemmt oder ihr
        Stand noch vom letzten Mal anliegt, bekäme sonst sofort einen
        Scan, den er nicht ausgelöst hat.**"""
        gemeldet, _ = self._lausche([
            {"copy": True}, {"copy": True},
        ], namen=("copy",))
        self.assertEqual(gemeldet, [])

    def test_gehalten_loest_nur_einmal_aus(self):
        gemeldet, _ = self._lausche([
            {"copy": False}, {"copy": True}, {"copy": True},
            {"copy": True},
        ], namen=("copy",))
        self.assertEqual(len(gemeldet), 1)

    def test_zweimal_druecken_zweimal_melden(self):
        gemeldet, _ = self._lausche([
            {"copy": False}, {"copy": True}, {"copy": False},
            {"copy": True},
        ], namen=("copy",))
        self.assertEqual(len(gemeldet), 2)

    def test_die_beschriftung_kommt_aus_dem_treiber(self):
        gemeldet, _ = self._lausche([
            {"copy": False}, {"copy": True},
        ], namen=("copy",))
        self.assertEqual(gemeldet[0].name, "Copy button")
        self.assertEqual(gemeldet[0].code, "copy")

    def test_ohne_tasten_wird_nicht_gelauscht(self):
        class Leer:
            def optionen(self):
                return {}

        l = modul.Sensorlauscher(Leer())
        self.assertEqual(l.lausche(lambda e: None), 0)

    def test_die_runde_endet_von_selbst(self):
        """**Damit das Gerät regelmäßig freikommt.** Solange gelauscht
        wird, ist die SANE-Verbindung offen und kein anderes
        Scanprogramm kommt an den Scanner."""
        l = modul.Sensorlauscher(_Geraet(staende=[{"copy": False}]),
                                 takt_s=0, runde_s=0.02)
        self.assertEqual(l.lausche(lambda e: None), 0)

    def test_ein_geraet_das_nichts_mehr_hergibt_beendet_die_runde(self):
        """Weiterzufragen hätte keinen Zweck — und würde das Protokoll
        zumüllen."""
        class Weg:
            def optionen(self):
                return {"copy": _taste("copy")}

            def lies(self, name):
                raise RuntimeError("Gerät weg")

        l = modul.Sensorlauscher(Weg(), takt_s=0, runde_s=5.0)
        self.assertEqual(l.lausche(lambda e: None,
                                   abbruch=_Abbruch(50)), 0)


class TestSensorereignis(unittest.TestCase):

    def test_es_traegt_dieselben_felder_wie_am_usb(self):
        """**Damit der Dienst nicht unterscheiden muss.** Nur ist
        `code` hier ein Name und keine Zahl."""
        e = modul.Sensorereignis("copy", "Copy button", True)
        self.assertEqual(e.code, "copy")
        self.assertEqual(e.name, "Copy button")
        self.assertEqual(e.wert, True)

    def test_gleichheit_geht_ueber_den_code(self):
        self.assertEqual(modul.Sensorereignis("copy", "A"),
                         modul.Sensorereignis("copy", "B"))
        self.assertNotEqual(modul.Sensorereignis("copy", "A"),
                            modul.Sensorereignis("scan", "A"))

    def test_es_laesst_sich_in_eine_menge_legen(self):
        menge = {modul.Sensorereignis("copy", "A"),
                 modul.Sensorereignis("copy", "B")}
        self.assertEqual(len(menge), 1)


class TestWasDasModulDokumentiert(unittest.TestCase):

    def test_dass_der_takt_zu_langsam_war_steht_da(self):
        """**Dieser Test stand zweimal auf dem Kopf.**

        Zuerst verlangte er das Wort »geraten«. Dann hielt er eine
        Bestätigung fest, die keine war: 25 erkannte Drücke, ohne dass
        jemand die Zahl der Versuche kannte. Am 06.12.2026 zählte der
        Anwender mit — 70 Versuche, 40 erkannt, 43 Prozent verloren.

        Was hier steht, muss den **Irrtum** festhalten und nicht nur
        den korrigierten Wert: Sonst zieht der Nächste dieselbe
        voreilige Schlussfolgerung aus der nächsten Teilmessung.
        """
        self.assertIn("70 Versuche, 40 erkannt", modul.__doc__)
        self.assertIn("getäuscht", modul.__doc__)

    def test_der_takt_ist_kleiner_als_ein_tastendruck(self):
        """**Der Grund, warum 0,3 s nicht reichten.** `genesys` setzt
        den Tastenstand beim Auslesen zurück; wer zwischen zwei
        Abfragen drückt und loslässt, hinterlässt keine Spur."""
        self.assertLessEqual(modul.TAKT_S, 0.15)

    def test_dass_zwischen_den_fragen_nichts_ankommt(self):
        self.assertIn("blind", modul.__doc__)


if __name__ == "__main__":
    unittest.main()
