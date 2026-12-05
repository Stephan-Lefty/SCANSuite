"""Einstellungen laden, prüfen und speichern.

Liegt nach XDG-Übereinkunft in ~/.config/scansuite/einstellungen.json.
Eine kaputte oder halb geschriebene Datei darf den Dienst nicht am Starten
hindern — in dem Fall gelten die Vorgaben, und die beschädigte Datei wird
beiseitegelegt statt überschrieben.
"""

import json
import logging
import os
import shutil
import tempfile
from dataclasses import asdict, dataclass, field, fields

from . import namen
from pathlib import Path

logger = logging.getLogger(__name__)

ANWENDUNG = "scansuite"


def konfigverzeichnis():
    basis = os.environ.get("XDG_CONFIG_HOME")
    if basis:
        return Path(basis) / ANWENDUNG
    return Path.home() / ".config" / ANWENDUNG


def standardziel():
    """Wohin gescannte Dateien kommen, wenn nichts eingestellt ist."""
    # XDG kennt kein Verzeichnis für Scans. Dokumente ist die beste Wahl,
    # und es wird über xdg-user-dirs lokalisiert.
    nutzerdirs = konfigverzeichnis().parent / "user-dirs.dirs"
    try:
        for zeile in nutzerdirs.read_text().splitlines():
            if zeile.startswith("XDG_DOCUMENTS_DIR="):
                wert = zeile.split("=", 1)[1].strip().strip('"')
                wert = wert.replace("$HOME", str(Path.home()))
                return Path(wert) / "Scans"
    except OSError:
        pass
    return Path.home() / "Dokumente" / "Scans"


@dataclass
class Scanvorgaben:
    """Wie gescannt wird, wenn eine Aktion nichts anderes sagt."""

    aufloesung: int = 300
    modus: str = "Color"
    breite_mm: float = 0.0
    """0 heißt: so breit wie das Gerät kann."""
    hoehe_mm: float = 0.0


@dataclass
class Einstellungen:
    """Alles, was der Dienst wissen muss."""

    zielordner: str = ""
    """Leer heißt: `standardziel()` benutzen."""

    namensschema: str = namen.STANDARD
    """Wie die Datei heißt — siehe `scansuite/namen.py`."""

    eigener_name: str = "Scan"
    """Der feste Teil des Dateinamens bei den eigenen Schemata."""

    eigene_anschrift: list = field(default_factory=list)
    """Die eigene Anschrift, zeilenweise — Name, Straße, Ort.

    **Nur zum Aussortieren**, und sie verlässt den Rechner nie. Beim
    Schema »Aus dem Dokument« ist der Empfänger die teuerste
    Verwechslung.

    **Meist bleibt das Feld leer**, und das ist richtig so: Seit
    04.12.2026 erkennt SCANSuite den Empfänger an seiner Lage im
    Brief — das Anschriftenfeld steht nach DIN 5008 an einem festen
    Platz, und wer dort steht, bekommt den Brief, ganz gleich wie er
    heißt. Eine Namensliste wäre bei Post, die jemand für andere
    verwaltet, ohnehin nie vollständig.

    Die Angabe ist der Rückfall für den Fall ohne Koordinaten: eine
    Textdatei, ein PDF ohne Textebene, ein fehlendes `pdftotext`.
    """

    scan: Scanvorgaben = field(default_factory=Scanvorgaben)

    tastenbelegung: dict = field(default_factory=dict)
    """Tastencode als Text ("0x05") auf Aktionsnamen."""

    texterkennung: bool = False
    """Nur wirksam, wenn ocrmypdf vorhanden ist."""

    texterkennung_sprache: str = "deu"

    drucker: str = ""
    """Leer heißt: der Standarddrucker von CUPS."""

    # ------------------------------------------------------------- Cloud
    #
    # **Hier steht kein Passwort.** Diese Datei ist Klartext und landet
    # in jeder Sicherung; das Passwort liegt im Schlüsselbund und wird
    # über Server und Benutzer wiedergefunden.

    cloud_art: str = ""
    """Welcher Weg — "ordner", "webdav", "rclone". Leer heißt: nicht
    eingerichtet. Dann führt die Cloud-Aktion ins Leere und sagt das."""

    cloud_ordner: str = ""
    """Der synchronisierte Ordner, bei `cloud_art == "ordner"`."""

    cloud_rclone: str = ""
    """Das rclone-Ziel in der Form "fern:Pfad"."""

    cloud_server: str = ""
    """Serveradresse bei WebDAV, etwa https://wolke.beispiel.de."""

    cloud_benutzer: str = ""

    cloud_unterordner: str = ""
    """Der Ordner *auf dem Server*, in den gelegt wird. Leer heißt:
    der Hauptordner."""

    schliesshinweis_gezeigt: bool = False
    """Ob schon erklärt wurde, dass Schließen nicht beendet.

    Einmal, nicht jedes Mal: Ein Hinweis, der bei jedem Schließen
    kommt, wird nach einer Woche blind weggeklickt — und dann liest
    ihn auch nicht mehr, wer ihn bräuchte."""

    @property
    def ziel_pfad(self):
        return Path(self.zielordner) if self.zielordner else standardziel()

    @property
    def cloud_ziel(self):
        """Das Ziel in der Form, die `cloud.lade_hoch()` erwartet.

        Je Weg ein anderer Typ: ein Pfad, eine rclone-Adresse oder ein
        Wörterbuch mit den Zugangsdaten. Die Umsetzung gehört an eine
        Stelle, sonst baut sie jeder Aufrufer neu — und einer davon
        falsch.
        """
        from . import cloud
        if self.cloud_art == cloud.WEBDAV:
            return {"server": self.cloud_server,
                    "benutzer": self.cloud_benutzer,
                    "ordner": self.cloud_unterordner}
        if self.cloud_art == cloud.RCLONE:
            return self.cloud_rclone
        if self.cloud_art == cloud.ORDNER:
            return self.cloud_ordner
        return ""

    def aktion_fuer(self, code):
        """Welche Aktion zu einem Tastencode gehört."""
        return self.tastenbelegung.get(schluessel_fuer(code), "nichts")

    def belege(self, code, aktionsname):
        self.tastenbelegung[schluessel_fuer(code)] = aktionsname


