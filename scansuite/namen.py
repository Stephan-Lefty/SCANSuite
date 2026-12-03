"""Wie eine gescannte Datei heißt.

Vier Schemata, mehr nicht. Ein freies Zeitformat stand hier zuerst —
`Scan-%Y%m%d-%H%M%S` —, und das ist für einen Anwender die falsche
Frage: Wer `%Y` nicht kennt, kann den Namen nicht ändern, und wer sich
vertippt, bekommt einen Dateinamen aus Prozentzeichen.

Die fortlaufende Nummer kommt **aus dem Zielordner**, nicht aus einem
Zähler in den Einstellungen. Ein Zähler läuft auseinander, sobald
jemand Dateien verschiebt, den Ordner wechselt oder die Einstellungen
zurücksetzt — und dann überschreibt SCANSuite eine Vorlage, die es
nicht wiederherstellen kann. Der Ordner weiß immer die Wahrheit.
"""

import re
import time
from pathlib import Path

#: Die Schemata, wie sie in der Einstellungsdatei stehen.
NAME_NUMMER = "name_nummer"
NAME_DATUM_NUMMER = "name_datum_nummer"
NAME_DATUM_ZEIT = "name_datum_zeit"
AUS_DEM_DOKUMENT = "aus_dem_dokument"
STANDARD = "standard"

#: Name, Beispiel und Erklärung — die Oberfläche stellt sie zur Auswahl.
SCHEMATA = (
    (STANDARD, "Scan-Datum-Uhrzeit",
     "Scan-20261201-103045", "Die Vorgabe. Jeder Name kommt nur einmal vor."),
    (NAME_NUMMER, "Eigener Name-Nummer",
     "Rechnung-000001", "Fortlaufend gezählt, ohne Datum."),
    (NAME_DATUM_NUMMER, "Eigener Name-Datum-Nummer",
     "Rechnung-20261201-000001", "Je Tag von vorn gezählt."),
    (NAME_DATUM_ZEIT, "Eigener Name-Datum-Uhrzeit",
     "Rechnung-20261201-103045", "Wie die Vorgabe, nur mit eigenem Namen."),
    (AUS_DEM_DOKUMENT, "Aus dem Dokument",
     "Stadtwerke-20261127-01",
     "Absender und Datum, aus dem Brief gelesen. Braucht die "
     "Texterkennung; wird nichts erkannt, gilt die Vorgabe."),
)

ALLE = tuple(s[0] for s in SCHEMATA)

#: Wie viele Stellen die fortlaufende Nummer hat.
NUMMERNSTELLEN = 6

#: Was als eigener Name gilt, wenn keiner eingetragen ist.
ERSATZNAME = "Scan"

#: Zeichen, die in keinem Dateinamen etwas verloren haben.
#: Der Schrägstrich würde ein Verzeichnis aufmachen, die übrigen machen
#: unter Windows und auf Netzlaufwerken Ärger.
VERBOTEN = re.compile(r'[/\\:*?"<>|\x00-\x1f]')


def saeubere(name):
    """Einen eingegebenen Namen für einen Dateinamen tauglich machen."""
    sauber = VERBOTEN.sub("", (name or "").strip())
    # Punkte am Anfang machen die Datei versteckt, Punkte am Ende sind
    # unter Windows ungültig.
    sauber = sauber.strip(". ")
    return sauber or ERSATZNAME


def _datum(zeitpunkt):
    return time.strftime("%Y%m%d", zeitpunkt)


def _uhrzeit(zeitpunkt):
    return time.strftime("%H%M%S", zeitpunkt)


