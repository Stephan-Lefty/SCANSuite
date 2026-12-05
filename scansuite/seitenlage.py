"""Wo auf dem Blatt eine Textzeile steht.

**Ein deutscher Geschäftsbrief ist genormt.** DIN 5008 legt fest, wo
das Anschriftenfeld sitzt, und darüber steht in kleiner Schrift die
Absenderzeile für den Fensterumschlag. Das Datum steht rechts im
oberen Drittel. Das ist kein Zufall und keine Mode — es ist eine Norm,
an die sich Behörden, Versicherungen und Rechenzentren halten, weil
ihre Post maschinell kuvertiert wird.

**Diese Information war da und wurde weggeworfen.** Die erste Fassung
der Erkennung las nur Zeilen in Leserichtung und musste aus Wörtern
erraten, was die Seite durch die Anordnung längst sagt. An sechs
echten Dokumenten gemessen (03.12.2026):

    Absenderzeile:  6,5–8,4 pt   8–11 % von links   11–16 % von oben
    Briefdatum:     5 von 6 rechts der Mitte im oberen Drittel

Der Fließtext derselben Briefe hat 10–14 pt. Die Absenderzeile ist
also nicht nur *irgendwo* oben links, sie ist **kleiner als alles
andere** — ein Merkmal, das kein Wort verrät.

Die Maße sind Anteile der Seite, keine Punkte: Ein Scan in 200 dpi und
einer in 600 dpi ergeben dasselbe Verhältnis, und A4 gegen Letter
ändert nichts an »ein Drittel von oben«.

**Ohne Koordinaten geht es weiter.** Eine Textdatei hat keine, und
manche PDF geben keine her. Dann bleibt die Erkennung bei dem, was sie
aus der Zeilenfolge lesen kann — schwächer, aber nicht blind.
"""

import logging
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

#: Der Namensraum, in dem `pdftotext -bbox-layout` seine Ausgabe
#: schreibt. Ohne ihn findet `ElementTree` kein einziges Element.
XHTML = "{http://www.w3.org/1999/xhtml}"

#: Wie lange auf das Auslesen gewartet wird.
WARTEZEIT_S = 120


@dataclass(frozen=True)
class Textzeile:
    """Eine Zeile mit dem, was über ihre Lage bekannt ist.

    `links`, `oben` und `hoehe` sind `None`, wenn keine Koordinaten
    vorlagen. **Nicht 0** — das wäre »am linken Rand« und damit eine
    Angabe, die niemand gemacht hat.
    """

    text: str
    links: float = None
    """Anteil der Seitenbreite, 0 am linken Rand bis 1 am rechten."""
    oben: float = None
    """Anteil der Seitenhöhe, 0 oben bis 1 unten."""
    hoehe: float = None
    """Schrifthöhe, als Anteil der Seitenhöhe."""
    rechts: float = None
    """Wo die Zeile endet, als Anteil der Seitenbreite.

    **Ohne sie ist der Abstand zweier Stücke nicht zu messen.** Von
    linker Kante zu linker Kante gerechnet wäre ein langes Wort
    dasselbe wie eine große Lücke.
    """

    @property
    def vermessen(self):
        return self.links is not None and self.oben is not None

    def __str__(self):
        return self.text


def aus_pdf(pfad):
    """Die Zeilen eines PDF mit ihrer Lage.

    Gelesen wird die **vorhandene Textebene**. Ein PDF, das SCANSuite
    mit eingeschalteter Texterkennung geschrieben hat, trägt sie schon
    — samt Koordinaten, denn ocrmypdf legt jedes erkannte Wort dorthin,
    wo es im Bild stand.

    Leere Liste, wenn `pdftotext` fehlt oder das PDF keinen Text hat.
    """
    programm = shutil.which("pdftotext")
    if programm is None:
        return []
    try:
        fertig = subprocess.run(
            [programm, "-bbox-layout", "-enc", "UTF-8", str(pfad), "-"],
            capture_output=True, timeout=WARTEZEIT_S, check=False)
    except (OSError, subprocess.SubprocessError) as fehler:
        logger.info("pdftotext scheiterte: %s", fehler)
        return []
    if fertig.returncode != 0:
        return []
    return _aus_bbox(fertig.stdout)


