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
from pathlib import Path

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

    pypi: str = ""
    """Name auf PyPI, falls es sich auch ohne Verwalterrechte in die
    eigene Umgebung holen lässt.

    **Das ist nicht nur Bequemlichkeit.** Auf Arch und Manjaro ist
    `ocrmypdf` gar nicht paketiert — es liegt im AUR. Am 01.12.2026 im
    Betrieb: `sudo pacman -S ocrmypdf` endete mit »Ziel nicht
    gefunden«. Über PyPI geht es, und zwar ohne sudo."""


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
    pypi="ocrmypdf",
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

SCHLUESSELBUND = Baustein(
    kennung="keyring",
    name="Anbindung an den Schlüsselbund",
    wofuer="Ihr Schreibtisch hat einen Schlüsselbund (KWallet unter KDE, "
           "die Passwortverwaltung unter GNOME). Es fehlt der Weg "
           "dorthin — und in die Einstellungsdatei gehört das Passwort "
           "nicht, die ist Klartext und landet in jeder Sicherung.",
    pakete={
        "apt": "python3-keyring",
        "pacman": "python-keyring",
        "dnf": "python3-keyring",
        "zypper": "python3-keyring",
    },
    pypi="keyring",
)

#: Was zur Texterkennung gehört — und **nur** das. Der Knopf
#: »Texterkennung entfernen« arbeitet mit dieser Gruppe; stünde der
#: Schlüsselbund darin, nähme er beim Entfernen den Cloud-Zugang mit.
TEXTERKENNUNG = (OCRMYPDF, SPRACHDATEN)

