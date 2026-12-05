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
from dataclasses import dataclass
from pathlib import Path

from . import aktionen as aktionen_modul
from . import briefkopf as briefkopf_modul
from . import cloud as cloud_modul
from . import namen
from . import seitenlage as seitenlage_modul
from .texterkennung import finde, text_aus_bild
from .scannen.bild import speichere_pdf

logger = logging.getLogger(__name__)

#: Wie lange auf ein Fremdprogramm gewartet wird. Thunderbird kehrt
#: sofort zurück, lp ebenfalls; mehr als eine Minute heißt, dass etwas
#: klemmt.
WARTEZEIT_S = 60

#: Die Antworten auf die Frage »wohin damit?«.
PER_MAIL = "mail"
IN_DIE_CLOUD = "cloud"
NUR_ABLEGEN = "ablegen"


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
                 texterkennung=None, lade_hoch=None, frage_senden=None):
        self.einstellungen = einstellungen
        self._scanne = scanne
        self._drucke = drucke or _an_drucker
        self._maile = maile or _an_mailprogramm
        self._texterkennung = texterkennung or _texterkennung
        self._lade_hoch = lade_hoch or cloud_modul.lade_hoch
        self._frage_senden = frage_senden
        """Wird gerufen, um »Mail oder Cloud?« zu klären.

        `None` heißt: Es gibt niemanden, der fragen könnte — SCANSuite
        läuft ohne Oberfläche. Dann wird abgelegt statt verschickt."""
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

        Gibt den Pfad zurück — **der kann ein anderer sein als der
        übergebene**, denn beim Schema »Aus dem Dokument« heißt die
        Datei hinterher nach Absender und Briefdatum — und dazu muss
        sie erst geschrieben und gelesen worden sein.

        Dazu, ob die Texterkennung gelaufen ist — **oder None**, wenn
        sie gar nicht verlangt war.

        **Das Ergebnis wird nicht weggeworfen.** Am 01.12.2026 wurde
        es das, und die Folge war ein PDF ohne Textebene, das wie ein
        Erfolg aussah: »2 Seiten gespeichert«. Der Anwender hätte es
        erst gemerkt, wenn er Monate später vergeblich darin sucht.
        """
        speichere_pdf(bilder, ziel,
                      aufloesung=self.einstellungen.scan.aufloesung)
        if not self.einstellungen.texterkennung:
            # Ohne Texterkennung gibt es keinen Text, aus dem ein Name
            # werden könnte — die Datei behält den, den sie hat.
            return ziel, None

        ergebnis = self._texterkennung(
            ziel, self.einstellungen.texterkennung_sprache)
        # **Mit getattr, nicht mit Punktzugriff.** Die Werkstatt nimmt
        # die Texterkennung von außen; wer eine eigene einsetzt — im
        # Test etwa —, darf weiter einen einfachen Wahrheitswert
        # liefern, ohne dass der Scan daran scheitert.
        text = getattr(ergebnis, "text", "")
        return (self._nach_dem_dokument_benennen(ziel, text),
                bool(ergebnis))

    def _nach_dem_dokument_benennen(self, ziel, text):
        """Die fertige Datei nach Absender und Briefdatum umbenennen.

        **Erst schreiben, dann benennen** — nicht umgekehrt. Der Name
        steht erst fest, wenn der Text erkannt ist, und bis dahin muss
        die Datei schon auf der Platte liegen. Scheitert hier etwas,
        behält sie den Namen aus dem üblichen Schema: Ein Scan darf an
        einem Dateinamen nicht verloren gehen.
        """
        if self.einstellungen.namensschema != namen.AUS_DEM_DOKUMENT:
            return ziel
        if not text:
            logger.info("Kein Text erkannt — %s behält seinen Namen",
                        ziel.name)
            return ziel

        # **Die Lage auf dem Blatt, wenn sie zu haben ist.** Ein
        # deutscher Geschäftsbrief ist genormt: Die Absenderzeile steht
        # klein über dem Anschriftenfeld, das Datum rechts im oberen
        # Drittel. Aus dem Text allein ist das nur zu erraten.
        #
        # Gelesen wird aus der Datei, die gerade geschrieben wurde —
        # ocrmypdf hat jedes erkannte Wort dorthin gelegt, wo es im
        # Bild stand. Der Sidecar-Text hat diese Koordinaten nicht.
        quelle = seitenlage_modul.aus_datei(
            ziel, self.einstellungen.texterkennung_sprache) or text

        brief = briefkopf_modul.lies(
            quelle, eigene_anschrift=self.einstellungen.eigene_anschrift)
        if not brief.taugt:
            logger.info(
                "Aus %s war kein Name zu lesen (Absender %r, Datum %s)",
                ziel.name, brief.absender, brief.datum)
            return ziel

        stamm = namen.aus_brief(brief.absender, brief.datum,
                                ordner=ziel.parent, endung=ziel.suffix,
                                genau=brief.datum_genau)
        if not stamm:
            return ziel
        neu = ziel.with_name("%s%s" % (stamm, ziel.suffix))
        try:
            ziel.rename(neu)
        except OSError as fehler:
            # Etwa ein Netzlaufwerk, das nicht umbenennen mag. Die
            # Datei ist da, nur anders benannt — kein Grund für einen
            # Fehler.
            logger.warning("%s ließ sich nicht in %s umbenennen: %s",
                           ziel.name, neu.name, fehler)
            return ziel
        logger.info("%s heißt jetzt %s (%s)", ziel.name, neu.name,
                    brief.absender)
        return neu

    # ----------------------------------------------------------- Aktionen

    def scan_datei(self):
        bild = self._seite_holen()
        ziel = self._dateiname(".png")
        try:
            bild.save(ziel)
        finally:
            bild.close()
        ziel = self._png_benennen(ziel)
        return Ergebnis("Gescannt nach %s" % ziel.name, ziel)

    def _png_benennen(self, ziel):
        """Ein PNG nach dem Dokument benennen.

        **Hier muss eigens gelesen werden.** Ein PNG hat keine
        Textebene, also läuft auch kein ocrmypdf, aus dem sich der Text
        mitnehmen ließe — tesseract wird direkt auf das Bild
        angesetzt. Das kostet die Sekunden, die eine Erkennung kostet,
        und nur dieses Schema verlangt es.
        """
        if self.einstellungen.namensschema != namen.AUS_DEM_DOKUMENT:
            return ziel
        text = text_aus_bild(ziel, self.einstellungen.texterkennung_sprache)
        return self._nach_dem_dokument_benennen(ziel, text)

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
            ziel, erkannt = self._pdf_schreiben(seiten, ziel)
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

    def _seite_als_pdf(self):
        """Eine Seite scannen und als PDF in den Zielordner legen.

        **Die Datei entsteht immer**, auch wenn das Verschicken danach
        scheitert. Ein Scan, der nur im Arbeitsspeicher lebte und mit
        einem Netzwerkfehler verschwindet, wäre der schlechtere Tausch:
        Das Blatt ist dann längst weggeräumt.
        """
        bild = self._seite_holen()
        ziel = self._dateiname(".pdf")
        try:
            ziel, erkannt = self._pdf_schreiben([bild], ziel)
        finally:
            bild.close()
        return ziel, erkannt

    def _in_die_cloud(self, datei):
        """Eine fertige Datei hochladen. Gibt zurück, wo sie liegt."""
        art = self.einstellungen.cloud_art
        if not art:
            raise cloud_modul.CloudFehler(
                "Es ist keine Cloud eingerichtet — das geht in den "
                "Einstellungen unter »Cloud«.")
        wo = self._lade_hoch(datei, art, self.einstellungen.cloud_ziel)
        # **Vollständig ins Protokoll.** Die Meldung nennt nur den
        # Ordner, sonst passt sie in keine Zeile; wer die genaue
        # Adresse braucht, findet sie hier.
        logger.info("%s liegt jetzt unter %s", Path(datei).name, wo)
        return wo

    def an_thunderbird(self):
        ziel, erkannt = self._seite_als_pdf()
        self._maile(ziel)
        return Ergebnis("Nachricht mit %s im Anhang geöffnet.%s"
                        % (ziel.name, _textvermerk(erkannt)), ziel)

    def in_cloud(self):
        ziel, erkannt = self._seite_als_pdf()
        try:
            wo = self._in_die_cloud(ziel)
        except cloud_modul.CloudFehler as fehler:
            # **Mit dem Hinweis, dass der Scan da ist.** Ohne ihn legt
            # der Anwender das Blatt wieder ein und scannt ein zweites
            # Mal - obwohl die Datei schon im Zielordner liegt.
            raise AktionGescheitert(
                "Hochladen gescheitert: %s — der Scan liegt als %s im "
                "Zielordner und ist nicht verloren."
                % (fehler, ziel.name)) from fehler
        return Ergebnis("%s ist in der Cloud (%s)%s"
                        % (ziel.name, cloud_modul.kurzform(wo),
                           _textvermerk(erkannt)), ziel)

    def senden_fragen(self):
        """Scannen und dann fragen, wohin.

        Gescannt wird **vor** der Frage: Wer am Gerät die Taste drückt,
        erwartet, dass der Scanner losfährt. Stünde er erst still, bis
        am Rechner jemand geklickt hat, sähe das nach einem Defekt aus.
        """
        ziel, erkannt = self._seite_als_pdf()
        vermerk = _textvermerk(erkannt)

        antwort = NUR_ABLEGEN
        if self._frage_senden is not None:
            try:
                antwort = self._frage_senden(ziel) or NUR_ABLEGEN
            except Exception:
                # Eine klemmende Nachfrage darf den Scan nicht
                # mitnehmen. Er liegt bereits im Zielordner.
                logger.exception("Die Nachfrage ist gescheitert")
                antwort = NUR_ABLEGEN

        if antwort == PER_MAIL:
            self._maile(ziel)
            return Ergebnis("Nachricht mit %s im Anhang geöffnet.%s"
                            % (ziel.name, vermerk), ziel)

        if antwort == IN_DIE_CLOUD:
            try:
                wo = self._in_die_cloud(ziel)
            except cloud_modul.CloudFehler as fehler:
                raise AktionGescheitert(
                    "Hochladen gescheitert: %s — der Scan liegt als %s "
                    "im Zielordner und ist nicht verloren."
                    % (fehler, ziel.name)) from fehler
            return Ergebnis("%s ist in der Cloud (%s)%s"
                            % (ziel.name, cloud_modul.kurzform(wo),
                               vermerk), ziel)

        return Ergebnis("%s liegt im Zielordner.%s" % (ziel.name, vermerk),
                        ziel)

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


def drucker_liste():
    """Welche Drucker CUPS kennt, in der Reihenfolge von `lpstat -a`.

    Leer, wenn keiner eingerichtet ist oder CUPS fehlt — **das ist
    kein Fehler**, sondern die Lage auf einem Rechner ohne Drucker.
    Die Oberfläche füllt damit ihr Auswahlfeld und kann sagen, dass
    nichts da ist, statt es den Anwender beim Tastendruck
    herausfinden zu lassen.
    """
    programm = finde("lpstat")
    if programm is None:
        return []
    try:
        fertig = subprocess.run([programm, "-a"], capture_output=True,
                                timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        logger.info("lpstat ließ sich nicht aufrufen", exc_info=True)
        return []
    if fertig.returncode != 0:
        return []

    gefunden = []
    for zeile in fertig.stdout.decode(errors="replace").splitlines():
        # »HL-L2350DW_series akzeptiert Anfragen seit …« — der Name
        # steht vorn, der Rest ist übersetzt und damit nicht
        # verlässlich auswertbar.
        name = zeile.split(None, 1)[0] if zeile.strip() else ""
        if name:
            gefunden.append(name)
    return gefunden


def _an_drucker(pfad, drucker=""):
    programm = finde("lp")
    if programm is None:
        raise AktionGescheitert(
            "Das Programm »lp« ist nicht installiert. Es gehört zu "
            "CUPS — unter Debian in cups-client, unter Arch in cups.")

    # **Vor dem Druck nachsehen, nicht danach deuten.** Ohne
    # eingerichteten Drucker meldete lp etwas, das ein Anwender nicht
    # einordnen kann; am 05.12.2026 gemeldet: »Copy sendet irgendwas
    # an /usr/bin/lp«. Die Erklärung gehört hierher, wo bekannt ist,
    # was fehlt.
    vorhanden = drucker_liste()
    if not vorhanden:
        raise AktionGescheitert(
            "Es ist kein Drucker eingerichtet. SCANSuite schickt den "
            "Scan an CUPS, die Druckerverwaltung Ihres Systems — dort "
            "muss ein Drucker angelegt sein. Das geht in den "
            "Systemeinstellungen unter »Drucker« oder im Browser "
            "unter localhost:631.\n\n"
            "Der Scan selbst ist nicht verloren: Belegen Sie die "
            "Taste mit »Scannen und ablegen«, dann landet er als "
            "Datei im Zielordner.")
    if drucker and drucker not in vorhanden:
        raise AktionGescheitert(
            "Der eingestellte Drucker »%s« ist CUPS nicht bekannt. "
            "Vorhanden sind: %s." % (drucker, ", ".join(vorhanden)))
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


def _an_mailprogramm(pfad):
    """Eine neue Nachricht mit dem Scan als Anhang öffnen.

    **Zuerst das Mailprogramm des Anwenders, dann Thunderbird.** Bis
    zum 05.12.2026 suchte SCANSuite nur nach »thunderbird« und gab
    sonst auf. Ein Anwender meldete: »Senden versucht, Thunderbird
    aufzurufen. Ich habe aber nur Evolution installiert.« Evolution,
    KMail, Geary, Claws — alle übergangen, weil nach einem
    Programmnamen gesucht wurde statt nach der Einstellung.

    `xdg-email` öffnet das Programm, das der Anwender in seiner
    Arbeitsumgebung als Standard gewählt hat. Es gehört zu
    `xdg-utils`, das praktisch jede Oberfläche mitbringt.

    **Thunderbird bleibt als Rückfall**, denn `xdg-email` ist nicht
    garantiert: Auf einem schlanken System ohne Arbeitsumgebung — und
    SCANSuite läuft auch als Dienst ohne Fenster — kann es fehlen,
    oder es ist kein Standardprogramm eingestellt.
    """
    # Eine Datei-URL, weil ein blanker Pfad mit Leerzeichen die
    # Argumentliste zerlegt.
    adresse = Path(pfad).absolute().as_uri()

    programm = finde("xdg-email")
    if programm is not None:
        try:
            subprocess.Popen(
                [programm, "--attach", str(pfad)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except (OSError, subprocess.SubprocessError) as fehler:
            # Kein Abbruch: Vielleicht trägt Thunderbird noch.
            logger.info("xdg-email ließ sich nicht starten: %s", fehler)

    try:
        programm = finde("thunderbird")
        if programm is None:
            raise AktionGescheitert(
                "Es ließ sich kein Mailprogramm öffnen. SCANSuite "
                "fragt zuerst Ihre Arbeitsumgebung über »xdg-email«, "
                "welches Programm für E-Mail zuständig ist — dafür "
                "muss dort eines eingestellt sein. Ersatzweise sucht "
                "es Thunderbird, und auch der ist nicht vorhanden.")
        subprocess.Popen(
            [programm, "-compose", "attachment=%s" % adresse],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as fehler:
        raise AktionGescheitert(
            "Das Mailprogramm ließ sich nicht starten: %s"
            % fehler) from fehler


@dataclass(frozen=True)
class Erkennung:
    """Was die Texterkennung geleistet hat.

    **Verhält sich wie der Wahrheitswert, der hier früher stand.**
    Der Rückgabewert wurde an mehreren Stellen einfach auf »wahr oder
    falsch« geprüft; wäre daraus ein Tupel geworden, hätten alle
    Stellen stillschweigend »wahr« gesehen — auch die gescheiterten.
    """

    gelaufen: bool
    text: str = ""

    def __bool__(self):
        return self.gelaufen


def _texterkennung(pfad, sprache="deu"):
    """Den erkannten Text als unsichtbare Ebene ins PDF legen.

    Der Text wird **zusätzlich mitgenommen**, nicht nur ins PDF
    geschrieben: Aus ihm kann der Dateiname entstehen, und ein zweiter
    Erkennungslauf dafür würde die Scandauer verdoppeln — tesseract
    braucht pro Seite rund zehn Sekunden.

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
        return Erkennung(False)

    with tempfile.TemporaryDirectory(prefix="scansuite-text-") as ordner:
        # Der Text liegt neben dem PDF in einem Wegwerfordner, nicht im
        # Zielordner: Dort wäre er eine Datei, die der Anwender nicht
        # bestellt hat und nicht erklärt bekommt.
        nebenbei = Path(ordner) / "text.txt"
        try:
            fertig = subprocess.run(
                [programm, "--language", sprache, "--skip-text",
                 "--sidecar", str(nebenbei), str(pfad), str(pfad)],
                capture_output=True, timeout=600, check=False)
        except (OSError, subprocess.SubprocessError) as fehler:
            logger.warning("Texterkennung übersprungen: %s", fehler)
            return Erkennung(False)
        if fertig.returncode != 0:
            logger.warning("Texterkennung gescheitert: %s",
                           fertig.stderr.decode(errors="replace").strip())
            return Erkennung(False)
        try:
            text = nebenbei.read_text(encoding="utf-8", errors="replace")
        except OSError:
            # Die Textebene liegt im PDF, nur der Nebenauszug fehlt.
            # Das ist kein Fehlschlag der Texterkennung.
            text = ""
    return Erkennung(True, text)
