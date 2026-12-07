"""Prüft, wie SCANSuite den Weg zu den Tasten eines Geräts wählt.

**Der Umbau vom einen Weg zur Auswahl.** Bis zum 05.12.2026 las
SCANSuite die Tasten auf genau eine Art — am USB-Interrupt-Endpunkt,
gemessen an einem einzigen Gerät. Drei von vier Anwendern standen
daraufhin vor einem Programm, das auf Tastendrücke wartete, die nie
ankommen.
"""

import unittest

from scansuite import betriebsart as modul


class _Lauschstelle:
    schnittstelle = 0
    endpunkt = 0x89
    paketgroesse = 32


class _Geraet:
    def __init__(self, mit_lauschstelle=True):
        self.lauschstelle = _Lauschstelle() if mit_lauschstelle else None


class _Option:
    """Eine setzbare Option — etwa die Warteoption.

    Fahnen aus der echten Messung am eigenen Gerät (05.12.2026):
    `button-controlled` trägt cap 5, also `CAP_SOFT_SELECT |
    CAP_SOFT_DETECT`. **Kein `CAP_HARD_SELECT`** — genau deshalb ist
    sie keine Sensortaste, und genau das soll geprüft werden.
    """

    setzbar = True
    inaktiv = False
    name = "button-controlled"
    typ = 0                     # TYP_BOOL
    faehigkeiten = 5


class _SaneGeraet:
    def __init__(self, optionen=None):
        self._optionen = optionen or {}

    def optionen(self):
        return self._optionen


def _sensortaste(name):
    """Eine Taste, wie `genesys` sie führt.

    Fahnen aus der echten Ausgabe einer CanoScan LiDE 35
    (05.12.2026): `--scan[=(yes|no)] [no] [hardware]`.
    """
    from scansuite.scannen import sane

    class O:
        pass
    o = O()
    o.name = name
    o.typ = sane.TYP_BOOL
    o.faehigkeiten = sane.CAP_HARD_SELECT | sane.CAP_SOFT_DETECT
    o.titel = "%s button" % name.capitalize()
    o.setzbar = False
    o.inaktiv = False
    return o


#: Die vier Tasten der LiDE 35.
LIDE_35 = {n: _sensortaste(n) for n in ("scan", "file", "email", "copy")}


