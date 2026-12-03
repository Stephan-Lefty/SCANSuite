"""Prüft den Durchstich: vom erkannten Text zum Dateinamen.

Was in `test_briefkopf.py` geprüft wird, ist die Erkennung allein.
Hier geht es um das, was die Werkstatt damit macht — und um die Fälle,
in denen sie es **nicht** tun darf:

*Die Reihenfolge.* Der Name steht erst fest, wenn der Text erkannt
ist, und erkannt wird erst, wenn die Datei geschrieben ist. Also:
schreiben, lesen, umbenennen. Wer vorher benennen will, braucht einen
Text, den es noch nicht gibt.

*Der Rückfall.* Ein Scan darf an einem Dateinamen nicht verloren
gehen. Jeder Fehlschlag — kein Text, kein Absender, kein Datum, ein
Dateisystem, das nicht umbenennen mag — endet damit, dass die Datei
unter ihrem bisherigen Namen liegen bleibt.
"""

import logging
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from scansuite import briefkopf
from scansuite import namen
from scansuite.ausfuehrung import Erkennung, Werkstatt
from scansuite.einstellungen import Einstellungen

BRIEF = """Stadtwerke Musterstadt GmbH
Energieweg 12
12345 Musterstadt

Musterstadt, 27.11.2026

Jahresabrechnung Strom 2026
"""

ZWEITER_BRIEF = """Stadtwerke Musterstadt GmbH
Energieweg 12

Musterstadt, 27.11.2026

Mahnung
"""

OHNE_BRIEFKOPF = """Lieferschein

Menge  Artikel
2      Dichtring
"""


def seite():
    return Image.new("RGB", (40, 60), (255, 255, 255))


class BenennenTest(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.einstellungen = Einstellungen(
            zielordner=self.ordner.name,
            namensschema=namen.AUS_DEM_DOKUMENT,
            texterkennung=True,
            eigene_anschrift=["Max Beispiel", "Lindenallee 7"])
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)
        self.ordner.cleanup()

    def werkstatt(self, text=BRIEF, gelaufen=True):
        return Werkstatt(
            self.einstellungen,
            scanne=seite,
            texterkennung=lambda pfad, sprache: Erkennung(gelaufen, text))

    @property
    def dateien(self):
        return sorted(p.name for p in Path(self.ordner.name).iterdir())