def _aus_bbox(roh):
    """Die XML-Ausgabe von `pdftotext -bbox-layout` zerlegen."""
    try:
        baum = ET.fromstring(roh)
    except ET.ParseError as fehler:
        logger.info("pdftotext lieferte kein brauchbares XML: %s", fehler)
        return []

    zeilen = []
    for seite in baum.iter("%spage" % XHTML):
        try:
            breite = float(seite.get("width"))
            hoehe = float(seite.get("height"))
        except (TypeError, ValueError):
            continue
        if breite <= 0 or hoehe <= 0:
            continue

        gefunden = []
        for zeile in seite.iter("%sline" % XHTML):
            text = " ".join(
                wort.text or "" for wort in zeile.iter("%sword" % XHTML))
            text = re.sub(r"\s+", " ", text).strip()
            if not text:
                continue
            try:
                x0 = float(zeile.get("xMin"))
                x1 = float(zeile.get("xMax"))
                y0 = float(zeile.get("yMin"))
                y1 = float(zeile.get("yMax"))
            except (TypeError, ValueError):
                continue
            gefunden.append(Textzeile(
                text=text, links=x0 / breite, oben=y0 / hoehe,
                hoehe=(y1 - y0) / hoehe, rechts=x1 / breite))

        # **Von oben nach unten sortieren, nicht in Flussreihenfolge.**
        # `pdftotext` gibt Blöcke in der Reihenfolge aus, in der sie im
        # PDF stehen — bei einem OCR-PDF ist das die Reihenfolge, in
        # der tesseract sie gefunden hat. Für »steht oben« zählt die
        # Lage auf dem Blatt, nicht die im Datenstrom.
        gefunden.sort(key=lambda z: (round(z.oben, 4), z.links))
        zeilen.extend(_auf_gleicher_hoehe(gefunden, hoehe / breite))
    return zeilen


#: Wie stark sich zwei Stücke senkrecht überlappen müssen, um
#: dieselbe Druckzeile zu sein — als Anteil der kleineren Höhe.
#:
#: **Überlappung, nicht Abstand der Oberkanten.** Ein Blatt liegt im
#: Scanner nie ganz gerade; an echter Post wackelten die Oberkanten
#: einer einzigen Zeile um fast eine volle Zeilenhöhe. Zwei Bereiche,
#: die sich zur Hälfte überdecken, gehören zusammen — egal wie schief
#: das Blatt lag.
UEBERLAPPUNG = 0.4

#: Wie groß die Lücke zwischen zwei Stücken sein darf, bevor sie als
#: getrennte Felder gelten — als Vielfaches der Schrifthöhe.
#:
#: **Hier liegt die ganze Schwierigkeit.** Zu klein, und die
#: Absenderzeile bleibt zerrissen; zu groß, und das Datum rechts oben
#: wird an den Briefkopf links angeklebt.
#:
#: Gemessen wird von der **rechten Kante** des vorigen Stücks — ohne
#: sie wäre ein langes Wort dasselbe wie eine große Lücke.
LUECKE = 4.0


def _auf_gleicher_hoehe(zeilen, seitenverhaeltnis=1.0):
    """Stücke derselben Druckzeile wieder zusammensetzen.

    **`pdftotext` zerlegt eine Zeile, wenn die Abstände groß sind.**
    Am 03.12.2026 an einem Kontoauszug gesehen: Die Absenderzeile

        Musterstadt Bank XY eG · Musterweg 206 · 12345 Musterstadt

    (Name und Adresse ersetzt — es war echte Post.)

    kam als sechs Stücke an, alle auf 6 bis 7 Prozent Höhe
    nebeneinander: Der Trennpunkt »·« zerlegte sie, und die
    Texterkennung hatte den Namen aus dem Logo zusätzlich zu einem
    Kürzel verkürzt. Die
    Erkennung sah sechs Zeilen mit je drei Punkten statt einer mit
    vierzehn und gab auf.

    Zusammengefügt wird nur, was **auf gleicher Höhe** steht und
    **nicht zu weit** auseinander: Sonst klebte das Datum rechts oben
    am Briefkopf links.

    `seitenverhaeltnis` ist Höhe durch Breite der Seite. **Ohne das
    wird falsch gerechnet**: Die Schrifthöhe ist ein Anteil der
    Seitenhöhe, die Lücke einer der Seitenbreite — bei A4 liegt
    dazwischen der Faktor 1,38.
    """
    if not zeilen:
        return []

    ergebnis = []
    laufend = [zeilen[0]]
    for naechste in zeilen[1:]:
        vorige = laufend[-1]
        if _dieselbe_druckzeile(vorige, naechste, seitenverhaeltnis):
            laufend.append(naechste)
        else:
            ergebnis.append(_verschmolzen(laufend))
            laufend = [naechste]
    ergebnis.append(_verschmolzen(laufend))
    return ergebnis


def _dieselbe_druckzeile(vorige, naechste, seitenverhaeltnis=1.0):
    """Gehören zwei Stücke in dieselbe Druckzeile?"""
    hoehe = max(vorige.hoehe or 0, naechste.hoehe or 0) or 0.012

    # Senkrecht: Überlappen sich die Bereiche?
    oben = max(vorige.oben, naechste.oben)
    unten = min(vorige.oben + (vorige.hoehe or hoehe),
                naechste.oben + (naechste.hoehe or hoehe))
    if unten - oben < hoehe * UEBERLAPPUNG:
        return False

    # Waagerecht: Wie groß ist die Lücke dazwischen?
    #
    # **Umgerechnet, nicht roh verglichen.** Die Schrifthöhe ist ein
    # Anteil der Seitenhöhe, die Lücke einer der Seitenbreite; bei A4
    # liegt dazwischen der Faktor 1,38. Ohne die Umrechnung ist die
    # Toleranz um ein Drittel zu klein, und eine Absenderzeile bleibt
    # zerrissen, obwohl die Lücke stimmt.
    erlaubt = hoehe * LUECKE * seitenverhaeltnis
    kante = vorige.rechts if vorige.rechts is not None else vorige.links
    luecke = naechste.links - kante
    return -erlaubt / LUECKE <= luecke <= erlaubt


