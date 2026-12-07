"""Prüft den Dienst — die Schleife, die alles verbindet.

**Diese Datei fehlte, und das war die größte Lücke im Projekt.** Bis
zum 05.12.2026 fasste kein einziger der 758 Tests den `Dienst` an.
Ausgerechnet das Herz des Programms — die Schleife, die lauscht,
handelt und weiterlauscht — war ungeprüft. Grün hat darüber nichts
gesagt und konnte es nicht.

Geprüft werden die **Verzweigungen**, nicht das Scannen: Welcher
Lauscher wird gewählt? Was passiert, wenn ein Gerät keine Tasten
hergibt? Läuft die Schleife weiter oder hört sie auf?

Alles gegen Attrappen. Ein echtes Gerät hier anzusprechen hieße, den
Testlauf von Millisekunden auf Minuten zu bringen und ihn von
Hardware abhängig zu machen, die auf dem Bauserver nicht steckt.
"""

import logging
import unittest
from unittest import mock

from scansuite import betriebsart
from scansuite.dienst import Dienst
from scansuite.einstellungen import Einstellungen
from scansuite.scannen import sane


# ----------------------------------------------------------- Attrappen

class _Lauschstelle:
    schnittstelle = 0
    endpunkt = 0x89
    paketgroesse = 32


class _UsbGeraet:
    def __init__(self, mit_lauschstelle=True):
        self.hersteller_id = 0x04A9
        self.produkt_id = 0x1912
        self.seriennummer = None
        # Bus und Adresse braucht die Zuordnung zum SANE-Namen.
        self.bus = 1
        self.adresse = 3
        self.modell = ""
        self.lauschstelle = _Lauschstelle() if mit_lauschstelle else None


class _Profil:
    schnittstelle = 0
    tasten = ()
    bestaetigt = True


class _Scanner:
    name = "Prüfgerät"

    def __init__(self, mit_lauschstelle=True):
        self.geraet = _UsbGeraet(mit_lauschstelle)
        self.profil = _Profil()

    sane_modell = ""

    def mit_sane_modell(self, modell):
        """Wie beim echten `Scanner`: eine Kopie mit dem SANE-Namen.

        Die Attrappe ändert sich an Ort und Stelle statt zu kopieren —
        für den Test genügt das, und es hält ihn kurz.
        """
        if modell:
            self.sane_modell = modell.strip()
        return self


def _sensortaste(name):
    """Eine Taste mit den Fahnen, die an einer LiDE 35 gemessen wurden."""
    class O:
        pass
    o = O()
    o.name = name
    o.typ = sane.TYP_BOOL
    o.faehigkeiten = sane.CAP_HARD_SELECT | sane.CAP_SOFT_DETECT
    o.titel = "%s button" % name.capitalize()
    return o


class _OffenesGeraet:
    """Ein offenes SANE-Gerät, so viel wie der Dienst davon braucht."""

    def __init__(self, optionen=None, staende=None):
        self._optionen = optionen or {}
        self._staende = list(staende or [])
        self.gelesen = 0

    def optionen(self):
        return self._optionen

    def lies(self, name):
        # Jeder Durchgang liest alle Tasten; die Stände werden der
        # Reihe nach ausgegeben.
        runde = min(self.gelesen // max(len(self._optionen), 1),
                    max(len(self._staende) - 1, 0))
        self.gelesen += 1
        if not self._staende:
            return False
        return self._staende[runde].get(name, False)

    def setze(self, name, wert):
        return wert

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _Sitzung:
    def __init__(self, geraete=None, offen=None, oeffnen_scheitert=False):
        self._geraete = geraete if geraete is not None else [
            {"name": "pixma:04A91912"}]
        self._offen = offen
        self._oeffnen_scheitert = oeffnen_scheitert
        self.oeffnungen = 0

    def geraete(self):
        return self._geraete

    def oeffne(self, name):
        self.oeffnungen += 1
        if self._oeffnen_scheitert:
            raise sane.SaneFehler("Device busy")
        return self._offen if self._offen is not None else _OffenesGeraet()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _UsbKontext:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def oeffne(self, *_):
        raise AssertionError(
            "Über USB darf hier nicht gelauscht werden")


