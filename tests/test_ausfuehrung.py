"""Prüft die Aktionen — ohne Scanner, ohne Drucker, ohne Thunderbird.

Gerade die unangenehmen Fälle: ein Abschluss ohne gesammelte Seiten,
zwei Scans in derselben Sekunde, ein Zielordner ohne Schreibrecht, ein
fehlendes Fremdprogramm und eine Texterkennung, die stolpert.
"""

import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from scansuite import ausfuehrung as modul
from scansuite.ausfuehrung import AktionGescheitert, Werkstatt
from scansuite.einstellungen import Einstellungen


def seite(farbe=(255, 255, 255)):
    return Image.new("RGB", (40, 60), farbe)


class WerkstattTest(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.einstellungen = Einstellungen(zielordner=self.ordner.name)
        self.gescannt = 0
        self.gedruckt = []
        self.gemailt = []
        self.erkannt = []
        self.hochgeladen = []
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)
        self.ordner.cleanup()

    def _scanne(self):
        self.gescannt += 1
        return seite()

    def werkstatt(self, scanne=None, lade_hoch=None, frage_senden=None):
        return Werkstatt(
            self.einstellungen,
            scanne=scanne or self._scanne,
            drucke=lambda pfad, drucker="": self.gedruckt.append(
                (Path(pfad).name, drucker)),
            maile=lambda pfad: self.gemailt.append(Path(pfad).name),
            texterkennung=lambda pfad, sprache: self.erkannt.append(
                (Path(pfad).name, sprache)) or True,
            lade_hoch=lade_hoch or self._lade_hoch,
            frage_senden=frage_senden,
        )

    def _lade_hoch(self, datei, art, ziel):
        self.hochgeladen.append((Path(datei).name, art, ziel))
        return "wolke:/%s" % Path(datei).name

    @property
    def dateien(self):
        return sorted(p.name for p in Path(self.ordner.name).iterdir())


class TestScanDatei(WerkstattTest):

    def test_legt_eine_datei_an(self):
        w = self.werkstatt()
        ergebnis = w.fuehre_aus("scan_datei")
        self.assertEqual(self.gescannt, 1)
        self.assertEqual(len(self.dateien), 1)
        self.assertTrue(self.dateien[0].endswith(".png"))
        self.assertTrue(ergebnis.datei.exists())

    def test_zweiter_scan_ueberschreibt_nicht(self):
        """Zwei Scans in derselben Sekunde sind selten, aber möglich —
        und eine überschriebene Vorlage ist nicht wiederherstellbar."""
        w = self.werkstatt()
        with mock.patch("scansuite.namen.stamm",
                        return_value="Scan-immer-gleich"):
            w.fuehre_aus("scan_datei")
            w.fuehre_aus("scan_datei")
        self.assertEqual(self.dateien,
                         ["Scan-immer-gleich-2.png", "Scan-immer-gleich.png"])

    def test_fortlaufende_nummer_zaehlt_hoch(self):
        from scansuite import namen
        self.einstellungen.namensschema = namen.NAME_NUMMER
        self.einstellungen.eigener_name = "Rechnung"
        w = self.werkstatt()
        for _ in range(3):
            w.fuehre_aus("scan_datei")
        self.assertEqual(self.dateien, ["Rechnung-000001.png",
                                        "Rechnung-000002.png",
                                        "Rechnung-000003.png"])

    def test_kein_bild_wird_gemeldet(self):
        w = self.werkstatt(scanne=lambda: None)
        with self.assertRaises(AktionGescheitert):
            w.fuehre_aus("scan_datei")

    def test_unbeschreibbarer_zielordner_wird_gemeldet(self):
        self.einstellungen.zielordner = "/proc/geht-nicht/scans"
        w = self.werkstatt()
        with self.assertRaises(AktionGescheitert):
            w.fuehre_aus("scan_datei")