ALLE = TEXTERKENNUNG + (SCHLUESSELBUND,)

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
    """Was für die Texterkennung gerade fehlt.

    Gefragt wird nach der *Sache*, nicht nach dem Paket: Ein
    installiertes tesseract ohne deutsche Sprachdaten ist nicht
    dasselbe wie ein vorhandenes tesseract.

    **Der Schlüsselbund steht hier nicht mit drin.** Er wird nur für
    den WebDAV-Weg gebraucht; wer die Cloud nicht benutzt, soll nicht
    beim Start gefragt werden, ob er etwas nachrüsten will.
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


def fehlender_schluesselbund():
    """`[SCHLUESSELBUND]`, wenn er fehlt — sonst leer.

    Als Liste, damit es direkt in den Nachrüstdialog passt.
    """
    from . import cloud
    return [] if cloud.schluesselbund_da() else [SCHLUESSELBUND]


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


def paket_bekannt(name, verwaltung=None):
    """Kennt die Paketverwaltung dieses Paket überhaupt?

    **Ohne diese Prüfung scheitert die ganze Installation an einem
    falschen Namen.** `pacman` und `apt` brechen ab, sobald *ein*
    Paket der Liste unauffindbar ist — auch die übrigen werden dann
    nicht installiert, obwohl sie es gäbe.
    """
    verwaltung = verwaltung or paketverwaltung()
    befehle = {
        "apt": ["apt-cache", "show", name],
        "pacman": ["pacman", "-Si", name],
        "dnf": ["dnf", "info", name],
        "zypper": ["zypper", "--non-interactive", "info", name],
    }
    befehl_ = befehle.get(verwaltung)
    if not befehl_ or shutil.which(befehl_[0]) is None:
        return False
    try:
        fertig = subprocess.run(befehl_, capture_output=True, timeout=30,
                                check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return fertig.returncode == 0


def ueber_pip(bausteine):
    """Welche Bausteine sich ohne Verwalterrechte holen lassen."""
    return [b for b in bausteine if b.pypi]


def pip_befehl(bausteine):
    """Der pip-Aufruf in die eigene Umgebung — ohne sudo, ohne Terminal."""
    namen = [b.pypi for b in ueber_pip(bausteine)]
    if not namen:
        return []
    return [sys.executable, "-m", "pip", "install", "--upgrade"] + namen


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
    if gefunden is None:
        return None
    programm, schalter = gefunden

    # Zwei Wege, nacheinander im selben Terminal: Was die
    # Paketverwaltung kennt, kommt von dort; der Rest aus PyPI in die
    # eigene Umgebung. Auf Arch betrifft das ocrmypdf, das es als
    # Systempaket nicht gibt.
    systempaket, pip, _nichts = plan(bausteine)
    teile = []
    if systempaket:
        teile.append(" ".join(befehl(systempaket)))
    if pip:
        teile.append(" ".join(pip_befehl(pip)))
    if not teile:
        return None
    innen = " && ".join(teile)
    # Nach der Installation stehenbleiben, damit man die Ausgabe lesen
    # kann - und erst dann die Marke setzen.
    skript = (
        "echo '== SCANSuite rüstet nach =='; echo; "
        "echo '%s'; echo; " % innen.replace("'", "'\\''") +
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


def plan(bausteine, verwaltung=None):
    """Wie sich diese Bausteine hier beschaffen lassen.

    Gibt (ueber_systempaket, ueber_pip, aussichtslos) zurück.

    **Geprüft wird, ob es das Paket gibt — nicht, ob wir einen Namen
    dafür hinterlegt haben.** Am 01.12.2026 stand `ocrmypdf` als
    pacman-Paket in der Tabelle; es existiert dort aber nicht, und
    `pacman` brach mit »Ziel nicht gefunden« ab, ohne irgendetwas zu
    installieren.
    """
    verwaltung = verwaltung or paketverwaltung()
    systempaket, pip, nichts = [], [], []
    for baustein in bausteine:
        name = baustein.pakete.get(verwaltung)
        if name and paket_bekannt(name, verwaltung):
            systempaket.append(baustein)
        elif baustein.pypi:
            pip.append(baustein)
        else:
            nichts.append(baustein)
    return systempaket, pip, nichts


def erklaere_plan(systempaket, pip, nichts, verwaltung=None):
    """Was passieren wird, in Sätzen für die Oberfläche."""
    verwaltung = verwaltung or paketverwaltung()
    zeilen = []
    if systempaket:
        zeilen.append(
            "Über die Paketverwaltung (fragt nach dem Verwalterpasswort): "
            + ", ".join(b.name for b in systempaket))
    if pip:
        zeilen.append(
            "In die eigene Umgebung von SCANSuite, ohne Verwalterrechte: "
            + ", ".join(b.name for b in pip))
    if nichts:
        zeilen.append(
            "Dafür gibt es hier keinen Weg: "
            + ", ".join(b.name for b in nichts))
    return zeilen


def entfernbar(bausteine):
    """Was SCANSuite selbst wieder loswerden kann.

    **Nur was wir selbst in die eigene Umgebung geholt haben.**
    Systempakete rührt SCANSuite nicht an: Sie können von anderen
    Programmen gebraucht werden, und ein Werkzeug, das ungefragt
    Systempakete entfernt, ist gefährlicher als eines, das zu wenig
    kann. Wer ein Systempaket loswerden will, tut das über seine
    Paketverwaltung.
    """
    eigene = Path(sys.prefix) / "bin"
    gefunden = []
    for baustein in bausteine:
        if not baustein.pypi:
            continue
        if (eigene / baustein.pypi).is_file():
            gefunden.append(baustein)
    return gefunden


def entfernbefehl(bausteine):
    """Der pip-Aufruf zum Entfernen — ohne sudo."""
    namen = [b.pypi for b in bausteine if b.pypi]
    if not namen:
        return []
    return [sys.executable, "-m", "pip", "uninstall", "-y"] + namen


def entfernt(bausteine):
    """Nachsehen, ob es wirklich weg ist.

    Dieselbe Regel wie beim Installieren: »Erledigt« heißt
    nachgesehen, nicht geglaubt.
    """
    noch_da = [b for b in bausteine
               if b.pypi and (Path(sys.prefix) / "bin" / b.pypi).is_file()]
    if not noch_da:
        return True, "Entfernt. Die Texterkennung ist jetzt " \
                     "ausgeschaltet."
    return False, ("Das ist noch da: %s"
                   % ", ".join(b.name for b in noch_da))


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
