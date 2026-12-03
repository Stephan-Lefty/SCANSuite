"""Prüft die Benennung in der Oberfläche — Fenster und Einrichtung.

Was hier zählt: Was landet in den Einstellungen, welche Felder sind
überhaupt bedienbar, und **wird gesagt, dass »Aus dem Dokument« die
Texterkennung braucht**. Ohne sie bliebe es bei der Vorgabe, und wer
den Zusammenhang nicht kennt, hält die Einstellung für wirkungslos.

Nicht geprüft wird die Optik. Geprüft wird, dass sich die Seiten
überhaupt bauen: Ein Tippfehler im Namen eines Qt-Bausteins fällt
sonst erst dem Anwender auf, der die Einstellungen öffnet.
"""

import logging
import unittest
from unittest import mock

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from scansuite import namen
    from scansuite import texterkennung
    from scansuite.einstellungen import Einstellungen
    from scansuite.ui import fenster as fenster_modul
    QT_DA = True
except ImportError:                      # pragma: no cover
    QT_DA = False


def lage(bereit=True):
    """Eine Texterkennungslage zum Vorgeben."""
    if not bereit:
        return texterkennung.Lage()
    return texterkennung.Lage(ocrmypdf=True, tesseract=True,
                              sprachen=[("deu", "Deutsch")])


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class ScanseiteTest(unittest.TestCase):
    """Der Reiter »Scannen« im Einstellungsfenster."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def seite(self, bereit=True, **felder):
        einstellungen = Einstellungen(**felder)
        patch = mock.patch.object(texterkennung, "pruefe",
                                  return_value=lage(bereit))
        patch.start()
        self.addCleanup(patch.stop)
        return fenster_modul.Scanseite(einstellungen), einstellungen

    def test_das_schema_steht_zur_auswahl(self):
        seite, _ = self.seite()
        self.assertGreaterEqual(
            seite.schema.findData(namen.AUS_DEM_DOKUMENT), 0)

    def test_der_anschriftkasten_erscheint_nur_dazu(self):
        """Die Frage geht vier von fünf Anwendern nichts an."""
        seite, _ = self.seite()
        seite.schema.setCurrentIndex(
            seite.schema.findData(namen.STANDARD))
        self.assertFalse(seite.anschriftkasten.isVisibleTo(seite))
        seite.schema.setCurrentIndex(
            seite.schema.findData(namen.AUS_DEM_DOKUMENT))
        self.assertTrue(seite.anschriftkasten.isVisibleTo(seite))

    def test_der_eigene_name_wird_ausgegraut(self):
        """Bei diesem Schema kommt der Name aus dem Brief — ein
        bedienbares Feld daneben wäre eine Zusage, die nicht gilt."""
        seite, _ = self.seite()
        seite.schema.setCurrentIndex(
            seite.schema.findData(namen.AUS_DEM_DOKUMENT))
        self.assertFalse(seite.eigener_name.isEnabled())

    def test_die_anschrift_wird_zeilenweise_uebernommen(self):
        seite, einstellungen = self.seite()
        seite.eigene_anschrift.setPlainText(
            "Max Beispiel\n\n  Lindenallee 7  \n12345 Musterstadt\n")
        seite.uebernehmen()
        self.assertEqual(einstellungen.eigene_anschrift,
                         ["Max Beispiel", "Lindenallee 7",
                          "12345 Musterstadt"])

    def test_eine_gespeicherte_anschrift_steht_im_feld(self):
        seite, _ = self.seite(eigene_anschrift=["Max Beispiel",
                                                "12345 Musterstadt"])
        self.assertEqual(seite.eigene_anschrift.toPlainText(),
                         "Max Beispiel\n12345 Musterstadt")

    def test_ohne_texterkennung_steht_da_warum(self):
        """**Kein stummes Scheitern.** Ohne erkannten Text hieße jede
        Datei weiter wie in der Vorgabe."""
        seite, _ = self.seite(bereit=False)
        seite.schema.setCurrentIndex(
            seite.schema.findData(namen.AUS_DEM_DOKUMENT))
        self.assertTrue(seite.texthinweis.isVisibleTo(seite))
        self.assertIn("Texterkennung", seite.texthinweis.text())

    def test_ausgeschaltete_texterkennung_wird_auch_gemeldet(self):
        """Vorhanden und eingeschaltet sind zwei verschiedene Dinge —
        ein Unterschied, der sonst erst nach dem Scan auffällt."""
        seite, _ = self.seite(bereit=True, texterkennung=False)
        seite.schema.setCurrentIndex(
            seite.schema.findData(namen.AUS_DEM_DOKUMENT))
        self.assertIn("eingeschaltet", seite.texthinweis.text())

    def test_mit_texterkennung_steht_da_was_passiert(self):
        seite, _ = self.seite(bereit=True, texterkennung=True)
        seite.schema.setCurrentIndex(
            seite.schema.findData(namen.AUS_DEM_DOKUMENT))
        text = seite.texthinweis.text()
        self.assertIn("Vorgabe", text)
        self.assertNotIn("fehlt", text)

    def test_bei_den_anderen_schemata_kein_hinweis(self):
        seite, _ = self.seite()
        seite.schema.setCurrentIndex(seite.schema.findData(namen.STANDARD))
        self.assertFalse(seite.texthinweis.isVisibleTo(seite))

    def test_die_vorschau_gibt_keine_zusage(self):
        """Was wirklich herauskommt, hängt am Brief. Wer hier einen
        festen Namen liest, hält ihn für ausgerechnet."""
        seite, _ = self.seite()
        seite.schema.setCurrentIndex(
            seite.schema.findData(namen.AUS_DEM_DOKUMENT))
        self.assertIn("je nach Brief", seite.vorschau.text())

    def test_der_reiter_rollt(self):
        """**Weil die Seite wachsen kann.** Mit dem Anschriftkasten
        braucht sie 513 statt 282 px; auf einem Laptop mit 768 px
        Bildschirmhöhe wäre der untere Teil abgeschnitten, und zwar
        ohne Andeutung — Qt schneidet still ab. Genau das ist am
        02.12.2026 bei der Cloud-Seite passiert."""
        from PySide6.QtWidgets import QScrollArea
        rolle = fenster_modul._rollbar(fenster_modul.Scanseite(
            Einstellungen()))
        self.assertIsInstance(rolle, QScrollArea)
        self.assertTrue(rolle.widgetResizable())
        # Waagerecht nie: Text soll umbrechen, nicht seitlich weglaufen.
        self.assertEqual(rolle.horizontalScrollBarPolicy(),
                         Qt.ScrollBarAlwaysOff)


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class AssistentAblageTest(unittest.TestCase):
    """Dieselbe Seite in der Einrichtung."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)
        patch = mock.patch.object(texterkennung, "pruefe",
                                  return_value=lage(True))
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def seite(self, **felder):
        from scansuite.ui import assistent as assistent_modul

        class Falscher:
            def __init__(self):
                self.einstellungen = Einstellungen(**felder)
                self.nachgerechnet = 0

            def _nachrechnen(self):
                self.nachgerechnet += 1

        assistent = Falscher()
        seite = assistent_modul.AblageSeite(assistent)
        seite.initializePage()
        return seite, assistent

    def test_das_fenster_rechnet_beim_schemawechsel_nach(self):
        """**Der Assistent bemisst sich beim Seitenwechsel.** Der
        Kasten erscheint aber erst, wenn hier das Schema umgestellt
        wird — danach feuert `currentIdChanged` nicht mehr. Ohne
        diesen Anstoß wäre der Kasten abgeschnitten."""
        seite, assistent = self.seite()
        vorher = assistent.nachgerechnet
        seite.schema.setCurrentIndex(
            seite.schema.findData(namen.AUS_DEM_DOKUMENT))
        self.assertGreater(assistent.nachgerechnet, vorher)

    def test_die_texterkennung_wird_mitgeschaltet(self):
        """Sie ist die Bedingung für dieses Schema. Sie getrennt zu
        verlangen hieße, den Anwender mit einer Einstellung allein zu
        lassen, die nicht wirkt."""
        seite, assistent = self.seite(texterkennung=False)
        seite.schema.setCurrentIndex(
            seite.schema.findData(namen.AUS_DEM_DOKUMENT))
        seite.validatePage()
        self.assertTrue(assistent.einstellungen.texterkennung)

    def test_bei_anderem_schema_bleibt_sie_aus(self):
        """Sie ungefragt einzuschalten, wo sie nicht gebraucht wird,
        kostete bei jedem Scan zehn Sekunden."""
        seite, assistent = self.seite(texterkennung=False)
        seite.schema.setCurrentIndex(seite.schema.findData(namen.STANDARD))
        seite.validatePage()
        self.assertFalse(assistent.einstellungen.texterkennung)

    def test_die_anschrift_wird_uebernommen(self):
        seite, assistent = self.seite()
        seite.eigene_anschrift.setPlainText("Max Beispiel\n12345 Ort")
        seite.validatePage()
        self.assertEqual(assistent.einstellungen.eigene_anschrift,
                         ["Max Beispiel", "12345 Ort"])


if __name__ == "__main__":
    unittest.main()
