"""Ob Texterkennung möglich ist — und wenn nicht, warum.

Die Texterkennung ist ausdrücklich optional. Fehlt sie, soll SCANSuite
die Funktion still abschalten und sagen, was zu tun wäre — nicht beim
Start abstürzen und nicht so tun, als ginge es.

Geprüft wird, ob die Programme *da* sind, und bei tesseract zusätzlich,
welche Sprachen es kennt. Das ist nicht dasselbe: Ein installiertes
tesseract ohne deutsche Sprachdaten liest deutsche Rechnungen mit dem
englischen Modell, und der Unsinn landet unbemerkt im PDF.
"""

import shutil
import subprocess
from dataclasses import dataclass, field

#: Klarnamen der Sprachen, die praktisch vorkommen. Was hier fehlt,
#: wird mit seinem Kürzel angezeigt — besser als gar nicht.
SPRACHNAMEN = {
    "deu": "Deutsch",
    "eng": "Englisch",
    "fra": "Französisch",
    "ita": "Italienisch",
    "spa": "Spanisch",
    "nld": "Niederländisch",
    "por": "Portugiesisch",
    "pol": "Polnisch",
    "ces": "Tschechisch",
    "dan": "Dänisch",
    "swe": "Schwedisch",
    "nor": "Norwegisch",
    "fin": "Finnisch",
    "rus": "Russisch",
    "tur": "Türkisch",
    "afr": "Afrikaans",
}

#: Keine Sprache, sondern die Seitenausrichtungserkennung.
KEINE_SPRACHE = {"osd"}

#: Paare aus Distribution und Befehl.
#:
#: **Der Befehl steht für sich, ohne Satzzeichen dahinter.** In MailBurg
#: ist genau das einmal schiefgegangen: In der Meldung stand »…
#: tesseract-ocr-deu, unter Arch: …«, Stephan kopierte das Komma mit und
#: die Installation scheiterte an einem Paket namens »tesseract-ocr-deu,«.
#: Wenn derjenige danebengreift, der das Programm gebaut hat, greift
#: jeder Anwender daneben.
NACHRUESTEN = (
    ("Debian, Ubuntu und GuideOS",
     "sudo apt install ocrmypdf tesseract-ocr-deu"),
    ("Arch und Manjaro",
     "sudo pacman -S ocrmypdf tesseract-data-deu"),
    ("Fedora",
     "sudo dnf install ocrmypdf tesseract-langpack-deu"),
)


@dataclass
class Lage:
    """Was für die Texterkennung da ist und was fehlt."""

    ocrmypdf: bool = False
    tesseract: bool = False
    sprachen: list = field(default_factory=list)
    """Paare aus Kürzel und Klarname."""

    @property
    def bereit(self):
        return self.ocrmypdf and self.tesseract and bool(self.sprachen)

    @property
    def fehlende(self):
        """Welche Programme fehlen."""
        fehlt = []
        if not self.ocrmypdf:
            fehlt.append("ocrmypdf")
        if not self.tesseract:
            fehlt.append("tesseract")
        return fehlt

    @property
    def meldung(self):
        """Ein Satz für die Oberfläche — **ohne** die Befehle.

        Die Befehle stehen getrennt in `NACHRUESTEN`. Wer sie in diesen
        Satz hineinschriebe, bekäme sie in der Oberfläche zu einem
        Absatz zusammengeflossen: Ein Fließtext setzt `Qt.RichText`, und
        damit werden Zeilenumbrüche zu Leerzeichen. Aus zwei Befehlen
        untereinander wird dann eine Zeile, aus der sich keiner mehr
        herauskopieren lässt.
        """
        if self.bereit:
            return ("Texterkennung einsatzbereit: ocrmypdf und tesseract "
                    "mit %d Sprachen." % len(self.sprachen))

        if self.tesseract and not self.sprachen:
            return ("tesseract ist vorhanden, hat aber keine Sprachdaten. "
                    "Ohne sie wird nichts erkannt.")

        return ("Texterkennung ist ausgeschaltet, weil %s fehlt. Alles "
                "andere arbeitet davon unabhängig weiter."
                % " und ".join(self.fehlende))


def _sprachen_von_tesseract():
    try:
        fertig = subprocess.run(
            ["tesseract", "--list-langs"],
            capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return []

    gefunden = []
    for zeile in fertig.stdout.decode(errors="replace").splitlines():
        kuerzel = zeile.strip()
        # Die erste Zeile ist eine Überschrift, keine Sprache.
        if not kuerzel or " " in kuerzel or kuerzel in KEINE_SPRACHE:
            continue
        gefunden.append((kuerzel, SPRACHNAMEN.get(kuerzel, kuerzel)))
    return sorted(gefunden, key=lambda p: p[1])


def pruefe():
    """Nachsehen, was vorhanden ist."""
    lage = Lage(
        ocrmypdf=shutil.which("ocrmypdf") is not None,
        tesseract=shutil.which("tesseract") is not None,
    )
    if lage.tesseract:
        lage.sprachen = _sprachen_von_tesseract()
    return lage
