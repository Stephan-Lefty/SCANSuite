"""Prüft, wie SCANSuite die Lage einer Textzeile auf dem Blatt liest.

**Diese Information war da und wurde weggeworfen.** Die erste Fassung
der Briefkopf-Erkennung las nur Zeilen in Leserichtung und musste aus
Wörtern erraten, was ein genormter Geschäftsbrief durch die Anordnung
längst sagt.

Geprüft wird an nachgestellten Ausgaben von `pdftotext -bbox-layout`
und `tesseract … tsv`. Die echten Werkzeuge hier aufzurufen, würde
den Testlauf von Millisekunden auf Minuten bringen und ihn von einer
Installation abhängig machen, die auf dem Bauserver nicht da ist.
"""

import unittest

from scansuite import seitenlage

#: Eine Seite, wie `pdftotext -bbox-layout` sie ausgibt: A4 in Punkten,
#: eine kleingedruckte Absenderzeile oben links und ein Datum rechts.
BBOX = b"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
<body><doc>
  <page width="612.0" height="842.0">
    <flow><block xMin="60" yMin="130" xMax="270" yMax="138">
      <line xMin="60" yMin="130" xMax="270" yMax="138">
        <word xMin="60" yMin="130" xMax="130" yMax="138">Musterwerke</word>
        <word xMin="132" yMin="130" xMax="270" yMax="138">12345 Musterstadt</word>
      </line>
    </block></flow>
    <flow><block xMin="410" yMin="160" xMax="500" yMax="172">
      <line xMin="410" yMin="160" xMax="500" yMax="172">
        <word xMin="410" yMin="160" xMax="500" yMax="172">27.11.2026</word>
      </line>
    </block></flow>
  </page>
</doc></body></html>
"""

#: Dieselbe Seite, aber die Blöcke in umgekehrter Reihenfolge im
#: Datenstrom — so, wie ein OCR-PDF sie durchaus enthält.
BBOX_VERDREHT = b"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
<body><doc>
  <page width="612.0" height="842.0">
    <flow><block xMin="410" yMin="600" xMax="500" yMax="612">
      <line xMin="410" yMin="600" xMax="500" yMax="612">
        <word xMin="410" yMin="600" xMax="500" yMax="612">unten</word>
      </line>
    </block></flow>
    <flow><block xMin="60" yMin="100" xMax="200" yMax="112">
      <line xMin="60" yMin="100" xMax="200" yMax="112">
        <word xMin="60" yMin="100" xMax="200" yMax="112">oben</word>
      </line>
    </block></flow>
  </page>
</doc></body></html>
"""

#: Was `tesseract … tsv` schreibt: ein Wort je Zeile, mit Pixelmaßen.
TSV = "\t".join(seitenlage.TSV_SPALTEN) + """
5\t1\t1\t1\t1\t1\t100\t200\t60\t10\t96\tMusterwerke
5\t1\t1\t1\t1\t2\t170\t200\t90\t10\t96\tMusterstadt
5\t1\t2\t1\t1\t1\t800\t260\t80\t12\t95\t27.11.2026
"""


class TestPdfLage(unittest.TestCase):

    def zeilen(self, roh=BBOX):
        return seitenlage._aus_bbox(roh)

    def test_die_zeilen_werden_zusammengesetzt(self):
        self.assertEqual(self.zeilen()[0].text,
                         "Musterwerke 12345 Musterstadt")

    def test_die_lage_ist_ein_anteil_der_seite(self):
        """**Keine Punkte, keine Pixel.** Ein Scan in 200 dpi und einer
        in 600 dpi ergeben dasselbe Verhältnis, und A4 gegen Letter
        ändert nichts an »ein Drittel von oben«."""
        absender = self.zeilen()[0]
        self.assertAlmostEqual(absender.links, 60 / 612, places=3)
        self.assertAlmostEqual(absender.oben, 130 / 842, places=3)

    def test_die_schrifthoehe_kommt_mit(self):
        """**Das eigentliche Merkmal der Absenderzeile.** Sie ist nicht
        nur irgendwo oben links, sie ist kleiner gesetzt als alles
        andere auf dem Blatt."""
        absender, datum = self.zeilen()
        self.assertAlmostEqual(absender.hoehe, 8 / 842, places=4)
        self.assertGreater(datum.hoehe, absender.hoehe)

    def test_das_datum_steht_rechts(self):
        datum = self.zeilen()[1]
        self.assertGreater(datum.links, 0.45)
        self.assertLess(datum.oben, 0.38)

    def test_von_oben_nach_unten_sortiert(self):
        """**Nicht in Flussreihenfolge.** `pdftotext` gibt Blöcke so
        aus, wie sie im PDF stehen — bei einem OCR-PDF ist das die
        Reihenfolge, in der tesseract sie gefunden hat. Für »steht
        oben« zählt die Lage auf dem Blatt, nicht die im Datenstrom."""
        self.assertEqual([z.text for z in self.zeilen(BBOX_VERDREHT)],
                         ["oben", "unten"])

    def test_kaputtes_xml_wirft_nicht(self):
        """Ein Dateiname ist kein Grund, einen Scan zu verlieren."""
        self.assertEqual(seitenlage._aus_bbox(b"<html>kein"), [])
        self.assertEqual(seitenlage._aus_bbox(b""), [])

    def test_eine_seite_ohne_masse_wird_uebersprungen(self):
        ohne = BBOX.replace(b'width="612.0"', b'width="0"')
        self.assertEqual(seitenlage._aus_bbox(ohne), [])