class _Abbruch:
    """Ein Abbruch, der auch dann greift, wenn nichts passiert.

    **Eine Zählerattrappe mit festen Antworten reicht hier nicht.**
    Erster Versuch war `side_effect=[False, True, …]` — doch
    `is_set()` wird von zwei Stellen gefragt: von der Schleife in
    `laufe()` und vom Lauscher selbst. Die Schleife verbrauchte das
    erste `False`, der Lauscher sah `True` und brach ab, noch bevor
    eine Taste gelesen wurde.

    Diese Fassung endet auf zwei Weisen: durch `set()` — so beendet
    der Dienst das Lauschen, wenn ein Ereignis da ist — oder nach
    einer Obergrenze an Abfragen, damit ein Test ohne Tastendruck
    nicht endlos läuft.
    """

    def __init__(self, hoechstens=400):
        self.abfragen = 0
        self.hoechstens = hoechstens
        self._gesetzt = False

    def set(self):
        self._gesetzt = True

    def is_set(self):
        self.abfragen += 1
        return self._gesetzt or self.abfragen > self.hoechstens


def _dienst(scanner=None, **kw):
    d = Dienst(scanner or _Scanner(), Einstellungen(), **kw)
    return d


# ------------------------------------------------------------- Die Tests

class TestBetriebsartBestimmen(unittest.TestCase):
    """**Gemessen, nicht aus einer Treiberliste abgeleitet.**"""

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_mit_endpunkt_wird_am_usb_gelauscht(self):
        d = _dienst()
        art = d._betriebsart_bestimmen(_Sitzung())
        self.assertEqual(art, betriebsart.EINZELNE_TASTEN)

    def test_ohne_endpunkt_aber_mit_sensortasten(self):
        """**Der Fall der CanoScan LiDE 35.** Vier Tasten über den
        Treiber, kein brauchbarer Interrupt-Endpunkt."""
        offen = _OffenesGeraet(
            {n: _sensortaste(n) for n in ("scan", "file", "email", "copy")})
        d = _dienst(_Scanner(mit_lauschstelle=False))
        art = d._betriebsart_bestimmen(_Sitzung(offen=offen))
        self.assertEqual(art, betriebsart.SENSORTASTEN)

    def test_ohne_alles_ohne_tasten(self):
        d = _dienst(_Scanner(mit_lauschstelle=False))
        art = d._betriebsart_bestimmen(_Sitzung(offen=_OffenesGeraet()))
        self.assertEqual(art, betriebsart.OHNE_TASTEN)

    def test_ein_belegtes_geraet_faellt_auf_den_usb_weg_zurueck(self):
        """**Ein »Device busy« darf den Dienst nicht lahmlegen.** Lässt
        sich das Gerät nicht öffnen, bleibt der Weg, den SCANSuite
        ohne SANE gehen kann."""
        d = _dienst()
        art = d._betriebsart_bestimmen(_Sitzung(oeffnen_scheitert=True))
        self.assertEqual(art, betriebsart.EINZELNE_TASTEN)

    def test_ohne_sane_geraet_ohne_tasten(self):
        d = _dienst(_Scanner(mit_lauschstelle=False))
        art = d._betriebsart_bestimmen(_Sitzung(geraete=[]))
        self.assertEqual(art, betriebsart.OHNE_TASTEN)

    def test_v4l_geraete_zaehlen_nicht(self):
        """Eine Webcam ist kein Scanner — und sie steht bei SANE oft
        an erster Stelle."""
        d = _dienst(_Scanner(mit_lauschstelle=False))
        art = d._betriebsart_bestimmen(
            _Sitzung(geraete=[{"name": "v4l:/dev/video0"}]))
        self.assertEqual(art, betriebsart.OHNE_TASTEN)


