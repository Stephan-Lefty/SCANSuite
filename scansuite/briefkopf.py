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

# ----------------------------------------------- Lage auf dem Blatt
#
# **An sechs echten Dokumenten gemessen, nicht gesetzt** (03.12.2026).
# Ein deutscher Geschäftsbrief ist genormt; die Anordnung sagt, was
# kein Wort verrät. Die Zahlen sind Anteile der Seite, damit die
# Auflösung des Scans keine Rolle spielt.

#: Ab wo »rechts« anfängt. Gemessen: Das Briefdatum stand bei fünf von
#: sechs Dokumenten zwischen 50 % und 71 % von links.
DATUM_RECHTS = 0.45

#: Wie weit oben das Briefdatum steht. Gemessen: 2 % bis 31 %.
DATUM_OBEN = 0.38

#: Die Absenderzeile über dem Anschriftenfeld. Gemessen: 8 % bis 11 %
#: von links, 11 % bis 16 % von oben.
ABSENDERZEILE_LINKS = 0.20
ABSENDERZEILE_OBEN = 0.30

#: Wie klein die Absenderzeile gesetzt ist — **das eigentliche
#: Merkmal.** Gemessen: 6,5 bis 8,4 pt auf 842 pt Seitenhöhe, also
#: 0,8 bis 1,0 Prozent. Der Fließtext derselben Briefe hatte 10 bis
#: 14 pt, also 1,2 bis 1,7 Prozent. Die Zeile ist nicht nur irgendwo
#: oben links, sie ist **kleiner als alles andere auf dem Blatt**.
KLEINGEDRUCKT = 0.0125

# ------------------------------------------------- Das Anschriftenfeld
#
# **Hier steht der Empfänger — und das ist die bessere Auskunft als
# jede Namensliste.** Die erste Fassung ließ den Anwender seine eigene
# Anschrift eintragen, damit sie nicht zum Absender wird. Stephan hat
# am 03.12.2026 den Einwand gebracht, der das erledigt: Er verwaltet
# auch die Post seiner Eltern, mit anderer Anschrift. Eine Liste wird
# so nie vollständig — und für jeden anderen Anwender ist sie eine
# Hürde, die er nicht versteht.
#
# Nach DIN 5008 hat das Anschriftenfeld einen festen Platz: links,
# unterhalb der kleingedruckten Absenderzeile. Wer dort steht, ist der
# Empfänger, **ganz gleich wie er heißt**.
#
# An den sechs echten Dokumenten gemessen:
#
#     Absenderzeile      links  8–11 %   oben 11–16 %
#     Anschriftenfeld    links 11–13 %   oben 20–24 %

#: Wo der Briefkopf steht: links.
#:
#: **Rechts oben steht der Infoblock**, nicht der Absender. An einem
#: Kontoauszug gesehen: »Datum«, »Seite«, »Personalnummer«,
#: »Geburtsdatum« und der Werbespruch standen alle zwischen 60 und
#: 64 Prozent, der Absenderblock bei 12 Prozent. Ohne diese
#: Unterscheidung hatten vier Zeilen genau gleich viele Punkte, und
#: der Werbespruch hätte gewonnen, weil er eine Zeile höher stand.
BRIEFKOPF_LINKS = 0.42

#: Wie weit rechts das Anschriftenfeld reicht.
#:
#: Großzügig: Es beginnt links, aber lange Zeilen reichen weiter. Was
#: rechts davon steht, gehört nicht dazu — in einem Behördenbrief
#: stand dort die Sachbearbeiterin (»Frau Reiff«, 66 % von links), und
#: die ist weder Absender noch Empfänger.
EMPFAENGERFELD_RECHTS = 0.40

#: Wo das Anschriftenfeld anfängt und endet, wenn **keine**
#: Absenderzeile gefunden wurde.
#:
#: Mit Absenderzeile wird von ihr aus gerechnet — das ist
#: selbstkalibrierend und besser als eine feste Grenze: Gemessen lag
#: die Absenderzeile einmal bei 16 % und das Feld bei 20 %, also nur
#: vier Prozentpunkte darunter.
EMPFAENGERFELD_OBEN = 0.18
EMPFAENGERFELD_UNTEN = 0.33

#: Wie weit unter der Absenderzeile das Anschriftenfeld reicht.
EMPFAENGERFELD_HOEHE = 0.17

#: Bis zu welcher Zeile das Briefdatum zu erwarten ist.
#:
#: Etwas weiter als `KOPFZEILEN`: Das Datum steht nach Briefkopf und
#: Anschriftenfeld, bei den gemessenen Briefen zwischen Zeile 8 und
#: 22. **Absolut, nicht als Anteil** — die Begründung steht in
#: `_datum_bewerten`.
DATUMSZONE = 30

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
#:
#: Die Einträge mit »…amt« und »…kammer« stehen hier, weil sie an
#: echter Post gefehlt haben: Ein Versorgungsnachweis des
#: Landesverwaltungsamts und ein Schreiben der Bayerischen
#: Versorgungskammer fielen am 03.12.2026 beide durch.
BEHOERDEN = (
    "Finanzamt", "Hauptzollamt", "Zollamt", "Amtsgericht", "Landgericht",
    "Oberlandesgericht", "Verwaltungsgericht", "Sozialgericht",
    "Arbeitsgericht", "Staatsanwaltschaft", "Notariat",
    "Landesverwaltungsamt", "Verwaltungsamt", "Stadtverwaltung",
    "Stadtkasse", "Gemeindeverwaltung", "Landratsamt",
    "Bezirksamt", "Bürgeramt", "Ordnungsamt", "Jugendamt", "Standesamt",
    "Sozialamt", "Schulamt", "Grundbuchamt", "Katasteramt",
    "Kraftfahrt-Bundesamt", "Bundesagentur für Arbeit",
    "Agentur für Arbeit", "Jobcenter", "Familienkasse",
    "Deutsche Rentenversicherung", "Rentenversicherung",
    "Versorgungskammer", "Versorgungsanstalt", "Versorgungswerk",
    "Versorgungsservice", "Pensionskasse",
    "Krankenkasse", "Pflegekasse", "Berufsgenossenschaft",
    "Handwerkskammer", "Industrie- und Handelskammer", "Ärztekammer",
    "Universität", "Hochschule", "Rundfunkbeitrag", "Beitragsservice",
)