class TestWasMoeglichIst(unittest.TestCase):

    def test_mit_endpunkt_und_warteoption_alle_drei(self):
        """Der Fall der CanoScan LiDE 400 — am Gerät geprüft."""
        wege = modul.moeglich(
            _Geraet(), _SaneGeraet({"button-controlled": _Option()}))
        self.assertEqual(wege, [modul.EINZELNE_TASTEN, modul.EINE_TASTE,
                                modul.OHNE_TASTEN])

    def test_der_fall_der_lide_35(self):
        """**Der Fall, für den Weg D gebaut wurde.** Kein brauchbarer
        Interrupt-Endpunkt, keine Warteoption — aber vier Tasten als
        Sensoroptionen. Fahnen aus der echten Ausgabe eines
        Forum-Anwenders vom 05.12.2026."""
        wege = modul.moeglich(_Geraet(mit_lauschstelle=False),
                              _SaneGeraet(LIDE_35))
        self.assertEqual(wege, [modul.SENSORTASTEN, modul.OHNE_TASTEN])

    def test_sensortasten_vor_der_warteoption(self):
        """**Beide halten das Gerät fest, aber nur einer
        unterscheidet die Tasten.** Wer vier Tasten hat, soll nicht
        auf eine Funktion verzichten."""
        wege = modul.moeglich(
            _Geraet(mit_lauschstelle=False),
            _SaneGeraet({**LIDE_35, "wait-for-button": _Option()}))
        self.assertEqual(wege, [modul.SENSORTASTEN, modul.EINE_TASTE,
                                modul.OHNE_TASTEN])

    def test_sensortasten_schlagen_den_usb_endpunkt(self):
        """**Dieser Test stand auf dem Kopf und hat den Fehler
        festgehalten.**

        Er verlangte, dass der USB-Weg vorn steht, begründet damit,
        dass er das Gerät zwischendurch freigibt. Der Vergleich war
        schief: `CAP_HARD_SELECT` ist ein **Beleg** — der Treiber
        sagt, dass der Mensch diese Taste auslöst. Ein
        Interrupt-Endpunkt ist bloß **vorhanden**, und bei
        `genesys`-Geräten ist er das, ohne je etwas zu melden.

        Ein Anwender mit einer CanoScan LiDE 35 lief am 06.12.2026
        hinein: vier Sensortasten gefunden, trotzdem
        `einzelne_tasten` gewählt. Der Assistent bot ihm das Anlernen
        an, das bei seinem Gerät nichts registrieren kann.
        """
        wege = modul.moeglich(_Geraet(), _SaneGeraet(LIDE_35))
        self.assertEqual(wege[0], modul.SENSORTASTEN)

    def test_ohne_sensortasten_bleibt_der_usb_weg_vorn(self):
        """Der Fall der CanoScan LiDE 400: `pixma` führt keine
        Sensoroptionen, also bleibt der Interrupt."""
        wege = modul.moeglich(_Geraet(), _SaneGeraet({}))
        self.assertEqual(wege[0], modul.EINZELNE_TASTEN)

    def test_nur_warteoption(self):
        """Der Fall, für den Weg C gebaut wurde: ein Gerät ohne
        brauchbaren Interrupt-Endpunkt, dessen Treiber aber warten
        kann."""
        wege = modul.moeglich(
            _Geraet(mit_lauschstelle=False),
            _SaneGeraet({"wait-for-button": _Option()}))
        self.assertEqual(wege, [modul.EINE_TASTE, modul.OHNE_TASTEN])

    def test_nur_endpunkt(self):
        wege = modul.moeglich(_Geraet(), _SaneGeraet({}))
        self.assertEqual(wege, [modul.EINZELNE_TASTEN, modul.OHNE_TASTEN])

    def test_gar_nichts_ist_auch_eine_betriebsart(self):
        """**Keine Fehlermeldung, sondern eine Betriebsart.** Wer
        seine Tasten nicht nutzen kann, soll trotzdem scannen — mit
        Auflösung, PDF, Texterkennung, Cloud und der Benennung aus
        dem Dokument."""
        wege = modul.moeglich(_Geraet(mit_lauschstelle=False),
                              _SaneGeraet({}))
        self.assertEqual(wege, [modul.OHNE_TASTEN])

    def test_ohne_sane_geraet_bleibt_der_usb_weg(self):
        """SANE antwortet nicht, während SCANSuite das Interface
        hält. Das darf die Auskunft nicht wertlos machen."""
        wege = modul.moeglich(_Geraet(), None)
        self.assertEqual(wege, [modul.EINZELNE_TASTEN, modul.OHNE_TASTEN])

    def test_ohne_alles(self):
        self.assertEqual(modul.moeglich(None, None), [modul.OHNE_TASTEN])

    def test_ohne_tasten_steht_immer_dabei(self):
        """Und immer zuletzt — es ist der Rückfall, nicht die Wahl."""
        for geraet in (_Geraet(), _Geraet(mit_lauschstelle=False), None):
            for sane in (_SaneGeraet({"button-controlled": _Option()}),
                         _SaneGeraet({}), None):
                with self.subTest(geraet=geraet, sane=sane):
                    wege = modul.moeglich(geraet, sane)
                    self.assertEqual(wege[-1], modul.OHNE_TASTEN)


class TestVorschlag(unittest.TestCase):

    def test_die_beste_verfuegbare(self):
        self.assertEqual(
            modul.vorschlag(_Geraet(),
                            _SaneGeraet({"button-controlled": _Option()})),
            modul.EINZELNE_TASTEN)

    def test_ohne_endpunkt_die_warteoption(self):
        self.assertEqual(
            modul.vorschlag(_Geraet(mit_lauschstelle=False),
                            _SaneGeraet({"wait-for-button": _Option()})),
            modul.EINE_TASTE)

    def test_im_zweifel_ohne_tasten(self):
        self.assertEqual(modul.vorschlag(None, None), modul.OHNE_TASTEN)


class TestWasDerAnwenderLiest(unittest.TestCase):

    def test_jede_betriebsart_hat_namen_und_erklaerung(self):
        for art in (modul.EINZELNE_TASTEN, modul.SENSORTASTEN,
                    modul.EINE_TASTE, modul.OHNE_TASTEN):
            with self.subTest(art=art):
                self.assertTrue(modul.name(art))
                self.assertGreater(len(modul.erklaerung(art)), 40)

    def test_bei_einer_taste_steht_die_einschraenkung_da(self):
        """**Zwei Dinge, die der Anwender wissen muss**, bevor er sich
        darauf einlässt: Es gibt nur eine Funktion, und der Scanner
        ist belegt, solange gewartet wird."""
        text = modul.erklaerung(modul.EINE_TASTE)
        self.assertIn("nur eine Funktion", text)
        self.assertIn("belegt", text)

    def test_ohne_tasten_wird_nicht_als_fehler_dargestellt(self):
        """Wer hier landet, soll lesen, was trotzdem geht."""
        text = modul.erklaerung(modul.OHNE_TASTEN)
        self.assertIn("Scannen geht trotzdem", text)

    def test_der_verworfene_vierte_weg_ist_dokumentiert(self):
        """**Damit ihn niemand noch einmal baut.** Die SANE-Optionen
        button-1 und button-2 sind im pixma-Backend nach zwei
        Ereignissen tot — genau deshalb entstand SCANSuite mit einem
        eigenen USB-Weg."""
        self.assertIn("button-1", modul.__doc__)
        self.assertIn("update_button_state", modul.__doc__)

