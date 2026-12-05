"""Prüft die Tastenseite der geführten Einrichtung.

**Hier sitzt der Anwender und drückt.** Oder eben nicht — und bis zum
05.12.2026 erfuhr er nie, warum. Die Seite bot das Anlernen jedem
Gerät an; wer einen Scanner hatte, der seine Tasten nicht am
USB-Endpunkt meldet, drückte in eine Oberfläche, die nichts empfangen
konnte. Drei von vier Anwendern ging es so.

Jetzt gibt es vier Fälle, und jeder bekommt eine eigene Darstellung.
Geprüft wird, dass der richtige greift — und dass die Einrichtung in
**keinem** Fall stehen bleibt.

Die zweite Lücke, die diese Datei schließt: Der Assistent war von
keinem Test angefasst. Wie beim Dienst hat Grün darüber nichts
gesagt.
"""

import logging
import unittest
from unittest import mock

try:
    from PySide6.QtWidgets import QApplication

    from scansuite import betriebsart
    from scansuite.einstellungen import Einstellungen
    from scansuite.scannen import sane
    from scansuite.tasten.profile import Profil, Taste
    from scansuite.ui import assistent as modul
    QT_DA = True
except ImportError:                      # pragma: no cover
    QT_DA = False


class _Lauschstelle:
    schnittstelle = 0
    endpunkt = 0x89
    paketgroesse = 32


class _UsbGeraet:
    def __init__(self, mit_lauschstelle=True):
        self.hersteller_id = 0x04A9
        self.produkt_id = 0x1912
        self.seriennummer = None
        self.bus = 1
        self.adresse = 3
        self.modell = "Prüfgerät"
        self.lauschstelle = _Lauschstelle() if mit_lauschstelle else None


class _Scanner:
    name = "Prüfgerät"

    def __init__(self, mit_lauschstelle=True, tasten=(), bestaetigt=True):
        self.geraet = _UsbGeraet(mit_lauschstelle)
        self.profil = Profil(kennung="pruef", bezeichnung="Prüfprofil",
                             art="einfach", tasten=tuple(tasten),
                             bestaetigt=bestaetigt)


def _sensoroption(name):
    """Eine Taste mit den Fahnen einer CanoScan LiDE 35."""
    class O:
        pass
    o = O()
    o.name = name
    o.typ = sane.TYP_BOOL
    o.faehigkeiten = sane.CAP_HARD_SELECT | sane.CAP_SOFT_DETECT
    o.titel = "%s button" % name.capitalize()
    return o


