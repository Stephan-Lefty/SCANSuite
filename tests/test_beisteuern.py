"""Prüft, was ein Profil mitnimmt, wenn es das Haus verlässt.

**Der wichtigste Teil dieser Datei ist der erste.** Alles andere ließe
sich beim nächsten Mal nachbessern; was einmal in einem öffentlichen
Issue steht, steht dort. Deshalb wird nicht geprüft, ob der Text
schön ist, sondern ob er etwas enthält, das niemanden angeht.
"""

import json
import unittest
import urllib.parse

from scansuite import beisteuern as b
from scansuite import eigeneprofile
from scansuite.tasten import profile


def profil(**abweichend):
    daten = eigeneprofile._als_dict(profile.LIDE400, 0x1912, 0x04A9)
    daten.update(abweichend)
    return daten


class TestNichtsPersoenliches(unittest.TestCase):
    """Was nicht hinausgehen darf — geprüft, nicht behauptet."""

    def test_ein_echtes_profil_ist_unbedenklich(self):
        self.assertEqual(b.pruefe_unbedenklich(profil()), [])

    def test_keine_seriennummer_im_format(self):
        """Das Profilformat sieht gar keine vor — hier festgehalten,
        damit es so bleibt, wenn jemand ein Feld hinzufügt."""
        self.assertNotIn("seriennummer", b.ERLAUBTE_FELDER)
        self.assertNotIn("seriennummer", json.dumps(profil()))

    def test_eine_mailadresse_wird_beanstandet(self):
        gefunden = b.pruefe_unbedenklich(
            profil(anmerkung="Fragen an wer@beispiel.de"))
        self.assertTrue(any("Mailadresse" in g for g in gefunden))

    def test_ein_benutzerpfad_wird_beanstandet(self):
        gefunden = b.pruefe_unbedenklich(
            profil(bezeichnung="Scanner aus /home/stephan/geraete"))
        self.assertTrue(any("Benutzerordner" in g for g in gefunden))

    def test_eine_seriennummer_wird_beanstandet(self):
        gefunden = b.pruefe_unbedenklich(profil(anmerkung="Gerät AB123456"))
        self.assertTrue(any("Seriennummer" in g for g in gefunden))

    def test_auch_in_den_tastennamen_wird_gesucht(self):
        """Dort tippt jemand von Hand — da landet am ehesten etwas."""
        daten = profil()
        daten["tasten"][0]["name"] = "PDF (stephan@beispiel.de)"
        gefunden = b.pruefe_unbedenklich(daten)
        self.assertTrue(any("Taste 1" in g for g in gefunden))

    def test_beanstandetes_geht_nicht_hinaus(self):
        """**Und wird nicht stillschweigend entfernt.** Was wegfiele,
        wüsste der Benutzer sonst nicht — es ist seine Entscheidung."""
        with self.assertRaises(b.NichtUnbedenklich) as gefangen:
            b.als_text(profil(anmerkung="wer@beispiel.de"))
        self.assertIn("Mailadresse", str(gefangen.exception))

    def test_unbekannte_felder_bleiben_zu_hause(self):
        """**Eine Erlaubnisliste, keine Verbotsliste.** Kommt dem
        Format später ein Feld hinzu, landet es nicht versehentlich
        im Netz."""
        daten = profil(seriennummer="A1B2C3", zielordner="/home/x/Scans")
        rein = b.saubere_daten(daten)
        self.assertNotIn("seriennummer", rein)
        self.assertNotIn("zielordner", rein)
        self.assertNotIn("A1B2C3", b.als_text(daten))

    def test_auch_in_den_tasten_wird_gefiltert(self):
        daten = profil()
        daten["tasten"][0]["notiz"] = "/home/stephan"
        self.assertNotIn("/home/stephan", b.als_text(daten))

    def test_github_adressen_sind_erlaubt(self):
        """Sonst beanstandet sich das eigene Repo selbst."""
        self.assertEqual(
            b.pruefe_unbedenklich(
                profil(anmerkung="Siehe https://github.com/x/y")), [])