class TestPdf(BenennenTest):

    def test_das_pdf_heisst_nach_dem_brief(self):
        w = self.werkstatt()
        w.pdf_anhaengen()
        ergebnis = w.pdf_abschliessen()
        self.assertEqual(self.dateien,
                         ["Stadtwerke Musterstadt-20261127-01.pdf"])
        # **Auch die Meldung muss den neuen Namen nennen.** Sie nennt
        # die Datei, die der Anwender gleich sucht; stünde dort der
        # vorläufige Name, suchte er eine Datei, die es nicht gibt.
        self.assertIn("Stadtwerke Musterstadt-20261127-01.pdf",
                      ergebnis.text)
        self.assertEqual(ergebnis.datei.name,
                         "Stadtwerke Musterstadt-20261127-01.pdf")

    def test_zwei_briefe_vom_selben_tag(self):
        """Eine Mahnung und eine Rechnung von derselben Stelle am
        selben Tag — da wird durchgezählt, nicht überschrieben."""
        w = self.werkstatt()
        w.pdf_anhaengen()
        w.pdf_abschliessen()
        w = self.werkstatt(text=ZWEITER_BRIEF)
        w.pdf_anhaengen()
        w.pdf_abschliessen()
        self.assertEqual(self.dateien,
                         ["Stadtwerke Musterstadt-20261127-01.pdf",
                          "Stadtwerke Musterstadt-20261127-02.pdf"])

    def test_die_zaehlnummer_hat_zwei_stellen(self):
        """**Keine Schönheitsfrage, sondern die Sortierung.** Mit einer
        Stelle stellt der Dateimanager »-10« vor »-2«, weil er Zeichen
        vergleicht und nicht Zahlen. An zwölf Briefen gesehen, nachdem
        Stephan am 03.12.2026 nach dem Durchzählen gefragt hatte."""
        from datetime import date
        ordner = Path(self.ordner.name)
        gebaut = []
        for _ in range(12):
            stamm = namen.aus_brief("Musterka", date(2026, 11, 1),
                                    ordner=ordner, endung=".pdf",
                                    genau=False)
            (ordner / (stamm + ".pdf")).touch()
            gebaut.append(stamm)
        self.assertEqual(gebaut[0], "Musterka-202611-01")
        self.assertEqual(gebaut[1], "Musterka-202611-02")
        self.assertEqual(gebaut[11], "Musterka-202611-12")
        # Die gezählten stehen in der richtigen Ordnung beieinander.
        # **Jede Datei trägt eine Nummer**, auch die erste — sonst
        # müsste sie umbenannt werden, wenn Wochen später ein zweiter
        # Brief derselben Stelle kommt.
        gezaehlt = sorted(p.name for p in ordner.iterdir())
        self.assertEqual(gezaehlt[0], "Musterka-202611-01.pdf")
        self.assertEqual(gezaehlt[-1], "Musterka-202611-12.pdf")

    def test_ohne_briefkopf_bleibt_der_name(self):
        """**Kein Fehler, sondern der Normalfall.** Ein Lieferschein
        hat keinen Absender im Briefkopf."""
        w = self.werkstatt(text=OHNE_BRIEFKOPF)
        w.pdf_anhaengen()
        w.pdf_abschliessen()
        self.assertEqual(len(self.dateien), 1)
        self.assertTrue(self.dateien[0].startswith("Scan-"))

    def test_ohne_text_bleibt_der_name(self):
        w = self.werkstatt(text="")
        w.pdf_anhaengen()
        w.pdf_abschliessen()
        self.assertTrue(self.dateien[0].startswith("Scan-"))

    def test_bei_anderem_schema_wird_nicht_umbenannt(self):
        """Der Text wird trotzdem erkannt — er liegt ja im PDF. Aber
        benannt wird nach dem, was eingestellt ist."""
        self.einstellungen.namensschema = namen.STANDARD
        w = self.werkstatt()
        w.pdf_anhaengen()
        w.pdf_abschliessen()
        self.assertTrue(self.dateien[0].startswith("Scan-"))

    def test_ohne_texterkennung_wird_nicht_gelesen(self):
        """Ohne Textebene gibt es keinen Text, aus dem ein Name werden
        könnte — und die Erkennung wird nicht einmal gerufen."""
        self.einstellungen.texterkennung = False
        gerufen = []
        w = Werkstatt(
            self.einstellungen, scanne=seite,
            texterkennung=lambda pfad, sprache: gerufen.append(1))
        w.pdf_anhaengen()
        w.pdf_abschliessen()
        self.assertEqual(gerufen, [])
        self.assertTrue(self.dateien[0].startswith("Scan-"))

    def test_eine_eigene_texterkennung_ohne_text_stuerzt_nicht(self):
        """Die Werkstatt nimmt die Texterkennung von außen. Wer eine
        eigene einsetzt, die nur einen Wahrheitswert liefert, darf
        damit keinen Scan verlieren."""
        w = Werkstatt(self.einstellungen, scanne=seite,
                      texterkennung=lambda pfad, sprache: True)
        w.pdf_anhaengen()
        w.pdf_abschliessen()
        self.assertEqual(len(self.dateien), 1)

    def test_ein_dateisystem_das_nicht_umbenennt(self):
        """Etwa ein Netzlaufwerk. Die Datei ist da, nur anders
        benannt — das ist kein Grund für eine Fehlermeldung."""
        w = self.werkstatt()
        w.pdf_anhaengen()
        with mock.patch.object(Path, "rename",
                               side_effect=OSError("nur lesbar")):
            ergebnis = w.pdf_abschliessen()
        self.assertEqual(len(self.dateien), 1)
        self.assertTrue(self.dateien[0].startswith("Scan-"))
        self.assertTrue(ergebnis.datei.exists())


class TestPng(BenennenTest):
    """Beim PNG läuft kein ocrmypdf — dort muss eigens gelesen werden."""

    def test_das_png_heisst_nach_dem_brief(self):
        with mock.patch("scansuite.ausfuehrung.text_aus_bild",
                        return_value=BRIEF) as gelesen:
            ergebnis = self.werkstatt().scan_datei()
        self.assertEqual(self.dateien,
                         ["Stadtwerke Musterstadt-20261127-01.png"])
        self.assertIn("Stadtwerke Musterstadt-20261127-01.png", ergebnis.text)
        # Mit der eingestellten Sprache, nicht mit einer festen.
        self.assertEqual(gelesen.call_args[0][1], "deu")

    def test_bei_anderem_schema_wird_nicht_gelesen(self):
        """**Sonst kostet jeder Scan zehn Sekunden umsonst.** Nur
        dieses eine Schema braucht den Text eines PNG."""
        self.einstellungen.namensschema = namen.STANDARD
        with mock.patch("scansuite.ausfuehrung.text_aus_bild") as gelesen:
            self.werkstatt().scan_datei()
        gelesen.assert_not_called()

    def test_ohne_tesseract_bleibt_der_name(self):
        with mock.patch("scansuite.ausfuehrung.text_aus_bild",
                        return_value=""):
            self.werkstatt().scan_datei()
        self.assertTrue(self.dateien[0].startswith("Scan-"))