def naechste_nummer(ordner, vorsatz, endung):
    """Die nächste freie Nummer für `vorsatz-NNNNNN.endung`.

    Gelesen wird der Ordner, nicht ein gemerkter Stand. Gibt es
    Lücken, werden sie nicht gefüllt — hochgezählt wird ab der
    höchsten vorhandenen Nummer.
    """
    ordner = Path(ordner)
    if not ordner.is_dir():
        return 1

    muster = re.compile(
        r"^%s-(\d{%d,})%s$" % (re.escape(vorsatz), NUMMERNSTELLEN,
                               re.escape(endung)),
        re.IGNORECASE)
    hoechste = 0
    for eintrag in ordner.iterdir():
        treffer = muster.match(eintrag.name)
        if treffer:
            hoechste = max(hoechste, int(treffer.group(1)))
    return hoechste + 1


def stamm(schema, eigener_name="", zeitpunkt=None, ordner=None,
          endung=".png"):
    """Den Dateinamen ohne Endung bilden.

    `ordner` und `endung` werden nur für die Schemata mit Nummer
    gebraucht — dort muss nachgesehen werden, was schon da ist.
    """
    zeitpunkt = zeitpunkt or time.localtime()
    name = saeubere(eigener_name)

    if schema == STANDARD:
        return "%s-%s-%s" % (ERSATZNAME, _datum(zeitpunkt),
                             _uhrzeit(zeitpunkt))

    if schema == NAME_DATUM_ZEIT:
        return "%s-%s-%s" % (name, _datum(zeitpunkt), _uhrzeit(zeitpunkt))

    if schema == NAME_NUMMER:
        vorsatz = name
    elif schema == NAME_DATUM_NUMMER:
        vorsatz = "%s-%s" % (name, _datum(zeitpunkt))
    else:
        # **Auch »Aus dem Dokument« landet hier**, und das mit Absicht:
        # Der Name steht erst fest, wenn der Text erkannt ist, und
        # erkannt wird erst, wenn die Datei geschrieben ist. Bis dahin
        # heißt sie wie die Vorgabe und wird danach umbenannt. Wird
        # nichts erkannt, bleibt dieser Name — eine Datei ohne Namen
        # gibt es nie.
        #
        # Das gilt genauso für ein unbekanntes Schema aus einer
        # neueren Fassung.
        return "%s-%s-%s" % (ERSATZNAME, _datum(zeitpunkt),
                             _uhrzeit(zeitpunkt))

    nummer = naechste_nummer(ordner or ".", vorsatz, endung)
    return "%s-%0*d" % (vorsatz, NUMMERNSTELLEN, nummer)


def beispiel(schema, eigener_name="", zeitpunkt=None):
    """Wie ein Name aussähe — für die Oberfläche.

    Ohne in den Ordner zu sehen: Die Nummer ist hier nur ein Beispiel.
    """
    zeitpunkt = zeitpunkt or time.localtime()
    name = saeubere(eigener_name)
    beispielnummer = "1".rjust(NUMMERNSTELLEN, "0")

    if schema == NAME_NUMMER:
        return "%s-%s" % (name, beispielnummer)
    if schema == NAME_DATUM_NUMMER:
        return "%s-%s-%s" % (name, _datum(zeitpunkt), beispielnummer)
    if schema == NAME_DATUM_ZEIT:
        return "%s-%s-%s" % (name, _datum(zeitpunkt), _uhrzeit(zeitpunkt))
    if schema == AUS_DEM_DOKUMENT:
        # Ein erfundenes Beispiel, kein Rechenergebnis: Was wirklich
        # herauskommt, steht erst nach dem Scan fest. **Mit Nummer**,
        # denn die trägt auch der erste Brief — sonst zeigt die
        # Vorschau einen Namen, den es so nie gibt.
        return "Stadtwerke-%s-%0*d" % (_datum(zeitpunkt),
                                       ZAEHLSTELLEN, 1)
    return "%s-%s-%s" % (ERSATZNAME, _datum(zeitpunkt), _uhrzeit(zeitpunkt))