def schluessel_fuer(code):
    """Wie eine Taste in der Einstellungsdatei heißt.

    **Zwei Arten von Tasten, zwei Arten von Schlüsseln.**

    Tasten am USB-Interrupt-Endpunkt melden ein Byte; das steht als
    `"0x05"` in der Datei, damit sie lesbar bleibt.

    Tasten, die über eine SANE-Option kommen, haben keinen Code,
    sondern einen **Namen** — `genesys` nennt sie `scan`, `file`,
    `email`, `copy`. Der wird unverändert übernommen. Künstliche
    Nummern zu verteilen wäre schlechter: Sie hingen an der
    Reihenfolge, in der der Treiber seine Optionen aufzählt, und eine
    neue Treiberfassung könnte stillschweigend alle Belegungen
    verschieben.

    Dass beide Arten in derselben Datei stehen, ist gewollt: Ein
    Gerät nutzt zu einer Zeit nur einen Weg, und die Schlüssel können
    sich nicht überschneiden — ein Optionsname beginnt nie mit `0x`.
    """
    if isinstance(code, str):
        return code
    return "0x%02x" % code


def standardbelegung(profil):
    """Eine sinnvolle Erstbelegung für ein Geräteprofil.

    Die Tastenaufschrift verrät, was der Benutzer erwartet — COPY soll
    kopieren, SEND soll verschicken. Danach richten wir uns.
    """
    nach_namen = {
        "PDF": "pdf_anhaengen",
        "PDF-Abschluss": "pdf_abschliessen",
        "AUTO SCAN": "scan_datei",
        "SCAN": "scan_datei",
        "COPY": "kopie_drucken",
        # **Fragen statt festlegen.** »SEND« sagt nicht, wohin — und
        # beides ist plausibel. Wer die Frage nicht will, stellt die
        # Taste im Reiter »Tasten« auf einen festen Weg.
        "SEND": "senden_fragen",
    }
    belegung = {}
    for taste in profil.tasten:
        belegung[schluessel_fuer(taste.code)] = nach_namen.get(
            taste.name, "scan_datei")
    return belegung


def _aus_dict(daten):
    scan_daten = daten.get("scan") or {}
    erlaubt = {f.name for f in fields(Scanvorgaben)}
    scan = Scanvorgaben(**{k: v for k, v in scan_daten.items()
                           if k in erlaubt})

    erlaubt = {f.name for f in fields(Einstellungen)} - {"scan"}
    rest = {k: v for k, v in daten.items() if k in erlaubt}
    return Einstellungen(scan=scan, **rest)


def pfad():
    return konfigverzeichnis() / "einstellungen.json"


def lade(datei=None):
    """Einstellungen lesen. Bei jedem Problem gelten die Vorgaben."""
    datei = Path(datei) if datei else pfad()
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except FileNotFoundError:
        logger.debug("Noch keine Einstellungen unter %s", datei)
        return Einstellungen()
    except (json.JSONDecodeError, UnicodeDecodeError) as fehler:
        beiseite = datei.with_suffix(".json.kaputt")
        logger.error(
            "Die Einstellungen in %s sind unlesbar (%s). Die Datei wird als "
            "%s beiseitegelegt, es gelten die Vorgaben.",
            datei, fehler, beiseite.name)
        try:
            shutil.move(str(datei), str(beiseite))
        except OSError:
            logger.warning("Die beschädigte Datei ließ sich nicht umbenennen")
        return Einstellungen()
    except OSError as fehler:
        logger.error("Einstellungen nicht lesbar: %s", fehler)
        return Einstellungen()

    if not isinstance(daten, dict):
        logger.error("Die Einstellungsdatei enthält kein Objekt, "
                     "es gelten die Vorgaben")
        return Einstellungen()

    try:
        return _aus_dict(daten)
    except TypeError as fehler:
        logger.error("Einstellungen passen nicht zum erwarteten Aufbau (%s), "
                     "es gelten die Vorgaben", fehler)
        return Einstellungen()


def speichere(einstellungen, datei=None):
    """Einstellungen schreiben — erst vollständig, dann umbenennen.

    So bleibt bei einem Absturz mitten im Schreiben die alte Fassung heil,
    statt dass eine halbe Datei zurückbleibt.
    """
    datei = Path(datei) if datei else pfad()
    datei.parent.mkdir(parents=True, exist_ok=True)

    inhalt = json.dumps(asdict(einstellungen), indent=2, ensure_ascii=False)
    griff, zwischenname = tempfile.mkstemp(
        dir=str(datei.parent), prefix=".einstellungen-", suffix=".json")
    try:
        with os.fdopen(griff, "w", encoding="utf-8") as f:
            f.write(inhalt + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(zwischenname, datei)
    except BaseException:
        try:
            os.unlink(zwischenname)
        except OSError:
            pass
        raise
    return datei