#: Eine Absenderzeile, die `pdftotext` in Stücke zerlegt hat.
#:
#: **Die Koordinaten sind die echten** aus einem Kontoauszug vom
#: 03.12.2026, nur die Wörter sind ersetzt. Beim ersten Anlauf hatte
#: ich sie aus der gerundeten Prozentanzeige geschätzt — und damit
#: eine Schieflage nachgestellt, die es nicht gab. Die Tests waren
#: rot, obwohl der Code an echter Post arbeitete.
ZERRISSEN = b"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
<body><doc>
  <page width="612.48" height="841.92">
    <flow><block xMin="72.89" yMin="54.22" xMax="128.57" yMax="64.03">
      <line xMin="72.89" yMin="54.22" xMax="128.57" yMax="64.03">
        <word xMin="72.89" yMin="54.22" xMax="128.57" yMax="64.03">Musterner</word>
      </line>
    </block></flow>
    <flow><block xMin="138.17" yMin="54.88" xMax="164.57" yMax="64.68">
      <line xMin="138.17" yMin="54.88" xMax="164.57" yMax="64.68">
        <word xMin="138.17" yMin="54.88" xMax="164.57" yMax="64.68">Muba</word>
      </line>
    </block></flow>
    <flow><block xMin="390.90" yMin="57.09" xMax="511.37" yMax="67.74">
      <line xMin="390.90" yMin="57.09" xMax="511.37" yMax="67.74">
        <word xMin="390.90" yMin="57.09" xMax="511.37" yMax="67.74">Entgeltabrechnung</word>
      </line>
    </block></flow>
  </page>
