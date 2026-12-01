"""Wächst SCANSuite mit jedem Scan?

**Dieser Test hat einen Anlass.** Am 01.12.2026 wuchs SCANSuite im
Betrieb von 25 auf 239 MB über fünf zweiseitige Durchgänge — rund
34 MB je Durchgang, linear. Pillow gibt den Puffer eines Bildes erst
beim Schließen frei; die gescannten Seiten wurden nie geschlossen.

Aufgefallen ist es nur, weil in Stephans systemd-Status eine
Speicherspitze von 299 MB stand. Kein Test hätte das gemeldet — es
gab keinen.

Ein Scan bei 300 dpi belegt rund 27 MB. Wer einen Stapel Papier
scannt, treibt ein solches Leck ins Unermessliche.
"""

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scansuite.ausfuehrung import Werkstatt
from scansuite.einstellungen import Einstellungen

#: So groß wie ein A4-Blatt bei 150 dpi. Groß genug, dass ein Leck
#: auffällt, klein genug für eine CI.
BREITE, HOEHE = 1276, 1754

#: Wie viel Zuwachs über mehrere Durchgänge hinnehmbar ist. Python
#: gibt nicht jedes Byte ans System zurück, deshalb kein Nullwert —
#: aber weit unterhalb eines einzelnen Bildes (6,7 MB bei 150 dpi).
ZUWACHS_GRENZE_MB = 15


def rss_mb():
    with open("/proc/self/status", encoding="ascii") as f:
        for zeile in f:
            if zeile.startswith("VmRSS:"):
                return int(zeile.split()[1]) / 1024
    return 0.0


class TestKeinSpeicherleck(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.einstellungen = Einstellungen(zielordner=self.ordner.name)
        self.einstellungen.scan.aufloesung = 150

    def tearDown(self):
        self.ordner.cleanup()

    @staticmethod
    def _seite():
        return Image.new("RGB", (BREITE, HOEHE), "white")

    def _messen(self, durchgang, runden=5):
        """Speicherzuwachs über mehrere Durchgänge.

        **Ohne `gc.collect()`.** Der erste Entwurf rief es auf — und
        blieb grün, auch nachdem die Korrektur entfernt war. Der
        Sammler räumt den Speicher nämlich irgendwann ohnehin ein;
        im Betrieb läuft er nur nicht auf Zuruf, und »irgendwann« ist
        zu spät. Nachgemessen am 01.12.2026:

            mit gc.collect(), ohne Korrektur:   +0,0 MB
            ohne gc.collect(), ohne Korrektur: +205,2 MB

        Eine Prüfung, die die fragliche Umgebung nicht nachstellt,
        misst etwas anderes.
        """
        w = Werkstatt(self.einstellungen, scanne=self._seite)
        durchgang(w)                      # einmal warmlaufen
        vorher = rss_mb()
        for _ in range(runden):
            durchgang(w)
        return rss_mb() - vorher

    def test_mehrseitiges_pdf_waechst_nicht(self):
        def durchgang(w):
            w.fuehre_aus("pdf_anhaengen")
            w.fuehre_aus("pdf_anhaengen")
            w.fuehre_aus("pdf_abschliessen")

        zuwachs = self._messen(durchgang)
        self.assertLess(
            zuwachs, ZUWACHS_GRENZE_MB,
            "SCANSuite wuchs um %.1f MB über fünf Durchgänge — die "
            "gescannten Seiten werden nicht freigegeben." % zuwachs)

    def test_bilddatei_waechst_nicht(self):
        zuwachs = self._messen(lambda w: w.fuehre_aus("scan_datei"))
        self.assertLess(
            zuwachs, ZUWACHS_GRENZE_MB,
            "SCANSuite wuchs um %.1f MB über fünf Scans." % zuwachs)

    def test_die_sammlung_ist_nach_dem_abschluss_leer(self):
        """Der sichtbare Teil desselben: Was noch in der Liste steht,
        kann gar nicht freigegeben sein."""
        w = Werkstatt(self.einstellungen, scanne=self._seite)
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_anhaengen")
        w.fuehre_aus("pdf_abschliessen")
        self.assertEqual(w.sammlung, [])


if __name__ == "__main__":
    unittest.main()
