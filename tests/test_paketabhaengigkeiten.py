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


#: Fremde Programme, die SCANSuite aufruft, und das Paket dahinter.
#:
#: **Derselbe Fehlertyp wie bei den Qt-Modulen.** Ein Programm, das
#: auf dem Entwicklungsrechner liegt, aber in keiner Paketliste steht,
#: fehlt beim Anwender — und die Funktion scheitert still. Bei
#: `pdftotext` war es genau so: Die Benennung »Aus dem Dokument« liest
#: damit, wo Absenderzeile und Datum auf dem Blatt stehen, und es
#: stand am 03.12.2026 in keiner der beiden Paketlisten.
FREMDPROGRAMME = {
    "pdftotext": "poppler-utils",
    "ocrmypdf": "ocrmypdf",
    "tesseract": "tesseract",
    "rclone": "rclone",
    "thunderbird": "thunderbird",
    "xdg-email": "xdg-utils",
    "notify-send": "libnotify-bin",
    "lp": "cups-client",
    "lpstat": "cups-client",
    "pip": "python3-pip",
}

#: Programme, die aufgerufen werden und **absichtlich** in keiner
#: Paketliste stehen.
#:
#: `sudo` ist keine Abhängigkeit, sondern eine Eigenschaft des
#: Systems: Auf manchen Installationen heißt es `doas` oder `pkexec`,
#: auf anderen gibt es es gar nicht und man arbeitet als Verwalter.
#: SCANSuite sucht danach, um das Nachrüsten anzubieten — findet es
#: nichts, sagt es das und nennt den Befehl zum Kopieren.
#: `systemctl` gehört zu systemd. Wer einen Nutzerdienst hat, hat es;
#: wer keinen hat, braucht es nicht — SCANSuite ruft es nur, um beim
#: Beenden die eigene Unit zu stoppen, und kommt ohne aus.
OHNE_PAKET = {"sudo", "systemctl"}

#: Wie ein Aufruf im Quelltext aussieht: `finde("…")` sucht in der
#: eigenen Umgebung und im Suchpfad, `shutil.which("…")` nur dort.
AUFRUF = re.compile(r'(?:finde|which)\(\s*"([a-z][\w-]*)"')


class FremdprogrammTest(unittest.TestCase):
    """Steht jedes aufgerufene Programm in den Paketdaten?"""

    @classmethod
    def setUpClass(cls):
        cls.control = (WURZEL / "debian" / "control").read_text(
            encoding="utf-8")
        cls.pkgbuild = (WURZEL / "paketierung" / "arch"
                        / "PKGBUILD").read_text(encoding="utf-8")

    def aufgerufene(self):
        gefunden = set()
        for datei in (WURZEL / "scansuite").rglob("*.py"):
            gefunden |= set(AUFRUF.findall(
                datei.read_text(encoding="utf-8")))
        return gefunden

    def test_jedes_aufgerufene_programm_ist_bekannt(self):
        """Wird ein neues Fremdprogramm aufgerufen, muss es hier
        eingetragen werden — sonst prüft dieser Test es nicht, und
        genau dann fehlt es später im Paket."""
        unbekannt = self.aufgerufene() - set(FREMDPROGRAMME) - OHNE_PAKET
        self.assertEqual(
            unbekannt, set(),
            "Diese Programme werden aufgerufen, stehen aber nicht in "
            "FREMDPROGRAMME: %s" % sorted(unbekannt))

    def test_jedes_steht_in_debian_control(self):
        for programm in sorted(self.aufgerufene() - OHNE_PAKET):
            paket = FREMDPROGRAMME.get(programm)
            if paket is None:
                continue
            with self.subTest(programm=programm):
                self.assertIn(paket, self.control,
                              "%s wird aufgerufen, %s fehlt in "
                              "debian/control" % (programm, paket))

    def test_pdftotext_ist_dabei(self):
        """Namentlich, weil es beim Einbauen der Seitenlage gefehlt
        hat — und weil ohne es die Benennung aus dem Dokument
        schlechter arbeitet, ohne das zu sagen."""
        self.assertIn("poppler-utils", self.control)
        self.assertIn("poppler", self.pkgbuild)


if __name__ == "__main__":
    unittest.main()
