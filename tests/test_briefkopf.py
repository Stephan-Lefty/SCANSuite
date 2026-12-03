"""Prüft, was SCANSuite aus einem Brieftext herausliest.

**Die Briefe hier sind nachgestellt**, mit erfundenen Firmen und
Anschriften. Echte Post gehört in kein öffentliches Repo, auch nicht
in einen Test — und sie wäre als Beleg ohnehin schwach: Entscheidend
ist, dass die *Formen* abgedeckt sind, in denen deutsche Briefe
auftreten.

Der Text ist so geschrieben, wie tesseract ihn liefert: Zeile für
Zeile in Leserichtung, ohne Spaltenwissen, mit den Leerzeichen des
Druckbilds.
"""

import unittest
from datetime import date

from scansuite import briefkopf

HEUTE = date(2026, 12, 3)

#: Ein Geschäftsbrief nach DIN 5008, wie er im Fensterumschlag kommt.
STADTWERKE = """Stadtwerke Musterstadt GmbH
Energieweg 12
12345 Musterstadt

Stadtwerke Musterstadt GmbH · Energieweg 12 · 12345 Musterstadt

Herrn
Max Beispiel
Lindenallee 7
12345 Musterstadt

Musterstadt, 27.11.2026

Jahresabrechnung Strom 2026

Kundennummer: 4711-0815
Zählernummer: 1 234 567

Sehr geehrter Herr Beispiel,

für den Abrechnungszeitraum 01.01.2026 bis 31.10.2026 ergibt sich ein
Guthaben von 142,50 EUR. Die Auszahlung erfolgt bis zum 15.12.2026 auf
das uns bekannte Konto.

Mit freundlichen Grüßen
Stadtwerke Musterstadt GmbH
"""

#: Eine Rechnung mit mehreren Daten — der Fall, an dem eine naive
#: Erkennung scheitert.
RECHNUNG = """Mustermann Haustechnik GmbH & Co. KG
Handwerkerring 3
54321 Musterdorf
Telefon 01234 / 56789-0
www.mustermann-haustechnik.de

Rechnung Nr. 2026-4455

Rechnungsdatum: 18.11.2026
Leistungsdatum: 05.11.2026
Fällig bis: 02.12.2026

Herrn Max Beispiel
Lindenallee 7
12345 Musterstadt

Sehr geehrter Herr Beispiel,

wir berechnen Ihnen die Wartung der Heizungsanlage.

Zahlbar ohne Abzug bis zum 02.12.2026.

USt-IdNr. DE123456789 · HRA 9876
"""

#: Behördenpost. Keine Rechtsform, keine Webadresse im Kopf.
FINANZAMT = """Finanzamt Musterstadt
Steuernummer 123/456/78901

Finanzamt Musterstadt · Amtsstraße 1 · 12345 Musterstadt

Herrn
Max Beispiel
Lindenallee 7
12345 Musterstadt

Datum: 20.11.2026

Bescheid über Einkommensteuer für 2025

Festsetzung und Abrechnung

Der Betrag ist fällig am 28.12.2026.
"""

#: Ein Briefkopf, der nur aus einem Logo besteht. tesseract liest vom
#: Bild nichts, erst die Fußzeile nennt den Absender.
NUR_LOGO = """Herrn
Max Beispiel
Lindenallee 7
12345 Musterstadt

15. November 2026

Ihre Anfrage vom 10.11.2026

Sehr geehrter Herr Beispiel,

vielen Dank für Ihr Interesse.

www.beispielwerke.de
"""

#: Ein Privatbrief: keine Rechtsform, keine Einrichtung, nichts.
#: Hier soll die Erkennung aufgeben statt zu raten.
PRIVATBRIEF = """Liebe Grüße aus dem Urlaub!

Wir sind gut angekommen und das Wetter ist herrlich.
Bis bald, wir melden uns wenn wir zurück sind.

Deine Tante
"""