#: Branchenwörter. **Schwächer als ein Behördenname**, weil sie auch
#: in Beschreibungen vorkommen: »Allgemeine Versicherung« ist eher
#: eine Gattung als ein Name, »Finanzamt Musterstadt« ist einer.
#:
#: An einem Versicherungsbrief gesehen: »Allgemeine Versicherung AG« bekam mehr
#: Punkte als »Musterka« und wäre als Dateiname genommen worden — und
#: unter »Allgemeine Versicherung« sucht niemand seine Post.
BRANCHEN = (
    "Sparkasse", "Volksbank", "Raiffeisenbank", "Bank", "Bausparkasse",
    "Versicherung", "Versicherungen", "Krankenversicherung",
    "Stadtwerke", "Kreiswerke", "Wasserwerke", "Energie", "Netze",
    "Verkehrsbetriebe", "Wohnungsbaugenossenschaft", "Hausverwaltung",
    "Steuerberat", "Rechtsanwält", "Rechtsanwalt", "Notar",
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
    # **Verweise auf andere Post.** »Ihr Schreiben vom«, »mein
    # Schreiben vom« — das Datum gehört dann einem anderen Brief, fast
    # immer einem früheren. An echter Behördenpost gefunden: »ich
    # möchte Sie an mein Schreiben vom 06.08.2026 erinnern« wurde als
    # Briefdatum genommen, obwohl der Brief selbst drei Monate jünger
    # war.
    "schreiben vom", "schreiben v.", "brief vom", "nachricht vom",
    "antrag vom", "mitteilung vom", "bescheid vom", "anfrage vom",
    "zuschrift vom", "e-mail vom", "mail vom", "fax vom",
    "bezug", "ihrem schreiben", "ihr zeichen",
)

