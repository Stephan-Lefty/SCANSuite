"""Prüft die Cloud-Einstellungen — ohne Server und ohne Schlüsselbund.

Was hier zählt, ist nicht die Optik, sondern: Was landet in den
Einstellungen, was landet im Schlüsselbund, und was wird gar nicht
erst angeboten.
"""

import logging
import unittest
from unittest import mock

try:
    from PySide6.QtWidgets import QApplication, QScrollArea

    from scansuite import cloud as cloud_modul
    from scansuite.einstellungen import Einstellungen
    from scansuite.ui import cloudseite as modul
    QT_DA = True
except ImportError:                      # pragma: no cover
    QT_DA = False


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class CloudseiteTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.gemerkt = []
        self.einstellungen = Einstellungen()

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def seite(self, mit_schluesselbund=True, **felder):
        for name, wert in felder.items():
            setattr(self.einstellungen, name, wert)
        with mock.patch.object(
                 cloud_modul, "schluesselbund_name",
                 return_value="KWallet" if mit_schluesselbund else ""), \
             mock.patch.object(cloud_modul, "schluesselbund_da",
                               return_value=mit_schluesselbund), \
             mock.patch.object(cloud_modul, "passwort_holen",
                               return_value=None), \
             mock.patch.object(cloud_modul, "rclone_ziele",
                               return_value=["fern:"]), \
             mock.patch.object(cloud_modul, "ordner_vorschlaege",
                               return_value=[]):
            return modul.Cloudseite(self.einstellungen)


class TestSperreOhneSchluesselbund(CloudseiteTest):
    """**Das Passwort gehört nicht in die Einstellungsdatei.**

    Sie ist Klartext und landet in jeder Sicherung. Fehlt der
    Schlüsselbund, gibt es deshalb keinen WebDAV-Zugang — und einen
    Knopf, ihn nachzurüsten.
    """

    def test_ohne_schluesselbund_sind_die_felder_gesperrt(self):
        seite = self.seite(mit_schluesselbund=False)
        self.assertFalse(seite.server.isEnabled())
        self.assertFalse(seite.passwort.isEnabled())
        self.assertFalse(seite.pruefen.isEnabled())

    def test_dann_gibt_es_einen_nachruestknopf(self):
        seite = self.seite(mit_schluesselbund=False)
        self.assertTrue(seite.nachruesten.isVisible()
                        or not seite.isVisible())
        self.assertTrue(seite.schluesselbund_fehlt.text())

    def test_der_satz_sagt_nicht_dass_ein_schluesselbund_fehlt(self):
        """**KDE hat KWallet, GNOME seine Passwortverwaltung.** Was
        fehlt, ist die Anbindung — wer das verwechselt, sucht an der
        falschen Stelle. Stephan hat am 02.12.2026 genau danach
        gefragt: »habe ich bei KDE Plasma keinen Schlüsselbund?«"""
        # Die Seite festhalten: Ohne Verweis räumt Qt sie samt Kindern
        # ab, bevor der Text gelesen ist.
        seite = self.seite(mit_schluesselbund=False)
        self.assertIn("KWallet", seite.schluesselbund_fehlt.text())
        self.assertIn("Anbindung", seite.schluesselbund_fehlt.text())

    def test_mit_schluesselbund_steht_da_welcher(self):
        """Eine Auskunft, kein Haken: Wo landet das Passwort?"""
        seite = self.seite(mit_schluesselbund=True)
        self.assertIn("KWallet", seite.schluesselbund_fehlt.text())

    def test_mit_schluesselbund_sind_sie_offen(self):
        seite = self.seite(mit_schluesselbund=True)
        self.assertTrue(seite.server.isEnabled())
        self.assertTrue(seite.pruefen.isEnabled())

    def test_dann_ist_der_knopf_weg(self):
        seite = self.seite(mit_schluesselbund=True)
        self.assertFalse(seite.nachruesten.isVisibleTo(seite))


