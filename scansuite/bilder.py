"""Wo die Symbole liegen.

Liegt bewusst in `scansuite/` und nicht in `scansuite/ui/`: Auch ein
Dienst ohne Oberfläche braucht den Pfad zum Symbol für die
Benachrichtigungen, und der darf nicht von PySide6 abhängen.

**Die Symbole liegen im Paket, nicht daneben.** In MailBurg hat genau
das einmal gefehlt: `pip install` nimmt nur mit, was *im* Paket steht;
auf einem Rechner mit Quelltext fällt das nie auf, weil die Datei im
Repo gefunden wird — beim Anwender kam nichts an.
"""

import os
from pathlib import Path

#: Wo im installierten System nach Symbolen gesucht wird.
SYSTEMPFADE = (
    "/usr/share/icons/hicolor",
    "/usr/local/share/icons/hicolor",
)

NAME = "scansuite"


def _mitgeliefert():
    return Path(__file__).resolve().parent / "bilder" / "hicolor"


def _nutzerpfad():
    basis = os.environ.get("XDG_DATA_HOME")
    wurzel = Path(basis) if basis else Path.home() / ".local" / "share"
    return wurzel / "icons" / "hicolor"


def symbol(groesse=48):
    """Pfad zum Symbol in der gewünschten Größe, oder None.

    Gesucht wird zuerst im Paket — das ist die Fassung, die zum
    Programm gehört. Erst danach kommen die Systempfade; dort könnte
    ein Symbolthema eine eigene Fassung hinterlegt haben.
    """
    ordner = "%dx%d" % (groesse, groesse)
    for wurzel in (_mitgeliefert(), _nutzerpfad(),
                   *(Path(p) for p in SYSTEMPFADE)):
        pfad = Path(wurzel) / ordner / "apps" / ("%s.png" % NAME)
        if pfad.is_file():
            return pfad
    return None


def groessen():
    """Welche Größen mitgeliefert werden."""
    wurzel = _mitgeliefert()
    if not wurzel.is_dir():
        return []
    gefunden = []
    for eintrag in wurzel.iterdir():
        if not eintrag.is_dir() or "x" not in eintrag.name:
            continue
        if (eintrag / "apps" / ("%s.png" % NAME)).is_file():
            gefunden.append(int(eintrag.name.split("x")[0]))
    return sorted(gefunden)


def bestes_symbol():
    """Das größte mitgelieferte Symbol — für Fenster und Tray."""
    vorhanden = groessen()
    return symbol(vorhanden[-1]) if vorhanden else None