#: Wie viele Stellen die Zählnummer bei gleichnamigen Briefen hat.
#:
#: **Zwei, und das ist keine Schönheitsfrage.** Mit einer Stelle
#: sortiert der Dateimanager »-10« vor »-2«, weil er Zeichen
#: vergleicht und nicht Zahlen:
#:
#:     Musterka-202611-10.pdf
#:     Musterka-202611-2.pdf
#:     Musterka-202611-3.pdf
#:
#: Am 03.12.2026 an zwölf nachgestellten Briefen gesehen, nachdem
#: Stephan nach dem Durchzählen gefragt hatte. Zwei Stellen reichen
#: bis 99 Briefe derselben Stelle im selben Monat; danach wird die
#: Nummer von selbst dreistellig und sortiert wieder daneben — aber
#: dann gibt es ein anderes Problem als Dateinamen.
ZAEHLSTELLEN = 2


def _durchgezaehlt(vorsatz, nummer, endung):
    """Der Dateiname mit angehängter Zählnummer."""
    return "%s-%0*d%s" % (vorsatz, ZAEHLSTELLEN, nummer, endung)


def aus_brief(absender, datum, ordner=None, endung=".pdf", genau=True):
    """Den Dateinamen aus dem bilden, was im Brief stand.

    `absender` und `datum` kommen aus `briefkopf.lies()`. Fehlt eines
    von beiden, ist die Antwort **leer** — dann behält die Datei den
    Namen, unter dem sie geschrieben wurde.

    Das Datum steht hinten, nicht vorn. Vorn sortiert der Dateimanager
    nach Datum, und wer Post sucht, sucht nach dem Absender: Alle
    Briefe derselben Stelle stehen dann beieinander, in zeitlicher
    Ordnung.

    **Mit `genau=False` entfällt der Tag** und der Name endet auf
    `JJJJMM`. Serienbriefe datieren oft nur auf den Monat — »Im
    November 2026«, »12/2026«. Einen Tag dazuzuschreiben, der im Brief
    nicht steht, wäre eine Behauptung; und die Sortierung bleibt
    richtig, weil `202611` vor `20261105` steht.
    """
    name = saeubere(absender)
    if not absender or datum is None or name == ERSATZNAME:
        return ""

    gestalt = "%Y%m%d" if genau else "%Y%m"
    vorsatz = "%s-%s" % (name, datum.strftime(gestalt))
    if ordner is None:
        # Ohne Ordner lässt sich nicht nachsehen, was schon da ist —
        # dann die erste Nummer. **Auch hier mit Nummer**: Wer die
        # Vorschau liest, soll den Namen sehen, der wirklich entsteht.
        return _durchgezaehlt(vorsatz, 1, "")

    # **Mehrere Briefe können vom selben Tag und derselben Stelle
    # kommen** — eine Mahnung und eine Rechnung etwa, oder zwei
    # Schreiben aus demselben Monat, wenn das Datum nur den Monat
    # hergibt. Dann wird durchgezählt, statt die erste zu
    # überschreiben.
    #
    # **Auch die erste bekommt eine Nummer**, und das ist Stephans
    # Entscheidung vom 03.12.2026. Mein erster Entwurf ließ sie weg
    # und nummerierte ab der zweiten — das sortierte die erste hinter
    # ihre Nachfolger, weil der Bindestrich im Zeichenvergleich vor
    # dem Punkt kommt:
    #
    #     Musterka-202611-02.pdf
    #     Musterka-202611-03.pdf
    #     Musterka-202611.pdf      ← die erste, und sie stand hinten
    #
    # Ich hatte dagegen gehalten, die erste nachträglich umzubenennen
    # sei gefährlich — sie kann längst verschickt oder in einer Cloud
    # liegen. Stephan hat das Argument richtig gedreht: **Weil der
    # zweite Brief erst Wochen später kommen kann, muss die Nummer von
    # Anfang an da sein.** Dann wird nie nachträglich umbenannt, die
    # Ordnung stimmt, und ein Name ist drei Zeichen länger.
    nummer = 1
    while (Path(ordner) / _durchgezaehlt(vorsatz, nummer,
                                        endung)).exists():
        nummer += 1
    return _durchgezaehlt(vorsatz, nummer, endung)[:-len(endung)]
