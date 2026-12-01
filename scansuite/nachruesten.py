"""Was fehlt — und ein Weg, es ohne Terminal zu bekommen.

**»Hier ist ein Befehl, tippen Sie ihn ins Terminal« ist keine
Lösung.** Für jemanden, der SCANSuite auf einem fertigen System
vorfindet, ist es die Stelle, an der er aufhört.

Nach dem Vorbild von MailBurg (`core/nachruesten.py`), samt der vier
Festlegungen, die sich dort bewährt haben:

*Der Befehl wird gezeigt, bevor er läuft.* Ein Programm, das ungefragt
Pakete auf einem fremden Rechner installiert, hat sein Vertrauen
verspielt, auch wenn es das Richtige tut.

*Ein sichtbares Terminal, nicht `pkexec`.* Im Terminal sieht der
Anwender, was installiert wird, und wenn etwas schiefgeht, steht die
Ursache da, statt in einem Rückgabewert zu verschwinden.

*Niemals von selbst.* Der Anwender drückt den Knopf, oder es passiert
nichts.

*Was sich nicht automatisch machen lässt, wird gesagt statt
verschwiegen.* Auf einer unbekannten Distribution bleibt der Befehl
zum Abtippen, und daneben steht, warum es keinen Knopf gibt.
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

from . import texterkennung


@dataclass(frozen=True)
class Baustein:
    """Etwas, das SCANSuite braucht und nicht mitbringt."""

    kennung: str
    name: str
    """Wie es im Fenster heißt — die Sache, nicht der Paketname."""

    wofuer: str
    """Was ohne diesen Baustein nicht geht. Ein Satz, kein Fachjargon."""

    pakete: dict
    """Paketverwaltung auf Paketnamen — dieselbe Sache heißt überall
    anders."""


OCRMYPDF = Baustein(
    kennung="ocrmypdf",
    name="Texterkennung",
    wofuer="Ohne das lassen sich gescannte PDF nicht durchsuchbar machen.",
    pakete={
        "apt": "ocrmypdf",
        "pacman": "ocrmypdf",
        "dnf": "ocrmypdf",
        "zypper": "ocrmypdf",
    },
)

SPRACHDATEN = Baustein(
    kennung="sprachdaten",
    name="Deutsche Sprachdaten",
    wofuer="Ohne sie liest die Texterkennung deutsche Texte mit dem "
           "englischen Modell — und der Unsinn landet im PDF.",
    pakete={
        "apt": "tesseract-ocr-deu",
        "pacman": "tesseract-data-deu",
        "dnf": "tesseract-langpack-deu",
        "zypper": "tesseract-ocr-traineddata-german",
    },
)

ALLE = (OCRMYPDF, SPRACHDATEN)

#: Welches Terminal, und wie man ihm einen Befehl übergibt.
TERMINALS = (
    ("x-terminal-emulator", "-e"),
    ("gnome-terminal", "--"),
    ("konsole", "-e"),
    ("xfce4-terminal", "-x"),
    ("mate-terminal", "-x"),
    ("alacritty", "-e"),
    ("kitty", "-e"),
    ("foot", "-e"),
    ("xterm", "-e"),
)

#: Wie die Terminals nach einer Fensterposition fragen lassen.
GEOMETRIESCHALTER = ("--geometry", "--qwindowgeometry", "-geometry")


def fehlendes():
    """Was gerade fehlt.

    Gefragt wird nach der *Sache*, nicht nach dem Paket: Ein
    installiertes tesseract ohne deutsche Sprachdaten ist nicht
    dasselbe wie ein vorhandenes tesseract.
    """
    lage = texterkennung.pruefe()
    fehlt = []
    if not lage.ocrmypdf:
        fehlt.append(OCRMYPDF)
    # Die Sprachdaten kommen bei fehlendem tesseract mit dem Paket; ist
    # tesseract da und die Sprache nicht, braucht es sie einzeln.
    deutsch_da = any(k == "deu" for k, _ in lage.sprachen)
    if not deutsch_da:
        fehlt.append(SPRACHDATEN)
    return fehlt


def paketverwaltung():
    """Welche Paketverwaltung hier zuständig ist — oder None.

    **Über das vorhandene Programm, nicht über den Namen der
    Distribution.** `/etc/os-release` kennt Dutzende Ableger, und die
    nächste heißt wieder anders; `apt-get` heißt überall `apt-get`.
    """
    if sys.platform != "linux":
        return None
    for programm, name in (("apt-get", "apt"), ("pacman", "pacman"),
                           ("dnf", "dnf"), ("zypper", "zypper")):
        if shutil.which(programm):
            return name
    return None


def _im_flatpak():
    return os.path.exists("/.flatpak-info")


def warum_nicht():
    """Warum es hier keinen Knopf gibt — oder leer, wenn es einen gibt.

    Der Grund steht als Satz und nicht als Fehlernummer: Er landet
    unverändert im Fenster.
    """
    if sys.platform != "linux":
        return "Das automatische Nachrüsten gibt es nur unter Linux."
    if _im_flatpak():
        return ("In einem Flatpak lässt sich nichts ins System "
                "installieren — das muss außerhalb geschehen.")
    if paketverwaltung() is None:
        return ("Die Paketverwaltung dieses Systems ist unbekannt. "
                "Der Befehl steht unten zum Abtippen.")
    if terminal() is None:
        return ("Es wurde kein Terminalprogramm gefunden. Der Befehl "
                "steht unten zum Abtippen.")
    if shutil.which("sudo") is None:
        return ("sudo fehlt. Der Befehl steht unten zum Abtippen und "
                "muss als Verwalter laufen.")
    return ""


def paketnamen(bausteine, verwaltung=None):
    """Die Paketnamen für diese Bausteine auf diesem System."""
    verwaltung = verwaltung or paketverwaltung()
    namen = []
    for baustein in bausteine:
        name = baustein.pakete.get(verwaltung)
        if name and name not in namen:
            namen.append(name)
    return namen


def befehl(bausteine, verwaltung=None):
    """Der Installationsbefehl als Liste, oder leer."""
    verwaltung = verwaltung or paketverwaltung()
    namen = paketnamen(bausteine, verwaltung)
    if not namen:
        return []
    vorne = {
        "apt": ["sudo", "apt-get", "install", "-y"],
        "pacman": ["sudo", "pacman", "-S", "--needed", "--noconfirm"],
        "dnf": ["sudo", "dnf", "install", "-y"],
        "zypper": ["sudo", "zypper", "install", "-y"],
    }.get(verwaltung)
    return (vorne + namen) if vorne else []


def zum_abtippen(bausteine, verwaltung=None):
    """Derselbe Befehl als eine Zeile.

    **Ohne Satzzeichen dahinter.** In MailBurg stand einmal »…
    tesseract-ocr-deu, unter Arch: …« in der Meldung; das Komma wurde
    mitkopiert, und die Installation scheiterte an einem Paket, das es
    nicht gibt.
    """
    teile = befehl(bausteine, verwaltung)
    return " ".join(teile)


def terminal():
    """Das Terminalprogramm dieses Systems, mit seinem Schalter."""
    for name, schalter in TERMINALS:
        pfad = shutil.which(name)
        if pfad:
            return pfad, schalter
    return None


def geometrieschalter(programm):
    """Fragt das Terminal selbst, wie es nach einer Position fragt.

    **Nachgesehen statt erinnert, und hier zwingend.** Dieselbe Sache
    heißt bei jedem Terminal anders: `gnome-terminal` kennt
    `--geometry`, `konsole` nur das Qt-eigene `--qwindowgeometry`,
    `xterm` schreibt es mit einem Strich. Und hinter
    `x-terminal-emulator` kann jedes davon stecken.

    Ein geratener Schalter wäre teuer: Ein Terminal, das sein erstes
    Argument nicht versteht, startet gar nicht — und dann wartet der
    Dialog auf ein Fenster, das nie aufgeht.
    """
    try:
        hilfe = subprocess.run([programm, "--help"], capture_output=True,
                               timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (hilfe.stdout + hilfe.stderr).decode(errors="replace")
    for schalter in GEOMETRIESCHALTER:
        if schalter in text:
            return schalter
    return None


def _geschuetzt(pfad):
    """Einen Pfad für die Shell sicher machen."""
    return "'" + str(pfad).replace("'", "'\\''") + "'"


def im_terminal(bausteine, fertigmarke, position=None):
    """Die Installation in einem sichtbaren Terminal starten.

    `fertigmarke` ist ein Dateipfad. Das Terminal legt ihn an, wenn es
    durch ist — **darauf wird gewartet, nicht auf den Prozess.**
    `gnome-terminal` kehrt sofort zurück, weil es die Arbeit an einen
    Server weiterreicht; wer auf diesen Prozess wartet, wartet nicht.

    Gibt den Prozess zurück, oder None, wenn es nicht geht.
    """
    gefunden = terminal()
    if gefunden is None or not befehl(bausteine):
        return None
    programm, schalter = gefunden

    innen = " ".join(befehl(bausteine))
    # Nach der Installation stehenbleiben, damit man die Ausgabe lesen
    # kann - und erst dann die Marke setzen.
    skript = (
        "echo '== SCANSuite rüstet nach =='; echo; "
        "%s; ergebnis=$?; echo; "
        "if [ $ergebnis -eq 0 ]; then echo 'Fertig.'; "
        "else echo 'Das hat nicht geklappt.'; fi; "
        "touch %s; "
        "echo; read -p 'Eingabetaste schließt dieses Fenster.' _"
        % (innen, _geschuetzt(fertigmarke))
    )

    aufruf = [programm]
    if position is not None:
        schalter_pos = geometrieschalter(programm)
        if schalter_pos:
            # **Nur die Lage, keine Größe.** In »80x24+0+0« zählen die
            # ersten beiden Zahlen bei gnome-terminal Zeichen und
            # Zeilen, bei allem über Qt dagegen Bildpunkte.
            x, y = position
            aufruf += [schalter_pos, "+%d+%d" % (x, y)]
    aufruf += [schalter, "sh", "-c", skript]

    try:
        return subprocess.Popen(aufruf)
    except (OSError, subprocess.SubprocessError):
        return None


def ergebnis(bausteine):
    """Nachsehen, ob es jetzt da ist.

    **»Erledigt« heißt nachgesehen, nicht geglaubt.** `apt-get` meldet
    auch dann Erfolg, wenn es nichts zu tun fand, und der Anwender kann
    die Passwortabfrage weggeklickt haben. Gezählt wird allein, ob der
    Baustein jetzt vorhanden ist.
    """
    offen = [b for b in fehlendes() if b in bausteine]
    if not offen:
        return True, "Alles da. Die Texterkennung lässt sich jetzt " \
                     "einschalten."
    namen = ", ".join(b.name for b in offen)
    return False, "Das fehlt weiterhin: %s" % namen
