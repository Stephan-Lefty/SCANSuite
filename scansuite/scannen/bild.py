"""Aus SANE-Rohdaten ein Bild machen.

Ohne Gerätezugriff: Hier kommen Bytes und die Scanparameter herein und ein
Pillow-Bild heraus. Dadurch lassen sich auch die selteneren Fälle prüfen —
Strichzeichnung, 16 Bit, aufgefüllte Zeilen —, die am eigenen Scanner nur
mit Mühe herbeizuführen wären.
"""

import logging

from PIL import Image

from .sane import RAHMEN_GRAU, RAHMEN_RGB, SaneFehler

logger = logging.getLogger(__name__)


class BildFehler(SaneFehler):
    """Die Rohdaten passen nicht zu den gemeldeten Parametern."""


def _zeilen_aus_datenmenge(daten, bytes_pro_zeile):
    if bytes_pro_zeile <= 0:
        raise BildFehler("Das Gerät meldet %d Byte je Zeile"
                         % bytes_pro_zeile)
    return len(daten) // bytes_pro_zeile


def zu_bild(daten, parameter):
    """Rohdaten in ein Pillow-Bild umwandeln.

    `parameter` ist die SaneParameter-Struktur aus `ScanGeraet.scanne()`.
    """
    breite = parameter.pixels_per_line
    hoehe = parameter.lines
    tiefe = parameter.depth
    bytes_pro_zeile = parameter.bytes_per_line

    if breite <= 0:
        raise BildFehler("Das Gerät meldet eine Breite von %d Pixeln" % breite)

    # Manche Geräte kennen die Höhe vorher nicht und melden -1. Dann ergibt
    # sie sich aus der Datenmenge.
    if hoehe <= 0:
        hoehe = _zeilen_aus_datenmenge(daten, bytes_pro_zeile)
        logger.debug("Höhe war unbekannt, aus %d Byte berechnet: %d Zeilen",
                     len(daten), hoehe)

    if hoehe <= 0:
        raise BildFehler(
            "Keine Bilddaten empfangen (%d Byte bei %d Byte je Zeile)"
            % (len(daten), bytes_pro_zeile))

    noetig = bytes_pro_zeile * hoehe
    if len(daten) < noetig:
        # Ein abgebrochener Scan liefert zu wenig. Lieber die vollständigen
        # Zeilen behalten als alles wegwerfen.
        vollstaendig = _zeilen_aus_datenmenge(daten, bytes_pro_zeile)
        if vollstaendig <= 0:
            raise BildFehler(
                "Zu wenig Daten: %d Byte, nötig wären %d"
                % (len(daten), noetig))
        logger.warning(
            "Scan unvollständig: %d von %d Zeilen empfangen", vollstaendig,
            hoehe)
        hoehe = vollstaendig
        noetig = bytes_pro_zeile * hoehe

    daten = daten[:noetig]

    if parameter.format == RAHMEN_RGB:
        if tiefe == 8:
            return Image.frombuffer("RGB", (breite, hoehe), daten,
                                    "raw", "RGB", bytes_pro_zeile, 1)
        if tiefe == 16:
            # Pillow kennt kein 16-Bit-RGB. Auf 8 Bit je Kanal bringen.
            bild = Image.frombuffer("RGB", (breite, hoehe), daten,
                                    "raw", "RGB;16N", bytes_pro_zeile, 1)
            return bild.convert("RGB")
        raise BildFehler("Farbscan mit %d Bit wird nicht unterstützt" % tiefe)

    if parameter.format == RAHMEN_GRAU:
        if tiefe == 1:
            # Strichzeichnung: ein Bit je Punkt, 0 ist weiß.
            return Image.frombuffer("1", (breite, hoehe), daten,
                                    "raw", "1;I", bytes_pro_zeile, 1)
        if tiefe == 8:
            return Image.frombuffer("L", (breite, hoehe), daten,
                                    "raw", "L", bytes_pro_zeile, 1)
        if tiefe == 16:
            bild = Image.frombuffer("I;16", (breite, hoehe), daten,
                                    "raw", "I;16N", bytes_pro_zeile, 1)
            return bild.point(lambda w: w * (1 / 256)).convert("L")
        raise BildFehler("Graustufenscan mit %d Bit wird nicht unterstützt"
                         % tiefe)

    raise BildFehler(
        "Dieses Bildformat liefert SCANSuite nicht aus (SANE-Format %d). "
        "Mehrfarbdurchläufe sind nicht umgesetzt." % parameter.format)


def speichere_pdf(bilder, pfad, aufloesung=300, titel=None):
    """Mehrere Bilder in ein PDF legen.

    Für die PDF-Taste: Jeder Druck hängt eine Seite an, der Abschluss
    schreibt die Datei.
    """
    if not bilder:
        raise BildFehler("Keine Seite zum Speichern vorhanden")

    # PDF kennt keine Palettenbilder und kein 1-Bit-RGB.
    umgewandelt = []
    #: Was hier *neu* entstanden ist, gehört uns - und muss hinterher
    #: geschlossen werden. Die hereingereichten Bilder nicht: Sie
    #: gehören dem Aufrufer.
    eigene = []
    for bild in bilder:
        if bild.mode in ("RGB", "L", "1"):
            umgewandelt.append(bild)
        else:
            neu = bild.convert("RGB")
            umgewandelt.append(neu)
            eigene.append(neu)

    zusatz = {}
    if titel:
        zusatz["title"] = titel

    try:
        umgewandelt[0].save(
            pfad, "PDF", resolution=float(aufloesung),
            save_all=True, append_images=umgewandelt[1:], **zusatz)
    finally:
        # **Pillow gibt den Puffer erst beim Schließen frei.** Ohne
        # das wuchs SCANSuite am 01.12.2026 um rund 34 MB je
        # Durchgang - nach fünf zweiseitigen Scans von 25 auf 239 MB.
        # Wer einen Stapel scannt, treibt das ins Unermessliche.
        for bild in eigene:
            bild.close()
    return pfad
