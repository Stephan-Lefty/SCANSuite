"""Ob Texterkennung möglich ist — und wenn nicht, warum.

Die Texterkennung ist ausdrücklich optional. Fehlt sie, soll SCANSuite
die Funktion still abschalten und sagen, was zu tun wäre — nicht beim
Start abstürzen und nicht so tun, als ginge es.

Geprüft wird, ob die Programme *da* sind, und bei tesseract zusätzlich,
welche Sprachen es kennt. Das ist nicht dasselbe: Ein installiertes
tesseract ohne deutsche Sprachdaten liest deutsche Rechnungen mit dem
englischen Modell, und der Unsinn landet unbemerkt im PDF.
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

from pathlib import Path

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
    programm = finde("tesseract")
    if programm is None:
        return []
    try:
        fertig = subprocess.run(
            [programm, "--list-langs"],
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


def finde(programm):
    """Ein Programm suchen — **auch in der eigenen Umgebung.**

    Auf Arch und Manjaro ist `ocrmypdf` nicht paketiert; es liegt im
    AUR. Weil es aber ein Python-Programm ist, kann SCANSuite es in
    seine eigene venv holen — ohne Verwalterrechte, ohne AUR. Dann
    liegt es in `venv/bin` und nicht im Suchpfad der Shell.

    Am 01.12.2026 im Betrieb aufgefallen: `sudo pacman -S ocrmypdf`
    endete mit »Ziel nicht gefunden«.
    """
    eigenes = Path(sys.prefix) / "bin" / programm
    if eigenes.is_file() and os.access(eigenes, os.X_OK):
        return str(eigenes)
    return shutil.which(programm)


def text_aus_bild(pfad, sprache="deu"):
    """Den Text eines Bildes lesen, ohne ein PDF zu bauen.

    Gebraucht für PNG-Scans: Dort läuft kein ocrmypdf, und für den
    Dateinamen soll trotzdem im Dokument gelesen werden können.

    **Nur der Briefkopf wird gebraucht**, nicht die ganze Seite — aber
    tesseract lässt sich nicht auf einen Ausschnitt beschränken, ohne
    das Bild vorher zu schneiden. Das Schneiden wäre eine Annahme über
    das Layout; lieber die ganze Seite lesen und oben suchen.

    Leerer String, wenn nichts geht. Ein Dateiname ist kein Grund,
    einen Scan scheitern zu lassen.
    """
    programm = finde("tesseract")
    if programm is None:
        return ""
    try:
        fertig = subprocess.run(
            [programm, str(pfad), "stdout", "-l", sprache],
            capture_output=True, timeout=120, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    if fertig.returncode != 0:
        return ""
    return fertig.stdout.decode(errors="replace")


def pruefe():
    """Nachsehen, was vorhanden ist."""
    lage = Lage(
        ocrmypdf=finde("ocrmypdf") is not None,
        tesseract=finde("tesseract") is not None,
    )
    if lage.tesseract:
        lage.sprachen = _sprachen_von_tesseract()
    return lage
