"""Was bei einem Tastendruck tatsächlich geschieht.

Die Werkstatt kennt den Scanner nicht. Sie bekommt beim Bauen eine
Funktion gereicht, die eine Seite liefert — im Betrieb ist das der
echte Scan, im Test ein fertiges Bild. Dadurch lässt sich der ganze
Ablauf prüfen, auch die Fälle, die am eigenen Gerät mühsam
herbeizuführen sind: ein Abschluss ohne gesammelte Seiten, ein
Zielordner ohne Schreibrecht, ein fehlender Drucker.

Die PDF-Sammlung liegt im Arbeitsspeicher und ist Absicht: Die
PDF-Taste hängt an, der Abschluss schreibt. Wer SCANSuite zwischendurch
beendet, verliert die gesammelten Seiten — darauf weist die Oberfläche
hin, statt dass ein halbes Dokument auf der Platte zurückbleibt.
"""

import logging
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import aktionen as aktionen_modul
from . import namen
from .texterkennung import finde
from .scannen.bild import speichere_pdf

logger = logging.getLogger(__name__)

#: Wie lange auf ein Fremdprogramm gewartet wird. Thunderbird kehrt
#: sofort zurück, lp ebenfalls; mehr als eine Minute heißt, dass etwas
#: klemmt.
WARTEZEIT_S = 60


def _freigeben(bilder):
    """Gescannte Bilder schließen.

    **Pillow gibt den Puffer erst beim Schließen frei.** Ein
    A4-Scan bei 300 dpi belegt rund 27 MB; ohne das wuchs SCANSuite
    am 01.12.2026 von 25 auf 239 MB über fünf zweiseitige Durchgänge.
    Wer einen Stapel Papier scannt, treibt das ins Unermessliche.

    Ein Fehler beim Schließen bricht nichts ab: Die Datei ist zu dem
    Zeitpunkt längst geschrieben.
    """
    for bild in bilder:
        try:
            bild.close()
        except Exception:          # pragma: no cover
            logger.debug("Bild ließ sich nicht schließen", exc_info=True)


def _seiten(anzahl):
    """»1 Seite«, nicht »1 Seiten«.

    Eine Kleinigkeit, die man in jeder Meldung einzeln falsch macht,
    wenn sie nicht an einer Stelle steht.
    """
    return "1 Seite" if anzahl == 1 else "%d Seiten" % anzahl


def _textvermerk(erkannt):
    """Was zur Texterkennung in der Meldung steht.

    `None` heißt »war nicht verlangt« — dann schweigt die Meldung.
    Gescheitert wird dagegen gesagt: Ein PDF ohne Textebene sieht
    genauso aus wie eines mit, und wer es nicht erfährt, sucht Monate
    später vergeblich darin.
    """
    if erkannt is None:
        return ""
    if erkannt:
        return " (durchsuchbar)"
    return " — ABER die Texterkennung ist gescheitert, siehe Protokoll"


class AktionGescheitert(Exception):
    """Die Aktion ließ sich nicht ausführen.

    Trägt einen Satz, den man einem Menschen zeigen kann — kein
    Traceback und kein Rückgabewert.
    """


class Ergebnis:
    """Was eine Aktion bewirkt hat, in einem Satz."""

    def __init__(self, text, datei=None):
        self.text = text
        self.datei = datei

    def __str__(self):
        return self.text


