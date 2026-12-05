"""Geräteprofile: wie ein Scanner seine Tastendrücke im USB-Paket ablegt.

**Die Profile sind Daten, keine Programmzeilen** — je Gerät eine Datei
in `scansuite/geraeteprofile/`. Ein neues Scannermodell ist ein
Dateieintrag, keine neue Programmfassung.

Bis zum 02.12.2026 stand hier dieselbe Behauptung über einer Tabelle
aus 110 Zeilen Python. Aufgefallen ist es, als der erste Weg entstand,
ein Profil beizusteuern: Was ein Anwender schickt, hätte jemand von
Hand nach Python übersetzen müssen — und sich dabei vertippen können,
ohne dass es auffällt. Jetzt wandert die Datei fast unverändert ins
Repo; ergänzt wird nur, was ohnehin ein Mensch entscheidet.

Quelle der Angaben ist `backend/pixma/pixma_mp150.c` der sane-backends,
Funktion `handle_interrupt()`. Dort sind fünf verschiedene Paketaufbauten
umgesetzt; sie finden sich als die fünf Dekodierarten wieder.

Bestätigt am echten Gerät ist bisher nur die CanoScan LiDE 400. Alle
anderen Einträge geben den Quellcode wieder und sind ungetestet; das
Feld `bestaetigt` sagt es, und die Oberfläche zeigt es an.
"""

import json
import logging
from dataclasses import dataclass, field, fields
from pathlib import Path

logger = logging.getLogger(__name__)

VENDOR_CANON = 0x04A9


@dataclass(frozen=True)
class Taste:
    """Eine Taste am Gerät."""

    code: int
    """Wie diese Taste identifiziert wird.

    **Eine Zahl oder ein Name**, je nachdem, auf welchem Weg sie
    gemeldet wird:

    *Eine Zahl* — der Wert im Tastenbyte, das das Gerät am
    USB-Interrupt-Endpunkt schickt. So entstand dieses Feld.

    *Ein Name* — die SANE-Option, über die der Treiber die Taste
    führt: `scan`, `file`, `email`, `copy` bei `genesys`. Seit
    05.12.2026, als sich zeigte, dass viele Geräte ihre Tasten nur so
    hergeben.

    Für die Anzeige gibt es `codetext`, damit nicht an fünfzehn
    Stellen zwischen den beiden Fällen unterschieden werden muss.
    """

    name: str
    """Aufschrift am Gerät, so wie der Benutzer sie liest."""

    knopf: int = 1
    """1 oder 2 — welche der beiden SANE-Fahnen das Gerät dafür setzt.

    Für uns ohne Belang, aber nützlich beim Abgleich mit `scanimage -A`.
    """

    @property
    def codetext(self):
        """Der Code, wie er dem Anwender gezeigt wird.

        **Eine Stelle statt fünfzehn.** Vor diesem Feld stand an jedem
        Ausgabeort `"0x%02x" % taste.code` — und jede dieser Stellen
        wäre mit einem Namen statt einer Zahl gescheitert, mit einem
        `TypeError` mitten in der Oberfläche.
        """
        if isinstance(self.code, str):
            return self.code
        return "0x%02x" % self.code

    @property
    def ueber_sane(self):
        """Kommt diese Taste über eine SANE-Option statt über USB?"""
        return isinstance(self.code, str)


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
# Die Profile liegen als Dateien in `scansuite/geraeteprofile/` — eine
# je Gerät.
#
# **Das war bis zum 02.12.2026 anders**, und der Modulkopf behauptete
# schon damals, die Dekodierung stecke »in Daten, nicht in Code«.
# Tatsächlich standen hier 110 Zeilen Python. Ein beigesteuertes
# Profil hätte jemand von Hand übersetzen müssen — und sich dabei
# vertippen können, ohne dass es auffällt.
#
# Jetzt ist die Datei, die ein Anwender schickt, bis auf vier Felder
# dieselbe, die ins Repo wandert. Was ergänzt werden muss, ist genau
# das, was ohnehin ein Mensch entscheidet: ob es bestätigt ist, wie
# der Hersteller heißt und für welche USB-Kennungen es gilt.
# --------------------------------------------------------------------------