class TestDatum(unittest.TestCase):

    def test_ort_und_datum_gewinnt(self):
        """»Musterstadt, 27.11.2026« ist die Datumszeile nach DIN 5008
        — stärker als jedes andere Datum im Brief."""
        datum, _, _ = briefkopf.finde_datum(STADTWERKE, heute=HEUTE)
        self.assertEqual(datum, date(2026, 11, 27))

    def test_rechnungsdatum_nicht_faelligkeit(self):
        """**Der teuerste Fehler, der hier möglich ist.** Wer das
        Fälligkeitsdatum nimmt, benennt die Rechnung nach dem Tag, an
        dem er zahlen muss — und findet sie nie wieder."""
        datum, _, _ = briefkopf.finde_datum(RECHNUNG, heute=HEUTE)
        self.assertEqual(datum, date(2026, 11, 18))

    def test_behoerde_mit_signalwort(self):
        datum, _, _ = briefkopf.finde_datum(FINANZAMT, heute=HEUTE)
        self.assertEqual(datum, date(2026, 11, 20))

    def test_ausgeschriebener_monat(self):
        datum, _, _ = briefkopf.finde_datum(NUR_LOGO, heute=HEUTE)
        self.assertEqual(datum, date(2026, 11, 15))

    def test_zukunft_wird_verworfen(self):
        """Ein Briefdatum liegt nie in der Zukunft. Diese Regel
        sortiert die meisten Fälligkeitsdaten aus, noch bevor die
        Signalwörter zum Zug kommen."""
        self.assertEqual(
            briefkopf.daten_in_zeile("Fällig am 31.12.2026", HEUTE), [])

    def test_unmoegliche_tage_fallen_weg(self):
        """31.02. gibt es nicht — tesseract hat sich verlesen."""
        self.assertEqual(
            briefkopf.daten_in_zeile("31.02.2026", HEUTE), [])

    def test_gesperrter_druck(self):
        """Was tesseract aus »01. 12. 2026« macht, ist immer noch ein
        Datum."""
        self.assertEqual(
            briefkopf.daten_in_zeile("Datum: 01. 12. 2026", HEUTE),
            [(date(2026, 12, 1), True)])

    def test_zweistelliges_jahr(self):
        self.assertEqual(
            briefkopf.daten_in_zeile("27.11.26", HEUTE),
            [(date(2026, 11, 27), True)])

    def test_iso_datum(self):
        self.assertEqual(
            briefkopf.daten_in_zeile("Stand 2026-11-27", HEUTE),
            [(date(2026, 11, 27), True)])

    def test_leistungsdatum_schlaegt_nicht_das_rechnungsdatum(self):
        """**Beide enthalten das Wort »datum«.** Bevor
        »Leistungsdatum« in die Gegenliste kam, bekamen beide Zeilen
        gleich viele Punkte, und das Richtige gewann nur, weil es eine
        Zeile höher stand. Beim nächsten Brief steht es eine Zeile
        tiefer."""
        rechnung, _ = briefkopf._datum_bewerten(
            "Rechnungsdatum: 18.11.2026", 6, 16)
        leistung, _ = briefkopf._datum_bewerten(
            "Leistungsdatum: 05.11.2026", 7, 16)
        self.assertGreater(rechnung, leistung)
        self.assertLess(leistung, briefkopf.SCHWELLE_DATUM)

    def test_geburtsdatum_ist_kein_briefdatum(self):
        punkte, _ = briefkopf._datum_bewerten("geboren am 04.05.1980", 1, 20)
        self.assertLess(punkte, briefkopf.SCHWELLE_DATUM)

    def test_ohne_datum_nichts(self):
        datum, _, kandidaten = briefkopf.finde_datum(PRIVATBRIEF, heute=HEUTE)
        self.assertIsNone(datum)
        self.assertEqual(kandidaten, ())

    def test_telefonnummer_ist_kein_datum(self):
        """»01234 / 56789-0« darf nicht als Datum durchgehen."""
        self.assertEqual(
            briefkopf.daten_in_zeile("Telefon 01234 / 56789-0", HEUTE), [])


