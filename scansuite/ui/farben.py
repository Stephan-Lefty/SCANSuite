"""Die wenigen Farben, die SCANSuite selbst festlegt.

Nach dem Vorbild von MailBurg (mailburg/ui/farben.py), und zwar aus
demselben Grund: Fast alles überlässt die Oberfläche dem System —
Auswahl, Hintergrund, Schrift, Akzent. Wer die Systemfarben
überschreibt, sieht auf jedem fremden Desktop falsch aus und bricht
Hochkontrast-Themen. Für ein Programm, das auf allen Linux-Umgebungen
laufen soll, wiegt das doppelt.

Zwei Farben lassen sich aber nicht ableiten, weil sie eine *Bedeutung*
tragen und keine Rolle: »hat geklappt« und »ist schiefgegangen«. Dafür
gibt es in keiner Qt-Palette einen Eintrag. Und genau die müssen zum
Thema passen — ein festes ``#c62828`` erreicht auf weißem Grund 5,6 und
auf dunklem nur 2,7, verlangt sind 4,5 nach WCAG AA.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

#: Wie viele Zeichen ein Eingabefeld mindestens zeigen soll, bevor
#: gekürzt wird. **Kein geratener Pixelwert:** Gerechnet wird in
#: Zeichenbreiten der eingestellten Schrift, sonst sitzt die Zahl
#: falsch, sobald jemand die Schrift ändert.
#:
#: Der Deckel muss sein: Ein Pfadfeld darf nicht so breit werden wie der
#: längste denkbare Pfad, sonst sprengt ein Dialog den Bildschirm. Ab
#: hier hilft Rollen im Feld.
#:
#: Übernommen aus MailBurg, dort auf 45 — hier höher, weil die längsten
#: Felder in SCANSuite Installationsbefehle sind. Ein Befehl, den man
#: kopieren soll, darf nicht abgeschnitten dastehen.
FELDBREITE_ZEICHEN = 58


def feldbreite(masse, text: str) -> int:
    """Wie breit ein Eingabefeld für diesen Text sein soll.

    ``masse`` ist die ``QFontMetrics`` des Feldes.
    """
    # Rand und Einzug des Stils dazu, sonst klebt der Text am Rahmen.
    noetig = masse.horizontalAdvance(text) + 12
    return min(noetig, masse.averageCharWidth() * FELDBREITE_ZEICHEN)


#: Für helle Themen. Nachgerechnet auf Weiß: 5,1 und 5,6.
_HELL = {"gut": "#2e7d32", "schlecht": "#c62828"}

#: Für dunkle. Nachgerechnet auf dem üblichen Breeze-Dunkel (#232629):
#: 8,0 und 7,3. Dieselben Farbtöne, nur aufgehellt.
_DUNKEL = {"gut": "#81c784", "schlecht": "#ef9a9a"}

#: Verweise. Qts Standardblau (#0000ff) hat auf dunklem Grund ein
#: Kontrastverhältnis von 2,4 — ein Link, den man nur findet, wenn man
#: weiß, dass er da ist.
_LINK_HELL = "#0645ad"
_LINK_DUNKEL = "#6cb6ff"


def dunkles_thema() -> bool:
    """Ob die Oberfläche gerade dunkel eingestellt ist.

    Gefragt wird die Palette, nicht die Arbeitsumgebung: Das Thema kann
    zur Laufzeit wechseln, und es gibt mehr Arbeitsumgebungen, als man
    einzeln abfragen möchte — bei einem Programm für *alle*
    Linux-Desktops ist das keine theoretische Erwägung.
    """
    anwendung = QApplication.instance()
    if anwendung is None:
        return False
    grund = anwendung.palette().color(QPalette.Window)
    # value() ist der Helligkeitsanteil in HSV, von 0 bis 255.
    return grund.value() < 128


def _rolle(rolle) -> str:
    """Eine Farbe der Systempalette als Zeichenkette.

    **Nie ein fester Farbwert.** Was hier herauskommt, stammt aus dem
    Thema des Anwenders: hell, dunkel oder Hochkontrast. Ein
    einprogrammierter Ton säße in zweien davon falsch.
    """
    anwendung = QApplication.instance()
    if anwendung is None:
        return "#808080"
    return anwendung.palette().color(rolle).name()


def kante() -> str:
    """Die Farbe für Trennlinien zwischen den Bereichen.

    ``Mid`` ist genau dafür da: eine Farbe zwischen Hintergrund und
    Rahmen, die jedes Thema mitliefert und jedes Hochkontrast-Thema
    kräftig setzt. In MailBurg nachgemessen: Zwischen ``Window`` und
    ``Base`` liegen nur 1,15 Kontrast — das liest kein Auge als Grenze.
    """
    return _rolle(QPalette.Mid)


def link() -> str:
    """Farbe für Verweise, passend zum Thema."""
    return _LINK_DUNKEL if dunkles_thema() else _LINK_HELL


def verweis(adresse: str, beschriftung: str) -> str:
    """Ein Verweis, der auf hellem wie dunklem Grund lesbar ist."""
    return f"<a href='{adresse}' style='color: {link()}'>{beschriftung}</a>"


def _waehlen(rolle: str) -> str:
    return (_DUNKEL if dunkles_thema() else _HELL)[rolle]


def gut() -> str:
    """Farbe für »hat geklappt«."""
    return _waehlen("gut")


def schlecht() -> str:
    """Farbe für »ist schiefgegangen«."""
    return _waehlen("schlecht")


def stil(gelungen: bool | None) -> str:
    """Fertiges Stylesheet für eine Zustandsanzeige.

    ``None`` heißt »noch nichts zu sagen« und gibt die Schrift wieder
    frei — dann gilt wieder die Farbe des Themas.
    """
    if gelungen is None:
        return ""
    return f"color: {gut() if gelungen else schlecht()}"


def bereichsrahmen() -> str:
    """Stylesheet, das die Bereiche voneinander abgrenzt.

    Bewusst knapp: nur der Rahmen, keine Hintergründe, keine Schrift.
    Alles andere bleibt beim Thema des Systems.
    """
    strich = kante()
    return (
        # Die Inhaltsbereiche: Listen, Textfelder, Auswahlfelder.
        f"QTreeView, QTableView, QListView, QTextBrowser, QTextEdit, "
        f"QPlainTextEdit, QLineEdit, QComboBox, QSpinBox "
        f"{{ border: 1px solid {strich}; }}\n"
        # Gruppen in den Einstellungen. Qt zeichnet sie je nach Thema mit
        # einem Rahmen, der im Dunkeln nicht zu sehen ist.
        f"QGroupBox {{ border: 1px solid {strich}; border-radius: 3px; "
        f"margin-top: 0.7em; padding-top: 0.4em; }}\n"
        f"QGroupBox::title {{ subcontrol-origin: margin; left: 0.6em; "
        f"padding: 0 0.3em; }}\n"
        # Waagerechte und senkrechte Trennstriche.
        f"QFrame[frameShape=\"4\"], QFrame[frameShape=\"5\"] "
        f"{{ color: {strich}; }}\n"
        # Die Reiter der Einstellungen.
        f"QTabWidget::pane {{ border: 1px solid {strich}; }}\n"
        # Der Kopfbereich mit Gerät und Zustand. Window gegen Base ist
        # die Abstufung, die jedes Thema selbst vorsieht; allein wäre das
        # zu wenig, deshalb die Kante darunter.
        f"QWidget#kopfbereich {{ background: {_rolle(QPalette.Window)}; "
        f"border-bottom: 1px solid {strich}; }}\n"
        # Die Statuszeile unten.
        f"QStatusBar {{ border-top: 1px solid {strich}; }}\n"
        # Qt zeichnet sonst je Element noch einen eigenen Rahmen - drei
        # Kästchen in einer Zeile, die eine durchgehende Leiste sein soll.
        f"QStatusBar::item {{ border: none; }}"
    )


def platzhalter_aufhellen(anwendung) -> None:
    """Macht Platzhaltertexte im dunklen Thema lesbar.

    Qt setzt sie auf die Textfarbe mit halber Deckkraft. Auf hellem
    Grund geht die Rechnung auf, auf dunklem nicht: Hellgrau auf
    Fast-Schwarz mit 50 % verschwindet im selben Dunkel.
    """
    if not dunkles_thema():
        return
    palette = anwendung.palette()
    farbe = QColor(palette.color(QPalette.Text))
    # 70 statt 50 Prozent. Gedämpft genug, um Hinweis zu bleiben, hell
    # genug, um gelesen zu werden.
    farbe.setAlphaF(0.70)
    palette.setColor(QPalette.PlaceholderText, farbe)
    anwendung.setPalette(palette)