class TestOhneTastenWirdNichtGelauscht(unittest.TestCase):
    """**Der Fehler, der drei Anwender traf.**

    Bis zum 05.12.2026 lauschte der Dienst auch an einem Endpunkt,
    der nie etwas melden kann. Die drei saßen vor einem Programm, das
    auf Tastendrücke wartete, die es nicht geben konnte — und jeder
    hielt zuerst sich oder seine Installation für die Ursache.
    """

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _laufe_ohne_tasten(self):
        meldungen = []
        d = _dienst(_Scanner(mit_lauschstelle=False),
                    melde=lambda t, gut=True: meldungen.append((t, gut)))
        with mock.patch("scansuite.dienst.UsbKontext", _UsbKontext), \
             mock.patch.object(sane, "SaneSitzung",
                               lambda: _Sitzung(offen=_OffenesGeraet())):
            d.laufe()
        return d, meldungen

    def test_der_dienst_laeuft_nicht_ins_leere(self):
        """`_UsbKontext.oeffne` wirft — wird hier gelauscht, platzt
        der Test."""
        d, _ = self._laufe_ohne_tasten()
        self.assertEqual(d.betriebsart, betriebsart.OHNE_TASTEN)

    def test_es_wird_gesagt_warum(self):
        _, meldungen = self._laufe_ohne_tasten()
        self.assertTrue(meldungen, "Stillschweigen ist das Schlimmste")
        text, gut = meldungen[-1]
        self.assertFalse(gut)
        self.assertIn("nicht her", text)

    def test_und_dass_scannen_trotzdem_geht(self):
        """**Ein Hinweis auf ein Problem ohne Ausweg ist eine Klage.**
        Wer hier landet, soll lesen, was trotzdem funktioniert."""
        _, meldungen = self._laufe_ohne_tasten()
        self.assertIn("trotzdem", meldungen[-1][0])


class TestSensortastenImDienst(unittest.TestCase):

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _mit_druck(self, staende, takt=0.0):
        """Ein Dienstlauf, bei dem eine Sensortaste gedrückt wird."""
        tasten = {n: _sensortaste(n)
                  for n in ("scan", "file", "email", "copy")}
        offen = _OffenesGeraet(tasten, staende)
        gehandelt = []
        d = _dienst(_Scanner(mit_lauschstelle=False))
        abbruch = _Abbruch()

        def handle(ereignis):
            # So wie der echte Dienst: Nach dem Handeln ist Schluss,
            # sonst liefe die Schleife weiter.
            gehandelt.append(ereignis)
            abbruch.set()

        d._handle = handle

        with mock.patch("scansuite.dienst.UsbKontext", _UsbKontext), \
             mock.patch("scansuite.sensorlauscher.TAKT_S", takt), \
             mock.patch("scansuite.sensorlauscher.RUNDE_S", 0.2), \
             mock.patch.object(sane, "SaneSitzung",
                               lambda: _Sitzung(offen=offen)):
            d.laufe(abbruch=abbruch)
        return d, gehandelt

    def test_ein_druck_wird_gehandelt(self):
        """Der ganze Weg: Stand wechselt → Ereignis → `_handle`."""
        d, gehandelt = self._mit_druck([
            {"scan": False, "file": False, "email": False, "copy": False},
            {"scan": False, "file": False, "email": False, "copy": True},
        ])
        self.assertEqual(d.betriebsart, betriebsart.SENSORTASTEN)
        self.assertEqual([e.code for e in gehandelt], ["copy"])

    def test_die_beschriftung_kommt_aus_dem_treiber(self):
        """»Copy button« ist für den Anwender brauchbarer als »copy«."""
        _, gehandelt = self._mit_druck([
            {"copy": False}, {"copy": True},
        ])
        self.assertEqual(gehandelt[0].name, "Copy button")

    def test_ohne_druck_kein_ereignis(self):
        _, gehandelt = self._mit_druck([{"copy": False}, {"copy": False}])
        self.assertEqual(gehandelt, [])

    def test_der_anfangszustand_loest_nichts_aus(self):
        """**Wer SCANSuite startet, während eine Taste klemmt, bekäme
        sonst sofort einen Scan.** Der erste Stand wird gelesen und
        verworfen."""
        _, gehandelt = self._mit_druck([{"copy": True}, {"copy": True}])
        self.assertEqual(gehandelt, [])


