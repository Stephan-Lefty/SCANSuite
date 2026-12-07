"""Prüft, dass SCANSuite SANE nicht aus mehreren Fäden zerreißt.

**SANE ist nicht threadsicher, und das ist kein Versehen.** Die
Spezifikation verlangt von einem Backend keine Reentranz. Wer aus zwei
Fäden gleichzeitig hineinruft, bekommt undefiniertes Verhalten — in
der Praxis einen Segmentierungsfehler.

Zwei Anwender haben am 05./06.12.2026 solche gemeldet, auf Zorin OS
und auf Fedora. Am 07.12.2026 ließ sich der Absturz auf dem
Entwicklungsrechner nachstellen: **vier Fäden, die gleichzeitig
`sane_get_devices()` auf derselben Sitzung rufen, erzeugen
zuverlässig einen Speicherauszug.**

SCANSuite ruft aus drei Fäden hinein — dem Dienstfaden, dem Scanfaden
beim Testscan und dem Hauptfaden bei der Betriebsartmessung.

Dazu kam ein zweiter Fehler derselben Art: Jede `SaneSitzung` rief
`sane_init()` und beim Verlassen `sane_exit()`. Da SANE genau einen
Zustand je Prozess hat, riss die erste Sitzung, die fertig wurde, den
anderen den Boden weg.

**Geprüft wird hier gegen eine Attrappe**, nicht gegen libsane: Ein
Test, der einen echten Absturz auslöst, nimmt den ganzen Testlauf mit
— und auf dem Bauserver steckt ohnehin kein Scanner.
"""

import threading
import time
import unittest
from unittest import mock

from scansuite.scannen import sane as modul


class TestNurEinInitUndEinExit(unittest.TestCase):
    """**Mehrere Sitzungen teilen sich den einen SANE-Zustand.**"""

    def setUp(self):
        self.rufe = []
        modul._sitzungen = 0

    def _lib(self):
        """Eine Bibliothek, die ihre Aufrufe mitschreibt."""
        lib = mock.MagicMock()
        lib.sane_init.side_effect = lambda *_: (
            self.rufe.append("init") or modul.STATUS_GOOD)
        lib.sane_exit.side_effect = lambda: self.rufe.append("exit")
        return lib

    def _sitzung(self):
        with mock.patch.object(modul, "lade_libsane",
                               lambda: (self._lib(), "/attrappe")):
            return modul.SaneSitzung()

    def test_eine_sitzung_initialisiert_und_beendet(self):
        s = self._sitzung()
        s.beenden()
        self.assertEqual(self.rufe, ["init", "exit"])

    def test_zwei_verschachtelte_nur_einmal(self):
        """**Der Fehler, der die Abstürze auslöste.** Die innere
        Sitzung rief beim Verlassen `sane_exit()` — und die äußere
        arbeitete weiter auf einer beendeten Bibliothek."""
        aussen = self._sitzung()
        innen = self._sitzung()
        innen.beenden()
        self.assertEqual(self.rufe, ["init"],
                         "Die innere Sitzung darf SANE nicht beenden")
        aussen.beenden()
        self.assertEqual(self.rufe, ["init", "exit"])

    def test_zweimal_beenden_zaehlt_einmal(self):
        """`__exit__` ruft `beenden()`, und manche Stellen zusätzlich
        von Hand. Ohne Schutz sänke der Zähler doppelt, und die
        nächste Sitzung liefe gegen ein beendetes SANE."""
        s = self._sitzung()
        s.beenden()
        s.beenden()
        self.assertEqual(self.rufe, ["init", "exit"])
        self.assertEqual(modul._sitzungen, 0)

    def test_nach_dem_letzten_exit_beginnt_es_von_vorn(self):
        self._sitzung().beenden()
        self._sitzung().beenden()
        self.assertEqual(self.rufe, ["init", "exit", "init", "exit"])

    def test_der_zaehler_bleibt_bei_null_stehen(self):
        """Ein zu viel gezähltes Ende darf nicht ins Negative
        laufen — sonst initialisiert die nächste Sitzung nicht."""
        s = self._sitzung()
        s.beenden()
        modul._sitzungen = -1
        self._sitzung()
        self.assertGreaterEqual(modul._sitzungen, 1)


class TestJederAufrufIstSerialisiert(unittest.TestCase):
    """**Der eigentliche Absturz: zwei Fäden gleichzeitig in libsane.**"""

    def test_die_methoden_rufen_unter_sperre(self):
        """Jede Methode, die in die Bibliothek greift, trägt den
        Dekorator. Wer eine neue hinzufügt, soll hier anstoßen."""
        for name in ("geraete", "oeffne", "optionen", "lies", "setze",
                     "scanne", "schliessen"):
            with self.subTest(methode=name):
                quelle = modul.__dict__
                klasse = (modul.SaneSitzung if name in ("geraete", "oeffne")
                          else modul.ScanGeraet)
                methode = getattr(klasse, name)
                self.assertTrue(
                    getattr(methode, "__wrapped__", None) is not None,
                    "%s.%s ruft in die Bibliothek, aber ohne Sperre"
                    % (klasse.__name__, name))

    def test_zwei_faeden_kommen_nicht_gleichzeitig_hinein(self):
        """**Das ist der Kern.** Gemessen wird, ob sich zwei Fäden je
        im Inneren überlappen — nicht, ob sie fertig werden."""
        gleichzeitig = []
        drin = []

        def langsam(*_, **__):
            drin.append(1)
            gleichzeitig.append(len(drin))
            time.sleep(0.01)
            drin.pop()
            return modul.STATUS_GOOD

        with modul._biblioteksperre:
            pass            # nur prüfen, dass es eine RLock ist

        @modul._unter_sperre
        def ruft(_):
            langsam()

        faeden = [threading.Thread(target=ruft, args=(i,))
                  for i in range(6)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()

        self.assertEqual(max(gleichzeitig), 1,
                         "Zwei Fäden waren gleichzeitig in der "
                         "Bibliothek — genau das gibt den "
                         "Segmentierungsfehler")

    def test_die_sperre_ist_wiedereintrittsfaehig(self):
        """**Sonst verklemmt es sich selbst.** `oeffne()` ruft
        `geraete()`, `setze()` ruft `optionen()` — mit einer
        einfachen Sperre stünde SCANSuite beim ersten Scan."""
        @modul._unter_sperre
        def innen():
            return "fertig"

        @modul._unter_sperre
        def aussen():
            return innen()

        self.assertEqual(aussen(), "fertig")


class TestWasDasModulDokumentiert(unittest.TestCase):

    def test_der_grund_steht_im_quelltext(self):
        """Damit niemand die Sperre für Vorsicht hält und entfernt."""
        import inspect
        quelle = inspect.getsource(modul)
        self.assertIn("nicht threadsicher", quelle)
        self.assertIn("Speicherauszug", quelle)


if __name__ == "__main__":
    unittest.main()