class TestAbsender(unittest.TestCase):

    def test_rechtsform_im_briefkopf(self):
        absender, _ = briefkopf.finde_absender(STADTWERKE)
        self.assertEqual(absender, "Stadtwerke Musterstadt")

    def test_die_rechtsform_faellt_aus_dem_namen(self):
        """»GmbH« unterscheidet keine zwei Briefe und kostet in jedem
        Dateinamen vier Zeichen."""
        self.assertEqual(briefkopf._kuerzen("Mustermann Haustechnik GmbH"),
                         "Mustermann Haustechnik")
        self.assertEqual(
            briefkopf._kuerzen("Muster Energie GmbH & Co. KG"),
            "Muster Energie")

    def test_absenderzeile_wird_zerlegt(self):
        self.assertEqual(
            briefkopf._kuerzen(
                "Stadtwerke Musterstadt GmbH · Energieweg 12 · 12345 Ort"),
            "Stadtwerke Musterstadt")

    def test_tesseract_liest_den_trenner_als_bindestrich(self):
        """**Nur im echten Erkennungslauf zu sehen.** Aus
        »GmbH · Energieweg 12« wird beim Lesen »GmbH - Energieweg 12«:
        Der Mittelpunkt ist ein kleines Zeichen, und die Texterkennung
        macht daraus den naheliegenden Bindestrich. Am 03.12.2026an
        einem gerenderten Brief durch tesseract gesehen."""
        zeile = "Stadtwerke Musterstadt GmbH - Energieweg 12 - 12345 Ort"
        self.assertEqual(briefkopf._kuerzen(zeile), "Stadtwerke Musterstadt")
        punkte, gruende = briefkopf._absender_bewerten(zeile, 3, ())
        self.assertIn("Absenderzeile", gruende)
        self.assertGreaterEqual(punkte, briefkopf.SCHWELLE_ABSENDER)

    def test_bindestrich_im_namen_ist_kein_trenner(self):
        """Der Gegentest: Sonst wäre jedes »Müller-Lüdenscheidt« eine
        Absenderzeile und hieße hinterher nur noch »Müller«."""
        self.assertEqual(
            briefkopf._kuerzen("Müller-Lüdenscheidt Baustoffe GmbH"),
            "Müller-Lüdenscheidt Baustoffe")

    def test_absenderzeile_zieht_sich_nichts_selbst_ab(self):
        """In einer Absenderzeile *gehören* Straße und Ort dazu. Ohne
        die Ausnahme zöge sich die verlässlichste Zeile im Brief ihre
        eigenen Punkte wieder ab."""
        zeile = "Finanzamt Musterstadt · Amtsstraße 1 · 12345 Musterstadt"
        _, gruende = briefkopf._absender_bewerten(zeile, 3, ())
        self.assertNotIn("aber Straße", gruende)
        self.assertNotIn("aber Ortszeile", gruende)

    def test_behoerde_ohne_rechtsform(self):
        """Behördenpost trägt kein »GmbH« — und ist der Fall, in dem
        ein sprechender Dateiname am meisten hilft."""
        absender, _ = briefkopf.finde_absender(FINANZAMT)
        self.assertEqual(absender, "Finanzamt Musterstadt")

    def test_eigene_anschrift_wird_nie_absender(self):
        """**Die teuerste Verwechslung.** Die eigene Anschrift steht in
        jedem Brief, meist ordentlicher gesetzt als der Briefkopf. Wer
        sie nimmt, bekommt zwanzig Dateien mit dem eigenen Namen."""
        absender, _ = briefkopf.finde_absender(
            NUR_LOGO, eigene_anschrift=("Max Beispiel", "Lindenallee 7"))
        self.assertNotEqual(absender, "Max Beispiel")
        self.assertTrue(briefkopf._ist_eigene_anschrift(
            "Herrn Max Beispiel", ("Max Beispiel",)))

    def test_eigener_name_in_einer_firma_schuetzt_nicht(self):
        """**Der Schutz darf den richtigen Fund nicht wegwerfen.** Wer
        »Rösner« als eigenen Namen einträgt und Post von »Rösner &
        Partner GmbH« bekommt, soll den Absender trotzdem bekommen —
        entscheidend ist, ob die Zeile *überwiegend* die eigene
        Anschrift ist."""
        self.assertFalse(briefkopf._ist_eigene_anschrift(
            "Rösner & Partner GmbH, Musterweg 3", ("Rösner",)))
        absender, _ = briefkopf.finde_absender(
            "Rösner & Partner GmbH\nMusterweg 3\n12345 Musterstadt",
            eigene_anschrift=("Rösner",))
        self.assertEqual(absender, "Rösner & Partner")

    def test_logo_briefkopf_ueber_die_webadresse(self):
        """Ist der Kopf eine Grafik, liest tesseract ihn nicht — die
        Fußzeile mit der Webadresse ist dann die einzige Spur."""
        absender, _ = briefkopf.finde_absender(
            NUR_LOGO, eigene_anschrift=("Max Beispiel", "Lindenallee 7"))
        self.assertEqual(absender, "Beispielwerke")

    def test_privatbrief_gibt_auf(self):
        """**Lieber nichts als falsch.** Ohne Absender nimmt der
        Aufrufer das übliche Schema; ein falscher Name wäre eine Datei,
        die man nie wiederfindet."""
        absender, _ = briefkopf.finde_absender(PRIVATBRIEF)
        self.assertEqual(absender, "")

    def test_strasse_ist_kein_absender(self):
        punkte, _ = briefkopf._absender_bewerten("Energieweg 12", 1, ())
        self.assertLess(punkte, briefkopf.SCHWELLE_ABSENDER)

    def test_ortszeile_ist_kein_absender(self):
        punkte, _ = briefkopf._absender_bewerten("12345 Musterstadt", 2, ())
        self.assertLess(punkte, briefkopf.SCHWELLE_ABSENDER)

    def test_nummernzeile_ist_kein_absender(self):
        punkte, _ = briefkopf._absender_bewerten(
            "USt-IdNr. DE123456789", 1, ())
        self.assertLess(punkte, briefkopf.SCHWELLE_ABSENDER)

    def test_fliesstext_mit_rechtsform_wird_nicht_absender(self):
        """**Die Rechtsform im Satz ist keine Absenderangabe.** »wir
        haben die Muster GmbH beauftragt« bekäme sechs Punkte für das
        »GmbH« — und die Firma steht dort, weil der Brief von ihr
        *spricht*, nicht weil er von ihr kommt."""
        satz = "wir haben die Muster GmbH mit der Wartung beauftragt."
        self.assertTrue(briefkopf._ist_fliesstext(satz))
        # Aus dem Rennen, nicht nur mit Abzug: Als Abzug ergab es genau
        # die Schwelle, und der Satz wäre durchgegangen.
        punkte, gruende = briefkopf._absender_bewerten(satz, 1, ())
        self.assertIsNone(punkte)
        self.assertIn("Fließtext", gruende)

    def test_kurzer_firmenname_ist_kein_fliesstext(self):
        """Der Gegentest: Die Fließtext-Regel darf echte Namen nicht
        treffen. »Muster AG« hat zwei Wörter — daran lässt sich kein
        Großschreibungsanteil messen."""
        for name in ("Muster AG", "Stadtwerke Musterstadt GmbH",
                     "Finanzamt Musterstadt", "Mustermann Haustechnik "
                     "GmbH & Co. KG"):
            with self.subTest(name=name):
                self.assertFalse(briefkopf._ist_fliesstext(name))

    def test_ag_nicht_in_jedem_tag(self):
        """Ohne Wortgrenze fände »AG« jedes »Tag« und »SE« jede
        »Messe«."""
        self.assertIsNone(briefkopf._rechtsform("Guten Tag"))
        self.assertIsNone(briefkopf._rechtsform("Zur Messe in Musterstadt"))
        self.assertEqual(briefkopf._rechtsform("Muster AG"), "AG")

    def test_langer_name_wird_gekappt(self):
        lang = ("Gemeinsame Einrichtung der Berufsgenossenschaften "
                "für Feinmechanik und Werkzeugbau")
        gekuerzt = briefkopf._kuerzen(lang)
        self.assertLessEqual(len(gekuerzt), briefkopf.HOECHSTLAENGE)
        # Nicht mitten im Wort abgeschnitten.
        self.assertTrue(lang.startswith(gekuerzt))
        self.assertNotIn("  ", gekuerzt)