def _verschmolzen(stuecke):
    """Mehrere Stücke einer Druckzeile als eine Zeile."""
    if len(stuecke) == 1:
        return stuecke[0]
    return Textzeile(
        text=" ".join(s.text for s in stuecke),
        links=min(s.links for s in stuecke),
        oben=min(s.oben for s in stuecke),
        # Die größte Schrift bestimmt: Eine Zeile ist so hoch wie ihr
        # höchster Buchstabe.
        hoehe=max((s.hoehe or 0) for s in stuecke) or None,
        rechts=max((s.rechts or s.links) for s in stuecke))


#: Die Spalten, die `tesseract … tsv` schreibt.
TSV_SPALTEN = ("level", "page_num", "block_num", "par_num", "line_num",
               "word_num", "left", "top", "width", "height", "conf", "text")


def aus_bild(pfad, sprache="deu"):
    """Die Zeilen eines Bildes mit ihrer Lage.

    Gebraucht für PNG-Scans: Dort gibt es keine Textebene. tesseract
    kann die Koordinaten in einer Tabelle ausgeben (`tsv`); daraus
    werden die Wörter je Zeile wieder zusammengesetzt.
    """
    from .texterkennung import finde

    programm = finde("tesseract")
    if programm is None:
        return []
    try:
        fertig = subprocess.run(
            [programm, str(pfad), "stdout", "-l", sprache, "tsv"],
            capture_output=True, timeout=WARTEZEIT_S, check=False)
    except (OSError, subprocess.SubprocessError) as fehler:
        logger.info("tesseract scheiterte: %s", fehler)
        return []
    if fertig.returncode != 0:
        return []
    return _aus_tsv(fertig.stdout.decode(errors="replace"),
                    _bildmasse(pfad))


def _bildmasse(pfad):
    """Breite und Höhe des Bildes — für die Anteile.

    tesseract gibt Pixel aus; gebraucht werden Anteile der Seite.
    """
    try:
        from PIL import Image
        with Image.open(pfad) as bild:
            return bild.size
    except Exception:
        return None


def _aus_tsv(text, masse):
    """Die Tabellenausgabe von tesseract zu Zeilen zusammensetzen."""
    if not masse:
        return []
    breite, hoehe = masse
    if breite <= 0 or hoehe <= 0:
        return []

    reihen = text.splitlines()
    if not reihen:
        return []
    kopf = reihen[0].split("\t")
    try:
        spalte = {name: kopf.index(name) for name in TSV_SPALTEN}
    except ValueError:
        # Eine andere tesseract-Fassung mit anderen Spalten. Lieber
        # ohne Lage weiterarbeiten als falsche Spalten deuten.
        logger.info("tesseract-Tabelle mit unerwarteten Spalten")
        return []

    gesammelt = {}
    for reihe in reihen[1:]:
        felder = reihe.split("\t")
        if len(felder) <= spalte["text"]:
            continue
        wort = felder[spalte["text"]].strip()
        if not wort:
            continue
        try:
            schluessel = tuple(int(felder[spalte[n]]) for n in
                               ("page_num", "block_num", "par_num",
                                "line_num"))
            links = int(felder[spalte["left"]])
            oben = int(felder[spalte["top"]])
            wortbreite = int(felder[spalte["height"]])
        except ValueError:
            continue
        eintrag = gesammelt.setdefault(
            schluessel, {"worte": [], "links": links, "oben": oben,
                         "hoehe": wortbreite})
        eintrag["worte"].append(wort)
        eintrag["links"] = min(eintrag["links"], links)
        eintrag["oben"] = min(eintrag["oben"], oben)
        eintrag["hoehe"] = max(eintrag["hoehe"], wortbreite)

    zeilen = [
        Textzeile(text=" ".join(e["worte"]),
                  links=e["links"] / breite,
                  oben=e["oben"] / hoehe,
                  hoehe=e["hoehe"] / hoehe)
        for _, e in sorted(gesammelt.items())
    ]
    zeilen.sort(key=lambda z: (round(z.oben, 4), z.links))
    return _auf_gleicher_hoehe(zeilen, hoehe / breite)


def aus_datei(pfad, sprache="deu"):
    """Die Zeilen einer Datei mit ihrer Lage — PDF oder Bild.

    Für eine Textdatei eine leere Liste: Dort gibt es keine Lage, und
    eine erfundene wäre schlimmer als keine.
    """
    pfad = Path(pfad)
    endung = pfad.suffix.lower()
    if endung == ".pdf":
        return aus_pdf(pfad)
    if endung in (".txt", ".text"):
        return []
    return aus_bild(pfad, sprache)
