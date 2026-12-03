"""Absender und Datum aus einem gescannten Brief lesen.

Damit kann eine Datei `Stadtwerke-20261127.pdf` heißen statt
`Scan-20261203-101544.pdf`. Der Scanzeitpunkt ist die unwichtigste
Angabe an einem Brief: Wer einen Stapel Post abarbeitet, hat am Ende
zwanzig Dateien, die alle auf dieselbe Viertelstunde datiert sind.

**Dieses Modul rät, und es weiß das.** Ein Brief hat kein Feld
»Absender«; es gibt nur Text, den tesseract aus Pixeln gelesen hat.
Deshalb drei Regeln, die über allem stehen:

*Lieber nichts als falsch.* Wird nichts Überzeugendes gefunden, ist die
Antwort leer und der Aufrufer nimmt das übliche Schema. Ein Brief, der
`Scan-20261203-101544.pdf` heißt, ist auffindbar. Einer, der nach dem
falschen Absender heißt, ist verloren — man sucht ihn unter dem
richtigen Namen und findet ihn nie.

*Der Empfänger ist nicht der Absender.* Das ist die teuerste
Verwechslung, die hier möglich ist: In jedem Brief steht die eigene
Anschrift, meist größer und ordentlicher gesetzt als der Briefkopf.
Wer sie nimmt, bekommt zwanzig Dateien mit dem eigenen Namen.

*Ein Brief trägt viele Daten.* Rechnungsdatum, Fälligkeit,
Leistungszeitraum, Vertragsbeginn, Geburtsdatum. Gesucht ist das
Briefdatum, und das steht oben — nicht das erste, das im Text
auftaucht.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

#: Wie viele Zeilen vom Anfang überhaupt betrachtet werden.
#:
#: Der Briefkopf steht oben. Weiter unten kommen Betreff und
#: Fließtext, und dort steht jede Firma, von der der Brief *spricht* —
#: nicht die, von der er kommt.
KOPFZEILEN = 30

#: Rechtsformen. Eine Zeile, die eine davon enthält, ist ein Name und
#: keine Adresse — das stärkste Signal, das ein deutscher Brief hergibt.
RECHTSFORMEN = (
    "GmbH & Co. KG", "GmbH & Co KG", "gGmbH", "GmbH", "mbH", "mbB",
    "AG & Co. KGaA", "KGaA", "Aktiengesellschaft", "AG",
    "GmbH & Co. OHG", "OHG", "KG", "GbR", "PartG", "SE",
    "e.V.", "e. V.", "eingetragener Verein",
    "e.K.", "e. K.", "eG", "eGbR", "UG (haftungsbeschränkt)", "UG",
    "Ltd.", "Ltd", "S.A.", "N.V.", "B.V.", "A/S",
)

#: Einrichtungen, die keine Rechtsform im Namen tragen und trotzdem
#: Absender sind. Behördenpost ist der Fall, bei dem ein sprechender
#: Dateiname am meisten hilft — und der, in dem am wenigsten »GmbH«
#: steht.
EINRICHTUNGEN = (
    "Finanzamt", "Hauptzollamt", "Zollamt", "Amtsgericht", "Landgericht",
    "Oberlandesgericht", "Verwaltungsgericht", "Sozialgericht",
    "Arbeitsgericht", "Staatsanwaltschaft", "Notariat",
    "Stadtverwaltung", "Stadtkasse", "Gemeindeverwaltung", "Landratsamt",
    "Bezirksamt", "Bürgeramt", "Ordnungsamt", "Jugendamt", "Standesamt",
    "Kraftfahrt-Bundesamt", "Bundesagentur für Arbeit",
    "Agentur für Arbeit", "Jobcenter", "Familienkasse",
    "Deutsche Rentenversicherung", "Rentenversicherung",
    "Krankenkasse", "Krankenversicherung", "Pflegekasse",
    "Berufsgenossenschaft", "Handwerkskammer", "Industrie- und Handelskammer",
    "Universität", "Hochschule", "Schulamt",
    "Sparkasse", "Volksbank", "Raiffeisenbank", "Bank", "Bausparkasse",
    "Versicherung", "Stadtwerke", "Kreiswerke", "Wasserwerke",
)

#: Wörter, hinter denen ein Datum steht, das *nicht* das Briefdatum ist.
#:
#: **Das wichtigste Stück Erfahrung in diesem Modul.** Eine Rechnung
#: nennt bis zu fünf Daten, und das Fälligkeitsdatum steht oft
#: auffälliger als das Briefdatum. Ohne diese Liste heißt die Rechnung
#: nach dem Tag, an dem man zahlen muss.
GEGEN_DATUM = (
    "fällig", "faellig", "zahlbar", "zahlung bis", "überweisen bis",
    "ueberweisen bis", "bis zum", "spätestens", "spaetestens", "frist",
    "geboren", "geburtsdatum", "geb.", "geb ",
    "gültig", "gueltig", "ablauf", "abgelaufen",
    "zeitraum", "leistungszeitraum", "abrechnungszeitraum",
    "verbrauchszeitraum", "vertragsbeginn", "vertragsende", "laufzeit",
    "kündigung", "kuendigung", "termin am", "ab dem", "ab ", " seit ",
    "eingegangen", "eingang", "buchungstag", "wertstellung",
    "stand:", "ausgedruckt", "zuletzt",
    # **Alles, was auf »-datum« endet und nicht das Briefdatum ist.**
    # Am 03.12.2026 an einer nachgestellten Rechnung aufgefallen:
    # »Rechnungsdatum« und »Leistungsdatum« bekamen gleich viele
    # Punkte, weil in beiden das Wort »datum« steckt. Das Richtige
    # gewann nur, weil es eine Zeile höher stand — Zufall, kein
    # Können. Beim nächsten Brief steht es eine Zeile tiefer.
    "leistungsdatum", "lieferdatum", "liefer- und leistungsdatum",
    "liefertermin", "bestelldatum", "auftragsdatum", "zahlungsdatum",
    "valutadatum", "eingangsdatum", "druckdatum", "versanddatum",
    "ausstellungsdatum", "beginndatum", "endedatum", "stichtag",
)

#: Wörter, hinter denen das Briefdatum steht.
FUER_DATUM = (
    "datum", "briefdatum", "rechnungsdatum", "schreiben vom", "ihr brief vom",
    "unser schreiben vom", "vom",
)

#: Was eine Zeile als Adresse ausweist statt als Name.
PLZ_ORT = re.compile(r"\b\d{5}\s+[A-ZÄÖÜ]")
STRASSE = re.compile(
    r"(?:stra(?:ß|ss)e|str\.|weg|allee|platz|gasse|ring|damm|ufer|chaussee)"
    r"\s*\d|\bpostfach\b|\bpost\s?fach\b", re.IGNORECASE)

#: Kontaktzeilen. Sie stehen im Briefkopf, sind aber kein Name.
KONTAKT = re.compile(
    r"\b(?:tel\.?|telefon|fax|telefax|mobil|e-?mail|mail|www\.|http)",
    re.IGNORECASE)

#: Eine Webadresse — der Notnagel, wenn sonst nichts trägt.
DOMAIN = re.compile(
    r"\b(?:www\.|https?://(?:www\.)?)([a-z0-9][a-z0-9-]{1,40})\."
    r"(?:de|com|at|ch|org|net|eu|info|berlin)\b", re.IGNORECASE)

#: Zeilen, die in keinem Briefkopf etwas zu suchen haben.
MUELL = re.compile(
    r"^(?:seite\s*\d|blatt\s*\d|\d+\s*/\s*\d+$|-\s*\d+\s*-$)",
    re.IGNORECASE)

#: Der Trenner der Absenderzeile nach DIN 5008.
#:
#: **Der Mittelpunkt allein reicht nicht.** Am 03.12.2026 an einem
#: gerenderten Brief durch echtes tesseract gesehen: Aus
#: »GmbH · Energieweg 12 · 12345 Musterstadt« wird beim Lesen
#: »GmbH - Energieweg 12 - 12345 Musterstadt«. Der Mittelpunkt ist
#: ein kleines Zeichen; die Texterkennung macht daraus den
#: naheliegenden Bindestrich.
#:
#: Der Bindestrich zählt nur mit Leerzeichen auf beiden Seiten — sonst
#: wäre jedes »Müller-Lüdenscheidt« eine Absenderzeile.
TRENNER = re.compile(r"\s[-–·•|]\s|[·•|]")

#: Steuer-, Register- und Kundennummern. Sie enthalten Ziffernfolgen,
#: die wie Daten aussehen, und stehen gern direkt unter dem Namen.
NUMMERNZEILE = re.compile(
    r"\b(?:ust|umsatzsteuer|steuer-?nr|steuernummer|idnr|id-?nr|hrb|hra|"
    r"handelsregister|kunden-?nr|kundennummer|rechnungs-?nr|iban|bic|"
    r"gläubiger|glaeubiger|mandats)", re.IGNORECASE)

MONATSNAMEN = {
    "januar": 1, "jan": 1, "jänner": 1, "jaenner": 1,
    "februar": 2, "feb": 2, "febr": 2,
    "märz": 3, "maerz": 3, "mrz": 3, "mar": 3,
    "april": 4, "apr": 4,
    "mai": 5,
    "juni": 6, "jun": 6,
    "juli": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "oktober": 10, "okt": 10, "oct": 10,
    "november": 11, "nov": 11,
    "dezember": 12, "dez": 12, "dec": 12,
}

_TAG = r"(?:0?[1-9]|[12]\d|3[01])"
_MONAT = r"(?:0?[1-9]|1[0-2])"

#: `01.12.2026`, `1. 12. 26` — Leerzeichen nach dem Punkt sind kein
#: Tippfehler, sondern das, was tesseract aus gesperrtem Druck macht.
DATUM_ZIFFERN = re.compile(
    r"(?<![\d.])(%s)\.\s?(%s)\.\s?((?:19|20)\d{2}|\d{2})(?![\d])"
    % (_TAG, _MONAT))

#: `1. Dezember 2026`, `01. Dez 2026`
DATUM_WORT = re.compile(
    r"(?<!\d)(%s)\.?\s+([A-Za-zÄÖÜäöüß]{3,10})\.?\s+((?:19|20)\d{2})(?!\d)"
    % _TAG)

#: `2026-12-01` — selten in Briefen, aber eindeutig.
DATUM_ISO = re.compile(
    r"(?<!\d)((?:19|20)\d{2})-(%s)-(%s)(?!\d)" % (_MONAT, _TAG))

#: Wie weit ein Briefdatum in der Vergangenheit liegen darf.
#:
#: Alte Post wird durchaus gescannt — Verträge, Urkunden. Was davor
#: liegt, ist fast immer eine falsch gelesene Ziffernfolge.
AELTESTES_JAHR = 1970

#: Wie viele Zeichen der Absender im Dateinamen haben darf.
#:
#: »Gemeinsame Einrichtung der Berufsgenossenschaften für …« wäre
#: richtig und im Dateimanager unlesbar.
HOECHSTLAENGE = 40

#: Ab wie vielen Punkten ein Kandidat genommen wird.
#:
#: **Die Schwelle ist der eigentliche Schalter dieses Moduls.** Zu
#: niedrig, und jede Betreffzeile wird zum Absender; zu hoch, und nur
#: Kapitalgesellschaften werden erkannt. Der Wert ist an echten Briefen
#: zu prüfen, nicht am Schreibtisch zu setzen.
SCHWELLE_ABSENDER = 5
SCHWELLE_DATUM = 2


@dataclass(frozen=True)
class Kandidat:
    """Ein Fund mit seiner Bewertung — für die Fehlersuche.

    **Die Begründung wird mitgeführt, nicht nur das Ergebnis.** Wer
    wissen will, warum eine Datei heißt, wie sie heißt, soll es
    nachlesen können; und ohne die Punkte lässt sich die Schwelle nicht
    einstellen.
    """

    wert: object
    punkte: int
    zeile: int
    gruende: tuple = field(default_factory=tuple)

    @property
    def grund(self):
        return ", ".join(self.gruende)


@dataclass(frozen=True)
class Brief:
    """Was aus einem Brieftext herausgelesen wurde."""

    absender: str = ""
    datum: date = None
    absender_kandidaten: tuple = field(default_factory=tuple)
    datum_kandidaten: tuple = field(default_factory=tuple)

    @property
    def taugt(self):
        """Ob daraus ein Dateiname werden kann.

        **Beides muss stimmen.** Ein Name nur aus dem Absender
        bräuchte wieder eine fortlaufende Nummer, und ein Name nur aus
        dem Datum ist das, was es vorher schon gab.
        """
        return bool(self.absender) and self.datum is not None


def _entschaerft(zeile):
    """Eine Zeile für den Vergleich vorbereiten."""
    # Unicode-Normalform: tesseract liefert Umlaute je nach Schriftart
    # zusammengesetzt oder einzeln, und "ä" ist dann nicht gleich "ä".
    zeile = unicodedata.normalize("NFC", zeile)
    return re.sub(r"\s+", " ", zeile).strip()


def zeilen(text):
    """Den erkannten Text in brauchbare Zeilen zerlegen."""
    ergebnis = []
    for rohzeile in (text or "").splitlines():
        zeile = _entschaerft(rohzeile)
        if zeile and not MUELL.match(zeile):
            ergebnis.append(zeile)
    return ergebnis


# ------------------------------------------------------------------ Datum

def _jahr(rohwert):
    jahr = int(rohwert)
    if jahr < 100:
        # Zweistellig: 26 ist dieses Jahrhundert, 98 das vorige.
        jahr += 2000 if jahr < 70 else 1900
    return jahr


def _datum_oder_nichts(jahr, monat, tag, heute):
    try:
        gefunden = date(jahr, monat, tag)
    except ValueError:
        # 31.02. — tesseract hat sich verlesen.
        return None
    if gefunden.year < AELTESTES_JAHR or gefunden > heute:
        # **Ein Briefdatum liegt nie in der Zukunft.** Diese eine Zeile
        # sortiert die meisten Fälligkeitsdaten aus, noch bevor die
        # Signalwörter zum Zug kommen.
        return None
    return gefunden


def daten_in_zeile(zeile, heute):
    """Alle plausiblen Daten einer Zeile, in der Reihenfolge des Textes."""
    gefunden = []
    for treffer in DATUM_ZIFFERN.finditer(zeile):
        tag, monat, jahr = treffer.groups()
        wert = _datum_oder_nichts(_jahr(jahr), int(monat), int(tag), heute)
        if wert:
            gefunden.append(wert)
    for treffer in DATUM_WORT.finditer(zeile):
        tag, monatswort, jahr = treffer.groups()
        monat = MONATSNAMEN.get(monatswort.strip(".").casefold())
        if monat:
            wert = _datum_oder_nichts(int(jahr), monat, int(tag), heute)
            if wert:
                gefunden.append(wert)
    for treffer in DATUM_ISO.finditer(zeile):
        jahr, monat, tag = treffer.groups()
        wert = _datum_oder_nichts(int(jahr), int(monat), int(tag), heute)
        if wert:
            gefunden.append(wert)
    return gefunden


def _datum_bewerten(zeile, nummer, anzahl):
    """Wie sehr diese Zeile nach dem Briefdatum aussieht."""
    klein = zeile.casefold()
    punkte = 0
    gruende = []

    anteil = nummer / max(anzahl, 1)
    if anteil <= 0.25:
        punkte += 3
        gruende.append("steht oben")
    elif anteil <= 0.5:
        punkte += 1
        gruende.append("obere Hälfte")

    # »Musterstadt, 27.11.2026« — die Ortszeile nach DIN 5008. Wenn sie
    # da ist, ist die Frage entschieden.
    if re.search(r"[A-ZÄÖÜ][a-zäöüß]{2,}\s*,\s*(?:den\s+)?\d", zeile):
        punkte += 4
        gruende.append("Ort und Datum")

    for wort in FUER_DATUM:
        if wort in klein:
            punkte += 3
            gruende.append("»%s«" % wort.strip())
            break

    # Eine Zeile, die fast nur aus dem Datum besteht, ist die
    # Datumszeile — nichts anderes steht so allein.
    ohne_datum = DATUM_ZIFFERN.sub("", DATUM_WORT.sub("", zeile))
    if len(ohne_datum.strip(" ,.;:-–")) <= 8:
        punkte += 2
        gruende.append("allein in der Zeile")

    for wort in GEGEN_DATUM:
        if wort in klein:
            punkte -= 6
            gruende.append("aber »%s«" % wort.strip())
            break

    if NUMMERNZEILE.search(zeile):
        punkte -= 4
        gruende.append("aber Nummernzeile")

    return punkte, tuple(gruende)


def finde_datum(text, heute=None):
    """Das Briefdatum und alle Kandidaten, die erwogen wurden."""
    heute = heute or date.today()
    alle = zeilen(text)
    kandidaten = []

    for nummer, zeile in enumerate(alle):
        treffer = daten_in_zeile(zeile, heute)
        if not treffer:
            continue
        punkte, gruende = _datum_bewerten(zeile, nummer, len(alle))
        for wert in treffer:
            kandidaten.append(Kandidat(wert, punkte, nummer, gruende))

    # Bestbewertet gewinnt; bei Gleichstand das, was weiter oben steht.
    kandidaten.sort(key=lambda k: (-k.punkte, k.zeile))
    bester = kandidaten[0] if kandidaten else None
    datum = bester.wert if bester and bester.punkte >= SCHWELLE_DATUM else None
    return datum, tuple(kandidaten)


# --------------------------------------------------------------- Absender

def _rechtsform(zeile):
    """Welche Rechtsform in der Zeile steht, wenn eine darin steht."""
    for form in RECHTSFORMEN:
        # Wortgrenzen, sonst findet »AG« jedes »Tag« und »SE« jedes
        # »Messe«. Punkte in »e.V.« müssen maskiert werden.
        muster = r"(?<![\w.])%s(?![\w])" % re.escape(form)
        if re.search(muster, zeile):
            return form
    return None


def _einrichtung(zeile):
    for name in EINRICHTUNGEN:
        if re.search(r"\b%s\b" % re.escape(name), zeile, re.IGNORECASE):
            return name
    return None


def _kuerzen(name):
    """Den Namen auf das reduzieren, was im Dateinamen hilft.

    Die Rechtsform fällt weg: »GmbH« unterscheidet keine zwei Briefe
    und kostet vier Zeichen in jedem Dateinamen.
    """
    name = _entschaerft(name)
    # Alles ab der Rechtsform abschneiden — dort endet der Name, und
    # was dahinter steht, ist Adresse oder Zusatz.
    for form in RECHTSFORMEN:
        muster = r"(?<![\w.])%s(?![\w]).*$" % re.escape(form)
        gekuerzt = re.sub(muster, "", name).strip(" ,-–·|")
        if gekuerzt and gekuerzt != name:
            name = gekuerzt
            break
    # Trennzeichen der Absenderzeile: »Muster GmbH · Weg 1 · 12345 Ort«
    name = TRENNER.split(name)[0]
    name = re.sub(r"\s*[-–]\s*\d{5}.*$", "", name)
    name = name.strip(" ,.;:-–·|")
    if len(name) > HOECHSTLAENGE:
        # An der Wortgrenze kappen, nicht mitten im Wort.
        name = name[:HOECHSTLAENGE].rsplit(" ", 1)[0] or name[:HOECHSTLAENGE]
    return name.strip()


#: Wie viel einer Zeile die eigene Anschrift ausmachen muss, damit die
#: Zeile als Empfängerfeld gilt.
#:
#: **Ein Teilstring allein reicht nicht.** Wer »Rösner« als eigenen
#: Namen einträgt und Post von »Rösner & Partner GmbH« bekommt, hätte
#: sonst nie einen Absender erkannt bekommen — der Schutz vor der
#: eigenen Anschrift würde den richtigen Fund wegwerfen. Am
#: 03.12.2026 im Test aufgefallen, an »Beispielwerke« gegen »Max
#: Beispiel«.
ANTEIL_EIGENE = 0.6


def _ist_eigene_anschrift(zeile, eigene):
    """Steht hier der Empfänger — also der Anwender selbst?

    Verglichen wird ohne Satzzeichen und Groß­schreibung: Wer »Stephan
    Rösner« einträgt, soll auch bei »Herrn Stephan Rösner« geschützt
    sein, und tesseract setzt Leerzeichen anders als der Drucker.

    Entscheidend ist aber der **Anteil**: Die Zeile muss überwiegend
    aus der eigenen Anschrift bestehen. Eine Firma, die den eigenen
    Namen im Firmennamen trägt, bleibt damit ein möglicher Absender.
    """
    klein = re.sub(r"[^a-z0-9äöüß]", "", zeile.casefold())
    if not klein:
        return False
    for eintrag in eigene or ():
        vergleich = re.sub(r"[^a-z0-9äöüß]", "", (eintrag or "").casefold())
        if len(vergleich) < 4 or vergleich not in klein:
            continue
        if len(vergleich) / len(klein) >= ANTEIL_EIGENE:
            return True
    return False


def _absender_bewerten(zeile, nummer, eigene):
    """Wie sehr diese Zeile nach dem Absender aussieht."""
    punkte = 0
    gruende = []

    if _ist_eigene_anschrift(zeile, eigene):
        # Kein Abzug, sondern aus dem Rennen: Die eigene Anschrift ist
        # der Empfänger, und zwar sicher.
        return None, ("eigene Anschrift",)

    if _ist_fliesstext(zeile):
        # Ebenfalls aus dem Rennen, aus demselben Grund: Ein Satz ist
        # kein Name, auch wenn eine Rechtsform darin vorkommt.
        return None, ("Fließtext",)

    form = _rechtsform(zeile)
    if form:
        punkte += 6
        gruende.append("Rechtsform »%s«" % form)

    einrichtung = _einrichtung(zeile)
    if einrichtung:
        punkte += 6
        gruende.append("»%s«" % einrichtung)

    # Die Absenderzeile nach DIN 5008: Name, Straße und Ort in einer
    # Zeile, durch Punkte oder Striche getrennt. Sie steht klein über
    # dem Anschriftenfeld und ist das zuverlässigste Feld im Brief.
    getrennt = bool(TRENNER.search(zeile))
    absenderzeile = getrennt and bool(PLZ_ORT.search(zeile))
    if absenderzeile:
        punkte += 5
        gruende.append("Absenderzeile")

    if nummer <= 2:
        punkte += 3
        gruende.append("Briefkopf")
    elif nummer <= 7:
        punkte += 1
        gruende.append("oben")

    # **Bei einer Absenderzeile keine Adressabzüge.** Dort *gehören*
    # Straße und Ort dazu — sie stehen hinter dem Namen, nicht an
    # seiner Stelle. Ohne diese Ausnahme zöge sich die Zeile, die am
    # verlässlichsten den Absender nennt, ihre eigenen Punkte wieder ab.
    if not absenderzeile:
        if PLZ_ORT.search(zeile):
            punkte -= 4
            gruende.append("aber Ortszeile")
        if STRASSE.search(zeile):
            punkte -= 4
            gruende.append("aber Straße")
    if KONTAKT.search(zeile):
        punkte -= 3
        gruende.append("aber Kontaktzeile")
    if NUMMERNZEILE.search(zeile):
        punkte -= 5
        gruende.append("aber Nummernzeile")
    if daten_in_zeile(zeile, date.max):
        punkte -= 3
        gruende.append("aber Datumszeile")

    # Eine Zeile ohne Großbuchstaben am Wortanfang ist kein Name.
    if not re.search(r"\b[A-ZÄÖÜ][a-zäöüß]", zeile):
        punkte -= 3
        gruende.append("aber kein Eigenname")

    # Sehr lange Zeilen sind Fließtext.
    if len(zeile) > 70:
        punkte -= 3
        gruende.append("aber zu lang")

    return punkte, tuple(gruende)


def _ist_fliesstext(zeile):
    """Ist diese Zeile ein Satz und kein Name?

    **Sonst wird jeder Satz zum Absender, in dem eine Firma vorkommt.**
    »wir haben die Muster GmbH mit der Wartung beauftragt« bekäme sechs
    Punkte für die Rechtsform — und die steht dort nicht, weil der
    Brief von dieser Firma kommt, sondern weil er von ihr *spricht*.

    Als Punkteabzug reichte das nicht: Sechs Punkte Rechtsform plus
    drei für die Briefkopfzeile ergaben nach dem Abzug genau die
    Schwelle, und der Satz wäre durchgegangen. Am 03.12.2026 im Test
    gesehen — 5 war nicht kleiner als 5.

    Zwei Merkmale, beide tragfähig für einen deutschen Brief: In einem
    Firmennamen sind fast alle Wörter großgeschrieben, und ein
    Briefkopf endet nicht mit einem Schlusspunkt. Komma und
    Doppelpunkt zählen bewusst **nicht** — die stehen durchaus in
    einer Absenderzeile.
    """
    woerter = re.findall(r"[A-Za-zÄÖÜäöüß]{3,}", zeile)

    if re.search(r"[.!?]$", zeile) and len(woerter) >= 5:
        return True

    if len(woerter) < 4:
        # Zu kurz, um daran etwas zu messen — »Muster AG« hat zwei
        # Wörter und ist ein Name.
        return False
    gross = sum(1 for w in woerter if w[0].isupper())
    return gross / len(woerter) < 0.5


def _aus_domain(alle):
    """Den Absender aus einer Webadresse ableiten.

    **Der Notnagel.** Manche Briefköpfe sind reine Grafik: tesseract
    liest das Logo nicht, aber die Fußzeile mit der Webadresse schon.
    Dann ist `www.musterwerke.de` die einzige Spur, die es gibt.
    """
    for nummer, zeile in enumerate(alle):
        treffer = DOMAIN.search(zeile)
        if treffer:
            name = treffer.group(1).replace("-", " ")
            return Kandidat(name.title(), SCHWELLE_ABSENDER, nummer,
                            ("aus der Webadresse",))
    return None


def finde_absender(text, eigene_anschrift=()):
    """Den Absender und alle Kandidaten, die erwogen wurden.

    `eigene_anschrift` sind Zeilen, die der Anwender als seine eigenen
    benannt hat — Name, Straße, Ort. Zeilen, die davon etwas enthalten,
    kommen nicht in Betracht.
    """
    alle = zeilen(text)
    kandidaten = []

    for nummer, zeile in enumerate(alle[:KOPFZEILEN]):
        punkte, gruende = _absender_bewerten(zeile, nummer, eigene_anschrift)
        if punkte is None:
            continue
        name = _kuerzen(zeile)
        if len(name) < 3:
            continue
        kandidaten.append(Kandidat(name, punkte, nummer, gruende))

    kandidaten.sort(key=lambda k: (-k.punkte, k.zeile))
    bester = kandidaten[0] if kandidaten else None
    if bester is not None and bester.punkte >= SCHWELLE_ABSENDER:
        return bester.wert, tuple(kandidaten)

    notnagel = _aus_domain(alle)
    if notnagel is not None:
        return notnagel.wert, tuple(kandidaten) + (notnagel,)
    return "", tuple(kandidaten)


def lies(text, eigene_anschrift=(), heute=None):
    """Absender und Datum aus einem Brieftext — das Ganze auf einmal."""
    absender, absenderliste = finde_absender(text, eigene_anschrift)
    datum, datumsliste = finde_datum(text, heute)
    return Brief(absender=absender, datum=datum,
                 absender_kandidaten=absenderliste,
                 datum_kandidaten=datumsliste)