class TestText(unittest.TestCase):

    def test_der_titel_nennt_das_geraet(self):
        self.assertIn("CanoScan LiDE 400", b.titel(profil()))

    def test_ohne_bezeichnung_kein_leerer_titel(self):
        self.assertIn("Unbekannt", b.titel(profil(bezeichnung="")))

    def test_die_tasten_stehen_in_ihrer_reihenfolge(self):
        """Die Reihenfolge ist eine Zusage, keine Nebensache — wer das
        Profil übernimmt, muss sie sehen."""
        text = b.rumpf(profil())
        stellen = [text.index("1. PDF"), text.index("4. COPY"),
                   text.index("5. SEND")]
        self.assertEqual(stellen, sorted(stellen))

    def test_das_profil_steckt_als_json_darin(self):
        text = b.rumpf(profil())
        anfang = text.index("```json") + 7
        ende = text.index("```", anfang)
        gelesen = json.loads(text[anfang:ende])
        self.assertEqual(gelesen["kennung"], "lide400")

    def test_die_usb_kennung_steht_lesbar_da(self):
        self.assertIn("04a9:1912", b.rumpf(profil()))

    def test_die_fassung_wird_genannt(self):
        """Damit sich eine Meldung von vor drei Fassungen einordnen
        lässt."""
        self.assertIn("0.1.1", b.rumpf(profil(), "0.1.1"))

    def test_ohne_tasten_steht_das_auch_da(self):
        text = b.rumpf(profil(tasten=[]))
        self.assertIn("keine Tasten", text)


class TestAdressen(unittest.TestCase):

    def test_beide_wege_tragen_denselben_text(self):
        """**Der Dialog zeigt eine Vorschau.** Gäbe es zwei Fassungen,
        zeigte er etwas anderes, als er verschickt."""
        daten = profil()
        mail = urllib.parse.parse_qs(
            urllib.parse.urlparse(b.mail_adresse(daten)).query)["body"][0]
        issue = urllib.parse.parse_qs(
            urllib.parse.urlparse(b.issue_adresse(daten)).query)["body"][0]
        self.assertEqual(mail, issue)
        self.assertEqual(mail, b.rumpf(daten))

    def test_die_mail_geht_an_die_richtige_adresse(self):
        self.assertTrue(
            b.mail_adresse(profil()).startswith("mailto:" + b.MAILADRESSE))

    def test_der_betreff_steht_fest(self):
        """Fest, damit sich die Zuschriften von selbst sortieren."""
        felder = urllib.parse.parse_qs(
            urllib.parse.urlparse(b.mail_adresse(profil())).query)
        self.assertEqual(felder["subject"][0], b.MAILBETREFF)

    def test_das_issue_bekommt_eine_marke(self):
        felder = urllib.parse.parse_qs(
            urllib.parse.urlparse(b.issue_adresse(profil())).query)
        self.assertEqual(felder["labels"][0], b.MARKE)

    def test_zu_lange_meldungen_bekommen_keine_mailadresse(self):
        """**Lieber kein Knopf als eine abgeschnittene Meldung** — die
        sieht vollständig aus."""
        viele = [{"code": n, "name": "Taste mit langem Namen %d" % n,
                  "knopf": 1} for n in range(1, 60)]
        self.assertEqual(b.mail_adresse(profil(tasten=viele)), "")

    def test_ein_mittleres_profil_passt_noch_ins_issue(self):
        viele = [{"code": n, "name": "Taste %d" % n, "knopf": 1}
                 for n in range(1, 40)]
        self.assertTrue(b.issue_adresse(profil(tasten=viele)))

    def test_umlaute_werden_kodiert(self):
        adresse = b.mail_adresse(profil())
        self.assertNotIn("ä", adresse)
        self.assertIn("Ger%C3%A4t", adresse)


class TestDateiname(unittest.TestCase):

    def test_aus_der_bezeichnung(self):
        self.assertEqual(b.dateiname(profil()),
                         "Canon-CanoScan-LiDE-400.json")

    def test_schraegstriche_landen_nicht_im_namen(self):
        """Sonst schreibt das Speichern in ein fremdes Verzeichnis."""
        name = b.dateiname(profil(bezeichnung="../../etc/passwd"))
        self.assertNotIn("/", name)
        self.assertNotIn("..", name)

    def test_ohne_bezeichnung_ein_name_der_geht(self):
        self.assertEqual(b.dateiname(profil(bezeichnung="")), "profil.json")


