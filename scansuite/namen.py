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
        # Unbekanntes Schema, etwa aus einer neueren Fassung.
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
    return "%s-%s-%s" % (ERSATZNAME, _datum(zeitpunkt), _uhrzeit(zeitpunkt))