class TestWasDerDienstKann(unittest.TestCase):
    """**Der Unterschied zwischen »kann das Gerät« und »kann SCANSuite«.**

    Am 05.12.2026 beim Formulieren einer Anwendernachricht aufgefallen:
    `EINE_TASTE` ist gebaut und am Gerät belegt, aber der Dienst kann
    ihn nicht ausführen — er fiel in dessen `else`-Zweig und hätte am
    USB-Interrupt gelauscht. Also genau der Fehler, den diese Fassung
    behebt, nur für eine andere Geräteklasse.

    Gefunden hat ihn keine Testzeile, sondern der Versuch, einem
    Anwender zu erklären, was seine Fassung für ihn tut.
    """

    def test_der_dienst_waehlt_nur_was_er_ausfuehren_kann(self):
        wege = modul.moeglich_im_dienst(
            _Geraet(mit_lauschstelle=False),
            _SaneGeraet({"wait-for-button": _Option()}))
        self.assertNotIn(modul.EINE_TASTE, wege)
        self.assertEqual(wege, [modul.OHNE_TASTEN])

    def test_lieber_ehrlich_als_falsch_lauschend(self):
        """Ein Gerät, dessen einziger Weg noch nicht gebaut ist,
        bekommt die ehrliche Auskunft — nicht ein Programm, das auf
        Tastendrücke wartet, die nicht ankommen können."""
        wege = modul.moeglich_im_dienst(
            _Geraet(mit_lauschstelle=False),
            _SaneGeraet({"button-controlled": _Option()}))
        self.assertEqual(wege[0], modul.OHNE_TASTEN)

    def test_die_gebauten_wege_bleiben(self):
        for sane, erwartet in (
                (_SaneGeraet(LIDE_35), modul.SENSORTASTEN),
                (_SaneGeraet({}), modul.OHNE_TASTEN)):
            with self.subTest(erwartet=erwartet):
                wege = modul.moeglich_im_dienst(
                    _Geraet(mit_lauschstelle=False), sane)
                self.assertEqual(wege[0], erwartet)

    def test_der_usb_weg_bleibt(self):
        wege = modul.moeglich_im_dienst(_Geraet(), _SaneGeraet({}))
        self.assertEqual(wege[0], modul.EINZELNE_TASTEN)

    def test_ohne_tasten_bleibt_immer_uebrig(self):
        """Auch wenn ein Gerät mehr könnte als SCANSuite: Der Anwender
        ist dann nicht schlechter dran als vorher, erfährt aber den
        Grund."""
        for geraet in (_Geraet(), _Geraet(mit_lauschstelle=False), None):
            with self.subTest(geraet=geraet):
                self.assertIn(modul.OHNE_TASTEN,
                              modul.moeglich_im_dienst(geraet, None))

    def test_die_diagnose_zeigt_weiter_alles(self):
        """**`--geraete` darf nicht filtern.** Dort ist die Auskunft
        eine Aussage über die Hardware des Anwenders, nicht über den
        Stand von SCANSuite. Wer liest, dass sein Treiber die Tasten
        grundsätzlich kennt, hält sein Gerät nicht für kaputt."""
        wege = modul.moeglich(_Geraet(mit_lauschstelle=False),
                              _SaneGeraet({"wait-for-button": _Option()}))
        self.assertIn(modul.EINE_TASTE, wege)

    def test_was_im_dienst_eingebaut_ist_steht_fest(self):
        """Damit das Hinzufügen eines Weges bewusst passiert und nicht
        aus Versehen."""
        self.assertEqual(
            modul.IM_DIENST,
            {modul.EINZELNE_TASTEN, modul.SENSORTASTEN,
             modul.OHNE_TASTEN})


if __name__ == "__main__":
    unittest.main()