class TestGepruefteListe(unittest.TestCase):
    """Die Auswahl im Assistenten."""

    def test_nur_bestaetigte_stehen_drin(self):
        """Ungeprüfte Vermutungen neben gemessenen Geräten sagen dem
        Suchenden das Falsche."""
        for p in profile.geprueft():
            self.assertTrue(p.bestaetigt, p.kennung)

    def test_die_lide400_ist_dabei(self):
        self.assertIn(profile.LIDE400, profile.geprueft())

    def test_sortiert_nach_hersteller_dann_typ(self):
        schluessel = [(p.hersteller.casefold(), p.typ.casefold())
                      for p in profile.geprueft()]
        self.assertEqual(schluessel, sorted(schluessel))

    def test_der_typ_laesst_den_hersteller_weg(self):
        """In einer nach Hersteller gruppierten Liste stünde er sonst
        zweimal: »Canon → Canon CanoScan LiDE 400«."""
        self.assertEqual(profile.LIDE400.typ, "CanoScan LiDE 400")

    def test_gruppen_fassen_jeden_hersteller_einmal(self):
        namen = [h for h, _ in profile.nach_hersteller()]
        self.assertEqual(len(namen), len(set(namen)))

    def test_jede_gruppe_hat_eintraege(self):
        for _hersteller, liste in profile.nach_hersteller():
            self.assertTrue(liste)

    def test_alle_profile_haben_einen_hersteller(self):
        for p in profile.ALLE_PROFILE:
            self.assertTrue(p.hersteller, p.kennung)


if __name__ == "__main__":
    unittest.main()


class TestGeraetelisteImReadme(unittest.TestCase):
    """**Damit die Tabelle nicht veraltet.**

    Ein geprüftes Gerät, das im Programm steht und im README fehlt,
    findet niemand — und wer vor der Installation nachsieht, ob sein
    Scanner dabei ist, liest das README, nicht den Quelltext.
    """

    def _readme(self, name):
        from pathlib import Path
        pfad = Path(__file__).resolve().parent.parent / name
        return pfad.read_text(encoding="utf-8")

    def test_jedes_geprüfte_geraet_steht_im_readme(self):
        for datei in ("README.md", "README.en.md"):
            text = self._readme(datei)
            for p in profile.geprueft():
                with self.subTest(datei=datei, geraet=p.typ):
                    self.assertIn(p.typ, text)
                    self.assertIn(p.hersteller, text)

    def test_im_readme_steht_kein_ungepruefte_geraet_als_geprueft(self):
        """Die Tabelle führt nur, was nachgemessen ist."""
        import re
        for datei in ("README.md", "README.en.md"):
            text = self._readme(datei)
            # Die Zeilen der Gerätetabelle: »| Canon | Modell | … |«
            tabelle = re.findall(r"^\| (Canon|HP|Epson|Brother) \| ([^|]+)\|",
                                 text, re.MULTILINE)
            genannt = {typ.strip() for _hersteller, typ in tabelle}
            geprueft = {p.typ for p in profile.geprueft()}
            with self.subTest(datei=datei):
                self.assertEqual(genannt, geprueft)