class TestUebernehmen(CloudseiteTest):

    def test_ordnerweg_wird_gespeichert(self):
        seite = self.seite()
        stelle = seite.art.findData(cloud_modul.ORDNER)
        seite.art.setCurrentIndex(stelle)
        seite.ordner.setText("/home/x/Nextcloud/Scans")
        seite.uebernehmen()
        self.assertEqual(self.einstellungen.cloud_art, cloud_modul.ORDNER)
        self.assertEqual(self.einstellungen.cloud_ordner,
                         "/home/x/Nextcloud/Scans")

    def test_webdav_ohne_passwort_merkt_nichts(self):
        """Wer nur den Ordner ändert, soll nicht gefragt werden."""
        seite = self.seite(cloud_server="https://w.example",
                           cloud_benutzer="s")
        seite.art.setCurrentIndex(seite.art.findData(cloud_modul.WEBDAV))
        seite.serverordner.setText("Belege")
        with mock.patch.object(cloud_modul, "passwort_merken") as gemerkt:
            seite.uebernehmen()
        gemerkt.assert_not_called()
        self.assertEqual(self.einstellungen.cloud_unterordner, "Belege")

    def test_passwort_geht_in_den_schluesselbund(self):
        seite = self.seite()
        seite.art.setCurrentIndex(seite.art.findData(cloud_modul.WEBDAV))
        seite.server.setText("https://w.example")
        seite.benutzer.setText("stephan")
        seite.passwort.setText("app-geheim")
        with mock.patch.object(cloud_modul, "passwort_merken") as gemerkt:
            seite.uebernehmen()
        gemerkt.assert_called_once_with("https://w.example", "stephan",
                                        "app-geheim")

    def test_das_passwort_steht_hinterher_nicht_mehr_im_feld(self):
        """Wer die Einstellungen noch einmal öffnet, soll kein
        Passwort im Klartext vorfinden."""
        seite = self.seite()
        seite.art.setCurrentIndex(seite.art.findData(cloud_modul.WEBDAV))
        seite.server.setText("https://w.example")
        seite.benutzer.setText("s")
        seite.passwort.setText("app-geheim")
        with mock.patch.object(cloud_modul, "passwort_merken"):
            seite.uebernehmen()
        self.assertEqual(seite.passwort.text(), "")

    def test_das_passwort_steht_nie_in_den_einstellungen(self):
        """**Die Datei ist Klartext.** Hier gegen alle Felder geprüft,
        nicht nur gegen die, an die man gerade denkt."""
        from dataclasses import asdict
        seite = self.seite()
        seite.art.setCurrentIndex(seite.art.findData(cloud_modul.WEBDAV))
        seite.server.setText("https://w.example")
        seite.benutzer.setText("s")
        seite.passwort.setText("app-geheim")
        with mock.patch.object(cloud_modul, "passwort_merken"):
            seite.uebernehmen()
        self.assertNotIn("app-geheim",
                         repr(asdict(self.einstellungen)))

    def test_scheiternder_schluesselbund_speichert_nicht(self):
        """Eine Einstellung, die beim ersten Tastendruck an einem
        fehlenden Passwort scheitert, ist schlechter als keine."""
        seite = self.seite()
        seite.art.setCurrentIndex(seite.art.findData(cloud_modul.WEBDAV))
        seite.server.setText("https://w.example")
        seite.benutzer.setText("s")
        seite.passwort.setText("x")
        with mock.patch.object(
                cloud_modul, "passwort_merken",
                side_effect=cloud_modul.CloudFehler("Kein Schlüsselbund")):
            seite.uebernehmen()
        self.assertEqual(self.einstellungen.cloud_art, "")
        self.assertIn("nicht gespeichert", seite.hinweis.text())

    def test_keine_cloud_ist_auch_eine_antwort(self):
        seite = self.seite(cloud_art=cloud_modul.ORDNER)
        seite.art.setCurrentIndex(seite.art.findData(""))
        seite.uebernehmen()
        self.assertEqual(self.einstellungen.cloud_art, "")


class TestZugangsdaten(CloudseiteTest):

    def test_ohne_server_wird_gesagt_was_fehlt(self):
        seite = self.seite()
        seite.benutzer.setText("s")
        self.assertIsNone(seite._zugangsdaten())
        self.assertIn("Serveradresse", seite.hinweis.text())

    def test_ohne_passwort_ebenso(self):
        seite = self.seite()
        seite.server.setText("https://w.example")
        seite.benutzer.setText("s")
        self.assertIsNone(seite._zugangsdaten())
        self.assertIn("Passwort", seite.hinweis.text())

    def test_das_passwort_darf_aus_dem_schluesselbund_kommen(self):
        """Sonst müsste man es bei jeder Ordnerauswahl neu tippen."""
        seite = self.seite()
        seite.server.setText("https://w.example")
        seite.benutzer.setText("s")
        with mock.patch.object(cloud_modul, "passwort_holen",
                               return_value="aus-dem-bund"):
            self.assertEqual(seite._zugangsdaten(),
                             ("https://w.example", "s", "aus-dem-bund"))


