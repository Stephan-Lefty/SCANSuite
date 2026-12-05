"""Tasten als SANE-Sensoroptionen lesen — der Weg für `genesys`.

**SANE hat für Tasten doch einen Standard.** Eine frühere Notiz in
diesem Projekt behauptete das Gegenteil; sie war falsch. Es gibt die
Fähigkeitsfahne `SANE_CAP_HARD_SELECT` für Optionen, die der Anwender
**am Gerät** auslöst statt in Software. Was fehlt, ist nur eine
Vorschrift für die **Namen**.

Deshalb sucht dieses Modul über die **Fahne**, nicht über eine
Namensliste. Das deckt `genesys`, `plustek`, `canon_dr` und alles
Künftige ab, ohne gepflegt zu werden — und genau daran ist die erste
Fassung von SCANSuite gescheitert: Sie kannte einen Weg, den sie an
einem Gerät gemessen hatte.

**Warum dieser Weg gebraucht wird.** Am 05.12.2026 in allen
installierten Treibern nachgesehen (`forschung/treiberwege.md`):
`genesys` hat **keine** Warteoption, bietet aber eine Optionsgruppe
»Scanner sensors and buttons« mit Scan, Copy, Email, File, OCR, Extra,
Power und »PDF function button 1–4«. Für die CanoScan LiDE 110 und die
LiDE 35 ist das der einzige Weg zu den Tasten.

**Am 05.12.2026 an echter Hardware belegt.** Ein Anwender aus dem
Forum hat seine CanoScan LiDE 35 (Treiber `genesys`, LMDE) 60 Sekunden
lang gemessen: **25 Tastendrücke, alle vier Tasten einzeln
unterschieden**, keine Dublette und kein Dauerfeuer.

      2.4s  copy      3.4s  scan      4.0s  file      4.9s  email
      5.5s  email     6.1s  email     7.9s  file      8.5s  scan
      …
      copy 8x · email 6x · file 5x · scan 6x

Zwei Dinge sind damit mitbelegt: Der Treiber setzt den Tastenstand
beim Auslesen zurück — sonst hätte eine gehaltene Taste Dauerfeuer
erzeugt. Und der Abfragetakt von 0,3 s reicht: Zwei Drücke im Abstand
von 0,6 s (5,5 s und 6,1 s) wurden beide erkannt.

Dass die Optionen im Treiber stehen, wäre allein **kein Beweis**
gewesen: Bei `pixma` stehen `button-1` und `button-2` drin und melden
konstant Null. Entstanden ist dieses Modul an genau so einem Gerät,
das die Fahne nicht trägt — gemessen hat es ein Fremder mit anderer
Hardware.

**Der Preis dieses Wegs:** Das Gerät bleibt offen, solange gelauscht
wird. Ein anderes Scanprogramm kommt in dieser Zeit nicht daran. Beim
Lauschen am USB-Interrupt gibt SCANSuite zwischendurch frei; hier geht
das nicht, weil wiederholtes `sane_open` den Speicher auffrisst — das
war die Ursache des alten OOM.
"""

import logging

from .scannen import sane

logger = logging.getLogger(__name__)

#: Optionen, die die Fahne tragen können, aber **keine Tasten** sind.
#:
#: `page-loaded` ist der Papiersensor im Einzug: Er meldet, dass ein
#: Blatt liegt, nicht dass jemand gedrückt hat. Wer ihn als Taste
#: anbietet, löst bei jedem eingelegten Blatt einen Scan aus.
#:
#: `need-calibration` meldet, dass der Treiber kalibrieren möchte.
KEINE_TASTEN = frozenset({
    "page-loaded",
    "need-calibration",
    "cover-open",
})

#: Nur diese Typen können einen Tastenstand tragen.
#:
#: Ein `TYP_KNOPF` ist das Gegenteil von dem, was hier gesucht wird:
#: Den drückt die Software, nicht der Mensch.
TASTENTYPEN = (sane.TYP_BOOL, sane.TYP_INT)


def ist_taste(option):
    """Trägt diese Option einen Tastenstand?

    Drei Bedingungen, alle nötig:

    *Die Fahne `CAP_HARD_SELECT`* — der Anwender löst sie am Gerät
    aus. Das ist der eigentliche Nachweis.

    *Lesbar über `CAP_SOFT_DETECT`* — ohne sie dürfte SCANSuite den
    Wert nicht abfragen, und eine Taste, deren Stand unlesbar ist,
    nützt nichts.

    *Ein Typ, der einen Stand tragen kann* — und nicht auf der
    Ausschlussliste.

    **Und nicht inaktiv.** Ein Treiber darf eine Option je nach
    Quelle oder Betriebsmodus abschalten; eine inaktive ist dasselbe
    wie keine. Das stand zuerst nur im Diagnoseskript und fehlte
    hier — gefunden am 05.12.2026 von dem Test, der beide Fassungen
    über alle 64 Fahnenkombinationen vergleicht. Von Hand wäre
    `cap=38` niemandem eingefallen.
    """
    if not option.name or option.name in KEINE_TASTEN:
        return False
    if option.typ not in TASTENTYPEN:
        return False
    if option.faehigkeiten & sane.CAP_INACTIVE:
        return False
    if not option.faehigkeiten & sane.CAP_HARD_SELECT:
        return False
    return bool(option.faehigkeiten & sane.CAP_SOFT_DETECT)


