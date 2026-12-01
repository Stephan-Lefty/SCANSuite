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
from .scannen.bild import speichere_pdf

logger = logging.getLogger(__name__)

#: Wie lange auf ein Fremdprogramm gewartet wird. Thunderbird kehrt
#: sofort zurück, lp ebenfalls; mehr als eine Minute heißt, dass etwas
#: klemmt.
WARTEZEIT_S = 60


def _seiten(anzahl):
    """»1 Seite«, nicht »1 Seiten«.

    Eine Kleinigkeit, die man in jeder Meldung einzeln falsch macht,
    wenn sie nicht an einer Stelle steht.
    """
    return "1 Seite" if anzahl == 1 else "%d Seiten" % anzahl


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
        speichere_pdf(bilder, ziel,
                      aufloesung=self.einstellungen.scan.aufloesung)
        if self.einstellungen.texterkennung:
            self._texterkennung(
                ziel, self.einstellungen.texterkennung_sprache)
        return ziel

    # ----------------------------------------------------------- Aktionen

    def scan_datei(self):
        bild = self._seite_holen()
        ziel = self._dateiname(".png")
        bild.save(ziel)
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
            self._pdf_schreiben(seiten, ziel)
        except Exception:
            # Die Seiten zurücklegen, sonst sind sie verloren und der
            # Anwender hat die Vorlagen schon weggeräumt.
            self.sammlung = seiten
            raise
        return Ergebnis("%s gespeichert als %s"
                        % (_seiten(len(seiten)), ziel.name), ziel)

    def kopie_drucken(self):
        bild = self._seite_holen()
        with tempfile.TemporaryDirectory(prefix="scansuite-") as ordner:
            zwischen = Path(ordner) / "kopie.pdf"
            speichere_pdf([bild], zwischen,
                          aufloesung=self.einstellungen.scan.aufloesung)
            self._drucke(zwischen, self.einstellungen.drucker)
        return Ergebnis("Kopie an den Drucker geschickt.")

    def an_thunderbird(self):
        bild = self._seite_holen()
        ziel = self._dateiname(".pdf")
        self._pdf_schreiben([bild], ziel)
        self._maile(ziel)
        return Ergebnis("Nachricht mit %s im Anhang geöffnet."
                        % ziel.name, ziel)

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
            if shutil.which(programm) is None:
                raise AktionGescheitert(
                    "»%s« braucht das Programm %s, und das ist nicht "
                    "installiert." % (aktion.name, programm))
        return verfahren()


# ------------------------------------------------------- Fremdprogramme


def _an_drucker(pfad, drucker=""):
    befehl = ["lp"]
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
        subprocess.Popen(
            ["thunderbird", "-compose", "attachment=%s" % adresse],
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
    try:
        fertig = subprocess.run(
            ["ocrmypdf", "--language", sprache, "--skip-text",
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