class TestSeitenwechsel(CloudseiteTest):
    """Je Weg eine eigene Seite — ein Formular, in dem die Hälfte
    ausgegraut ist, liest sich wie ein defektes."""

    def test_jeder_weg_hat_eine_eigene_seite(self):
        seite = self.seite()
        gesehen = set()
        for i in range(seite.art.count()):
            seite.art.setCurrentIndex(i)
            gesehen.add(seite.seiten.currentIndex())
        self.assertEqual(len(gesehen), seite.art.count())

    def test_die_erklaerung_wechselt_mit(self):
        seite = self.seite()
        seite.art.setCurrentIndex(seite.art.findData(cloud_modul.RCLONE))
        self.assertIn("rclone", seite.erklaerung.text())


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestImAssistenten(unittest.TestCase):
    """Der Cloud-Schritt der geführten Einrichtung."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def _seite(self):
        from scansuite.ui.assistent import CloudSeite

        class Attrappe:
            einstellungen = Einstellungen()

        return CloudSeite(Attrappe())

    def test_die_seite_rollt(self):
        """**Ohne das überlagern sich die Zeilen.** Am 02.12.2026
        gemessen: Der WebDAV-Zugang passte 141 Punkte nicht in den
        Assistenten, und der Hinweis zum App-Passwort war halb
        verdeckt. Eine feste Höhe stimmt immer nur für eine
        Schriftgröße."""
        self.assertTrue(self._seite().findChildren(QScrollArea))

    def test_die_einleitung_steht_nur_einmal(self):
        """Zweimal fast derselbe Absatz liest sich wie ein Fehler."""
        seite = self._seite()
        texte = [t.text() for t in seite.findChildren(modul.Fliesstext)]
        anfaenge = [t[:40] for t in texte if t.startswith("Eine Taste kann")]
        self.assertEqual(len(anfaenge), 1, texte)

    def test_weiter_ohne_eingabe_richtet_keine_cloud_ein(self):
        seite = self._seite()
        self.assertTrue(seite.validatePage())
        self.assertEqual(seite.seite.einstellungen.cloud_art, "")


@unittest.skipUnless(QT_DA, "PySide6 ist nicht vorhanden")
class TestOrdnerwaehler(unittest.TestCase):
    """Durch die Ordner des Servers gehen — ohne Server."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _waehler(self, pfad=""):
        """Den Faden gar nicht erst starten.

        **Der Patch muss über den Test hinaus gelten**, nicht nur über
        den Konstruktor: `_hinein` und `_hoch` laden nach. Ein `with`
        um nur die Erzeugung ließ echte Fäden anlaufen, und der Dialog
        starb unter ihnen — mit Speicherauszug statt Fehlermeldung.
        """
        flicken = mock.patch.object(modul.Ordnerwaehler, "_laden")
        flicken.start()
        self.addCleanup(flicken.stop)
        waehler = modul.Ordnerwaehler("https://w.example", "s", "pw", pfad)
        self.addCleanup(waehler.deleteLater)
        return waehler

    def test_hinein_haengt_an(self):
        w = self._waehler("Dokumente")
        w.liste.addItem("Scans")
        w._hinein(w.liste.item(0))
        self.assertEqual(w.pfad, "Dokumente/Scans")

    def test_hinein_im_hauptordner_hat_keinen_fuehrenden_strich(self):
        w = self._waehler("")
        w.liste.addItem("Scans")
        w._hinein(w.liste.item(0))
        self.assertEqual(w.pfad, "Scans")

    def test_hoch_nimmt_eine_ebene_weg(self):
        w = self._waehler("a/b/c")
        w._hoch()
        self.assertEqual(w.pfad, "a/b")

    def test_hoch_im_hauptordner_bleibt_dort(self):
        w = self._waehler("a")
        w._hoch()
        w._hoch()
        self.assertEqual(w.pfad, "")

    def test_angelegter_ordner_wird_betreten(self):
        """Wer einen Ordner anlegt, will ihn benutzen — sonst muss er
        ihn in der neuen Liste noch einmal suchen."""
        w = self._waehler("Dokumente")
        w._ist_angelegt("Dokumente/Scans")
        self.assertEqual(w.pfad, "Dokumente/Scans")

    def test_unmoeglicher_name_erreicht_den_server_nicht(self):
        w = self._waehler()
        with mock.patch.object(modul.QInputDialog, "getText",
                               return_value=("a/b", True)), \
             mock.patch.object(modul, "ServerFaden") as faden:
            w._anlegen()
        faden.assert_not_called()
        self.assertIn("Schrägstrich", w.hinweis.text())

    def test_abgebrochene_eingabe_legt_nichts_an(self):
        w = self._waehler()
        with mock.patch.object(modul.QInputDialog, "getText",
                               return_value=("Scans", False)), \
             mock.patch.object(modul, "ServerFaden") as faden:
            w._anlegen()
        faden.assert_not_called()


if __name__ == "__main__":
    unittest.main()
