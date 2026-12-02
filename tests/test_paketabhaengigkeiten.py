"""Prüft, dass jedes benutzte Qt-Modul im Debian-Paket gefordert wird.

**Der Befund vom 02.12.2026.** Auf Arch ist PySide6 ein einziges
Paket, auf Debian sind es Dutzende. In `debian/control` stand nur
`qtwidgets`; `QtCore` und `QtGui` kamen als dessen Abhängigkeit mit,
`QtNetwork` nicht. Auf GuideOS brach SCANSuite beim Start ab — mitten
in der Einmalwache, die `QLocalServer` benutzt.

Der Entwicklungsrechner konnte das nie zeigen: Dort ist alles da.
Deshalb vergleicht dieser Test die Importe mit der Paketliste, statt
sich auf einen Programmlauf zu verlassen.
"""

import re
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent

#: Wie die Qt-Module auf Debian heißen.
PAKETNAME = "python3-pyside6.%s"

QT_IMPORT = re.compile(r"(?:from|import)\s+PySide6\.(\w+)")


def benutzte_module():
    """Alle PySide6-Module, die SCANSuite importiert."""
    gefunden = set()
    for datei in (WURZEL / "scansuite").rglob("*.py"):
        gefunden |= set(QT_IMPORT.findall(
            datei.read_text(encoding="utf-8")))
    return gefunden


class TestQtAbhaengigkeiten(unittest.TestCase):

    def setUp(self):
        self.control = (WURZEL / "debian" / "control").read_text(
            encoding="utf-8")

    def test_jedes_benutzte_qt_modul_steht_in_depends(self):
        """**Nicht auf die Abhängigkeitskette verlassen.** Dass
        qtwidgets heute QtGui mitzieht, ist keine Zusage für morgen —
        und bei QtNetwork galt es noch nie."""
        for modul in sorted(benutzte_module()):
            paket = PAKETNAME % modul.lower()
            with self.subTest(modul=modul):
                self.assertIn(paket, self.control,
                              "%s wird importiert, %s fehlt in "
                              "debian/control" % (modul, paket))

    def test_qtnetwork_ist_dabei(self):
        """Namentlich, weil genau das gefehlt hat."""
        self.assertIn("python3-pyside6.qtnetwork", self.control)

    def test_es_werden_keine_module_gefordert_die_niemand_braucht(self):
        """Ein Paket, das mehr verlangt als nötig, lässt sich auf
        kleinen Systemen schlechter installieren."""
        gefordert = set(re.findall(r"python3-pyside6\.(\w+)", self.control))
        benutzt = {m.lower() for m in benutzte_module()}
        self.assertEqual(gefordert - benutzt, set())

    def test_die_paketpruefung_laedt_die_oberflaeche(self):
        """**Sonst fällt es wieder nicht auf.** Die CI rief nur
        `scansuite --help` — den Dienst ohne Fenster, der QtNetwork
        gar nicht braucht."""
        werkzeug = (WURZEL / "werkzeuge" / "paket_pruefen.py").read_text(
            encoding="utf-8")
        self.assertIn("scansuite.ui.einmalstart", werkzeug)
        self.assertIn("scansuite.ui.app", werkzeug)


if __name__ == "__main__":
    unittest.main()