class TestPdfSammlung(WerkstattTest):

    def test_anhaengen_schreibt_noch_nichts(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_anhaengen")
        self.assertEqual(len(w.sammlung), 2)
        self.assertEqual(self.dateien, [])

    def test_abschluss_schreibt_alle_seiten(self):
        w = self.werkstatt()
        for _ in range(3):
            w.fuehre_aus("pdf_anhaengen")
        ergebnis = w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(self.dateien), 1)
        self.assertTrue(self.dateien[0].endswith(".pdf"))
        inhalt = ergebnis.datei.read_bytes()
        self.assertTrue(inhalt.startswith(b"%PDF"))
        self.assertGreaterEqual(inhalt.count(b"/Type /Page"), 3)

    def test_sammlung_ist_nach_dem_abschluss_leer(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(w.sammlung, [])

    def test_abschluss_ohne_seiten_ist_kein_fehler(self):
        """Wer versehentlich drückt, soll keine Fehlermeldung bekommen."""
        w = self.werkstatt()
        ergebnis = w.fuehre_aus("pdf_abschliessen")
        self.assertIn("nichts zu tun", str(ergebnis))
        self.assertEqual(self.dateien, [])

    def test_gescheitertes_schreiben_behaelt_die_seiten(self):
        """Sonst sind sie verloren, und die Vorlagen liegen schon weg."""
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_anhaengen")
        with mock.patch("scansuite.ausfuehrung.speichere_pdf",
                        side_effect=OSError("Platte voll")):
            with self.assertRaises(OSError):
                w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(w.sammlung), 2)

    def test_eine_seite_heisst_seite_nicht_seiten(self):
        w = self.werkstatt()
        self.assertIn("1 Seite gesammelt", str(w.fuehre_aus("pdf_anhaengen")))
        self.assertIn("1 Seite gespeichert",
                      str(w.fuehre_aus("pdf_abschliessen")))

    def test_mehrere_seiten_im_plural(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        self.assertIn("2 Seiten gesammelt",
                      str(w.fuehre_aus("pdf_anhaengen")))
        self.assertIn("2 Seiten gespeichert",
                      str(w.fuehre_aus("pdf_abschliessen")))

    def test_zwei_durchgaenge_nacheinander(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(self.dateien), 2)


class TestTexterkennung(WerkstattTest):

    def test_bleibt_aus_wenn_nicht_eingeschaltet(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(self.erkannt, [])

    def test_laeuft_wenn_eingeschaltet(self):
        self.einstellungen.texterkennung = True
        self.einstellungen.texterkennung_sprache = "deu"
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(self.erkannt), 1)
        self.assertEqual(self.erkannt[0][1], "deu")


class TestDrucken(WerkstattTest):

    def test_schickt_ein_pdf_an_den_drucker(self):
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/lp"):
            w = self.werkstatt()
            w.fuehre_aus("kopie_drucken")
        self.assertEqual(len(self.gedruckt), 1)
        self.assertTrue(self.gedruckt[0][0].endswith(".pdf"))

    def test_zwischendatei_bleibt_nicht_liegen(self):
        """Die Kopie landet beim Drucker, nicht im Zielordner."""
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/lp"):
            w = self.werkstatt()
            w.fuehre_aus("kopie_drucken")
        self.assertEqual(self.dateien, [])

    def test_eingestellter_drucker_wird_benutzt(self):
        self.einstellungen.drucker = "Buero"
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/lp"):
            self.werkstatt().fuehre_aus("kopie_drucken")
        self.assertEqual(self.gedruckt[0][1], "Buero")

    def test_fehlendes_lp_wird_verstaendlich_gemeldet(self):
        with mock.patch("scansuite.ausfuehrung.finde", return_value=None):
            w = self.werkstatt()
            with self.assertRaises(AktionGescheitert) as gefangen:
                w.fuehre_aus("kopie_drucken")
        self.assertIn("lp", str(gefangen.exception))
        # Und der Scanner wurde gar nicht erst bemüht.
        self.assertEqual(self.gescannt, 0)


class TestThunderbird(WerkstattTest):

    def test_legt_ein_pdf_an_und_uebergibt_es(self):
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/thunderbird"):
            w = self.werkstatt()
            ergebnis = w.fuehre_aus("an_thunderbird")
        self.assertEqual(len(self.gemailt), 1)
        self.assertTrue(ergebnis.datei.exists())
        self.assertEqual(self.gemailt[0], ergebnis.datei.name)

    def test_die_aktion_haengt_nicht_mehr_an_thunderbird(self):
        """**Dieser Test stand vorher auf dem Kopf** und verlangte,
        dass ohne Thunderbird abgebrochen wird.

        Genau das war der Mangel: Ein Anwender mit Evolution meldete
        am 05.12.2026, dass SCANSuite Thunderbird aufrufen will. Die
        Aktion prüft jetzt keinen Programmnamen mehr vorab — welches
        Mailprogramm zuständig ist, weiß die Arbeitsumgebung.
        """
        from scansuite import aktionen
        self.assertEqual(aktionen.AN_THUNDERBIRD.braucht, ())
        with mock.patch("scansuite.ausfuehrung.finde", return_value=None):
            w = self.werkstatt()
            ergebnis = w.fuehre_aus("an_thunderbird")
        self.assertEqual(len(self.gemailt), 1)
        self.assertTrue(ergebnis.datei.exists())

    def test_die_kennung_bleibt_erhalten(self):
        """**Sonst verlieren alle Anwender ihre Tastenbelegung.** Die
        Kennung steht in jeder Einstellungsdatei; nur der Anzeigename
        hat sich geändert."""
        from scansuite import aktionen
        self.assertEqual(aktionen.AN_THUNDERBIRD.kennung,
                         "an_thunderbird")
        self.assertNotIn("Thunderbird", aktionen.AN_THUNDERBIRD.name)


class TestZuordnung(WerkstattTest):

    def test_nichts_tut_nichts(self):
        w = self.werkstatt()
        w.fuehre_aus("nichts")
        self.assertEqual(self.gescannt, 0)
        self.assertEqual(self.dateien, [])

    def test_unbekannte_kennung_faellt_auf_nichts_zurueck(self):
        """Eine Einstellungsdatei aus einer neueren Fassung darf nicht
        zum Absturz führen."""
        w = self.werkstatt()
        w.fuehre_aus("voellig_neue_aktion")
        self.assertEqual(self.gescannt, 0)

    def test_jede_aktion_hat_einen_ablauf(self):
        from scansuite import aktionen
        w = self.werkstatt()
        for aktion in aktionen.ALLE:
            with self.subTest(aktion=aktion.kennung):
                self.assertTrue(hasattr(w, aktion.kennung),
                                "Für %r fehlt das Verfahren"
                                % aktion.kennung)


class TestWelchesMailprogramm(unittest.TestCase):
    """**Nicht nur Thunderbird.**

    Ein Anwender meldete am 05.12.2026: »Senden versucht, Thunderbird
    aufzurufen. Ich habe aber nur Evolution installiert.« SCANSuite
    suchte nach einem Programmnamen statt nach der Einstellung der
    Arbeitsumgebung — Evolution, KMail, Geary und Claws waren damit
    alle übergangen.
    """

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _gerufen(self, vorhanden, popen_scheitert=False):
        """Was gestartet wird, wenn nur `vorhanden` installiert ist."""
        rufe = []

        def popen(befehl, **_):
            if popen_scheitert and "xdg-email" in befehl[0]:
                raise OSError("geht nicht")
            rufe.append(befehl)

        with mock.patch.object(
                modul, "finde",
                lambda n: "/usr/bin/%s" % n if n in vorhanden else None), \
             mock.patch.object(modul.subprocess, "Popen", popen):
            modul._an_mailprogramm("/tmp/scan.pdf")
        return rufe

    def test_zuerst_das_programm_des_anwenders(self):
        """`xdg-email` öffnet, was in der Arbeitsumgebung eingestellt
        ist — damit greift es für jedes Mailprogramm."""
        rufe = self._gerufen({"xdg-email", "thunderbird"})
        self.assertEqual(len(rufe), 1)
        self.assertIn("xdg-email", rufe[0][0])
        self.assertEqual(rufe[0][1], "--attach")

    def test_thunderbird_als_rueckfall(self):
        """**Nicht garantiert vorhanden.** Auf einem schlanken System
        ohne Arbeitsumgebung — SCANSuite läuft auch als Dienst ohne
        Fenster — kann `xdg-email` fehlen."""
        rufe = self._gerufen({"thunderbird"})
        self.assertIn("thunderbird", rufe[0][0])
        self.assertIn("attachment=file://", rufe[0][2])

    def test_scheitert_xdg_email_greift_der_rueckfall(self):
        """Vorhanden heißt nicht startbar."""
        rufe = self._gerufen({"xdg-email", "thunderbird"},
                             popen_scheitert=True)
        self.assertEqual(len(rufe), 1)
        self.assertIn("thunderbird", rufe[0][0])

    def test_ohne_beides_eine_erklaerung(self):
        """**Und zwar eine, die weiterhilft.** »Thunderbird ist nicht
        installiert« war die alte Meldung — sie nannte ein Programm,
        das der Anwender gar nicht wollte."""
        with self.assertRaises(modul.AktionGescheitert) as fehler:
            self._gerufen(set())
        text = str(fehler.exception)
        self.assertIn("xdg-email", text)
        self.assertIn("eingestellt", text)

    def test_der_pfad_geht_unverfaelscht_durch(self):
        """Ein Dateiname mit Leerzeichen darf die Argumentliste nicht
        zerlegen."""
        rufe = self._gerufen({"xdg-email"})
        self.assertEqual(rufe[0][2], "/tmp/scan.pdf")


if __name__ == "__main__":
    unittest.main()


class TestTexterkennungNurBeiPdf(WerkstattTest):
    """Die Texterkennung wirkt nur dort, wo ein PDF entsteht.

    Stephans Frage am 01.12.2026 — »und dann Auto Scan drücken?« —
    zeigte, dass die Oberfläche das nicht sagte. Wer den Haken setzt,
    darf annehmen, dass er für alles gilt.
    """

    def setUp(self):
        super().setUp()
        self.einstellungen.texterkennung = True

    def test_bilddatei_bekommt_keine_texterkennung(self):
        w = self.werkstatt()
        w.fuehre_aus("scan_datei")
        self.assertEqual(self.erkannt, [])

    def test_pdf_abschluss_bekommt_texterkennung(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(len(self.erkannt), 1)

    def test_anhang_an_thunderbird_bekommt_texterkennung(self):
        with mock.patch("scansuite.ausfuehrung.finde", return_value="/usr/bin/thunderbird"):
            self.werkstatt().fuehre_aus("an_thunderbird")
        self.assertEqual(len(self.erkannt), 1)

    def test_die_erklaerungen_sagen_es(self):
        from scansuite import aktionen
        self.assertIn("keinen Text tragen",
                      aktionen.SCAN_DATEI.erklaerung)
        self.assertIn("Texterkennung",
                      aktionen.PDF_ABSCHLIESSEN.erklaerung)


class TestTexterkennungMeldetScheitern(WerkstattTest):
    """Ein gescheiterter Erkennungslauf darf nicht als Erfolg
    durchgehen.

    Am 01.12.2026 genau so passiert: ocrmypdf wurde nie aufgerufen,
    weil es nicht im Suchpfad lag — und die Meldung lautete trotzdem
    »1 Seite gespeichert«. Ein PDF ohne Textebene sieht aus wie eines
    mit; wer es nicht erfährt, sucht Monate später vergeblich darin.
    """

    def setUp(self):
        super().setUp()
        self.einstellungen.texterkennung = True

    def test_gelungene_erkennung_steht_in_der_meldung(self):
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        self.assertIn("durchsuchbar",
                      str(w.fuehre_aus("pdf_abschliessen")))

    def test_gescheiterte_erkennung_steht_in_der_meldung(self):
        w = Werkstatt(self.einstellungen, scanne=self._scanne,
                      texterkennung=lambda pfad, sprache: False)
        w.fuehre_aus("pdf_anhaengen")
        meldung = str(w.fuehre_aus("pdf_abschliessen"))
        self.assertIn("gescheitert", meldung)
        # Die Datei ist trotzdem da - das PDF zu verlieren wäre
        # schlimmer als eine fehlende Textebene.
        self.assertEqual(len(self.dateien), 1)

    def test_ohne_texterkennung_schweigt_die_meldung(self):
        self.einstellungen.texterkennung = False
        w = self.werkstatt()
        w.fuehre_aus("pdf_anhaengen")
        meldung = str(w.fuehre_aus("pdf_abschliessen"))
        self.assertNotIn("durchsuchbar", meldung)
        self.assertNotIn("gescheitert", meldung)

    def test_programme_werden_in_der_eigenen_umgebung_gesucht(self):
        """ocrmypdf liegt auf Arch in der venv, nicht im Suchpfad."""
        import scansuite.ausfuehrung as a
        from scansuite.texterkennung import finde
        self.assertIs(a.finde, finde)


class TestInCloud(WerkstattTest):
    """Hochladen — und was passiert, wenn es nicht geht."""

    def setUp(self):
        super().setUp()
        from scansuite import cloud
        self.cloud = cloud
        self.einstellungen.cloud_art = cloud.ORDNER
        self.einstellungen.cloud_ordner = "/irgendwo/Wolke"

    def test_die_datei_geht_hoch(self):
        ergebnis = self.werkstatt().fuehre_aus("in_cloud")
        self.assertEqual(len(self.hochgeladen), 1)
        name, art, ziel = self.hochgeladen[0]
        self.assertEqual((art, ziel), (self.cloud.ORDNER, "/irgendwo/Wolke"))
        self.assertIn("wolke:", str(ergebnis))

    def test_sie_liegt_auch_im_zielordner(self):
        """**Beides.** Wer die Cloud später aufräumt, hat sonst nichts
        mehr — und der Zielordner ist der Ort, an dem man sucht."""
        self.werkstatt().fuehre_aus("in_cloud")
        self.assertEqual(len(self.dateien), 1)
        self.assertTrue(self.dateien[0].endswith(".pdf"))

    def test_ohne_eingerichtete_cloud_wird_das_gesagt(self):
        self.einstellungen.cloud_art = ""
        with self.assertRaises(AktionGescheitert) as gefangen:
            self.werkstatt().fuehre_aus("in_cloud")
        self.assertIn("keine Cloud eingerichtet", str(gefangen.exception))

    def test_ein_gescheiterter_upload_nennt_die_liegende_datei(self):
        """Sonst scannt der Anwender ein zweites Mal — das Blatt liegt
        ja noch im Gerät."""
        def kaputt(_datei, _art, _ziel):
            raise self.cloud.CloudFehler("Server weg")

        with self.assertRaises(AktionGescheitert) as gefangen:
            self.werkstatt(lade_hoch=kaputt).fuehre_aus("in_cloud")
        text = str(gefangen.exception)
        self.assertIn("Server weg", text)
        self.assertIn("nicht verloren", text)
        # Und sie liegt wirklich da.
        self.assertEqual(len(self.dateien), 1)

    def test_texterkennung_wirkt_vor_dem_hochladen(self):
        """Ein PDF ohne Textebene in der Cloud lässt sich dort nicht
        nachbessern."""
        self.einstellungen.texterkennung = True
        self.werkstatt().fuehre_aus("in_cloud")
        self.assertEqual(len(self.erkannt), 1)


class TestSendenFragen(WerkstattTest):
    """Die aufgeteilte Sendetaste."""

    def _mit_antwort(self, antwort):
        self.gefragt = []

        def fragen(datei):
            self.gefragt.append(Path(datei).name)
            return antwort

        return self.werkstatt(frage_senden=fragen)

    def test_mail_gewaehlt(self):
        from scansuite.ausfuehrung import PER_MAIL
        ergebnis = self._mit_antwort(PER_MAIL).fuehre_aus("senden_fragen")
        self.assertEqual(len(self.gemailt), 1)
        self.assertEqual(self.hochgeladen, [])
        self.assertIn("Anhang", str(ergebnis))

    def test_cloud_gewaehlt(self):
        from scansuite.ausfuehrung import IN_DIE_CLOUD
        from scansuite import cloud
        self.einstellungen.cloud_art = cloud.ORDNER
        self.einstellungen.cloud_ordner = "/w"
        ergebnis = self._mit_antwort(IN_DIE_CLOUD).fuehre_aus("senden_fragen")
        self.assertEqual(len(self.hochgeladen), 1)
        self.assertEqual(self.gemailt, [])
        self.assertIn("Cloud", str(ergebnis))

    def test_abgelegt_gewaehlt(self):
        from scansuite.ausfuehrung import NUR_ABLEGEN
        ergebnis = self._mit_antwort(NUR_ABLEGEN).fuehre_aus("senden_fragen")
        self.assertEqual((self.gemailt, self.hochgeladen), ([], []))
        self.assertIn("Zielordner", str(ergebnis))

    def test_gefragt_wird_mit_dem_dateinamen(self):
        """Der Dialog muss sagen können, um welchen Scan es geht."""
        from scansuite.ausfuehrung import NUR_ABLEGEN
        self._mit_antwort(NUR_ABLEGEN).fuehre_aus("senden_fragen")
        self.assertEqual(len(self.gefragt), 1)
        self.assertTrue(self.gefragt[0].endswith(".pdf"))

    def test_gescannt_wird_vor_der_frage(self):
        """Wer am Gerät drückt, erwartet, dass der Scanner losfährt —
        ein stillstehendes Gerät sieht nach einem Defekt aus."""
        stand = []

        def fragen(datei):
            stand.append((self.gescannt, Path(datei).is_file()))
            return None

        self.werkstatt(frage_senden=fragen).fuehre_aus("senden_fragen")
        self.assertEqual(stand, [(1, True)])

    def test_ohne_oberflaeche_wird_abgelegt(self):
        """Läuft SCANSuite ohne Fenster, kann niemand fragen."""
        ergebnis = self.werkstatt().fuehre_aus("senden_fragen")
        self.assertEqual((self.gemailt, self.hochgeladen), ([], []))
        self.assertIn("Zielordner", str(ergebnis))

    def test_eine_klemmende_nachfrage_nimmt_den_scan_nicht_mit(self):
        """Die Datei liegt zu dem Zeitpunkt längst im Zielordner."""
        def kaputt(_datei):
            raise RuntimeError("Dialog zerbrochen")

        ergebnis = self.werkstatt(frage_senden=kaputt).fuehre_aus(
            "senden_fragen")
        self.assertIn("Zielordner", str(ergebnis))
        self.assertEqual(len(self.dateien), 1)

    def test_keine_antwort_heisst_ablegen(self):
        """`None` ist das, was bei Zeitablauf zurückkommt."""
        ergebnis = self._mit_antwort(None).fuehre_aus("senden_fragen")
        self.assertIn("Zielordner", str(ergebnis))

    def test_thunderbird_ist_keine_voraussetzung(self):
        """**Sonst scheitert die Taste, bevor gefragt wurde** — auch
        bei jemandem, der die Cloud wählen wollte."""
        from scansuite import aktionen
        self.assertEqual(aktionen.SENDEN_FRAGEN.braucht, ())


class TestWelcherDrucker(unittest.TestCase):
    """**»Copy sendet irgendwas an /usr/bin/lp.«** — gemeldet am
    05.12.2026.

    Zwei Dinge fehlten. Welcher Drucker gemeint ist, stand nur in der
    Einstellungsdatei und nirgends in der Oberfläche. Und wer keinen
    Drucker hat, erfuhr das erst beim Tastendruck — aus einer Meldung
    von `lp`, die keine Erklärung enthält.
    """

    def setUp(self):
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_die_druckerliste_kommt_aus_lpstat(self):
        """Der Name steht vorn in der Zeile; der Rest ist übersetzt
        und damit nicht verlässlich auswertbar."""
        class Fertig:
            returncode = 0
            stdout = ("HL-L2350DW_series akzeptiert Anfragen seit …\n"
                      "PDF akzeptiert Anfragen seit …\n").encode()

        with mock.patch.object(modul, "finde", lambda n: "/usr/bin/lpstat"), \
             mock.patch.object(modul.subprocess, "run",
                               return_value=Fertig()):
            self.assertEqual(modul.drucker_liste(),
                             ["HL-L2350DW_series", "PDF"])

    def test_ohne_lpstat_eine_leere_liste(self):
        """**Kein Fehler, sondern die Lage auf einem Rechner ohne
        CUPS.** Die Oberfläche kann damit umgehen."""
        with mock.patch.object(modul, "finde", lambda n: None):
            self.assertEqual(modul.drucker_liste(), [])

    def test_ein_scheiterndes_lpstat_wirft_nicht(self):
        with mock.patch.object(modul, "finde", lambda n: "/usr/bin/lpstat"), \
             mock.patch.object(modul.subprocess, "run",
                               side_effect=OSError("weg")):
            self.assertEqual(modul.drucker_liste(), [])

    def test_ohne_drucker_wird_erklaert_was_zu_tun_ist(self):
        """**Und wo der Scan geblieben ist.** Ein Anwender, dessen
        Taste nichts tut, soll nicht raten müssen, ob das Blatt
        umsonst durchgelaufen ist."""
        with mock.patch.object(modul, "drucker_liste", lambda: []), \
             mock.patch.object(modul, "finde", lambda n: "/usr/bin/lp"):
            with self.assertRaises(AktionGescheitert) as fehler:
                modul._an_drucker("/tmp/scan.pdf")
        text = str(fehler.exception)
        self.assertIn("kein Drucker eingerichtet", text)
        self.assertIn("localhost:631", text)
        self.assertIn("Scannen und ablegen", text)

    def test_ein_falscher_druckername_nennt_die_vorhandenen(self):
        """Ein Tippfehler in der Einstellungsdatei soll sich selbst
        erklären."""
        with mock.patch.object(modul, "drucker_liste",
                               lambda: ["Brother", "PDF"]), \
             mock.patch.object(modul, "finde", lambda n: "/usr/bin/lp"):
            with self.assertRaises(AktionGescheitert) as fehler:
                modul._an_drucker("/tmp/scan.pdf", "Tippfehler")
        text = str(fehler.exception)
        self.assertIn("Tippfehler", text)
        self.assertIn("Brother, PDF", text)

    def test_ohne_lp_wird_das_paket_genannt(self):
        """Drei Distributionen, zwei Paketnamen."""
        with mock.patch.object(modul, "finde", lambda n: None):
            with self.assertRaises(AktionGescheitert) as fehler:
                modul._an_drucker("/tmp/scan.pdf")
        self.assertIn("cups-client", str(fehler.exception))