class TestGanzerBrief(unittest.TestCase):
    """Was am Ende als Dateiname taugt."""

    def _lies(self, text):
        return briefkopf.lies(
            text, eigene_anschrift=("Max Beispiel", "Lindenallee 7"),
            heute=HEUTE)

    def test_stadtwerke(self):
        brief = self._lies(STADTWERKE)
        self.assertTrue(brief.taugt)
        self.assertEqual(brief.absender, "Stadtwerke Musterstadt")
        self.assertEqual(brief.datum, date(2026, 11, 27))

    def test_rechnung(self):
        brief = self._lies(RECHNUNG)
        self.assertTrue(brief.taugt)
        self.assertEqual(brief.absender, "Mustermann Haustechnik")
        self.assertEqual(brief.datum, date(2026, 11, 18))

    def test_finanzamt(self):
        brief = self._lies(FINANZAMT)
        self.assertTrue(brief.taugt)
        self.assertEqual(brief.absender, "Finanzamt Musterstadt")
        self.assertEqual(brief.datum, date(2026, 11, 20))

    def test_privatbrief_taugt_nicht(self):
        """Beides muss stimmen: Ein Name nur aus dem Absender bräuchte
        wieder eine fortlaufende Nummer, einer nur aus dem Datum ist
        das, was es vorher schon gab."""
        self.assertFalse(self._lies(PRIVATBRIEF).taugt)

    def test_die_begruendung_wird_mitgefuehrt(self):
        """Ohne die Punkte lässt sich die Schwelle nicht einstellen —
        und niemand kann nachlesen, warum eine Datei so heißt."""
        brief = self._lies(STADTWERKE)
        self.assertTrue(brief.absender_kandidaten)
        self.assertTrue(brief.datum_kandidaten[0].grund)

    def test_leerer_text_stuerzt_nicht(self):
        for text in ("", None, "\n\n\n", "   "):
            with self.subTest(text=repr(text)):
                self.assertFalse(briefkopf.lies(text, heute=HEUTE).taugt)