class TestLageImBetrieb(BenennenTest):
    """Nutzt der **Dienst** die Lage auf dem Blatt, nicht nur das
    Prüfwerkzeug?

    **Das ist die Frage, die ein Test leicht übersieht.** Die Lage
    wurde zuerst nur in `scansuite --brief` eingebaut; dort war sie
    nachweisbar besser, und im Dienst wirkte sie gar nicht. Tests, die
    nur `briefkopf` prüfen, hätten das nie gezeigt.
    """

    def test_der_dienst_liest_die_lage_aus_der_datei(self):
        """Der Sidecar-Text hat keine Koordinaten — die stehen in der
        Datei, die gerade geschrieben wurde. ocrmypdf legt jedes
        erkannte Wort dorthin, wo es im Bild stand."""
        vermessen = [
            briefkopf.Lose("Musterwerke GmbH - Weg 1 - 12345 Musterstadt",
                           links=0.10, oben=0.15, hoehe=0.009),
            briefkopf.Lose("27.11.2026", links=0.67, oben=0.19,
                           hoehe=0.012),
        ]
        w = self.werkstatt()
        ziel = Path(self.ordner.name) / "Scan-20261203-101544.pdf"
        ziel.write_bytes(b"%PDF-1.4 kein echtes PDF")
        with mock.patch("scansuite.seitenlage.aus_datei",
                        return_value=vermessen) as gelesen:
            # **Ein Text, der nichts hergibt.** Käme der Name daraus,
            # wäre er leer — er kommt aus der Lage.
            neu = w._nach_dem_dokument_benennen(ziel, "nichts Brauchbares")
        gelesen.assert_called_once()
        self.assertEqual(neu.name, "Musterwerke-20261127-01.pdf")

    def test_ohne_lage_zaehlt_der_text(self):
        """**Der Rückfall muss tragen.** Ein PDF ohne Textebene gibt
        keine Koordinaten her; dann gilt, was im Sidecar steht."""
        w = self.werkstatt()
        ziel = Path(self.ordner.name) / "Scan-20261203-101544.pdf"
        ziel.write_bytes(b"%PDF-1.4 kein echtes PDF")
        with mock.patch("scansuite.seitenlage.aus_datei", return_value=[]):
            neu = w._nach_dem_dokument_benennen(ziel, BRIEF)
        self.assertEqual(neu.name, "Stadtwerke Musterstadt-20261127-01.pdf")


class TestNamenAusBrief(unittest.TestCase):
    """Die Namensbildung für sich."""

    def test_das_datum_steht_hinten(self):
        """Vorn sortierte der Dateimanager nach Datum. Wer Post sucht,
        sucht nach dem Absender — dann stehen alle Briefe derselben
        Stelle beieinander, in zeitlicher Ordnung."""
        from datetime import date
        self.assertEqual(
            namen.aus_brief("Stadtwerke", date(2026, 11, 27)),
            "Stadtwerke-20261127-01")

    def test_ohne_datum_kein_name(self):
        self.assertEqual(namen.aus_brief("Stadtwerke", None), "")

    def test_ohne_absender_kein_name(self):
        from datetime import date
        self.assertEqual(namen.aus_brief("", date(2026, 11, 27)), "")

    def test_ein_absender_aus_verbotenen_zeichen_zaehlt_nicht(self):
        """`saeubere` macht daraus »Scan« — und ein Scan, der
        »Scan-20261127« heißt, wäre eine Erkennung, die es nicht gab."""
        from datetime import date
        self.assertEqual(namen.aus_brief("///", date(2026, 11, 27)), "")

    def test_schraegstriche_im_absender_machen_keinen_ordner(self):
        from datetime import date
        ergebnis = namen.aus_brief("Amt für Müll/Abfall",
                                   date(2026, 11, 27))
        self.assertNotIn("/", ergebnis)


if __name__ == "__main__":
    unittest.main()