class _OffenesGeraet:
    def __init__(self, optionen=None):
        self._optionen = optionen or {}

    def optionen(self):
        return self._optionen

    def lies(self, name):
        return False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _Sitzung:
    def __init__(self, offen=None, scheitert=False):
        self._offen = offen
        self._scheitert = scheitert

    def geraete(self):
        return [{"name": "pixma:04A91912"}]

    def oeffne(self, name):
        if self._scheitert:
            raise sane.SaneFehler("Device busy")
        return self._offen if self._offen is not None else _OffenesGeraet()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class Basis(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _seite(self, scanner, sitzung):
        """Eine Tastenseite, deren Seite schon aufgebaut ist."""
        assistent = modul.Einrichtungsassistent(einstellungen=Einstellungen())
        self.addCleanup(assistent.deleteLater)
        assistent.scanner = scanner
        seite = assistent.page(assistent.seite_tasten)
        with mock.patch.object(sane, "SaneSitzung", lambda: sitzung):
            seite.initializePage()
        return assistent, seite


class TestSensortasten(Basis):
    """**Der Fall der CanoScan LiDE 35** — belegt am 05.12.2026."""

    def _lide35(self):
        optionen = {n: _sensoroption(n)
                    for n in ("scan", "file", "email", "copy")}
        return self._seite(_Scanner(mit_lauschstelle=False),
                           _Sitzung(_OffenesGeraet(optionen)))

    def test_die_betriebsart_wird_erkannt(self):
        assistent, _ = self._lide35()
        self.assertEqual(assistent.betriebsart, betriebsart.SENSORTASTEN)

    def test_die_vier_tasten_stehen_in_der_liste(self):
        _, seite = self._lide35()
        eintraege = [seite.liste.item(i).text()
                     for i in range(seite.liste.count())]
        self.assertEqual(len(eintraege), 4)
        for erwartet in ("Scan button", "File button", "Email button",
                         "Copy button"):
            self.assertTrue(any(erwartet in e for e in eintraege),
                            "%r fehlt in %r" % (erwartet, eintraege))

    def test_es_wird_nichts_angelernt(self):
        """**Hier gibt es nichts zu lernen.** Der Treiber nennt jede
        Taste mit Namen; den Anwender drücken zu lassen wäre
        Beschäftigung ohne Zweck.

        Geprüft mit `isHidden()`, nicht mit `isVisible()`: Letzteres
        ist bei einer Seite, die nie angezeigt wurde, **immer**
        falsch — die Prüfung wäre trivial erfüllt und bewiese nichts.
        Aufgefallen am 05.12.2026, als der Gegentest für das Anlernen
        aus genau diesem Grund rot wurde.
        """
        _, seite = self._lide35()
        self.assertTrue(seite.lernknopf.isHidden())
        self.assertTrue(seite.namensfeld.isHidden())

    def test_die_einschraenkung_steht_da(self):
        """Auf diesem Weg bleibt der Scanner belegt. Wer das nicht
        weiß, sucht den Fehler bei seinem anderen Scanprogramm."""
        _, seite = self._lide35()
        self.assertIn("belegt", seite.text.text())
        self.assertIn("Leiste", seite.text.text())

    def test_es_geht_weiter(self):
        _, seite = self._lide35()
        self.assertTrue(seite.isComplete())

    def test_die_tasten_landen_beim_assistenten(self):
        """Damit die Zuordnungsseite sie findet."""
        assistent, _ = self._lide35()
        self.assertEqual([t.code for t in assistent.tasten()],
                         ["scan", "copy", "email", "file"])

    def test_die_reihenfolge_ist_festgelegt(self):
        """**Nicht die des Treibers.** Sonst hinge die Nummerierung
        davon ab, wie SANE seine Optionen aufzählt, und eine neue
        Treiberfassung könnte sie stillschweigend vertauschen."""
        assistent, _ = self._lide35()
        self.assertEqual(assistent.tasten()[0].code, "scan")


class TestOhneTasten(Basis):
    """**Der Fall, der bisher gefehlt hat.**

    Drei Anwender standen vor dem Anlernen und drückten Tasten, die
    nicht ankommen konnten. Keiner von ihnen kam deshalb zu Ablage,
    Cloud, Auflösung und Testscan — also nicht an die Teile, die bei
    ihnen sehr wohl funktionieren.
    """

    def _ohne(self):
        return self._seite(_Scanner(mit_lauschstelle=False),
                           _Sitzung(_OffenesGeraet({})))

    def test_die_betriebsart_wird_erkannt(self):
        assistent, _ = self._ohne()
        self.assertEqual(assistent.betriebsart, betriebsart.OHNE_TASTEN)

    def test_die_einrichtung_bleibt_nicht_stehen(self):
        """**Das Wichtigste an diesem Fall.** `isComplete` hing allein
        an `profil.tasten`; ohne Tasten war der »Weiter«-Knopf tot."""
        _, seite = self._ohne()
        self.assertTrue(seite.isComplete())

    def test_die_zuordnung_wird_uebersprungen(self):
        """Sonst stünde dort eine leere Seite mit der Überschrift
        »Was die Tasten tun sollen«."""
        assistent, seite = self._ohne()
        self.assertEqual(seite.nextId(), assistent.seite_ablage)

    def test_es_steht_da_dass_es_nicht_am_nutzer_liegt(self):
        _, seite = self._ohne()
        self.assertIn("nicht an Ihrer", seite.text.text())

    def test_und_was_trotzdem_geht(self):
        """**Ein Hinweis auf ein Problem ohne Ausweg ist eine Klage.**
        Hier stehen die Dinge, die bei diesem Anwender funktionieren."""
        text = seite = self._ohne()[1].text.text()
        self.assertIn("Scannen können Sie trotzdem", text)
        for teil in ("PDF", "Texterkennung", "Cloud"):
            self.assertIn(teil, text)

    def test_kein_anlernknopf(self):
        _, seite = self._ohne()
        self.assertTrue(seite.lernknopf.isHidden())


class TestUsbWege(Basis):
    """Die beiden Fälle, die es vorher schon gab — unverändert."""

    def test_bekanntes_profil_zeigt_seine_tasten(self):
        tasten = (Taste(code=0x02, name="PDF"),
                  Taste(code=0x04, name="COPY"))
        assistent, seite = self._seite(
            _Scanner(tasten=tasten), _Sitzung(_OffenesGeraet({})))
        self.assertEqual(assistent.betriebsart,
                         betriebsart.EINZELNE_TASTEN)
        self.assertEqual(seite.liste.count(), 2)
        self.assertIn("0x02", seite.liste.item(0).text())

    def test_unbekanntes_geraet_bietet_anlernen(self):
        """**Der Gegentest, der die anderen erst gültig macht.** Wäre
        der Lernknopf in jedem Fall versteckt, würden die Prüfungen
        oben trotzdem grün — dieser hier fällt dann um.
        """
        _, seite = self._seite(_Scanner(bestaetigt=False),
                               _Sitzung(_OffenesGeraet({})))
        self.assertFalse(seite.lernknopf.isHidden())

    def test_ein_belegtes_geraet_bleibt_beim_alten_verhalten(self):
        """**Ein »Device busy« darf die Einrichtung nicht umleiten.**
        Antwortet SANE nicht — etwa weil der Dienst läuft —, gilt der
        Weg, den SCANSuite ohne SANE kennt."""
        tasten = (Taste(code=0x02, name="PDF"),)
        assistent, seite = self._seite(_Scanner(tasten=tasten),
                                       _Sitzung(scheitert=True))
        self.assertEqual(assistent.betriebsart,
                         betriebsart.EINZELNE_TASTEN)
        self.assertEqual(seite.liste.count(), 1)


class TestNichtMessbar(Basis):
    """**»Konnte nicht nachsehen« ist nicht »kann es nicht«.**

    Beim Durchspielen am 05.12.2026 aufgefallen: Ließ sich ein Gerät
    nicht zuordnen, behauptete die Seite »Ihr Scanner gibt seine
    Tasten nicht her« — eine Aussage über Hardware, die niemand
    gefragt hatte. Dasselbe passiert, wenn SCANSuite im Hintergrund
    läuft und das Gerät hält, also im häufigsten Fall überhaupt.
    """

    def _nicht_messbar(self, mit_lauschstelle=False):
        return self._seite(_Scanner(mit_lauschstelle=mit_lauschstelle),
                           _Sitzung(scheitert=True))

    def test_es_wird_als_ungemessen_vermerkt(self):
        assistent, _ = self._nicht_messbar()
        self.assertFalse(assistent.betriebsart_gemessen)

    def test_der_text_behauptet_nichts_ueber_das_geraet(self):
        _, seite = self._nicht_messbar()
        text = seite.text.text()
        self.assertIn("konnte Ihren Scanner nicht fragen", text)
        self.assertIn("keine Aussage über Ihren Scanner", text)
        self.assertNotIn("gibt seine Tasten nicht her", text)

    def test_der_haeufigste_grund_steht_dabei(self):
        """SCANSuite läuft selbst und hält das Gerät."""
        _, seite = self._nicht_messbar()
        self.assertIn("SCANSuite selbst", seite.text.text())

    def test_anlernen_bleibt_angeboten(self):
        """Vielleicht meldet das Gerät seine Tasten ja über USB — das
        weiß hier niemand, also darf es versucht werden."""
        _, seite = self._nicht_messbar()
        self.assertFalse(seite.lernknopf.isHidden())

    def test_niemand_sitzt_fest(self):
        """**Der Mangel, den das Durchspielen aufdeckte.** Ein Gerät
        ohne Endpunkt und ohne Messung hatte nichts anzulernen und
        kein »Weiter« — der Anwender kam nie zu Ablage, Cloud und
        Testscan."""
        _, seite = self._nicht_messbar(mit_lauschstelle=False)
        self.assertTrue(seite.isComplete())

    def test_mit_endpunkt_wird_das_anlernen_abgewartet(self):
        """Hier **hilft** Warten: Es gibt eine Aufgabe, die der
        Anwender lösen kann."""
        _, seite = self._nicht_messbar(mit_lauschstelle=True)
        self.assertFalse(seite.isComplete())


class TestZuordnungMitSensortasten(Basis):
    """Dass die Belegung auch mit Namen statt Zahlen funktioniert."""

    def test_die_zuordnung_zeigt_die_sensortasten(self):
        optionen = {n: _sensoroption(n) for n in ("scan", "copy")}
        assistent, _ = self._seite(_Scanner(mit_lauschstelle=False),
                                   _Sitzung(_OffenesGeraet(optionen)))
        zuordnung = assistent.page(assistent.seite_zuordnung)
        zuordnung.initializePage()
        self.assertEqual(sorted(zuordnung.felder), ["copy", "scan"])

    def test_die_belegung_wird_gespeichert(self):
        """**Der Durchstich bis in die Einstellungsdatei.** Dort heißt
        der Schlüssel »copy« und nicht »0x05«."""
        optionen = {n: _sensoroption(n) for n in ("scan", "copy")}
        assistent, _ = self._seite(_Scanner(mit_lauschstelle=False),
                                   _Sitzung(_OffenesGeraet(optionen)))
        zuordnung = assistent.page(assistent.seite_zuordnung)
        zuordnung.initializePage()
        zuordnung.validatePage()
        self.assertIn("copy", assistent.einstellungen.tastenbelegung)


if __name__ == "__main__":
    unittest.main()