def tasten(geraet):
    """Welche Tasten dieses Gerät über SANE hergibt, nach Namen.

    Leer, wenn der Treiber diesen Weg nicht anbietet — das ist der
    Normalfall und kein Fehler. `pixma` etwa trägt die Fahne nicht.
    """
    try:
        vorhanden = geraet.optionen()
    except Exception:
        logger.info("Optionen nicht lesbar", exc_info=True)
        return {}

    gefunden = {n: o for n, o in vorhanden.items() if ist_taste(o)}
    if gefunden:
        logger.info("Tasten über SANE gefunden: %s",
                    ", ".join(sorted(gefunden)))
    return gefunden


def kann_sensoren(geraet):
    """Kurz: Gibt dieses Gerät seine Tasten über SANE her?"""
    return bool(tasten(geraet))


def stand(geraet, namen=None):
    """Den Stand aller Tasten lesen, nach Namen.

    Eine Taste, die sich nicht lesen lässt, **fehlt im Ergebnis**
    statt den Aufruf mitzureißen: Bei zehn Sensoren wäre es
    unverhältnismäßig, wegen eines widerspenstigen auf alle zu
    verzichten.
    """
    if namen is None:
        namen = tasten(geraet)
    werte = {}
    for name in namen:
        try:
            werte[name] = geraet.lies(name)
        except Exception:
            logger.debug("Taste %r nicht lesbar", name, exc_info=True)
    return werte


def gedrueckt(vorher, nachher):
    """Welche Tasten zwischen zwei Ständen gedrückt wurden.

    **Nicht »Wert ist wahr«, sondern »Wert hat sich geändert«.**
    Zwei Gründe:

    *Manche Treiber zählen.* Statt einer Fahne liefern sie, wie oft
    gedrückt wurde. Ein Zähler, der von 3 auf 4 springt, ist ein
    Tastendruck — eine Prüfung auf »ist wahr« hätte bei 3 schon
    dauernd ausgelöst.

    *Ein gehaltener Zustand löst sonst endlos aus.* Wer die Taste
    gedrückt hält oder dessen Treiber den Stand bis zum nächsten
    Auslesen behält, bekäme bei jeder Abfrage einen Scan.

    Der Weg von einem Wert **zurück auf Null** gilt nicht als Druck —
    das ist das Loslassen.
    """
    los = []
    for name, neu in nachher.items():
        if name not in vorher:
            # Beim ersten Durchgang ist jeder Wert neu. Ihn als Druck
            # zu zählen hieße: Wer SCANSuite startet, während eine
            # Taste klemmt, bekommt sofort einen Scan.
            continue
        if neu != vorher[name] and neu:
            los.append(name)
    return los


def als_tasten(geraet):
    """Die Sensortasten eines Geräts als `profile.Taste`-Objekte.

    **Damit die Oberfläche nicht zweigleisig werden muss.** Zuordnung,
    Einstellungen, Hilfe und Anzeige arbeiten mit `Taste`; wären
    Sensortasten etwas anderes, müsste jede dieser Stellen zwei Fälle
    kennen. So kennt nur `Taste.code` zwei Fälle — eine Zahl vom
    USB-Endpunkt oder einen Optionsnamen vom Treiber.

    Die Reihenfolge ist **festgelegt und nicht die des Treibers**:
    Sonst hinge die Nummerierung in der Oberfläche davon ab, wie SANE
    seine Optionen aufzählt, und eine neue Treiberfassung könnte sie
    stillschweigend vertauschen.
    """
    from .tasten.profile import Taste

    gefunden = tasten(geraet)
    return tuple(
        Taste(code=name, name=beschriftung(gefunden[name]))
        for name in sorted(gefunden, key=_reihenfolge))


#: In welcher Reihenfolge Sensortasten gezeigt werden.
#:
#: Angelehnt daran, wie die Tasten an einer CanoScan sitzen — und
#: nicht an der Aufzählreihenfolge des Treibers, die sich mit einer
#: neuen Fassung ändern kann. Was hier nicht steht, kommt dahinter,
#: alphabetisch.
TASTENFOLGE = ("scan", "copy", "email", "file", "ocr", "pdf", "extra",
               "power")


def _reihenfolge(name):
    try:
        return (0, TASTENFOLGE.index(name))
    except ValueError:
        return (1, name)


def beschriftung(option):
    """Wie diese Taste in der Oberfläche heißen soll.

    Der Titel aus dem Treiber, wenn es einen gibt — `genesys` liefert
    »Scan button«, »Copy button«, »PDF function button 1«. Das ist für
    den Anwender brauchbarer als der Optionsname, und es ist
    übersetzt, wo das Backend übersetzt ist.
    """
    return option.titel or option.name