class Werkstatt:
    """Führt die Aktionen hinter den Tasten aus."""

    def __init__(self, einstellungen, scanne, drucke=None, maile=None,
                 texterkennung=None):
        self.einstellungen = einstellungen
        self._scanne = scanne
        self._drucke = drucke or _an_drucker
        self._maile = maile or _an_thunderbird
        self._texterkennung = texterkennung or _texterkennung
        self.sammlung = []
        """Die noch nicht abgeschlossenen PDF-Seiten."""

    # ------------------------------------------------------------ Hilfen

    def _zielordner(self):
        ordner = self.einstellungen.ziel_pfad
        try:
            ordner.mkdir(parents=True, exist_ok=True)
        except OSError as fehler:
            raise AktionGescheitert(
                "Der Zielordner %s lässt sich nicht anlegen: %s"
                % (ordner, fehler)) from fehler
        return ordner

    def _dateiname(self, endung, zeitpunkt=None):
        """Ein freier Dateiname nach dem eingestellten Muster.

        Zwei Scans in derselben Sekunde sind selten, aber möglich — und
        eine überschriebene Vorlage ist nicht wiederherstellbar. Deshalb
        wird hochgezählt statt überschrieben.
        """
        ordner = self._zielordner()
        name = namen.stamm(
            self.einstellungen.namensschema,
            self.einstellungen.eigener_name,
            zeitpunkt=zeitpunkt,
            ordner=ordner,
            endung=endung)

        ziel = ordner / ("%s%s" % (name, endung))
        n = 2
        while ziel.exists():
            ziel = ordner / ("%s-%d%s" % (name, n, endung))
            n += 1
        return ziel

    def _seite_holen(self):
        bild = self._scanne()
        if bild is None:
            raise AktionGescheitert("Der Scanner hat kein Bild geliefert.")
        return bild

    def _pdf_schreiben(self, bilder, ziel):
        """Das PDF schreiben und, falls gewünscht, Text erkennen.

        Gibt zurück, ob die Texterkennung gelaufen ist — **oder None**,
        wenn sie gar nicht verlangt war.

        **Das Ergebnis wird nicht weggeworfen.** Am 01.12.2026 wurde
        es das, und die Folge war ein PDF ohne Textebene, das wie ein
        Erfolg aussah: »2 Seiten gespeichert«. Der Anwender hätte es
        erst gemerkt, wenn er Monate später vergeblich darin sucht.
        """
        speichere_pdf(bilder, ziel,
                      aufloesung=self.einstellungen.scan.aufloesung)
        if not self.einstellungen.texterkennung:
            return None
        return bool(self._texterkennung(
            ziel, self.einstellungen.texterkennung_sprache))

    # ----------------------------------------------------------- Aktionen

    def scan_datei(self):
        bild = self._seite_holen()
        ziel = self._dateiname(".png")
        try:
            bild.save(ziel)
        finally:
            bild.close()
        return Ergebnis("Gescannt nach %s" % ziel.name, ziel)

    def pdf_anhaengen(self):
        self.sammlung.append(self._seite_holen())
        return Ergebnis(
            "%s gesammelt. Mit der Abschlusstaste wird daraus ein PDF."
            % _seiten(len(self.sammlung)))

    def pdf_abschliessen(self):
        if not self.sammlung:
            # Kein Fehler, sondern eine Auskunft: Wer versehentlich
            # drückt, soll keine Fehlermeldung bekommen.
            return Ergebnis("Keine gesammelten Seiten — nichts zu tun.")
        ziel = self._dateiname(".pdf")
        seiten, self.sammlung = self.sammlung, []
        try:
            erkannt = self._pdf_schreiben(seiten, ziel)
        except Exception:
            # Die Seiten zurücklegen, sonst sind sie verloren und der
            # Anwender hat die Vorlagen schon weggeräumt.
            self.sammlung = seiten
            raise
        anzahl = len(seiten)
        # **Erst jetzt freigeben.** Vorher wären sie bei einem Fehler
        # verloren; hinterher hält sie nichts mehr, und Pillow gibt
        # den Puffer nur beim Schließen zurück.
        _freigeben(seiten)
        return Ergebnis("%s gespeichert als %s%s"
                        % (_seiten(anzahl), ziel.name,
                           _textvermerk(erkannt)), ziel)

    def kopie_drucken(self):
        bild = self._seite_holen()
        try:
            with tempfile.TemporaryDirectory(prefix="scansuite-") as ordner:
                zwischen = Path(ordner) / "kopie.pdf"
                speichere_pdf([bild], zwischen,
                              aufloesung=self.einstellungen.scan.aufloesung)
                self._drucke(zwischen, self.einstellungen.drucker)
        finally:
            bild.close()
        return Ergebnis("Kopie an den Drucker geschickt.")

    def an_thunderbird(self):
        bild = self._seite_holen()
        ziel = self._dateiname(".pdf")
        try:
            erkannt = self._pdf_schreiben([bild], ziel)
        finally:
            bild.close()
        self._maile(ziel)
        return Ergebnis("Nachricht mit %s im Anhang geöffnet.%s"
                        % (ziel.name, _textvermerk(erkannt)), ziel)

    def nichts(self):
        return Ergebnis("Keine Aktion zugeordnet.")

    # ------------------------------------------------------------- Zugang

    def fuehre_aus(self, kennung):
        """Die Aktion zu einer Kennung ausführen."""
        aktion = aktionen_modul.aktion_fuer(kennung)
        verfahren = getattr(self, aktion.kennung, None)
        if verfahren is None:
            raise AktionGescheitert(
                "Für %r gibt es keinen Ablauf." % aktion.kennung)
        for programm in aktion.braucht:
            if finde(programm) is None:
                raise AktionGescheitert(
                    "»%s« braucht das Programm %s, und das ist nicht "
                    "installiert." % (aktion.name, programm))
        return verfahren()