class TestDerSaneNameIstNichtKonstant(unittest.TestCase):
    """**Am 05.12.2026 gemessen und zweimal reproduziert.**

    Bei freiem USB-Interface nennt `pixma` das Gerät
    `pixma:04A91912_<serie>`, bei belegtem `pixma:04A91912` — der
    Treiber kommt dann nicht an die Seriennummer. Wer den Namen
    speichert, sucht später ein Gerät, das so nicht mehr heißt.
    """

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_aus_der_geraeteliste_wenn_kein_name_gebildet_wurde(self):
        d = _dienst()
        d._sane_name = None
        name = d._sane_name_ermitteln(
            _Sitzung(geraete=[{"name": "genesys:libusb:007:004"}]))
        self.assertEqual(name, "genesys:libusb:007:004")

    def test_webcams_werden_uebersprungen(self):
        d = _dienst()
        d._sane_name = None
        name = d._sane_name_ermitteln(_Sitzung(geraete=[
            {"name": "v4l:/dev/video0"},
            {"name": "genesys:libusb:007:004"}]))
        self.assertEqual(name, "genesys:libusb:007:004")

    def test_ohne_geraet_kein_name(self):
        d = _dienst()
        d._sane_name = None
        self.assertIsNone(d._sane_name_ermitteln(_Sitzung(geraete=[])))


class TestWasDerDienstDokumentiert(unittest.TestCase):

    def test_beide_wege_stehen_im_kopf(self):
        """Wer die Datei öffnet, soll in zehn Zeilen wissen, dass es
        zwei Wege gibt und warum."""
        from scansuite import dienst
        self.assertIn("Interrupt", dienst.__doc__)
        self.assertIn("Sensoroption", dienst.__doc__)

    def test_der_leerlauf_ist_als_fehler_benannt(self):
        from scansuite import dienst
        self.assertIn("drei Anwender", dienst.__doc__)


if __name__ == "__main__":
    unittest.main()


class TestWieDieTasteImProtokollSteht(unittest.TestCase):
    """**`0x05`, nicht `5`.**

    Am 05.12.2026 beim Durchstich am echten Gerät gesehen: Nach dem
    Umbau auf zwei Tastenarten stand im Protokoll »Taste PDF (5)«. Der
    Platzhalter war von `%02x` auf `%s` geändert worden, damit auch
    Namen durchgehen — und verlor dabei die Schreibweise, in der
    dieselben Codes in den Treiberquellen und in `scanimage -A`
    stehen.

    Ein kleiner Verlust, aber einer, der beim Vergleichen kostet: Wer
    einen Tastencode im Protokoll gegen den Treiberquelltext hält,
    müsste umrechnen.
    """

    def test_ein_usb_code_steht_hexadezimal(self):
        from scansuite.tasten.dekoder import Tastenereignis
        e = Tastenereignis(code=5, name="PDF", knopf=1, bekannt=True)
        self.assertEqual(e.codetext, "0x05")

    def test_eine_sensortaste_steht_als_name(self):
        from scansuite.sensorlauscher import Sensorereignis
        self.assertEqual(
            Sensorereignis("copy", "Copy button").codetext, "copy")

    def test_beide_ereignisarten_haben_die_eigenschaft(self):
        """**Damit der Dienst nicht unterscheiden muss.** Täte er es,
        wäre die Fallunterscheidung an genau der Stelle, an der ein
        TypeError den Tastendruck verschluckt."""
        from scansuite.sensorlauscher import Sensorereignis
        from scansuite.tasten.dekoder import Tastenereignis
        for ereignis in (Tastenereignis(code=2, name="A", knopf=1,
                                        bekannt=True),
                         Sensorereignis("scan", "B")):
            with self.subTest(ereignis=ereignis):
                self.assertTrue(hasattr(ereignis, "codetext"))
                self.assertIsInstance(ereignis.codetext, str)

    def test_auch_eine_taste_im_profil_kann_beides(self):
        from scansuite.tasten.profile import Taste
        self.assertEqual(Taste(code=0x05, name="PDF").codetext, "0x05")
        self.assertEqual(Taste(code="copy", name="Copy").codetext, "copy")
        self.assertFalse(Taste(code=0x05, name="PDF").ueber_sane)
        self.assertTrue(Taste(code="copy", name="Copy").ueber_sane)