class TestProfildateien(unittest.TestCase):
    """Die Profile liegen als Dateien, nicht als Python.

    **Bis zum 02.12.2026 war das anders**, obwohl der Modulkopf schon
    damals »Daten, nicht Code« versprach. Ein beigesteuertes Profil
    hätte jemand von Hand übersetzen müssen.
    """

    def test_jedes_profil_hat_eine_datei(self):
        dateien = {p.stem for p in profile.PROFILORDNER.glob("*.json")}
        self.assertEqual({p.kennung for p in profile.ALLE_PROFILE}, dateien)

    def test_die_dateien_sind_lesbares_json(self):
        for datei in profile.PROFILORDNER.glob("*.json"):
            with self.subTest(datei=datei.name):
                daten = json.loads(datei.read_text(encoding="utf-8"))
                self.assertEqual(daten.get("fassung"),
                                 profile.DATEIFASSUNG)
                self.assertEqual(daten.get("kennung"), datei.stem)

    def test_eine_kaputte_datei_verhindert_den_start_nicht(self):
        """Ein Profil ist eine Bequemlichkeit, keine Voraussetzung.
        Ohne das passende greift GENERISCH."""
        import logging
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as ordner:
            heil = profile.PROFILORDNER / "lide400.json"
            Path(ordner, "lide400.json").write_text(
                heil.read_text(encoding="utf-8"), encoding="utf-8")
            Path(ordner, "kaputt.json").write_text("{kein json",
                                                   encoding="utf-8")
            logging.disable(logging.CRITICAL)
            try:
                geladen = profile.lade_profile(ordner)
            finally:
                logging.disable(logging.NOTSET)
        self.assertEqual([p.kennung for p in geladen], ["lide400"])

    def test_eine_fremde_fassung_wird_uebergangen(self):
        """Lieber kein Profil als eines, das halb gelesen wurde."""
        import logging
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as ordner:
            Path(ordner, "neu.json").write_text(
                json.dumps({"fassung": 99, "kennung": "neu",
                            "bezeichnung": "Aus der Zukunft",
                            "art": "tastenbyte"}), encoding="utf-8")
            logging.disable(logging.CRITICAL)
            try:
                self.assertEqual(profile.lade_profile(ordner), ())
            finally:
                logging.disable(logging.NOTSET)

    def test_ein_leerer_ordner_ist_kein_absturz(self):
        import logging
        import tempfile
        with tempfile.TemporaryDirectory() as ordner:
            logging.disable(logging.CRITICAL)
            try:
                self.assertEqual(profile.lade_profile(ordner), ())
            finally:
                logging.disable(logging.NOTSET)

    def test_die_konstanten_zeigen_auf_die_geladenen(self):
        """21 Stellen im Code benutzen sie — sie müssen dieselben
        sein, nicht nur gleich heißen."""
        self.assertIs(profile.LIDE400, profile.NACH_KENNUNG["lide400"])
        self.assertIs(profile.GENERISCH, profile.NACH_KENNUNG["generisch"])

    def test_die_profile_stehen_in_der_paketliste(self):
        """**Sonst fehlen sie beim Anwender.** Auf einem Rechner mit
        Quelltext fällt das nie auf; genau so ist in MailBurg einmal
        die AppStream-Datei liegengeblieben."""
        from pathlib import Path
        toml = (Path(__file__).resolve().parent.parent
                / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("geraeteprofile/*.json", toml)

    def test_die_datei_heisst_wie_die_kennung(self):
        """Steht so in scansuite/geraeteprofile/README.md."""
        for datei in profile.PROFILORDNER.glob("*.json"):
            daten = json.loads(datei.read_text(encoding="utf-8"))
            with self.subTest(datei=datei.name):
                self.assertEqual(datei.stem, daten["kennung"])

    def test_bestaetigte_profile_haben_tasten(self):
        """Ein geprüftes Gerät ohne Tastennamen wäre eine leere
        Zusage — in der Auswahlliste stünde es trotzdem."""
        for p in profile.geprueft():
            with self.subTest(geraet=p.kennung):
                self.assertTrue(p.tasten)

    def test_der_ordner_hat_eine_anleitung(self):
        """Wer ein Profil einpflegt, soll nicht raten müssen, welche
        Felder die Zuschrift nicht mitbringt."""
        anleitung = profile.PROFILORDNER / "README.md"
        self.assertTrue(anleitung.is_file())
        text = anleitung.read_text(encoding="utf-8")
        for feld in ("fassung", "bestaetigt", "hersteller", "produkte"):
            self.assertIn(feld, text)


class TestZuschriftenBleibenDraussen(unittest.TestCase):
    """Rohe Zuschriften liegen **außerhalb** des Repos.

    Sie stammen von fremden Rechnern; in einer Gerätebezeichnung kann
    stehen, was jemand von Hand eingetippt hat. Was einmal in einem
    öffentlichen Repo steht, steht dort — auch in der Historie. Ein
    Ordner im Repo wäre nur eine `.gitignore` weit von einem Unfall
    entfernt.

    Abgelegt werden sie neben dem Repo, wie die Release-Texte.
    """

    def test_im_profilordner_liegen_nur_dateien(self):
        """Kein Unterordner, in dem etwas liegenbleiben könnte."""
        unterordner = [p.name for p in profile.PROFILORDNER.iterdir()
                       if p.is_dir()]
        self.assertEqual(unterordner, [])

    def test_der_lader_steigt_nicht_in_unterordner(self):
        """Hier festgehalten, falls jemand `glob` zu `rglob` macht:
        Dann würde eine ungeprüfte Zuschrift zum Profil."""
        import logging
        import tempfile
        from pathlib import Path as P
        self.addCleanup(logging.disable, logging.NOTSET)
        logging.disable(logging.CRITICAL)
        with tempfile.TemporaryDirectory() as ordner:
            tief = P(ordner, "eingang")
            tief.mkdir()
            (tief / "zuschrift.json").write_text(json.dumps({
                "fassung": profile.DATEIFASSUNG, "kennung": "zuschrift",
                "bezeichnung": "Ungeprüft", "art": "tastenbyte",
                "produkte": [1]}), encoding="utf-8")
            self.assertEqual(profile.lade_profile(ordner), ())

    def test_das_paketmuster_erfasst_keine_unterordner(self):
        """`geraeteprofile/*.json` ist Absicht — hier festgehalten,
        damit niemand daraus `**/*.json` macht."""
        from pathlib import Path as P
        toml = (P(__file__).resolve().parent.parent
                / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("geraeteprofile/*.json", toml)
        self.assertNotIn("geraeteprofile/**", toml)