# ------------------------------------------------------- Fremdprogramme


def _an_drucker(pfad, drucker=""):
    programm = finde("lp")
    if programm is None:
        raise AktionGescheitert(
            "Das Programm »lp« ist nicht installiert. Es gehört zu CUPS.")
    befehl = [programm]
    if drucker:
        befehl += ["-d", drucker]
    befehl.append(str(pfad))
    try:
        fertig = subprocess.run(befehl, capture_output=True,
                                timeout=WARTEZEIT_S, check=False)
    except (OSError, subprocess.SubprocessError) as fehler:
        raise AktionGescheitert(
            "Der Druckauftrag ließ sich nicht abschicken: %s"
            % fehler) from fehler
    if fertig.returncode != 0:
        raise AktionGescheitert(
            "Der Drucker hat abgelehnt: %s"
            % fertig.stderr.decode(errors="replace").strip())


def _an_thunderbird(pfad):
    # Thunderbird erwartet eine Datei-URL; ein blanker Pfad mit
    # Leerzeichen zerlegt die Argumentliste.
    adresse = Path(pfad).absolute().as_uri()
    try:
        programm = finde("thunderbird")
        if programm is None:
            raise AktionGescheitert("Thunderbird ist nicht installiert.")
        subprocess.Popen(
            [programm, "-compose", "attachment=%s" % adresse],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as fehler:
        raise AktionGescheitert(
            "Thunderbird ließ sich nicht starten: %s" % fehler) from fehler


def _texterkennung(pfad, sprache="deu"):
    """Den erkannten Text als unsichtbare Ebene ins PDF legen.

    Scheitert das, bleibt das PDF erhalten — nur eben ohne Textebene.
    Ein gescanntes Dokument zu verlieren, weil die Texterkennung
    gestolpert ist, wäre der schlechtere Tausch.
    """
    # **Nicht shutil.which.** ocrmypdf liegt auf Arch in der eigenen
    # venv und nicht im Suchpfad des Dienstes. Am 01.12.2026 genau
    # deshalb stillschweigend übersprungen: Die Suche war erweitert
    # worden, der Aufruf nicht nachgezogen.
    programm = finde("ocrmypdf")
    if programm is None:
        logger.warning("ocrmypdf nicht gefunden, Texterkennung "
                       "übersprungen")
        return False

    try:
        fertig = subprocess.run(
            [programm, "--language", sprache, "--skip-text",
             str(pfad), str(pfad)],
            capture_output=True, timeout=600, check=False)
    except (OSError, subprocess.SubprocessError) as fehler:
        logger.warning("Texterkennung übersprungen: %s", fehler)
        return False
    if fertig.returncode != 0:
        logger.warning("Texterkennung gescheitert: %s",
                       fertig.stderr.decode(errors="replace").strip())
        return False
    return True