#: Wörter, hinter denen das Briefdatum steht.
#:
#: **»Schreiben vom« stand hier und war falsch.** Ein Behördenbrief
#: enthielt »ich möchte Sie an mein Schreiben vom 06.08.2026
#: erinnern« — ein Verweis auf *andere* Post, und genau dieses Datum
#: wurde genommen. Verweise stehen jetzt in `GEGEN_DATUM`.
FUER_DATUM = (
    "briefdatum", "rechnungsdatum", "datum", "vom",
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

#: Anreden im Empfängerfeld. Eine Zeile, die so anfängt, nennt den
#: Empfänger — nie den Absender.
ANREDE = re.compile(
    r"^(?:an\s+|herrn?\b|frau\b|familie\b|firma\b|z\.?\s?h(?:d|dn)?\b|"
    r"eheleute\b)", re.IGNORECASE)

#: Eine Webadresse — der Notnagel, wenn sonst nichts trägt.
DOMAIN = re.compile(
    r"\b(?:www\.|https?://(?:www\.)?)([a-z0-9][a-z0-9-]{1,40})\."
    r"(?:de|com|at|ch|org|net|eu|info|berlin)\b", re.IGNORECASE)

#: Zeilen, die in keinem Briefkopf etwas zu suchen haben.
#:
#: **Die Seitenzahl ist höchstens zweistellig.** Mit `\d+/\d+` fiel
#: auch »12/2026« als Seitenangabe durch — und damit das einzige
#: Datum, das ein Versorgungsnachweis trug. Am 03.12.2026 an echter
#: Post gefunden: Der Brief war auf »kein Datum erkannt« gelaufen,
#: obwohl die Erkennung das Format beherrschte.
MUELL = re.compile(
    r"^(?:seite\s*\d|blatt\s*\d|\d{1,2}\s*/\s*\d{1,2}$|-\s*\d+\s*-$)",
    re.IGNORECASE)

#: Der Trenner der Absenderzeile nach DIN 5008.
#:
#: **Der Mittelpunkt allein reicht nicht.** Am 03.12.2026 an einem
#: gerenderten Brief durch echtes tesseract gesehen: Aus
#: »GmbH · Energieweg 12 · 12345 Musterstadt« wird beim Lesen
#: »GmbH - Energieweg 12 - 12345 Musterstadt«. An echter Post fand
#: sich derselbe Mittelpunkt als »»« gelesen. Die Texterkennung macht
#: aus dem kleinen Zeichen, was ihr naheliegt.
#:
#: Der Bindestrich zählt nur mit Leerzeichen auf beiden Seiten — sonst
#: wäre jedes »Müller-Lüdenscheidt« eine Absenderzeile.
TRENNER = re.compile(r"\s[-–·•|»<>]\s|[·•|»]")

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
#:
#: **Der Punkt darf ein Doppelpunkt sein.** An echter Post gefunden:
#: Ein Behördenbrief war auf »3: November 2026« datiert — die
#: Texterkennung hatte den Punkt nach der Tageszahl als Doppelpunkt
#: gelesen. Ohne diese Zeile fiel das Briefdatum durch, und genommen
#: wurde ein Verweis auf ein früheres Schreiben.
DATUM_WORT = re.compile(
    r"(?<!\d)(%s)[.:,;]?\s+([A-Za-zÄÖÜäöüß]{3,10})[.:,;]?\s+"
    r"((?:19|20)\d{2})(?!\d)" % _TAG)

#: `2026-12-01` — selten in Briefen, aber eindeutig.
DATUM_ISO = re.compile(
    r"(?<!\d)((?:19|20)\d{2})-(%s)-(%s)(?!\d)" % (_MONAT, _TAG))

#: `Im November 2026` — ein Briefdatum **ohne Tag.**
#:
#: **An echter Post gefunden, nicht gedacht.** Ein
#: Versicherungsschreiben trug als einziges Datum »Im November 2026«;
#: alles andere im Brief waren Fälligkeiten. Serienbriefe datieren so,
#: weil sie über Tage hinweg verschickt werden.
#:
#: Das »Im« ist Bedingung. Ohne es träfe die Regel auch »zum 1. Januar
#: 2027« in jeder zweiten Beitragsanpassung — und das ist ein Termin,
#: kein Briefdatum.
DATUM_MONATSWORT = re.compile(
    r"\b[Ii]m\s+([A-Za-zÄÖÜäöüß]{3,10})\s+((?:19|20)\d{2})(?!\d)")

#: `12/2026` — ebenfalls ohne Tag.
#:
#: Ein Versorgungsnachweis trug nur das. Die Jahreszahl muss
#: vierstellig sein: `12/26` wäre von einem Aktenzeichen nicht zu
#: unterscheiden.
DATUM_MONAT_JAHR = re.compile(
    r"(?<![\d./])(%s)\s?/\s?((?:19|20)\d{2})(?![\d/])" % _MONAT)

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
    genau: bool = True
    """Bei Daten: ob der **Tag** im Brief stand.

    »Im November 2026« und »12/2026« nennen keinen Tag. Der Wert ist
    dann der Monatserste — eine Rechengröße, keine Angabe aus dem
    Brief. Im Dateinamen darf deshalb kein Tag auftauchen, sonst
    behauptet er etwas, das dort nicht steht.
    """

    @property
    def grund(self):
        return ", ".join(self.gruende)


@dataclass(frozen=True)
class Brief:
    """Was aus einem Brieftext herausgelesen wurde."""

    absender: str = ""
    datum: date = None
    datum_genau: bool = True
    """Ob der Tag im Brief stand — siehe `Kandidat.genau`."""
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
    """Den erkannten Text in brauchbare Zeilen zerlegen.

    Nimmt entweder einen Text oder eine Liste von `Textzeile` aus
    `scansuite.seitenlage` — dann bleibt die Lage erhalten. Gibt immer
    Objekte mit `.text` zurück; wer nur den Text braucht, nimmt `str()`.
    """
    if text is None:
        return []
    if not isinstance(text, str):
        # Schon vermessene Zeilen. Nur säubern und filtern.
        ergebnis = []
        for zeile in text:
            sauber = _entschaerft(getattr(zeile, "text", str(zeile)))
            if sauber and not MUELL.match(sauber):
                ergebnis.append(_mit_text(zeile, sauber))
        return ergebnis

    ergebnis = []
    for rohzeile in text.splitlines():
        sauber = _entschaerft(rohzeile)
        if sauber and not MUELL.match(sauber):
            ergebnis.append(Lose(sauber))
    return ergebnis


@dataclass(frozen=True)
class Lose:
    """Eine Zeile ohne bekannte Lage.

    **Damit der ganze Rest nicht zwei Fälle unterscheiden muss.** Ohne
    sie stünde in jeder Bewertungsregel ein `if`, ob gerade Text oder
    vermessene Zeilen vorliegen — und genau dort schleicht sich der
    Fehler ein, der nur einen der beiden Wege trifft.
    """

    text: str
    links: float = None
    oben: float = None
    hoehe: float = None

    @property
    def vermessen(self):
        return self.links is not None and self.oben is not None

    def __str__(self):
        return self.text


def _mit_text(zeile, sauber):
    """Dieselbe Zeile mit gesäubertem Text."""
    if sauber == getattr(zeile, "text", None):
        return zeile
    return Lose(sauber, getattr(zeile, "links", None),
                getattr(zeile, "oben", None),
                getattr(zeile, "hoehe", None))


# ------------------------------------------------------------------ Datum

def _jahr(rohwert):
    jahr = int(rohwert)
    if jahr < 100:
        # Zweistellig: 26 ist dieses Jahrhundert, 98 das vorige.
        jahr += 2000 if jahr < 70 else 1900
    return jahr


def _datum_oder_nichts(jahr, monat, tag, heute, monatsweise=False):
    try:
        gefunden = date(jahr, monat, tag)
    except ValueError:
        # 31.02. — tesseract hat sich verlesen.
        return None
    if gefunden.year < AELTESTES_JAHR:
        return None

    # **Ein Briefdatum liegt nie in der Zukunft.** Diese eine Regel
    # sortiert die meisten Fälligkeitsdaten aus, noch bevor die
    # Signalwörter zum Zug kommen.
    if monatsweise:
        # Beim Monatsdatum **auf den Monat** vergleichen: »12/2026« ist
        # am 3. Dezember 2026 der laufende Monat und kein künftiger.
        # Verglichen am Monatsersten wäre es zwar nicht in der
        # Zukunft, aber ein Nachweis für Dezember, geschrieben Ende
        # November, dürfte sonst durchfallen.
        if (gefunden.year, gefunden.month) > (heute.year, heute.month):
            return None
    elif gefunden > heute:
        return None
    return gefunden


def daten_in_zeile(zeile, heute):
    """Alle plausiblen Daten einer Zeile, in der Reihenfolge des Textes.

    Jeder Eintrag ist ein Paar aus Datum und der Angabe, ob der **Tag**
    im Text stand. Stand er nicht da, ist das Datum der Monatserste —
    eine Rechengröße, die nicht in einen Dateinamen gehört.
    """
    gefunden = []
    for treffer in DATUM_ZIFFERN.finditer(zeile):
        tag, monat, jahr = treffer.groups()
        wert = _datum_oder_nichts(_jahr(jahr), int(monat), int(tag), heute)
        if wert:
            gefunden.append((wert, True))
    for treffer in DATUM_WORT.finditer(zeile):
        tag, monatswort, jahr = treffer.groups()
        monat = MONATSNAMEN.get(monatswort.strip(".").casefold())
        if monat:
            wert = _datum_oder_nichts(int(jahr), monat, int(tag), heute)
            if wert:
                gefunden.append((wert, True))
    for treffer in DATUM_ISO.finditer(zeile):
        jahr, monat, tag = treffer.groups()
        wert = _datum_oder_nichts(int(jahr), int(monat), int(tag), heute)
        if wert:
            gefunden.append((wert, True))

    # Jetzt die Formen ohne Tag. **Nur, wenn keine mit Tag gefunden
    # wurde**: In »Rechnung vom 18.11.2026 für 11/2026« ist das erste
    # das Briefdatum, das zweite der Abrechnungsmonat.
    if gefunden:
        return gefunden

    for treffer in DATUM_MONATSWORT.finditer(zeile):
        monatswort, jahr = treffer.groups()
        monat = MONATSNAMEN.get(monatswort.strip(".").casefold())
        if monat:
            wert = _datum_oder_nichts(int(jahr), monat, 1, heute,
                                      monatsweise=True)
            if wert:
                gefunden.append((wert, False))
    for treffer in DATUM_MONAT_JAHR.finditer(zeile):
        monat, jahr = treffer.groups()
        wert = _datum_oder_nichts(int(jahr), int(monat), 1, heute,
                                  monatsweise=True)
        if wert:
            gefunden.append((wert, False))
    return gefunden


#: Wie stark ein Signalwort aus der Zeile *darüber* zählt.
#:
#: **Bei Rechnungen steht die Beschriftung über dem Wert.** An einer
#: echten Mobilfunkrechnung gesehen: »Datum« in einer Zeile,
#: »31.07.2026« in der nächsten — und »Zeitraum« über
#: »01.07.26-31.07.26«. Beide Signalwörter griffen nicht, weil nur
#: dieselbe Zeile durchsucht wurde. Die Folge: sechs Kandidaten mit
#: genau gleich vielen Punkten, und der richtige gewann allein, weil
#: er weiter oben stand.
#:
#: Nur die Zeile **darüber**, nicht darunter: In einem Spaltensatz
#: folgt auf den Wert die nächste Beschriftung, und die gehört zum
#: nächsten Feld.
DARUEBER_FUER = 2
DARUEBER_GEGEN = -5

#: Zwei Daten, durch Bindestrich oder »bis« verbunden: ein Zeitraum.
#:
#: **Ein strukturelles Merkmal, kein Signalwort** — und deshalb das
#: belastbarere. An der Mobilfunkrechnung stand »01.07.26-31.07.26«
#: unter einer Tabellenüberschrift »Zeitraum«, die *vier* Zeilen
#: entfernt war. Das Fenster für Beschriftungen auf vier Zeilen zu
#: erweitern, hätte überall Fehltreffer erzeugt; die Form der Zeile
#: selbst sagt es ohne jedes Wort.
#:
#: Nur Bindestrich und »bis« zählen. »Rechnung vom 18.11.2026 für
#: 11/2026« enthält auch zwei Daten und ist kein Zeitraum.
ZEITSPANNE = re.compile(
    r"\d{1,2}[./]\d{1,2}[./]\d{2,4}\s*(?:-|–|—|bis)\s*"
    r"\d{1,2}[./]\d{1,2}[./]\d{2,4}", re.IGNORECASE)


def _datum_bewerten(zeile, nummer, anzahl, darueber="", lage=None):
    """Wie sehr diese Zeile nach dem Briefdatum aussieht.

    `darueber` ist die vorhergehende Zeile. Sie wird mitgelesen, weil
    in einem Spaltensatz die Beschriftung dort steht und nicht beim
    Wert.

    `lage` ist die vermessene Zeile, falls Koordinaten vorlagen. **Wo
    das Datum steht, ist das stärkste Signal überhaupt** — stärker als
    jedes Wort. Bei fünf von sechs gemessenen Dokumenten stand es
    rechts der Mitte im oberen Drittel.
    """
    klein = zeile.casefold()
    oben = (darueber or "").casefold()
    punkte = 0
    gruende = []

    # ------------------------------------------------- »steht es oben?«
    #
    # **Entweder die Lage oder der Zeilenindex, nie beides.** Sie
    # messen dasselbe; doppelt gezählt bekäme eine Zeile zweimal
    # Punkte für eine Eigenschaft. Im Test aufgefallen: Eine Zeile,
    # die im Index weit oben, auf dem Blatt aber unten stand, landete
    # mit +3 und −3 wieder genau auf der Schwelle.
    #
    # Liegt die Lage vor, ist sie die bessere Auskunft — sie sagt, wo
    # die Zeile wirklich steht, nicht nur, als wievielte sie gelesen
    # wurde.
    vermessen = lage is not None and lage.vermessen
    if vermessen:
        if lage.links >= DATUM_RECHTS and lage.oben <= DATUM_OBEN:
            punkte += 5
            gruende.append("rechts oben")
        elif lage.oben <= DATUM_OBEN:
            punkte += 2
            gruende.append("oberes Drittel")
        elif lage.oben > 0.5:
            # Unterhalb der Mitte steht kein Briefdatum. Dort stehen
            # Fälligkeiten, Fußzeilen und Tabellen.
            punkte -= 3
            gruende.append("aber untere Hälfte")
    # **Absolut gemessen, nicht als Anteil.** Der Briefkopf liegt immer
    # in den ersten Zeilen, egal wie lang das Dokument ist. Mit einem
    # Anteil gerechnet, waren an einer dreiseitigen Mobilfunkrechnung
    # »die ersten 25 Prozent« noch 184 Zeilen — mitten im
    # Einzelverbindungsnachweis, und jedes Gesprächsdatum dort bekam
    # die Punkte der Briefkopfzone.
    elif nummer <= DATUMSZONE:
        punkte += 3
        gruende.append("steht oben")
    elif nummer <= 2 * DATUMSZONE:
        punkte += 1
        gruende.append("noch oben")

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
    else:
        # Nichts in der Zeile selbst — dann die Beschriftung darüber.
        for wort in FUER_DATUM:
            if wort in oben:
                punkte += DARUEBER_FUER
                gruende.append("»%s« darüber" % wort.strip())
                break

    # Eine Zeile, die fast nur aus dem Datum besteht, ist die
    # Datumszeile — nichts anderes steht so allein.
    #
    # **Nur oben im Dokument.** Weiter unten ist eine Zeile mit einem
    # einzelnen Datum eine Tabellenzelle: Im Einzelverbindungsnachweis
    # der Mobilfunkrechnung stand so jedes Gesprächsdatum, und jedes
    # bekam die Punkte einer Datumszeile. Sie lagen damit genau auf
    # der Schwelle — bei einer Rechnung ohne Beschriftung »Datum«
    # hätte das erste Telefonat den Dateinamen bestimmt.
    ohne_datum = DATUM_ZIFFERN.sub("", DATUM_WORT.sub("", zeile))
    im_kopf = lage.oben <= DATUM_OBEN if vermessen else nummer <= DATUMSZONE
    if im_kopf and len(ohne_datum.strip(" ,.;:-–")) <= 8:
        punkte += 2
        gruende.append("allein in der Zeile")

    for wort in GEGEN_DATUM:
        if wort in klein:
            punkte -= 6
            gruende.append("aber »%s«" % wort.strip())
            break
    else:
        for wort in GEGEN_DATUM:
            if wort in oben:
                punkte += DARUEBER_GEGEN
                gruende.append("aber »%s« darüber" % wort.strip())
                break

    if ZEITSPANNE.search(zeile):
        punkte -= 5
        gruende.append("aber Zeitspanne")

    if NUMMERNZEILE.search(zeile):
        punkte -= 4
        gruende.append("aber Nummernzeile")

    return punkte, tuple(gruende)


def finde_datum(text, heute=None):
    """Das Briefdatum und alle Kandidaten, die erwogen wurden."""
    heute = heute or date.today()
    alle = zeilen(text)
    kandidaten = []

    for nummer, lage in enumerate(alle):
        zeile = lage.text
        treffer = daten_in_zeile(zeile, heute)
        if not treffer:
            continue
        punkte, gruende = _datum_bewerten(
            zeile, nummer, len(alle),
            darueber=alle[nummer - 1].text if nummer else "",
            lage=lage)
        for wert, genau in treffer:
            if not genau:
                # **Ein Datum ohne Tag ist schwächer, aber nicht
                # wertlos.** Es ist die einzige Angabe in manchen
                # Serienbriefen — ohne diesen Weg hieße die Datei
                # weiter nach dem Scanzeitpunkt.
                gruende = gruende + ("ohne Tag",)
            kandidaten.append(
                Kandidat(wert, punkte, nummer, gruende, genau=genau))

    # Bestbewertet gewinnt; bei Gleichstand das, was weiter oben steht.
    # **Ein Datum mit Tag schlägt eines ohne** — bei gleicher Punktzahl
    # ist die genauere Angabe die bessere.
    kandidaten.sort(key=lambda k: (-k.punkte, not k.genau, k.zeile))
    bester = kandidaten[0] if kandidaten else None
    if bester is None or bester.punkte < SCHWELLE_DATUM:
        return None, True, tuple(kandidaten)
    return bester.wert, bester.genau, tuple(kandidaten)


# --------------------------------------------------------------- Absender

def _rechtsform(zeile):
    """Welche Rechtsform in der Zeile steht, wenn eine darin steht."""
    for form in RECHTSFORMEN:
        # Wortgrenzen, sonst findet »AG« jedes »Tag« und »SE« jedes
        # »Messe«. Punkte in »e.V.« müssen maskiert werden.
        if re.search(r"(?<![\w.])%s(?![\w])" % re.escape(form), zeile):
            return form
    # **Zweiter Anlauf mit verlesenen Satzzeichen.** Aus »e.V.« macht
    # die Texterkennung in kleiner Schrift gern »e.V,.« oder »e,V.«.
    entschaerft = re.sub(r"[,;]", ".", zeile)
    if entschaerft != zeile:
        for form in RECHTSFORMEN:
            if "." not in form:
                continue
            if re.search(r"(?<![\w.])%s" % re.escape(form), entschaerft):
                return form
    return None


def _behoerde(zeile):
    for name in BEHOERDEN:
        if re.search(r"\b%s" % re.escape(name), zeile, re.IGNORECASE):
            return name
    return None


def _branche(zeile):
    for name in BRANCHEN:
        if re.search(r"\b%s" % re.escape(name), zeile, re.IGNORECASE):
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
    #
    # **Gesucht wird auch mit geglätteten Satzzeichen.** Aus »e.V.«
    # macht die Texterkennung in kleiner Schrift »e.V,.«; geschnitten
    # wird aber im Original, und das geht, weil das Glätten die Länge
    # nicht ändert — ein Komma wird zu einem Punkt, nicht zu nichts.
    geglaettet = re.sub(r"[,;]", ".", name)
    for form in RECHTSFORMEN:
        for text in (name, geglaettet):
            treffer = re.search(r"(?<![\w.])%s(?![\w])" % re.escape(form),
                                text)
            if treffer is None and text is geglaettet and "." in form:
                treffer = re.search(r"(?<![\w.])%s" % re.escape(form), text)
            if treffer and treffer.start():
                name = name[:treffer.start()].strip(" ,-–·|")
                break
        else:
            continue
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


def absenderzeile_name(zeile):
    """Den Namen aus der kleingedruckten Absenderzeile ziehen.

    Nach DIN 5008 steht über dem Anschriftenfeld eine Zeile mit Name,
    Straße und Ort des Absenders — klein, einzeilig, für den
    Fensterumschlag. **Das verlässlichste Feld im ganzen Brief**: Es
    ist für Maschinen gesetzt, nicht fürs Auge.

    **Und es braucht kein Trennzeichen.** Genau daran ist die erste
    Fassung an echter Post gescheitert: Gesucht wurde nach »·«, aber
    die Briefe trugen

        Musterkammer Bayern 81920 Musterstadt
        Landesmusteramt Musterstadt » 10700 Musterstadt (Postanschrift)

    — einmal gar kein Trenner, einmal ein »·«, das die Texterkennung
    als »»« gelesen hat. Das tragfähige Merkmal ist nicht das Zeichen,
    sondern der Bau: **ein Name, danach eine Postleitzahl mit Ort, in
    einer Zeile.**

    Gibt den Namen zurück oder `None`.
    """
    treffer = PLZ_ORT.search(zeile)
    if treffer is None:
        return None
    if ANREDE.match(zeile):
        # »Herrn Max Beispiel 12345 Musterstadt« — das Empfängerfeld,
        # in eine Zeile gelesen.
        return None

    davor = zeile[:treffer.start()]
    if ":" in davor:
        # **Eine Feldangabe, keine Absenderzeile.** An echter Post
        # gefunden: »Hausanschrift: Musterstraße 31, 81920 Musterstadt«
        # und »Mietsache: Musterweg 6, 54321 Musterdorf«.
        # Was vor dem Doppelpunkt steht, ist die Bezeichnung des
        # Feldes; was dahinter steht, eine Adresse ohne Namen.
        return None
    # Trenner, Straße und Satzzeichen abschneiden: Was bleibt, ist der
    # Name.
    davor = TRENNER.split(davor)[0]
    davor = STRASSE.split(davor)[0]
    davor = re.sub(r"\b(?:postfach|post\s?fach)\b.*$", "", davor,
                   flags=re.IGNORECASE)
    name = davor.strip(" ,.;:-–·•|»<>")
    if len(name) < 3 or not re.search(r"\b[A-ZÄÖÜ][a-zäöüß]", name):
        return None
    return name


def empfaengerfeld(alle):
    """Von wo bis wo auf dem Blatt der Empfänger steht.

    Gibt ein Paar aus oberer und unterer Grenze zurück, als Anteil der
    Seitenhöhe — oder `None`, wenn sich die Lage nicht bestimmen lässt.

    **Gerechnet wird von der Absenderzeile aus**, nicht von festen
    Prozentwerten: Sie ist die Zeile für den Fensterumschlag, und das
    Anschriftenfeld liegt direkt darunter. An echter Post lagen die
    beiden einmal nur vier Prozentpunkte auseinander — eine feste
    Grenze hätte das eine für das andere genommen.

    Fehlt die Absenderzeile, gilt die gemessene Zone. Sie ist
    schlechter, aber besser als nichts.
    """
    for zeile in alle[:KOPFZEILEN]:
        if not getattr(zeile, "vermessen", False):
            continue
        if (zeile.links <= ABSENDERZEILE_LINKS
                and zeile.oben <= ABSENDERZEILE_OBEN
                and zeile.hoehe is not None
                and zeile.hoehe <= KLEINGEDRUCKT
                and absenderzeile_name(zeile.text)):
            unten = zeile.oben + EMPFAENGERFELD_HOEHE
            return (zeile.oben + zeile.hoehe, unten)

    if any(getattr(z, "vermessen", False) for z in alle[:KOPFZEILEN]):
        return (EMPFAENGERFELD_OBEN, EMPFAENGERFELD_UNTEN)
    return None


def _steht_im_empfaengerfeld(lage, feld):
    """Steht diese Zeile im Anschriftenfeld?

    Dann nennt sie den Empfänger — **ganz gleich wie er heißt**. Das
    ist die Auskunft, die eine Liste eigener Anschriften nie geben
    kann: Wer die Post seiner Eltern mitverwaltet, bekommt Briefe an
    einen Namen, der in keiner Liste steht.
    """
    if feld is None or lage is None or not lage.vermessen:
        return False
    oben, unten = feld
    return (lage.links <= EMPFAENGERFELD_RECHTS
            and oben <= lage.oben <= unten)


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


def _absender_bewerten(zeile, nummer, eigene, lage=None, feld=None):
    """Wie sehr diese Zeile nach dem Absender aussieht.

    `lage` ist die vermessene Zeile, falls Koordinaten vorlagen. Die
    Absenderzeile nach DIN 5008 ist daran **sicher** zu erkennen: oben
    links und kleiner gesetzt als alles andere auf dem Blatt. Ohne
    Koordinaten muss das aus Postleitzahl und Trennzeichen erraten
    werden.
    """
    punkte = 0
    gruende = []

    if _steht_im_empfaengerfeld(lage, feld):
        # **Aus dem Rennen, und ohne dass jemand etwas eintragen
        # musste.** Wer im Anschriftenfeld steht, ist der Empfänger —
        # ganz gleich wie er heißt. Das trägt auch für Post, die man
        # für andere verwaltet.
        return None, ("Anschriftenfeld",)

    if _ist_eigene_anschrift(zeile, eigene):
        # Dasselbe über den Namen — für den Fall, dass keine
        # Koordinaten vorliegen. Dann ist das Anschriftenfeld nicht zu
        # bestimmen, und die eingetragene Anschrift ist alles, was
        # bleibt.
        return None, ("eigene Anschrift",)

    if _ist_fliesstext(zeile):
        # Ebenfalls aus dem Rennen, aus demselben Grund: Ein Satz ist
        # kein Name, auch wenn eine Rechtsform darin vorkommt.
        return None, ("Fließtext",)

    form = _rechtsform(zeile)
    if form:
        punkte += 6
        gruende.append("Rechtsform »%s«" % form)

    behoerde = _behoerde(zeile)
    if behoerde:
        punkte += 6
        gruende.append("»%s«" % behoerde)
    else:
        branche = _branche(zeile)
        if branche:
            punkte += 3
            gruende.append("Branche »%s«" % branche)

    # Die Absenderzeile nach DIN 5008: Name, Straße und Ort in einer
    # Zeile. Sie steht klein über dem Anschriftenfeld und ist das
    # zuverlässigste Feld im Brief — **ohne dass ein Trennzeichen
    # nötig wäre**; genau daran ist die erste Fassung an echter Post
    # gescheitert.
    absenderzeile = absenderzeile_name(zeile) is not None
    if absenderzeile:
        punkte += 5
        gruende.append("Absenderzeile")

    # **Die gemessene Lage bestätigt, sie erzeugt nicht.** Oben links
    # und kleiner gesetzt als der Fließtext: Das ist die Zeile für den
    # Fensterumschlag.
    #
    # Nur zusammen mit dem Textbefund, und das ist der ganze Punkt:
    # **Das Anschriftenfeld liegt direkt darunter** und ist genauso
    # klein gesetzt. An der Mobilfunkrechnung gesehen — die Zeilen der
    # Empfängeradresse bekamen die Lage-Punkte und lagen damit genau
    # auf der Schwelle. Bei einem Brief ohne erkennbaren Absender wäre
    # der Empfänger genommen worden, also die eigene Anschrift: die
    # teuerste Verwechslung, die hier möglich ist.
    #
    # Die DIN-5008-Absenderzeile trägt immer Postleitzahl *und* Namen
    # — sie ist die Rücksendeadresse. »12345 Musterstadt« allein hat
    # keinen Namen davor und ist damit kein Kandidat.
    vermessen = lage is not None and lage.vermessen
    if vermessen:
        if (absenderzeile
                and lage.links <= ABSENDERZEILE_LINKS
                and lage.oben <= ABSENDERZEILE_OBEN
                and lage.hoehe is not None
                and lage.hoehe <= KLEINGEDRUCKT):
            punkte += 5
            gruende.append("kleingedruckt oben links")

    # **Entweder die Lage oder der Zeilenindex, nie beides** — beide
    # messen »steht oben«, und doppelt gezählt bekäme eine Zeile
    # zweimal Punkte für eine Eigenschaft.
    if vermessen:
        if lage.links > BRIEFKOPF_LINKS and lage.oben <= DATUM_OBEN:
            # Rechts oben steht der Infoblock: Datum, Seite,
            # Kundennummer. Dort steht nie der Absender.
            punkte -= 3
            gruende.append("aber Infoblock rechts")
        elif lage.oben <= 0.12:
            punkte += 3
            gruende.append("Briefkopf")
        elif lage.oben <= ABSENDERZEILE_OBEN:
            punkte += 1
            gruende.append("oben")
        elif lage.oben > 0.4:
            # Kein Absender steht in der unteren Hälfte. Dort stehen
            # Grußformel, Fußzeile und Bankverbindung.
            punkte -= 4
            gruende.append("aber untere Hälfte")
    elif nummer <= 2:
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


def _domainstamm(alle):
    """Der Name aus einer Webadresse im Briefkopf, klein geschrieben."""
    for zeile in alle[:KOPFZEILEN]:
        treffer = DOMAIN.search(zeile.text)
        if treffer:
            return treffer.group(1).replace("-", " ").casefold()
    return None


def _vergleichbar(text):
    return re.sub(r"[^a-z0-9äöüß]", "", (text or "").casefold())


def _durch_die_webadresse_belegt(kandidaten, stamm, bester):
    """Ein Kandidat, den die Webadresse bestätigt und der höher steht.

    **Der Logoschriftzug verunglückt, die Webadresse nicht.** Ein
    Briefkopf ist typografisch gesetzt; die Texterkennung zerlegt ihn
    in einzelne Zeilen und verliest einzelne Zeichen. An einem Versicherungsbrief:
    »Musterka« / »Mus%« / »Allgemeine Versicherung AG« — drei Zeilen aus
    einem Namen, eine davon Müll. Nach Punkten gewann »Allgemeine
    Versicherung«, und unter dem Namen sucht niemand seine Post.

    Die Adresse `www.musterka.de` dagegen ist ASCII, klein und
    fehlerfrei gelesen. Sie **belegt**, welches Wort im Kopf der Name
    ist.

    Zwei Bedingungen, und die zweite ist an echter Post dazugekommen:

    *Der Beleg muss weiter oben stehen* als der Punktsieger. Der
    Firmenname steht im Logo, und das steht oben; eine
    Zahlungsadresse mitten im Text soll den Briefkopf nicht
    überstimmen.

    *Der Punktsieger darf den Namen nicht schon enthalten.* Sonst
    verdrängt der Beleg den **besseren** Kandidaten: Bei einem
    Schreiben der Bayerischen Versorgungskammer gewann nach Punkten
    die Absenderzeile »Musterkammer Bayern« (14) — und der
    Beleg schob das kürzere »Versorgungskammer« (9) aus Zeile 1
    davor. Wo der Punktsieger die Webadresse schon trägt, ist nichts
    zu belegen.
    """
    if not stamm or bester is None:
        return None
    gesucht = _vergleichbar(stamm)
    if len(gesucht) < 4:
        return None
    if gesucht in _vergleichbar(bester.wert):
        return None
    for kandidat in kandidaten:
        if kandidat.zeile >= bester.zeile:
            continue
        if gesucht in _vergleichbar(kandidat.wert):
            return kandidat
    return None


def finde_absender(text, eigene_anschrift=()):
    """Den Absender und alle Kandidaten, die erwogen wurden.

    `eigene_anschrift` sind Zeilen, die der Anwender als seine eigenen
    benannt hat — Name, Straße, Ort. Zeilen, die davon etwas enthalten,
    kommen nicht in Betracht.
    """
    alle = zeilen(text)
    kandidaten = []

    feld = empfaengerfeld(alle)
    for nummer, lage in enumerate(alle[:KOPFZEILEN]):
        zeile = lage.text
        punkte, gruende = _absender_bewerten(
            zeile, nummer, eigene_anschrift, lage=lage, feld=feld)
        if punkte is None:
            continue
        # **Bei der Absenderzeile steht der Name vor der
        # Postleitzahl**, nicht in der ganzen Zeile. »Bayerische
        # Musterkammer Bayern 81920 Musterstadt« soll zu »Musterkammer
        # Versorgungskammer« werden, nicht zur ganzen Zeile.
        name = absenderzeile_name(zeile) or _kuerzen(zeile)
        name = _kuerzen(name)
        if len(name) < 3:
            continue
        kandidaten.append(Kandidat(name, punkte, nummer, gruende))

    kandidaten.sort(key=lambda k: (-k.punkte, k.zeile))
    bester = kandidaten[0] if kandidaten else None
    stamm = _domainstamm(alle)

    if bester is not None and bester.punkte >= SCHWELLE_ABSENDER:
        belegt = _durch_die_webadresse_belegt(kandidaten, stamm, bester)
        if belegt is not None:
            belegt = Kandidat(belegt.wert, belegt.punkte, belegt.zeile,
                              belegt.gruende + ("durch die Webadresse "
                                                "belegt",))
            uebrige = tuple(k for k in kandidaten if k.zeile != belegt.zeile)
            return belegt.wert, (belegt,) + uebrige
        return bester.wert, tuple(kandidaten)

    # **Der Notnagel.** Manche Briefköpfe sind reine Grafik: Die
    # Texterkennung liest das Logo nicht, die Webadresse schon. Dann
    # ist sie die einzige Spur, die es gibt.
    if stamm:
        notnagel = Kandidat(stamm.title(), SCHWELLE_ABSENDER,
                            len(alle), ("aus der Webadresse",))
        return notnagel.wert, tuple(kandidaten) + (notnagel,)
    return "", tuple(kandidaten)


def lies(text, eigene_anschrift=(), heute=None):
    """Absender und Datum aus einem Brief — das Ganze auf einmal.

    `text` ist entweder der erkannte Text oder eine Liste vermessener
    Zeilen aus `scansuite.seitenlage`. **Mit Lage ist es deutlich
    besser**: Ein deutscher Geschäftsbrief ist genormt, und wo das
    Datum steht, sagt mehr als jedes Wort darin. Ohne Lage greifen nur
    die Regeln, die sich aus der Zeilenfolge lesen lassen.
    """
    absender, absenderliste = finde_absender(text, eigene_anschrift)
    datum, genau, datumsliste = finde_datum(text, heute)
    return Brief(absender=absender, datum=datum, datum_genau=genau,
                 absender_kandidaten=absenderliste,
                 datum_kandidaten=datumsliste)
