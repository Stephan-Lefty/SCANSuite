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
