"""Was hinter einer Taste stehen kann.

Hier steht nur, *welche* Aktionen es gibt und was sie bedeuten — nicht,
wie sie ausgeführt werden. Die Oberfläche braucht die Liste, um sie zur
Auswahl zu stellen, und der Dienst braucht sie, um eine Einstellung
einem Ablauf zuzuordnen. Beide sollen dieselbe Liste sehen.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Aktion:
    """Eine Aktion, die sich einer Taste zuordnen lässt."""

    kennung: str
    """Was in der Einstellungsdatei steht."""

    name: str
    """Was in der Oberfläche steht."""

    erklaerung: str
    """Ein Satz, der sagt, was passiert."""

    scannt: bool = True
    """Ob dafür das Gerät gebraucht wird.

    Wichtig, weil SCANSuite für einen Scan das USB-Interface abgeben
    muss und so lange keine Tasten hört.
    """

    braucht: tuple = ()
    """Fremdprogramme, ohne die es nicht geht."""


NICHTS = Aktion(
    kennung="nichts",
    name="Nichts tun",
    erklaerung="Die Taste wird gemeldet, löst aber nichts aus.",
    scannt=False,
)

SCAN_DATEI = Aktion(
    kennung="scan_datei",
    name="Scannen und ablegen",
    erklaerung="Scannt eine Seite und legt sie als Bilddatei im "
               "Zielordner ab. Ohne Texterkennung — ein Bild kann "
               "keinen Text tragen.",
)

PDF_ANHAENGEN = Aktion(
    kennung="pdf_anhaengen",
    name="Seite an PDF anhängen",
    erklaerung="Scannt eine Seite und sammelt sie. Erst der Abschluss "
               "schreibt die Datei.",
)

PDF_ABSCHLIESSEN = Aktion(
    kennung="pdf_abschliessen",
    name="PDF abschließen",
    erklaerung="Schreibt die gesammelten Seiten als ein PDF. Hier "
               "wirkt die Texterkennung, falls sie eingeschaltet ist. "
               "Ohne gesammelte Seiten passiert nichts.",
    scannt=False,
)

KOPIE_DRUCKEN = Aktion(
    kennung="kopie_drucken",
    name="Kopie an den Drucker",
    erklaerung="Scannt eine Seite und schickt sie an den Drucker.",
    braucht=("lp",),
)

AN_THUNDERBIRD = Aktion(
    # **Die Kennung bleibt »an_thunderbird«, der Name nicht.** Sie
    # steht in jeder Einstellungsdatei; sie zu ändern hieße, allen
    # Anwendern ihre Tastenbelegung wegzunehmen. Der Name dagegen war
    # falsch, seit die Aktion das eingestellte Mailprogramm öffnet
    # und nicht mehr nur Thunderbird — gemeldet am 05.12.2026 von
    # einem Anwender mit Evolution.
    kennung="an_thunderbird",
    name="Als Anhang verschicken",
    erklaerung="Scannt eine Seite und öffnet eine neue Nachricht mit "
               "dem PDF im Anhang — in dem Mailprogramm, das Sie als "
               "Standard eingestellt haben.",
    # **Keine harte Voraussetzung mehr.** Welches Programm zuständig
    # ist, weiß die Arbeitsumgebung; nach »thunderbird« zu suchen
    # hätte die Aktion bei allen anderen grau gelassen.
    braucht=(),
)

IN_CLOUD = Aktion(
    kennung="in_cloud",
    name="In die Cloud hochladen",
    erklaerung="Scannt eine Seite, legt sie im Zielordner ab und lädt "
               "sie zusätzlich in die eingerichtete Cloud. Dafür muss "
               "die Cloud in den Einstellungen eingerichtet sein.",
)

SENDEN_FRAGEN = Aktion(
    kennung="senden_fragen",
    name="Verschicken — nachfragen, wohin",
    erklaerung="Scannt eine Seite und fragt dann, ob sie an das "
               "Mailprogramm oder in die Cloud geht. Bleibt die Frage "
               "unbeantwortet, liegt der Scan im Zielordner.",
)


ALLE = (
    NICHTS,
    SCAN_DATEI,
    PDF_ANHAENGEN,
    PDF_ABSCHLIESSEN,
    KOPIE_DRUCKEN,
    AN_THUNDERBIRD,
    IN_CLOUD,
    SENDEN_FRAGEN,
)

NACH_KENNUNG = {a.kennung: a for a in ALLE}


def aktion_fuer(kennung):
    """Die Aktion zu einer Kennung, oder `NICHTS` bei unbekannter.

    Eine unbekannte Kennung ist kein Grund abzustürzen: Sie kann aus
    einer neueren Fassung stammen, deren Einstellungsdatei hier gelesen
    wird.
    """
    return NACH_KENNUNG.get(kennung, NICHTS)
