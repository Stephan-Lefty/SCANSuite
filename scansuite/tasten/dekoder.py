"""Aus einem USB-Interrupt-Paket ein Tastenereignis machen.

Bewusst ohne jeden Gerätezugriff: Hier kommt ein Haufen Bytes herein und ein
Ereignis heraus. Dadurch lässt sich die gesamte Dekodierung ohne Scanner
prüfen — und das ist die Stelle, an der Scannermodelle sich unterscheiden.
"""

from dataclasses import dataclass

from . import profile as profile_modul


# Bedeutungen der Begleitangaben, aus pixma_mp150.c
AUFLOESUNGEN = {1: 75, 2: 150, 3: 300, 4: 600}

PAPIERGROESSEN = {
    0x01: "A4",
    0x02: "Letter",
    0x08: "10x15",
    0x09: "13x18",
    0x0B: "automatisch",
}

FORMATE = {
    0x01: "JPEG",
    0x02: "TIFF",
    0x03: "PDF",
    0x04: "Kompakt-PDF",
}

DOKUMENTARTEN = {
    0x01: "Dokument",
    0x02: "Foto",
    0x03: "Autoscan",
}


@dataclass(frozen=True)
class Tastenereignis:
    """Ein erkannter Tastendruck."""

    code: int
    """Rohwert, den der Scanner gemeldet hat."""

    name: str
    """Tastenaufschrift, oder eine Ersatzbezeichnung bei unbekanntem Code."""

    knopf: int
    """1 oder 2 — welche Fahne das Gerät gesetzt hätte."""

    bekannt: bool
    """Ob das Profil diesen Code kennt."""

    aufloesung: int = 0
    """dpi, falls das Gerät sie mitschickt, sonst 0."""

    papiergroesse: str = ""
    format: str = ""
    dokumentart: str = ""

    roh: bytes = b""
    """Das vollständige Paket, für die Fehlersuche."""

    @property
    def codetext(self):
        """Der Code, wie er ins Protokoll und auf den Bildschirm gehört.

        **`0x05` und nicht `5`.** Am 05.12.2026 beim Durchstich am
        echten Gerät gesehen: Nachdem der Dienst für Sensortasten
        umgebaut war, stand im Protokoll »Taste PDF (5)« statt
        »(0x05)«. Der Platzhalter war von `%02x` auf `%s` geändert
        worden, damit auch Namen durchgehen — und verlor dabei die
        Schreibweise, in der dieselben Codes in den Treiberquellen und
        in `scanimage -A` stehen. Wer vergleichen will, müsste
        umrechnen.
        """
        if isinstance(self.code, str):
            return self.code
        return "0x%02x" % self.code


class PaketZuKurz(ValueError):
    """Das Paket enthält die Stelle nicht, an der der Tastencode stünde."""


def _benenne(profil, code, knopf):
    taste = profile_modul.taste_fuer(profil, code)
    if taste is not None:
        return taste.name, taste.knopf, True
    return "Taste 0x%02x" % code, knopf, False


def dekodiere(paket, profil):
    """Ein Interrupt-Paket auswerten.

    Gibt ein `Tastenereignis` zurück, oder None, wenn das Paket keinen
    Tastendruck meldet — der Scanner schickt auch Pakete ohne Tasteninhalt.

    Wirft `PaketZuKurz`, wenn das Paket die benötigte Stelle nicht enthält.
    """
    art = profil.art

    if art == "tastenbyte":
        # LiDE 300/400: Tastencode steht in buf[0x13].
        if len(paket) <= 0x13:
            raise PaketZuKurz(
                "Paket hat %d Byte, Tastencode stünde an Stelle 0x13"
                % len(paket))
        code = paket[0x13]
        if not code:
            return None
        # Welche Taste der Button-2 ist, steht im Profil. Alles andere ist
        # Button-1. Das Profil ist hier die Wahrheit, nicht eine feste Regel.
        name, knopf, bekannt = _benenne(profil, code, knopf=1)
        return Tastenereignis(code=code, name=name, knopf=knopf,
                              bekannt=bekannt, roh=bytes(paket))

    if art == "druckmarke":
        # Geräte mit nur einer Taste: buf[4], Bit 0.
        if len(paket) <= 4:
            raise PaketZuKurz(
                "Paket hat %d Byte, Druckmarke stünde an Stelle 4"
                % len(paket))
        if not paket[4] & 1:
            return None
        name, knopf, bekannt = _benenne(profil, 0x01, knopf=1)
        return Tastenereignis(code=0x01, name=name, knopf=knopf,
                              bekannt=bekannt, roh=bytes(paket))

    if art == "formatpaket":
        # buf[7] trägt die Tastennummer, buf[10..12] die Begleitangaben.
        if len(paket) <= 12:
            raise PaketZuKurz(
                "Paket hat %d Byte, Begleitangaben stünden bis Stelle 12"
                % len(paket))
        if paket[7] & 1:
            knopf = 1
        elif paket[7] & 2:
            knopf = 2
        else:
            return None
        code = paket[11] & 0x0F
        name, knopf, bekannt = _benenne(profil, code, knopf)
        return Tastenereignis(
            code=code,
            name=name if bekannt else "Scan (%s)" % FORMATE.get(code, "?"),
            knopf=knopf,
            bekannt=bekannt,
            aufloesung=AUFLOESUNGEN.get(paket[12] & 0x0F, 0),
            papiergroesse=PAPIERGROESSEN.get(paket[10] & 0x0F, ""),
            format=FORMATE.get(code, ""),
            roh=bytes(paket),
        )

    if art == "generisch":
        # buf[0] trägt die Fahnen und die Art des Vorlagenguts, buf[1] das Ziel.
        if len(paket) <= 1:
            raise PaketZuKurz(
                "Paket hat %d Byte, mindestens 2 wären nötig" % len(paket))
        if paket[0] & 1:
            knopf = 1
        elif paket[0] & 2:
            knopf = 2
        else:
            return None
        code = paket[1] & 0x0F
        name, knopf, bekannt = _benenne(profil, code, knopf)
        return Tastenereignis(code=code, name=name, knopf=knopf,
                              bekannt=bekannt, roh=bytes(paket))

    raise ValueError("Unbekannte Dekodierart %r im Profil %r"
                     % (art, profil.kennung))
