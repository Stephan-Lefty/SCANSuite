"""Geräteprofile: wie ein Scanner seine Tastendrücke im USB-Paket ablegt.

Die Dekodierung steckt bewusst in Daten, nicht in Code. Ein neues Scannermodell
soll ein Eintrag in diesen Tabellen sein, keine neue Programmfassung.

Quelle der Angaben ist `backend/pixma/pixma_mp150.c` der sane-backends,
Funktion `handle_interrupt()`. Dort sind fünf verschiedene Paketaufbauten
umgesetzt; sie finden sich unten als die fünf Dekodierarten wieder.

Bestätigt am echten Gerät ist bisher nur die CanoScan LiDE 400. Alle anderen
Einträge geben den Quellcode wieder und sind ungetestet; sie sind unten
entsprechend gekennzeichnet.
"""

from dataclasses import dataclass, field

VENDOR_CANON = 0x04A9


@dataclass(frozen=True)
class Taste:
    """Eine Taste am Gerät."""

    code: int
    """Wert, den der Scanner im Tastenbyte meldet."""

    name: str
    """Aufschrift am Gerät, so wie der Benutzer sie liest."""

    knopf: int = 1
    """1 oder 2 — welche der beiden SANE-Fahnen das Gerät dafür setzt.

    Für uns ohne Belang, aber nützlich beim Abgleich mit `scanimage -A`.
    """


@dataclass(frozen=True)
class Profil:
    """Wie die Pakete eines Geräts zu lesen sind."""

    kennung: str
    """Kurzname des Profils."""

    bezeichnung: str
    """Klartextname für die Oberfläche."""

    art: str
    """Dekodierart, siehe `dekoder.py`."""

    produkte: tuple = ()
    """USB-Produktkennungen, für die dieses Profil gilt."""

    tasten: tuple = ()
    """Bekannte Tasten, **in der Reihenfolge, in der sie am Gerät
    sitzen — von links nach rechts.**

    Das ist eine Zusage, keine Nebensache: Die Oberfläche nummeriert
    die Tasten danach durch, und wer fünf gleich aussehende Knöpfe vor
    sich hat, findet die gemeinte nur über ihre Lage. Ein Profil, das
    sie in anderer Reihenfolge führt, schickt den Benutzer zur
    falschen Taste.

    Bei angelernten Profilen entsteht die Reihenfolge dadurch, dass
    der Assistent bittet, von links nach rechts zu drücken.

    Leer heißt: Codes werden durchgereicht.
    """

    endpunkt: int = 0x89
    """Interrupt-Endpunkt, an dem gelauscht wird."""

    schnittstelle: int = 0
    """USB-Interface, das dafür belegt werden muss."""

    bestaetigt: bool = False
    """Am echten Gerät nachgemessen, nicht nur aus dem Quellcode übernommen."""

    anmerkung: str = ""

    hersteller: str = "Canon"
    """Wer das Gerät baut — für die Auswahlliste.

    **Steht hier und wird nicht aus der Bezeichnung geraten.** Sobald
    das erste Gerät eines anderen Herstellers dazukommt, müsste man
    sonst Zeichenketten zerlegen, und »HP ScanJet« und »Hewlett-Packard
    ScanJet« wären zwei Hersteller."""

    hersteller_id: int = VENDOR_CANON
    """USB-Herstellerkennung. Zusammen mit `produkte` erkennt SCANSuite
    das Gerät, ohne dass jemand etwas auswählen muss."""

    modell: str = ""
    """Die Typenbezeichnung allein, ohne Hersteller — danach wird
    sortiert. Leer heißt: `bezeichnung` ohne den Herstellernamen."""

    @property
    def typ(self):
        """Die Typenbezeichnung für die Auswahlliste."""
        if self.modell:
            return self.modell
        name = self.bezeichnung
        if name.startswith(self.hersteller + " "):
            return name[len(self.hersteller) + 1:]
        return name


# --------------------------------------------------------------------------
# LiDE 400 — am Gerät bestätigt am 01.12.2026
#
# pixma_mp150.c:
#   target in buf[0x13] 01=copy; 02=auto; 03=send; 05=start PDF; 06=finish PDF
#   "Finish PDF" is Button-2, all others are Button-1
# --------------------------------------------------------------------------

LIDE400 = Profil(
    kennung="lide400",
    bezeichnung="Canon CanoScan LiDE 400",
    art="tastenbyte",
    produkte=(0x1912,),
    tasten=(
        Taste(0x05, "PDF", knopf=1),
        Taste(0x06, "PDF-Abschluss", knopf=2),
        Taste(0x02, "AUTO SCAN", knopf=1),
        Taste(0x01, "COPY", knopf=1),
        Taste(0x03, "SEND", knopf=1),
    ),
    bestaetigt=True,
    anmerkung="Fünf Tasten. Paket ist 32 Byte lang, buf[4] ist die "
              "Druckmarke, buf[0x13] trägt den Tastencode.",
)

# --------------------------------------------------------------------------
# LiDE 300 — wie die 400, nur ohne PDF-Abschluss. Ungetestet.
#
# pixma_mp150.c:
#   target in buf[0x13] 01=copy; 02=auto; 03=send; 05=start PDF
#   "Send" is Button-2, all others are Button-1
# --------------------------------------------------------------------------

