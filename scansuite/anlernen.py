"""Tasten eines unbekannten Scanners selbst herausfinden.

**Das ist der Unterschied zwischen einem Programm für einen Scanner
und einem für alle.** Für die CanoScan LiDE 400 steht im Quelltext des
SANE-Treibers, dass der Tastencode in Byte 0x13 liegt. Für die
allermeisten Geräte steht das nirgends.

Es lässt sich aber messen. Drückt jemand nacheinander verschiedene
Tasten, unterscheiden sich die Pakete an genau einer Stelle — und
diese Stelle ist das Tastenbyte. Die Werte darin sind die Tastencodes.

Hier steht nur die Auswertung, ohne jeden Gerätezugriff: Pakete rein,
Profil raus. Dadurch lässt sich auch das prüfen, was am eigenen Gerät
gar nicht herbeizuführen ist — ein Scanner, der alle Tasten über
dieselbe Stelle meldet, oder einer, der nur einen Zähler hochzählt.
"""

from dataclasses import dataclass, field

from .tasten.profile import Profil, Taste


class AnlernFehler(Exception):
    """Aus diesen Proben lässt sich kein Profil ableiten."""


@dataclass
class Probe:
    """Ein Tastendruck, wie er aufgenommen wurde."""

    name: str
    """Was der Benutzer als Aufschrift angegeben hat."""

    pakete: list = field(default_factory=list)
    """Alle Pakete, die bei diesem Druck kamen."""


def _gleiche_laenge(proben):
    laengen = {len(p) for probe in proben for p in probe.pakete}
    return len(laengen) == 1


def unterscheidende_stellen(proben):
    """Welche Bytes sich zwischen den Tasten unterscheiden.

    Eine Stelle zählt nur, wenn sie *innerhalb* einer Taste immer
    gleich ist und *zwischen* den Tasten verschieden. Eine Stelle, die
    schon bei derselben Taste schwankt, ist ein Zähler oder ein
    Zeitstempel — kein Tastencode.
    """
    if len(proben) < 2:
        return []
    laenge = min(len(p) for probe in proben for p in probe.pakete)

    gefunden = []
    for stelle in range(laenge):
        je_taste = []
        for probe in proben:
            werte = {paket[stelle] for paket in probe.pakete}
            if len(werte) != 1:
                break          # schwankt bei derselben Taste
            je_taste.append(werte.pop())
        else:
            if len(set(je_taste)) == len(je_taste):
                gefunden.append(stelle)
    return gefunden


def werte_an(proben, stelle):
    """Welchen Wert jede Taste an dieser Stelle hat."""
    return {probe.name: probe.pakete[0][stelle] for probe in proben}


def auswerten(proben, kennung="angelernt", bezeichnung=None,
              lauschstelle=None):
    """Aus den Proben ein Profil bauen.

    Wirft `AnlernFehler`, wenn sich keine eindeutige Stelle findet —
    dann ist Raten schlimmer als Zugeben.
    """
    proben = [p for p in proben if p.pakete]
    if not proben:
        raise AnlernFehler(
            "Es kam kein einziges Paket an. Meldet dieses Gerät seine "
            "Tasten überhaupt?")

    if len(proben) == 1:
        # Eine einzelne Taste lässt sich nicht gegen andere abgrenzen.
        # Dann gilt: Paket da heißt gedrückt.
        return _einzeltaste(proben[0], kennung, bezeichnung, lauschstelle)

    stellen = unterscheidende_stellen(proben)
    if not stellen:
        raise AnlernFehler(
            "Alle Tasten senden dasselbe Paket. Dieses Gerät "
            "unterscheidet seine Tasten offenbar nicht — oder es wurde "
            "mehrfach dieselbe gedrückt.")

    # Die erste brauchbare Stelle nehmen. Gibt es mehrere, sind die
    # weiteren meist Begleitangaben, die sich zufällig mitändern.
    stelle = stellen[0]
    zuordnung = werte_an(proben, stelle)

    tasten = tuple(
        Taste(code=zuordnung[probe.name], name=probe.name)
        for probe in proben)

    return Profil(
        kennung=kennung,
        bezeichnung=bezeichnung or "Selbst angelernt",
        art="tastenbyte",
        tasten=tasten,
        endpunkt=lauschstelle.endpunkt if lauschstelle else 0x81,
        schnittstelle=lauschstelle.schnittstelle if lauschstelle else 0,
        bestaetigt=False,
        anmerkung="Vom Benutzer angelernt. Tastencode in Byte 0x%02x."
                  % stelle,
    ), stelle


def _einzeltaste(probe, kennung, bezeichnung, lauschstelle):
    return Profil(
        kennung=kennung,
        bezeichnung=bezeichnung or "Selbst angelernt",
        art="druckmarke",
        tasten=(Taste(code=0x01, name=probe.name),),
        endpunkt=lauschstelle.endpunkt if lauschstelle else 0x81,
        schnittstelle=lauschstelle.schnittstelle if lauschstelle else 0,
        bestaetigt=False,
        anmerkung="Vom Benutzer angelernt. Nur eine Taste, deshalb "
                  "gilt: Paket empfangen heißt gedrückt.",
    ), None


def beschreibe(proben, stelle):
    """Was gefunden wurde, in Worten — für die Oberfläche."""
    if stelle is None:
        return ("Es wurde nur eine Taste angelernt. SCANSuite wertet "
                "künftig jedes Paket dieses Geräts als Tastendruck.")
    zuordnung = werte_an(proben, stelle)
    zeilen = ["Der Tastencode steht in Byte 0x%02x:" % stelle]
    for name, wert in zuordnung.items():
        zeilen.append("    %-24s 0x%02x" % (name, wert))
    return "\n".join(zeilen)