#: Fassung des Dateiformats. Eine Datei aus einer neueren SCANSuite
#: soll sich erkennen lassen, statt halb gelesen zu werden.
DATEIFASSUNG = 1

PROFILORDNER = Path(__file__).resolve().parent.parent / "geraeteprofile"


def _aus_datei(daten):
    """Ein Profil aus den gelesenen Daten bauen."""
    tasten = tuple(
        Taste(code=int(t["code"]), name=str(t["name"]),
              knopf=int(t.get("knopf", 1)))
        for t in daten.get("tasten", []))
    erlaubt = {f.name for f in fields(Profil)} - {"tasten", "produkte"}
    rest = {k: v for k, v in daten.items() if k in erlaubt}
    return Profil(produkte=tuple(int(x) for x in daten.get("produkte", ())),
                  tasten=tasten, **rest)


def lade_profile(ordner=None):
    """Alle mitgelieferten Profile lesen.

    **Eine unlesbare Datei übergeht SCANSuite und läuft weiter.** Ein
    Profil ist eine Bequemlichkeit, keine Voraussetzung: Ohne das
    passende greift `GENERISCH`, und die Tasten lassen sich anlernen.
    Ein Programm, das wegen einer kaputten Datendatei nicht startet,
    wäre der schlechtere Tausch.
    """
    ordner = Path(ordner) if ordner else PROFILORDNER
    gefunden = []
    try:
        dateien = sorted(ordner.glob("*.json"))
    except OSError as fehler:          # pragma: no cover
        logger.error("Der Profilordner %s ist nicht lesbar: %s",
                     ordner, fehler)
        return ()

    for datei in dateien:
        try:
            daten = json.loads(datei.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as fehler:
            logger.error("Das Profil %s ist unlesbar und wird übergangen: "
                         "%s", datei.name, fehler)
            continue
        if daten.get("fassung") != DATEIFASSUNG:
            logger.warning(
                "Das Profil %s hat Fassung %r, erwartet wird %d — es wird "
                "übergangen.", datei.name, daten.get("fassung"),
                DATEIFASSUNG)
            continue
        try:
            gefunden.append(_aus_datei(daten))
        except (KeyError, TypeError, ValueError) as fehler:
            logger.error("Das Profil %s passt nicht zum erwarteten Aufbau "
                         "(%s) und wird übergangen.", datei.name, fehler)
    if not gefunden:
        logger.error(
            "In %s liegt kein brauchbares Profil. SCANSuite arbeitet "
            "weiter, kennt aber keine Tastennamen.", ordner)
    return tuple(gefunden)


ALLE_PROFILE = lade_profile()

#: Die bekannten Profile unter ihrer Kennung — damit Code und Tests
#: ein bestimmtes greifen können, ohne die Liste zu durchsuchen.
NACH_KENNUNG = {p.kennung: p for p in ALLE_PROFILE}


def _benannt(kennung, ersatzbezeichnung):
    """Ein Profil unter seinem Namen, oder ein leeres als Rückfall.

    **Ohne Rückfall stürzt der Import ab**, wenn eine Datei fehlt —
    und damit das ganze Programm, wegen einer fehlenden Datendatei.
    """
    gefunden = NACH_KENNUNG.get(kennung)
    if gefunden is not None:
        return gefunden
    logger.error("Das Profil %r fehlt im Profilordner.", kennung)
    return Profil(kennung=kennung, bezeichnung=ersatzbezeichnung,
                  art="tastenbyte")


LIDE400 = _benannt("lide400", "Canon CanoScan LiDE 400")
LIDE300 = _benannt("lide300", "Canon CanoScan LiDE 300")
EINZELTASTE = _benannt("einzeltaste", "Canon PIXMA mit einer Scan-Taste")
MEHRTASTEN = _benannt("mehrtasten", "Canon PIXMA mit Formatwahl")
GENERISCH = _benannt("generisch", "Canon PIXMA, allgemein")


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