class TestAnEchterPostGelernt(unittest.TestCase):
    """Befunde aus fünf echten Briefen, 03.12.2026.

    **Jeder Fall hier hat die Erkennung vorher zu Fall gebracht.** Die
    Briefe selbst gehören nicht ins Repo; was hier steht, sind die
    Formen, in denen sie geschrieben waren — mit erfundenen Namen,
    aber dem echten Bau.

    Die Reihe ist der eigentliche Beleg dafür, dass nachgestellte
    Briefe nicht reichen: Vier von fünf echten Briefen fielen durch,
    während alle sechs erdachten getroffen wurden.
    """

    # ------------------------------------------------- Absenderzeile

    def test_absenderzeile_ohne_trennzeichen(self):
        """»Musterkammer Bayern 81920 Musterstadt« — kein Punkt,
        kein Strich, nur Leerzeichen. Die erste Fassung suchte nach
        »·« und sah die verlässlichste Zeile im Brief nicht."""
        self.assertEqual(
            briefkopf.absenderzeile_name(
                "Musterkammer Bayern 81920 Musterstadt"),
            "Musterkammer Bayern")

    def test_der_trenner_als_guillemet(self):
        """Dieselbe Zeile, anderer Brief: Dort hatte die
        Texterkennung aus »·« ein »»« gemacht."""
        self.assertEqual(
            briefkopf.absenderzeile_name(
                "Landesmusteramt Musterstadt » 10700 Musterstadt (Postanschrift)"),
            "Landesmusteramt Musterstadt")

    def test_feldangaben_sind_keine_absenderzeile(self):
        """»Hausanschrift: …, 81920 Ort« und »Mietsache: …« haben
        denselben Bau wie eine Absenderzeile. Was vor dem Doppelpunkt
        steht, ist die Bezeichnung des Feldes."""
        for zeile in ("Hausanschrift: Musterstraße 31, 81920 Musterstadt",
                      "Mietsache: Musterweg 6, 54321 Musterdorf"):
            with self.subTest(zeile=zeile):
                self.assertIsNone(briefkopf.absenderzeile_name(zeile))

    def test_das_empfaengerfeld_in_einer_zeile(self):
        """»Herrn Max Beispiel 12345 Musterstadt« hat den Bau einer
        Absenderzeile und ist das Gegenteil davon."""
        self.assertIsNone(briefkopf.absenderzeile_name(
            "Herrn Max Beispiel 12345 Musterstadt"))

    # ------------------------------------------- Datum ohne Tagesangabe

    def test_im_november_ohne_tag(self):
        """**Das einzige Datum, das ein Versicherungsbrief trug.**
        Serienbriefe datieren so, weil sie über Tage verschickt
        werden; alles andere im Brief waren Fälligkeiten."""
        self.assertEqual(
            briefkopf.daten_in_zeile("Im November 2026", HEUTE),
            [(date(2026, 11, 1), False)])

    def test_monat_schraegstrich_jahr(self):
        """Ein Versorgungsnachweis trug nur »12/2026«."""
        self.assertEqual(briefkopf.daten_in_zeile("12/2026", HEUTE),
                         [(date(2026, 12, 1), False)])

    def test_die_seitenzahl_frisst_das_datum_nicht(self):
        """**Der Fehler, der »12/2026« unsichtbar machte.** Das Muster
        für »Seite 1/2« war `\\d+/\\d+` und traf auch Monat/Jahr. Der
        Brief lief auf »kein Datum erkannt«, obwohl die Erkennung das
        Format beherrschte."""
        self.assertEqual([z.text for z in briefkopf.zeilen("12/2026")],
                         ["12/2026"])
        # Seitenzahlen bleiben draußen.
        self.assertEqual(briefkopf.zeilen("1/2"), [])
        self.assertEqual(briefkopf.zeilen("Seite 2"), [])

    def test_ohne_tag_kein_tag_im_namen(self):
        """Einen Tag dazuzuschreiben, der im Brief nicht steht, wäre
        eine Behauptung. Die Sortierung bleibt richtig, weil `202611`
        vor `20261105` steht."""
        from scansuite import namen
        self.assertEqual(
            namen.aus_brief("Musterka", date(2026, 11, 1), genau=False),
            "Musterka-202611-01")

    def test_mit_tag_schlaegt_ohne_tag(self):
        """In »Rechnung vom 18.11.2026 für 11/2026« ist das erste das
        Briefdatum, das zweite der Abrechnungsmonat."""
        self.assertEqual(
            briefkopf.daten_in_zeile(
                "Rechnung vom 18.11.2026 für 11/2026", HEUTE),
            [(date(2026, 11, 18), True)])

    def test_der_punkt_als_doppelpunkt(self):
        """Ein Behördenbrief war auf »3: November 2026« datiert. Ohne
        das fiel sein Briefdatum durch — und genommen wurde ein
        Verweis auf ein früheres Schreiben."""
        self.assertEqual(
            briefkopf.daten_in_zeile("3: November 2026", HEUTE),
            [(date(2026, 11, 3), True)])

    # --------------------------------------------- Verweise auf andere Post

    def test_schreiben_vom_ist_nicht_das_briefdatum(self):
        """**»Schreiben vom« stand in der Liste der *guten* Wörter.**
        »ich möchte Sie an mein Schreiben vom 06.08.2026 erinnern« —
        das Datum gehört einem anderen Brief, und genau dieses wurde
        genommen, obwohl der Brief selbst drei Monate jünger war."""
        punkte, _ = briefkopf._datum_bewerten(
            "ich möchte Sie an mein Schreiben vom 06.08.2026 erinnern,",
            22, 41)
        self.assertLess(punkte, briefkopf.SCHWELLE_DATUM)

    def test_das_eigene_datum_gewinnt_gegen_den_verweis(self):
        brief = """Landesmusteramt Musterstadt
Landesmusteramt Musterstadt » 10700 Musterstadt (Postanschrift)

Herrn
Max Beispiel

3: November 2026

Sehr geehrter Herr Beispiel,

ich möchte Sie an mein Schreiben vom 06.08.2026 erinnern,
"""
        gelesen = briefkopf.lies(brief, heute=HEUTE)
        self.assertEqual(gelesen.datum, date(2026, 11, 3))
        self.assertTrue(gelesen.datum_genau)
        self.assertEqual(gelesen.absender, "Landesmusteramt Musterstadt")

    # ------------------------------------------------- Webadresse als Beleg

    def test_die_webadresse_belegt_den_namen(self):
        """**Der Logoschriftzug verunglückt, die Webadresse nicht.**
        Ein Versicherungskopf kam als »Musterka« / »Mus%« / »Allgemeine
        Versicherung AG« an — drei Zeilen aus einem Namen, eine davon
        Müll. Nach Punkten gewann »Allgemeine Versicherung«, und
        darunter sucht niemand seine Post."""
        brief = """Musterka
Mus%
Allgemeine Versicherung AG
Geschäftsstelle
Am Musterturm 13
13500 Musterstadt
www.musterka.de/service
"""
        absender, kandidaten = briefkopf.finde_absender(brief)
        self.assertEqual(absender, "Musterka")
        self.assertIn("durch die Webadresse belegt",
                      kandidaten[0].gruende)

    def test_der_beleg_verdraengt_nicht_den_besseren(self):
        """**Die Gegenprobe, und sie hat gefehlt.** Bei einem
        Schreiben der Bayerischen Versorgungskammer gewann nach
        Punkten die Absenderzeile »Musterkammer Bayern« (14),
        und der Beleg schob das kürzere »Versorgungskammer« (9) aus
        Zeile 1 davor. Wo der Punktsieger die Webadresse schon trägt,
        ist nichts zu belegen."""
        brief = """Bayerische
Musterkammer
Bayerische Musterkammer 81920 Musterstadt
nebenkosten@musterkammer.de
"""
        absender, _ = briefkopf.finde_absender(brief)
        self.assertEqual(absender, "Bayerische Musterkammer")

    # ------------------------------------------------------ Behördennamen

    def test_behoerden_wiegen_mehr_als_branchen(self):
        """»Allgemeine Versicherung« ist eine Gattung, »Finanzamt
        Musterstadt« ein Name. Als beides gleich viel zählte, gewann
        die Gattung."""
        amt, _ = briefkopf._absender_bewerten("Finanzamt Musterstadt", 9, ())
        gattung, _ = briefkopf._absender_bewerten(
            "Allgemeine Versicherung", 9, ())
        self.assertGreater(amt, gattung)

    # ------------------------------------------- Rechnung mit Spaltensatz

    def test_die_beschriftung_steht_ueber_dem_wert(self):
        """**An einer echten Mobilfunkrechnung gefunden.** »Datum« in
        einer Zeile, »31.07.2026« in der nächsten — bei Spaltensatz
        trennt die Texterkennung Beschriftung und Wert. Weil nur
        dieselbe Zeile durchsucht wurde, hatten sechs Kandidaten genau
        gleich viele Punkte, und der richtige gewann allein, weil er
        weiter oben stand."""
        mit, gruende = briefkopf._datum_bewerten(
            "31.07.2026", 10, 738, darueber="Datum")
        ohne, _ = briefkopf._datum_bewerten("31.07.2026", 10, 738)
        self.assertGreater(mit, ohne)
        self.assertIn("»datum« darüber", gruende)

    def test_auch_gegensignale_von_oben(self):
        """»Zeitraum« über dem Wert zählt genauso dagegen."""
        punkte, gruende = briefkopf._datum_bewerten(
            "01.07.2026", 31, 738, darueber="Abrechnungszeitraum")
        self.assertLess(punkte, briefkopf.SCHWELLE_DATUM)
        self.assertIn("aber »zeitraum« darüber", gruende)

    def test_zwei_daten_mit_bindestrich_sind_ein_zeitraum(self):
        """**Ein strukturelles Merkmal, kein Signalwort.** In der
        Rechnung stand »01.07.26-31.07.26« unter einer
        Tabellenüberschrift »Zeitraum«, die *vier* Zeilen entfernt war.
        Das Fenster auf vier Zeilen zu erweitern, hätte überall
        Fehltreffer erzeugt — die Form der Zeile sagt es ohne Wort."""
        punkte, gruende = briefkopf._datum_bewerten(
            "01.07.26-31.07.26", 31, 738)
        self.assertLess(punkte, briefkopf.SCHWELLE_DATUM)
        self.assertIn("aber Zeitspanne", gruende)

    def test_zwei_daten_ohne_bindestrich_sind_keiner(self):
        """Die Gegenprobe: »Rechnung vom 18.11.2026 für 11/2026«
        enthält auch zwei Daten und ist kein Zeitraum."""
        self.assertIsNone(briefkopf.ZEITSPANNE.search(
            "Rechnung vom 18.11.2026 für 11/2026"))

    def test_die_position_wird_absolut_gemessen(self):
        """**Nicht als Anteil.** An der dreiseitigen Rechnung mit 738
        Zeilen waren »die ersten 25 Prozent« noch 184 Zeilen — mitten
        im Einzelverbindungsnachweis, und jedes Gesprächsdatum dort
        bekam die Punkte der Briefkopfzone."""
        oben, _ = briefkopf._datum_bewerten("31.07.2026", 10, 738)
        unten, _ = briefkopf._datum_bewerten("02.07.2026", 161, 738)
        self.assertGreater(oben, unten)
        self.assertLess(unten, briefkopf.SCHWELLE_DATUM)

    def test_ein_einzelnes_datum_unten_ist_eine_tabellenzelle(self):
        """Oben ist eine Zeile mit nur einem Datum die Datumszeile,
        unten eine Tabellenzelle. Im Einzelverbindungsnachweis stand
        so jedes Gesprächsdatum — sie lagen damit genau auf der
        Schwelle, und bei einer Rechnung ohne Beschriftung »Datum«
        hätte das erste Telefonat den Dateinamen bestimmt."""
        _, oben = briefkopf._datum_bewerten("27.11.2026", 8, 738)
        _, unten = briefkopf._datum_bewerten("02.07.2026", 161, 738)
        self.assertIn("allein in der Zeile", oben)
        self.assertNotIn("allein in der Zeile", unten)

    def test_die_rechnung_als_ganzes(self):
        """Der Bau der echten Rechnung, mit erfundenen Angaben."""
        rechnung = """SIM
DE
Musterfunk Online GmbH - Musterstraße 10 - 60300 Musterstadt
Datum
31.07.2026
Rufnummer
0151 1234567
Kunden Nr.
C0000000
Monats-Basispreise
Zeitraum
Paketpreis
01.07.26-31.07.26
01.07.26-31.07.26
Für den Zeitraum 01.07.-31.07.2026
"""
        gelesen = briefkopf.lies(rechnung, heute=HEUTE)
        self.assertEqual(gelesen.absender, "Musterfunk Online")
        self.assertEqual(gelesen.datum, date(2026, 7, 31))
        self.assertTrue(gelesen.datum_genau)

    def test_die_namen_aus_echter_post_stehen_in_der_liste(self):
        """Ein Versorgungsnachweis des Landesverwaltungsamts und ein
        Schreiben der Versorgungskammer fielen beide durch, weil die
        Liste sie nicht kannte."""
        for name in ("Landesverwaltungsamt Musterstadt",
                     "Musterkammer Versorgungskammer",
                     "Landesverwaltungsamt Versorgungsservice"):
            with self.subTest(name=name):
                self.assertIsNotNone(briefkopf._behoerde(name))