</doc></body></html>
"""


class TestZerrisseneZeilen(unittest.TestCase):
    """**`pdftotext` zerlegt eine Zeile, wenn die Abstände groß sind.**

    Am 03.12.2026 an einem echten Kontoauszug gesehen: Die
    Absenderzeile kam als sechs Stücke an — die Erkennung sah sechs
    Zeilen mit je drei Punkten statt einer mit vierzehn und gab auf.
    """

    def test_stuecke_derselben_zeile_werden_zusammengefuegt(self):
        zeilen = seitenlage._aus_bbox(ZERRISSEN)
        self.assertEqual(zeilen[0].text, "Musterner Muba")

    def test_eine_weite_luecke_trennt(self):
        """Sonst klebte das Datum rechts oben am Briefkopf links."""
        zeilen = seitenlage._aus_bbox(ZERRISSEN)
        self.assertEqual([z.text for z in zeilen],
                         ["Musterner Muba", "Entgeltabrechnung"])

    def test_gemessen_wird_die_ueberlappung(self):
        """**Nicht der Abstand der Oberkanten.** Ein Blatt liegt im
        Scanner nie ganz gerade. Am echten Kontoauszug war der
        Versatz klein — 0,65 Punkt bei 9,8 Punkt Schrifthöhe —, aber
        er wächst mit der Schieflage. Überlappende Bereiche gehören
        zusammen, egal wie schief das Blatt lag."""
        # Dreimal so schief wie der echte Brief: 2 von 9,8 Punkten.
        a = seitenlage.Textzeile("links", links=0.12, oben=0.0644,
                                 hoehe=0.0116, rechts=0.21)
        b = seitenlage.Textzeile("rechts", links=0.226, oben=0.0668,
                                 hoehe=0.0116, rechts=0.27)
        self.assertTrue(
            seitenlage._dieselbe_druckzeile(a, b, 841.92 / 612.48))

    def test_die_naechste_druckzeile_bleibt_getrennt(self):
        """Der Gegentest: Zwei Zeilen untereinander dürfen nicht
        verschmelzen, sonst wird aus einem Absenderblock ein Satz."""
        a = seitenlage.Textzeile("oben", links=0.1, oben=0.05,
                                 hoehe=0.012, rechts=0.18)
        b = seitenlage.Textzeile("unten", links=0.1, oben=0.08,
                                 hoehe=0.012, rechts=0.18)
        self.assertFalse(
            seitenlage._dieselbe_druckzeile(a, b, 841.92 / 612.48))

    def test_die_luecke_wird_von_der_rechten_kante_gemessen(self):
        """**Ohne die rechte Kante ist kein Abstand zu messen.** Von
        linker zu linker Kante wäre ein langes Wort dasselbe wie eine
        große Lücke."""
        lang = seitenlage.Textzeile("ein sehr langes Wort", links=0.10,
                                    oben=0.05, hoehe=0.012, rechts=0.40)
        kurz = seitenlage.Textzeile("kurz", links=0.10, oben=0.05,
                                    hoehe=0.012, rechts=0.14)
        folgt = seitenlage.Textzeile("danach", links=0.42, oben=0.05,
                                     hoehe=0.012, rechts=0.50)
        verhaeltnis = 841.92 / 612.48
        # Direkt hinter dem langen Wort: gehört dazu.
        self.assertTrue(
            seitenlage._dieselbe_druckzeile(lang, folgt, verhaeltnis))
        # Hinter dem kurzen klafft eine Lücke von 28 Prozent: nicht.
        self.assertFalse(
            seitenlage._dieselbe_druckzeile(kurz, folgt, verhaeltnis))

    def test_die_verschmolzene_zeile_behaelt_ihre_lage(self):
        zeilen = seitenlage._aus_bbox(ZERRISSEN)
        zusammen = zeilen[0]
        self.assertAlmostEqual(zusammen.links, 72.89 / 612.48, places=3)
        self.assertAlmostEqual(zusammen.rechts, 164.57 / 612.48, places=3)
        self.assertAlmostEqual(zusammen.oben, 54.22 / 841.92, places=3)


class TestBildLage(unittest.TestCase):
    """Beim PNG kommen die Koordinaten von tesseract."""

    def test_woerter_werden_je_zeile_gesammelt(self):
        zeilen = seitenlage._aus_tsv(TSV, (1000, 1400))
        self.assertEqual([z.text for z in zeilen],
                         ["Musterwerke Musterstadt", "27.11.2026"])

    def test_die_lage_wird_auf_das_bild_bezogen(self):
        erste = seitenlage._aus_tsv(TSV, (1000, 1400))[0]
        self.assertAlmostEqual(erste.links, 0.1, places=3)
        self.assertAlmostEqual(erste.oben, 200 / 1400, places=3)

    def test_ohne_bildmasse_keine_lage(self):
        """Pixel ohne Bezugsgröße sind keine Angabe. Lieber keine Lage
        als eine erfundene."""
        self.assertEqual(seitenlage._aus_tsv(TSV, None), [])
        self.assertEqual(seitenlage._aus_tsv(TSV, (0, 0)), [])

    def test_eine_fremde_spaltenordnung_wird_nicht_gedeutet(self):
        """Eine andere tesseract-Fassung kann andere Spalten haben.
        Dann lieber ohne Lage weiterarbeiten als falsche Spalten
        deuten — aus einer verdrehten Spalte würde eine Zeile, die
        angeblich am Blattrand steht."""
        self.assertEqual(
            seitenlage._aus_tsv("ganz\tandere\tspalten\n1\t2\t3\n",
                                (1000, 1400)), [])

    def test_leere_ausgabe(self):
        self.assertEqual(seitenlage._aus_tsv("", (1000, 1400)), [])


class TestTextzeile(unittest.TestCase):

    def test_ohne_koordinaten_nicht_vermessen(self):
        """`None` und nicht 0: Null wäre »am linken Rand« und damit
        eine Angabe, die niemand gemacht hat."""
        self.assertFalse(seitenlage.Textzeile("ohne Lage").vermessen)
        self.assertTrue(
            seitenlage.Textzeile("mit", links=0.1, oben=0.2).vermessen)

    def test_am_linken_rand_ist_vermessen(self):
        """Der Gegentest zu oben: 0 ist ein gültiger Wert."""
        self.assertTrue(
            seitenlage.Textzeile("Rand", links=0.0, oben=0.0).vermessen)


class TestAusDatei(unittest.TestCase):

    def test_eine_textdatei_hat_keine_lage(self):
        """Und eine erfundene wäre schlimmer als keine."""
        self.assertEqual(seitenlage.aus_datei("brief.txt"), [])
        self.assertEqual(seitenlage.aus_datei("brief.text"), [])


if __name__ == "__main__":
    unittest.main()