LIDE300 = Profil(
    kennung="lide300",
    bezeichnung="Canon CanoScan LiDE 300",
    art="tastenbyte",
    produkte=(0x1913,),
    tasten=(
        Taste(0x05, "PDF", knopf=1),
        Taste(0x02, "AUTO SCAN", knopf=1),
        Taste(0x01, "COPY", knopf=1),
        Taste(0x03, "SEND", knopf=2),
    ),
    anmerkung="Vier Tasten, kein PDF-Abschluss. Hier ist SEND der Button-2. "
              "Nicht am Gerät geprüft.",
)

# --------------------------------------------------------------------------
# Geräte mit einer einzigen Taste. Ungetestet.
#
# pixma_mp150.c: SCAN button sends a packet with buf[4] = 01 when pressed
# --------------------------------------------------------------------------

EINZELTASTE = Profil(
    kennung="einzeltaste",
    bezeichnung="Canon PIXMA mit einzelner Scan-Taste",
    art="druckmarke",
    produkte=(
        0x1746,  # MP280
        0x1762,  # MG3200
    ),
    tasten=(Taste(0x01, "SCAN", knopf=1),),
    anmerkung="Meldet nur, dass gedrückt wurde, nicht welche Taste. "
              "Nicht am Gerät geprüft.",
)

# --------------------------------------------------------------------------
# Mehrtastengeräte mit Begleitangaben. Ungetestet.
#
# pixma_mp150.c:
#   button no. in buf[7]   (Bit 0 = Farbe -> Button-1, Bit 1 = s/w -> Button-2)
#   size   in buf[10] 01=A4; 02=Letter; 08=10x15; 09=13x18; 0b=auto
#   format in buf[11] 01=JPEG; 02=TIFF; 03=PDF; 04=Kompakt-PDF
#   dpi    in buf[12] 01=75; 02=150; 03=300; 04=600
# --------------------------------------------------------------------------

MEHRTASTEN = Profil(
    kennung="mehrtasten",
    bezeichnung="Canon PIXMA mit Format- und Auflösungswahl",
    art="formatpaket",
    produkte=(
        0x1741,  # MX340
        0x1754,  # MG5300
        0x1755,  # MG6200
        0x1764,  # MG5400
        0x1765,  # MG6300
        0x1769,  # MX520
        0x176A,  # MX720
        0x176B,  # MX920
        0x1776,  # MB5000
        0x1779,  # MB2300
        0x178E,  # MG5700
        0x178F,  # MB5400
        0x1854,  # TR4500
    ),
    anmerkung="Der Scanner schickt zusätzlich Format, Papiergröße und "
              "Auflösung mit. Nicht am Gerät geprüft.",
)

# --------------------------------------------------------------------------
# Rückfall für alle übrigen Geräte des Treibers. Ungetestet.
#
# pixma_mp150.c:
#   button no. in buf[0]  (Bit 0 = Farbe, Bit 1 = s/w), original in buf[0]>>4
#   target in buf[1]
# --------------------------------------------------------------------------

GENERISCH = Profil(
    kennung="generisch",
    bezeichnung="Canon PIXMA, allgemein",
    art="generisch",
    anmerkung="Rückfallebene für Geräte ohne eigenen Zweig im Treiber. "
              "Nicht am Gerät geprüft.",
)


ALLE_PROFILE = (LIDE400, LIDE300, EINZELTASTE, MEHRTASTEN, GENERISCH)


def geprueft():
    """Die Profile, die an einem echten Gerät nachgemessen sind.

    Sortiert nach Hersteller, dann nach Typenbezeichnung — so, wie
    jemand ein Gerät sucht. **Nur bestätigte**: Eine Auswahlliste, in
    der ungeprüfte Vermutungen neben gemessenen Geräten stehen, sagt
    dem Suchenden das Falsche. Die ungeprüften greifen weiterhin
    automatisch über die USB-Kennung.
    """
    return tuple(sorted(
        (p for p in ALLE_PROFILE if p.bestaetigt),
        key=lambda p: (p.hersteller.casefold(), p.typ.casefold())))


def nach_hersteller(profile=None):
    """Geprüfte Profile als `[(Hersteller, [Profil, …]), …]`.

    Für eine Auswahl mit Zwischenüberschriften. Die Reihenfolge ist
    dieselbe wie in `geprueft()`.
    """
    gruppen = []
    for profil in (geprueft() if profile is None else profile):
        if not gruppen or gruppen[-1][0] != profil.hersteller:
            gruppen.append((profil.hersteller, []))
        gruppen[-1][1].append(profil)
    return [(name, tuple(liste)) for name, liste in gruppen]


def profil_fuer(produkt_id, hersteller_id=VENDOR_CANON):
    """Das passende Profil zu einer USB-Produktkennung.

    Ist das Gerät in keiner Tabelle verzeichnet, kommt `GENERISCH` zurück —
    lauschen lässt sich trotzdem, nur die Tastennamen fehlen dann.
    """
    if hersteller_id != VENDOR_CANON:
        return GENERISCH
    for profil in ALLE_PROFILE:
        if produkt_id in profil.produkte:
            return profil
    return GENERISCH


def taste_fuer(profil, code):
    """Die Taste zu einem Code, oder None, wenn das Profil sie nicht kennt."""
    for taste in profil.tasten:
        if taste.code == code:
            return taste
    return None