class TestLageAufDemBlatt(unittest.TestCase):
    """Was die Anordnung sagt, wenn Koordinaten vorliegen.

    **Ein deutscher Geschäftsbrief ist genormt.** DIN 5008 legt das
    Anschriftenfeld fest, darüber steht klein die Absenderzeile für
    den Fensterumschlag, und das Datum steht rechts im oberen Drittel.
    An sechs echten Dokumenten gemessen (03.12.2026): Das Datum stand
    bei fünf von sechs rechts der Mitte, die Absenderzeile bei allen
    dreien, die eine hatten, zwischen 8 und 11 Prozent von links.
    """

    def lage(self, text, links, oben, hoehe=0.012):
        return briefkopf.Lose(text, links=links, oben=oben, hoehe=hoehe)

    def test_das_datum_rechts_oben_gewinnt(self):
        """Stärker als jedes Signalwort — und das Einzige, was bei
        einem Brief ohne Beschriftung noch trägt."""
        rechts, gruende = briefkopf._datum_bewerten(
            "27.11.2026", 40, 300,
            lage=self.lage("27.11.2026", 0.67, 0.19))
        ohne, _ = briefkopf._datum_bewerten("27.11.2026", 40, 300)
        self.assertGreater(rechts, ohne)
        self.assertIn("rechts oben", gruende)
        self.assertGreaterEqual(rechts, briefkopf.SCHWELLE_DATUM)

    def test_in_der_unteren_haelfte_steht_kein_briefdatum(self):
        """Dort stehen Fälligkeiten, Fußzeilen und Tabellen."""
        punkte, gruende = briefkopf._datum_bewerten(
            "02.07.2026", 8, 300,
            lage=self.lage("02.07.2026", 0.54, 0.78))
        self.assertLess(punkte, briefkopf.SCHWELLE_DATUM)
        self.assertIn("aber untere Hälfte", gruende)

    def test_die_absenderzeile_wird_durch_die_lage_bestaetigt(self):
        zeile = "Musterwerke GmbH - Musterweg 1 - 12345 Musterstadt"
        mit, gruende = briefkopf._absender_bewerten(
            zeile, 2, (), lage=self.lage(zeile, 0.10, 0.16, 0.009))
        ohne, _ = briefkopf._absender_bewerten(zeile, 2, ())
        self.assertGreater(mit, ohne)
        self.assertIn("kleingedruckt oben links", gruende)

    def test_das_empfaengerfeld_bekommt_die_punkte_nicht(self):
        """**Die teuerste Verwechslung, und sie war fast passiert.**
        Das Anschriftenfeld liegt direkt unter der Absenderzeile und
        ist genauso klein gesetzt. An der Mobilfunkrechnung bekamen
        die Zeilen der Empfängeradresse die Lage-Punkte und lagen
        damit genau auf der Schwelle — bei einem Brief ohne
        erkennbaren Absender wäre die eigene Anschrift genommen
        worden.

        Die DIN-5008-Absenderzeile trägt immer Postleitzahl *und*
        Namen. »12345 Musterstadt« allein hat keinen Namen davor."""
        for zeile in ("12345 Musterstadt", "Musterweg 6"):
            with self.subTest(zeile=zeile):
                punkte, gruende = briefkopf._absender_bewerten(
                    zeile, 18, (), lage=self.lage(zeile, 0.10, 0.19, 0.009))
                self.assertNotIn("kleingedruckt oben links", gruende)
                self.assertLess(punkte, briefkopf.SCHWELLE_ABSENDER)

    def test_grosse_schrift_ist_keine_absenderzeile(self):
        """Der Briefkopf selbst ist groß gesetzt. Die Zeile für den
        Fensterumschlag ist die kleine darunter."""
        zeile = "Musterwerke GmbH - Musterweg 1 - 12345 Musterstadt"
        _, gruende = briefkopf._absender_bewerten(
            zeile, 2, (), lage=self.lage(zeile, 0.10, 0.16, 0.02))
        self.assertNotIn("kleingedruckt oben links", gruende)

    def test_kein_absender_in_der_unteren_haelfte(self):
        """Dort stehen Grußformel, Fußzeile und Bankverbindung."""
        zeile = "Musterwerke GmbH"
        punkte, gruende = briefkopf._absender_bewerten(
            zeile, 60, (), lage=self.lage(zeile, 0.10, 0.82))
        self.assertIn("aber untere Hälfte", gruende)
        self.assertLess(punkte, briefkopf.SCHWELLE_ABSENDER)

    def test_ohne_lage_bleibt_alles_wie_vorher(self):
        """**Der Rückfall muss tragen.** Eine Textdatei hat keine
        Koordinaten, und manche PDF geben keine her. Dann gelten die
        Regeln, die sich aus der Zeilenfolge lesen lassen."""
        brief = briefkopf.lies(STADTWERKE, heute=HEUTE)
        self.assertEqual(brief.absender, "Stadtwerke Musterstadt")
        self.assertEqual(brief.datum, date(2026, 11, 27))

    def test_das_anschriftenfeld_schliesst_aus(self):
        """**Die Lösung für Post, die man für andere verwaltet.**
        Stephans Einwand am 03.12.2026: Er verwaltet auch die Post
        seiner Eltern, mit anderer Anschrift. Eine Liste eigener
        Anschriften wird so nie vollständig.

        Nach DIN 5008 hat das Anschriftenfeld einen festen Platz:
        links, unterhalb der kleingedruckten Absenderzeile. Wer dort
        steht, ist der Empfänger — **ganz gleich wie er heißt**, und
        ohne dass jemand etwas eintragen muss."""
        zeilen = [
            briefkopf.Lose("Musterwerke GmbH - Weg 1 - 12345 Musterstadt",
                           links=0.10, oben=0.15, hoehe=0.009),
            briefkopf.Lose("Herrn", links=0.11, oben=0.20, hoehe=0.012),
            briefkopf.Lose("Fremder Name", links=0.11, oben=0.21,
                           hoehe=0.012),
            briefkopf.Lose("27.11.2026", links=0.67, oben=0.19,
                           hoehe=0.012),
        ]
        # **Ohne jede eingetragene Anschrift.**
        brief = briefkopf.lies(zeilen, heute=HEUTE)
        self.assertEqual(brief.absender, "Musterwerke")
        self.assertEqual(brief.datum, date(2026, 11, 27))

        _, gruende = briefkopf._absender_bewerten(
            "Fremder Name", 2, (), lage=zeilen[2],
            feld=briefkopf.empfaengerfeld(zeilen))
        self.assertIn("Anschriftenfeld", gruende)

    def test_das_feld_wird_von_der_absenderzeile_aus_gerechnet(self):
        """**Nicht von festen Prozentwerten.** An echter Post lagen
        Absenderzeile (16 %) und Anschriftenfeld (20 %) nur vier
        Prozentpunkte auseinander — eine feste Grenze hätte das eine
        für das andere genommen."""
        zeilen = [
            briefkopf.Lose("Musterwerke GmbH - Weg 1 - 12345 Musterstadt",
                           links=0.10, oben=0.16, hoehe=0.009),
        ]
        oben, unten = briefkopf.empfaengerfeld(zeilen)
        self.assertGreater(oben, 0.16)
        self.assertLess(oben, 0.20)
        self.assertGreater(unten, 0.30)

    def test_ohne_absenderzeile_gilt_die_gemessene_zone(self):
        """Schlechter, aber besser als nichts."""
        zeilen = [briefkopf.Lose("Irgendwas", links=0.5, oben=0.5,
                                 hoehe=0.012)]
        self.assertEqual(briefkopf.empfaengerfeld(zeilen),
                         (briefkopf.EMPFAENGERFELD_OBEN,
                          briefkopf.EMPFAENGERFELD_UNTEN))

    def test_ohne_koordinaten_kein_feld(self):
        """Dann bleibt die eingetragene Anschrift alles, was es gibt —
        deshalb wird das Feld in den Einstellungen nicht abgeschafft."""
        self.assertIsNone(briefkopf.empfaengerfeld(
            briefkopf.zeilen(STADTWERKE)))

    def test_rechts_vom_feld_zaehlt_nicht_dazu(self):
        """In einem Behördenbrief stand dort die Sachbearbeiterin
        (»Frau Reiff«, 66 % von links) — die ist weder Absender noch
        Empfänger, und ihr Name darf das Feld nicht aufspannen."""
        rechts = briefkopf.Lose("Frau Muster", links=0.66, oben=0.19,
                                hoehe=0.012)
        self.assertFalse(briefkopf._steht_im_empfaengerfeld(
            rechts, (0.17, 0.33)))

    def test_die_eingetragene_anschrift_bleibt_wirksam(self):
        """Sie ist der Rückfall ohne Koordinaten — und sie soll
        niemandem weggenommen werden, der sie schon eingetragen hat."""
        absender, _ = briefkopf.finde_absender(
            NUR_LOGO, eigene_anschrift=("Max Beispiel", "Lindenallee 7"))
        self.assertNotEqual(absender, "Max Beispiel")

    def test_vermessene_zeilen_statt_text(self):
        """`lies()` nimmt beides — Text oder vermessene Zeilen."""
        zeilen = [
            briefkopf.Lose("Musterwerke GmbH - Weg 1 - 12345 Musterstadt",
                           links=0.10, oben=0.15, hoehe=0.009),
            briefkopf.Lose("Herrn", links=0.11, oben=0.20, hoehe=0.012),
            briefkopf.Lose("Max Beispiel", links=0.11, oben=0.21,
                           hoehe=0.012),
            briefkopf.Lose("27.11.2026", links=0.67, oben=0.19,
                           hoehe=0.012),
        ]
        brief = briefkopf.lies(zeilen, eigene_anschrift=("Max Beispiel",),
                               heute=HEUTE)
        self.assertEqual(brief.absender, "Musterwerke")
        self.assertEqual(brief.datum, date(2026, 11, 27))


if __name__ == "__main__":
    unittest.main()
