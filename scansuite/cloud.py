"""Einen Scan in die Cloud legen.

Drei Wege, und der erste ist der bessere, wo es ihn gibt:

**Ein synchronisierter Ordner.** Wer Nextcloud, Dropbox oder
Seafile benutzt, hat einen Ordner, den ein Client ohnehin hochlädt.
Die Datei dorthin zu legen ist ein Dateikopiervorgang — er kann nicht
an einem Netzwerkfehler scheitern, braucht keine Zugangsdaten und
funktioniert auch offline: Der Client holt es nach.

**rclone**, wenn kein Client läuft. Es spricht so ziemlich jeden
Anbieter, verlangt aber ein eingerichtetes Ziel und eine Verbindung.

**WebDAV**, wenn der Zugang direkt eingerichtet werden soll —
Nextcloud, ownCloud und jede andere WebDAV-Freigabe. Hier kennt
SCANSuite die Zugangsdaten selbst und kann die Ordner des Servers
zur Auswahl stellen.

**Das Passwort liegt im Schlüsselbund, nie in der
Einstellungsdatei.** Die ist Klartext und landet in jeder Sicherung.
Fehlt `keyring`, gibt es den WebDAV-Weg nicht — dann bleiben die
beiden anderen, die ohne Zugangsdaten auskommen.

**Und für Nextcloud bitte ein App-Passwort**, nicht das eigene. Es
lässt sich einzeln widerrufen, ohne dass man das Hauptpasswort
ändern muss — und es taugt nicht zum Anmelden an der Weboberfläche.
"""

import base64
import logging
import os
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

logger = logging.getLogger(__name__)

#: Kennungen der Wege, wie sie in der Einstellungsdatei stehen.
ORDNER = "ordner"
RCLONE = "rclone"
WEBDAV = "webdav"

#: Wo das Passwort im Schlüsselbund liegt.
SCHLUESSELBUND_DIENST = "SCANSuite-WebDAV"

ARTEN = (
    (ORDNER, "In einen Ordner legen",
     "Für Nextcloud, Dropbox und alles andere mit einem Client: Die "
     "Datei wird in den synchronisierten Ordner gelegt, den Rest macht "
     "der Client."),
    (WEBDAV, "Nextcloud oder WebDAV",
     "Zugang hier einrichten und einen Ordner auf dem Server wählen. "
     "Braucht eine Serveradresse, einen Benutzer und ein Passwort."),
    (RCLONE, "Mit rclone hochladen",
     "Für Ziele ohne Client. Verlangt ein eingerichtetes rclone-Ziel."),
)

#: Wie lange auf den Server gewartet wird, bevor aufgegeben wird.
#: Ein Scan soll nicht an einer lahmen Leitung hängenbleiben.
NETZ_WARTEZEIT_S = 30

#: Wie lange ein Upload dauern darf.
WARTEZEIT_S = 600


class CloudFehler(Exception):
    """Der Upload ist gescheitert — mit einem Satz für Menschen."""


#: Wo die Clients hinschreiben, welchen Ordner sie wirklich
#: synchronisieren. Schlüssel ist die Datei, Wert die Zeile darin.
CLIENT_KONFIGURATIONEN = (
    (".config/Nextcloud/nextcloud.cfg", "localPath", "Nextcloud"),
    (".config/ownCloud/owncloud.cfg", "localPath", "ownCloud"),
    (".config/Seafile/seafile-data/../seafile.ini", "", "Seafile"),
)


def _aus_clientkonfiguration():
    """Was die Clients selbst als Sync-Ordner eingetragen haben.

    **Der verlässliche Weg.** Am 02.12.2026 auf Stephans Rechner: Im
    Home lag ein Ordner »Nextcloud«, synchronisiert wurde aber
    »/mnt/raid/Nextcloud GuideOS«. Wer nach dem Namen rät, schickt
    die Scans in einen Ordner, der nie hochgeladen wird — und das
    merkt niemand, weil das Ablegen ja klappt.
    """
    gefunden = []
    zuhause = Path.home()
    for datei, schluessel, dienst in CLIENT_KONFIGURATIONEN:
        pfad = zuhause / datei
        if not schluessel or not pfad.is_file():
            continue
        try:
            inhalt = pfad.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for zeile in inhalt.splitlines():
            # Die Zeilen heißen »0\Folders\1\localPath=/pfad/«.
            if "=" not in zeile:
                continue
            links, rechts = zeile.split("=", 1)
            if not links.strip().endswith(schluessel):
                continue
            ordner = Path(rechts.strip().rstrip("/") or "/")
            if ordner.is_dir() and ordner not in [o for o, _ in gefunden]:
                gefunden.append((ordner, dienst))
    return gefunden


def ordner_vorschlaege():
    """Synchronisierte Ordner, die es auf diesem Rechner gibt.

    Zuerst das, was die Clients selbst eingetragen haben — das ist
    belastbar. Nur wenn sich nichts findet, wird nach den üblichen
    Ordnernamen im Home gesucht; das ist geraten und kann danebenn
    liegen.

    Gibt eine Liste von `(Pfad, Woher)` zurück. Das »Woher« gehört in
    die Oberfläche: Ein geratener Ordner und ein eingetragener sind
    nicht gleich viel wert, und der Anwender darf das wissen.
    """
    gefunden = _aus_clientkonfiguration()
    bekannt = {o for o, _ in gefunden}

    zuhause = Path.home()
    namen = ("Nextcloud", "nextcloud", "ownCloud", "Dropbox",
             "Seafile", "pCloudDrive", "Syncthing", "MEGA",
             "OneDrive", "Cryptomator")
    for name in namen:
        ordner = zuhause / name
        if ordner.is_dir() and ordner not in bekannt:
            gefunden.append((ordner, ""))
    return gefunden


def rclone_ziele():
    """Eingerichtete rclone-Ziele, oder eine leere Liste."""
    if shutil.which("rclone") is None:
        return []
    try:
        fertig = subprocess.run(["rclone", "listremotes"],
                                capture_output=True, timeout=30,
                                check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    if fertig.returncode != 0:
        return []
    return [z.strip() for z in fertig.stdout.decode(errors="replace").split()
            if z.strip().endswith(":")]


def _in_ordner(quelle, ziel):
    """Die Datei in einen Ordner legen, ohne etwas zu überschreiben."""
    ziel = Path(ziel).expanduser()
    if not ziel.is_dir():
        raise CloudFehler(
            "Der Ordner %s gibt es nicht. Läuft der Cloud-Client, und "
            "stimmt der Pfad in den Einstellungen?" % ziel)

    name = Path(quelle).name
    gewaehlt = ziel / name
    n = 2
    # **Nie überschreiben.** Ein Scan, der eine ältere Datei
    # ersetzt, ist nicht wiederherstellbar - und in einem
    # synchronisierten Ordner wäre er auch gleich überall weg.
    while gewaehlt.exists():
        gewaehlt = ziel / ("%s-%d%s" % (Path(name).stem, n,
                                        Path(name).suffix))
        n += 1

    try:
        shutil.copy2(quelle, gewaehlt)
    except OSError as fehler:
        raise CloudFehler("Kopieren nach %s gescheitert: %s"
                          % (ziel, fehler)) from fehler
    return gewaehlt


def _mit_rclone(quelle, ziel):
    """Über rclone hochladen."""
    if shutil.which("rclone") is None:
        raise CloudFehler(
            "rclone ist nicht installiert. Auf Debian und Ubuntu liegt "
            "es im Paket rclone, auf Arch ebenso.")
    if not ziel or ":" not in ziel:
        raise CloudFehler(
            "Für rclone fehlt ein Ziel. Es sieht aus wie "
            "»meinedrive:Scans« — eingerichtet wird es mit "
            "»rclone config«.")

    try:
        fertig = subprocess.run(
            ["rclone", "copy", "--no-traverse", str(quelle), ziel],
            capture_output=True, timeout=WARTEZEIT_S, check=False)
    except subprocess.TimeoutExpired as fehler:
        raise CloudFehler(
            "Der Upload hat länger als %d Minuten gedauert und wurde "
            "abgebrochen." % (WARTEZEIT_S // 60)) from fehler
    except (OSError, subprocess.SubprocessError) as fehler:
        raise CloudFehler("rclone ließ sich nicht starten: %s"
                          % fehler) from fehler

    if fertig.returncode != 0:
        meldung = fertig.stderr.decode(errors="replace").strip()
        # Die letzte Zeile ist meist die aussagekräftige.
        letzte = meldung.splitlines()[-1] if meldung else "ohne Meldung"
        raise CloudFehler("rclone ist gescheitert: %s" % letzte)

    return "%s/%s" % (ziel.rstrip("/"), Path(quelle).name)


# ----------------------------------------------------------- WebDAV
#
# Nextcloud und ownCloud sprechen WebDAV, und zwar unter
# /remote.php/dav/files/BENUTZER/. Gebraucht werden genau zwei
# Befehle: PROPFIND listet einen Ordner, PUT legt eine Datei ab.
# Dafür reicht die Standardbibliothek.


def _anfrage(adresse, benutzer, passwort, verfahren="PROPFIND",
             daten=None, kopf=None):
    """Eine WebDAV-Anfrage, mit einfacher Anmeldung."""
    anfrage = urllib.request.Request(adresse, data=daten, method=verfahren)
    schluessel = base64.b64encode(
        ("%s:%s" % (benutzer, passwort)).encode("utf-8")).decode("ascii")
    anfrage.add_header("Authorization", "Basic " + schluessel)
    anfrage.add_header("User-Agent", "SCANSuite")
    for name, wert in (kopf or {}).items():
        anfrage.add_header(name, wert)
    return urllib.request.urlopen(anfrage, timeout=NETZ_WARTEZEIT_S)


def _deuten(fehler, adresse):
    """Aus einem HTTP-Fehler einen Satz machen, der weiterhilft.

    **Und die Antwort schließen.** Ein `HTTPError` ist ein offener
    Datenstrom; wer ihn liegen lässt, hinterlässt eine Verbindung, die
    erst der Müllsammler abräumt — und meldet das dann als
    `ResourceWarning` mitten im Protokoll. Weil hier *jeder* Fehler
    durchläuft, genügt diese eine Stelle.
    """
    if isinstance(fehler, urllib.error.HTTPError):
        try:
            fehler.close()
        except Exception:
            pass
        if fehler.code == 401:
            return CloudFehler(
                "Benutzername oder Passwort stimmen nicht. Bei "
                "Nextcloud gehört hier ein App-Passwort hinein, nicht "
                "das eigene Anmeldekennwort.")
        if fehler.code == 403:
            return CloudFehler(
                "Der Server lässt den Zugriff nicht zu. Darf dieser "
                "Benutzer in den Ordner schreiben?")
        if fehler.code == 404:
            return CloudFehler(
                "Diese Adresse gibt es auf dem Server nicht: %s"
                % adresse)
        if fehler.code == 507:
            return CloudFehler("Auf dem Server ist kein Platz mehr.")
        return CloudFehler("Der Server antwortet mit %d %s."
                           % (fehler.code, fehler.reason))
    if isinstance(fehler, urllib.error.URLError):
        return CloudFehler(
            "Der Server ist nicht erreichbar: %s. Stimmt die Adresse, "
            "und ist eine Verbindung da?" % fehler.reason)
    return CloudFehler("Unerwarteter Fehler: %s" % fehler)


def webdav_wurzel(server, benutzer):
    """Die WebDAV-Adresse eines Nextcloud-Benutzers.

    Aus »https://wolke.example.org« wird
    »https://wolke.example.org/remote.php/dav/files/stephan/«.

    Wer schon eine vollständige WebDAV-Adresse einträgt, bekommt sie
    unverändert zurück — damit auch andere Server als Nextcloud gehen.
    """
    server = (server or "").strip().rstrip("/")
    if not server:
        return ""
    if "/remote.php/" in server or "/webdav" in server.lower():
        return server + "/"
    return "%s/remote.php/dav/files/%s/" % (
        server, urllib.parse.quote(benutzer or ""))


def webdav_ordner(server, benutzer, passwort, unterordner=""):
    """Die Ordner auf dem Server auflisten.

    Damit kann die Oberfläche eine Auswahl anbieten, statt den
    Benutzer einen Pfad tippen zu lassen — wer sich dabei vertippt,
    merkt es erst beim ersten Scan.
    """
    wurzel = webdav_wurzel(server, benutzer)
    if not wurzel:
        raise CloudFehler("Es fehlt die Adresse des Servers.")
    adresse = wurzel + urllib.parse.quote(unterordner.strip("/"))
    if not adresse.endswith("/"):
        adresse += "/"

    # Tiefe 1: nur der Ordner selbst und was unmittelbar darin liegt.
    rumpf = (b'<?xml version="1.0"?>'
             b'<d:propfind xmlns:d="DAV:"><d:prop>'
             b"<d:resourcetype/></d:prop></d:propfind>")
    try:
        with _anfrage(adresse, benutzer, passwort, "PROPFIND", rumpf,
                      {"Depth": "1",
                       "Content-Type": "application/xml"}) as antwort:
            roh = antwort.read()
    except Exception as fehler:
        raise _deuten(fehler, adresse) from fehler

    dav = "{DAV:}"
    try:
        baum = ET.fromstring(roh)
    except ET.ParseError as fehler:
        raise CloudFehler(
            "Die Antwort des Servers war nicht lesbar. Ist das "
            "wirklich eine WebDAV-Adresse?") from fehler

    # Eine Anmeldeseite kann durchaus gültiges XML sein. Dann ist der
    # Baum heil und einfach leer - und der Benutzer sähe »keine Ordner
    # vorhanden«, obwohl die Adresse nicht stimmt. PROPFIND *muss* mit
    # einem multistatus antworten; alles andere ist kein WebDAV.
    if baum.tag != dav + "multistatus":
        raise CloudFehler(
            "Der Server hat nicht wie ein WebDAV-Server geantwortet. "
            "Vermutlich steht dort die Adresse der Weboberfläche. "
            "SCANSuite baut den WebDAV-Pfad selbst - es genügt "
            "https://wolke.beispiel.de")

    eigener = urllib.parse.urlparse(adresse).path.rstrip("/")
    gefunden = []
    for eintrag in baum.findall(dav + "response"):
        pfad = eintrag.findtext(dav + "href") or ""
        pfad = urllib.parse.unquote(pfad).rstrip("/")
        if pfad == eigener:
            continue            # der Ordner selbst
        art = eintrag.find(".//" + dav + "resourcetype")
        if art is None or art.find(dav + "collection") is None:
            continue            # eine Datei, kein Ordner
        gefunden.append(pfad.rsplit("/", 1)[-1])
    return sorted(gefunden, key=str.casefold)


def ordnername_pruefen(name):
    """Taugt dieser Name für einen Ordner? Gibt den Grund zurück.

    Leer heißt: in Ordnung. Geprüft wird **vor** der Anfrage, denn ein
    Server beantwortet einen unmöglichen Namen mit einer Nummer, aus
    der niemand liest, was eigentlich falsch war.
    """
    name = (name or "").strip()
    if not name:
        return "Der Name ist leer."
    if name in (".", ".."):
        return "»%s« ist kein Ordnername." % name
    # Der Schrägstrich würde eine Ebene erzeugen, die es noch nicht
    # gibt - MKCOL legt keine Zwischenstufen an und scheitert mit 409.
    if "/" in name or "\\" in name:
        return ("Ein Ordnername darf keinen Schrägstrich enthalten. Für "
                "eine weitere Ebene erst hineingehen, dann anlegen.")
    if any(z in name for z in '<>:"|?*'):
        return ("Diese Zeichen gehen nicht: < > : \" | ? * — manche "
                "Betriebssysteme können sie beim Synchronisieren nicht "
                "als Dateinamen ablegen.")
    if name.endswith((" ", ".")):
        return "Der Name darf nicht mit Leerzeichen oder Punkt enden."
    if len(name) > 200:
        return "Der Name ist zu lang."
    return ""


def webdav_anlegen(server, benutzer, passwort, pfad):
    """Einen Ordner auf dem Server anlegen.

    `pfad` ist der vollständige Pfad unterhalb des Hauptordners, also
    etwa »Dokumente/Scans«. **Nur die letzte Ebene entsteht**: WebDAV
    legt mit MKCOL keine Zwischenstufen an, und das ist auch gut so —
    ein vertippter Pfad würde sonst eine ganze Kette von Ordnern
    hinterlassen.

    Gibt den Pfad zurück. Gibt es den Ordner schon, ist das kein
    Fehler: Das Ziel ist erreicht.
    """
    pfad = (pfad or "").strip("/")
    if not pfad:
        raise CloudFehler("Es fehlt der Name des Ordners.")

    grund = ordnername_pruefen(pfad.rsplit("/", 1)[-1])
    if grund:
        raise CloudFehler(grund)

    wurzel = webdav_wurzel(server, benutzer)
    if not wurzel:
        raise CloudFehler("Es fehlt die Adresse des Servers.")
    adresse = wurzel + "/".join(
        urllib.parse.quote(teil) for teil in pfad.split("/")) + "/"

    try:
        with _anfrage(adresse, benutzer, passwort, "MKCOL"):
            pass
    except urllib.error.HTTPError as fehler:
        try:
            if fehler.code == 405:
                # »Method Not Allowed« heißt hier: Es gibt ihn schon.
                logger.info("Der Ordner %s war schon da", pfad)
                return pfad
            if fehler.code == 409:
                raise CloudFehler(
                    "Der übergeordnete Ordner gibt es auf dem Server "
                    "nicht. WebDAV legt keine Zwischenebenen an — erst "
                    "in den vorhandenen Ordner gehen, dann anlegen."
                ) from fehler
            raise _deuten(fehler, adresse) from fehler
        finally:
            # Sonst räumt der Müllsammler die Antwort später ab und
            # meldet das als ResourceWarning mitten im Protokoll.
            fehler.close()
    except Exception as fehler:
        raise _deuten(fehler, adresse) from fehler
    return pfad


def webdav_pruefen(server, benutzer, passwort, ordner=""):
    """Zugang ausprobieren, ohne etwas hochzuladen.

    Gibt einen Satz zurück, der sich anzeigen lässt. Wirft
    `CloudFehler`, wenn es nicht geht — mit dem Grund darin.
    """
    inhalt = webdav_ordner(server, benutzer, passwort, ordner)
    wo = ("im Ordner »%s«" % ordner) if ordner else "im Hauptordner"
    if inhalt:
        return ("Verbindung steht. %s liegen %d Unterordner."
                % (wo.capitalize(), len(inhalt)))
    return "Verbindung steht. %s liegen keine Unterordner." % wo


def _mit_webdav(quelle, ziel):
    """Über WebDAV hochladen.

    `ziel` ist hier ein Wörterbuch mit Server, Benutzer und Ordner;
    das Passwort kommt aus dem Schlüsselbund.
    """
    if not isinstance(ziel, dict):
        raise CloudFehler("Für WebDAV fehlen die Zugangsdaten.")

    server = ziel.get("server", "")
    benutzer = ziel.get("benutzer", "")
    ordner = (ziel.get("ordner") or "").strip("/")
    passwort = passwort_holen(server, benutzer)

    if not server or not benutzer:
        raise CloudFehler(
            "Für WebDAV fehlen Serveradresse oder Benutzername.")
    if passwort is None:
        raise CloudFehler(
            "Im Schlüsselbund liegt kein Passwort für %s. Bitte den "
            "Zugang in den Einstellungen neu eintragen." % server)

    wurzel = webdav_wurzel(server, benutzer)
    name = Path(quelle).name
    adresse = wurzel + (urllib.parse.quote(ordner) + "/" if ordner else "")
    adresse += urllib.parse.quote(name)

    # **Nie überschreiben.** Gibt es den Namen schon, wird hochgezählt
    # - dieselbe Regel wie auf der Platte. Ein überschriebener Scan
    # ist nicht wiederherstellbar.
    stamm, endung = Path(name).stem, Path(name).suffix
    n = 2
    while _webdav_vorhanden(adresse, benutzer, passwort):
        neuer = "%s-%d%s" % (stamm, n, endung)
        adresse = wurzel + (urllib.parse.quote(ordner) + "/" if ordner
                            else "") + urllib.parse.quote(neuer)
        n += 1
        if n > 50:
            raise CloudFehler(
                "Es gibt schon fünfzig Dateien dieses Namens im Ziel.")

    try:
        daten = Path(quelle).read_bytes()
    except OSError as fehler:
        raise CloudFehler("Die Datei ließ sich nicht lesen: %s"
                          % fehler) from fehler

    try:
        with _anfrage(adresse, benutzer, passwort, "PUT", daten,
                      {"Content-Type": "application/octet-stream"}):
            pass
    except Exception as fehler:
        raise _deuten(fehler, adresse) from fehler

    return urllib.parse.unquote(adresse)


def _webdav_vorhanden(adresse, benutzer, passwort):
    """Gibt es die Datei dort schon?"""
    try:
        with _anfrage(adresse, benutzer, passwort, "HEAD"):
            return True
    except urllib.error.HTTPError as fehler:
        # Schließen: Hier wird je Namensversuch eine Anfrage gestellt,
        # und ein offener Strom je Versuch summiert sich.
        try:
            fehler.close()
        except Exception:
            pass
        # 404 heißt »frei«. Alles andere ist kein »gibt es nicht«, aber
        # auch dann ist »frei« die bessere Annahme: Sonst zählt die
        # Schleife wegen eines Serverfehlers bis fünfzig hoch.
        return False
    except Exception:
        return False


# -------------------------------------------------- Passwort ablegen
#
# **Im Schlüsselbund, nie in der Einstellungsdatei.** Die ist
# Klartext und landet in jeder Sicherung.


def schluesselbund_da():
    """Ob sich Passwörter wirklich ablegen lassen.

    **Nicht nur, ob sich `keyring` importieren lässt.** Findet es
    keinen Schlüsselbund, fällt es auf `fail.Keyring` zurück — das
    nimmt nichts an und wirft bei jedem Speichern. Wer nur den Import
    prüft, hält den Zugang für benutzbar und erfährt das Gegenteil
    erst, wenn der Anwender schon alles eingetippt hat.
    """
    return schluesselbund_name() != ""


#: Wie die Schlüsselbunde heißen, die ein Anwender kennt. Links steht,
#: was `keyring` meldet — »kwallet DBusKeyring« oder »SecretService
#: Keyring« sagt niemandem etwas, der nur wissen will, wo sein
#: Passwort landet.
SCHLUESSELBUNDNAMEN = (
    ("kwallet", "KWallet (die Passwortverwaltung von KDE)"),
    ("secretservice", "Die Passwortverwaltung Ihres Schreibtischs"),
    ("libsecret", "Die Passwortverwaltung Ihres Schreibtischs"),
    ("macos", "Der Schlüsselbund von macOS"),
    ("windows", "Die Anmeldeinformationsverwaltung von Windows"),
)


def _verstaendlich(roh):
    """Aus dem Namen des Backends einen Namen für Menschen machen."""
    vergleich = roh.lower().replace(" ", "").replace("_", "")
    for kennzeichen, name in SCHLUESSELBUNDNAMEN:
        if kennzeichen in vergleich:
            return name
    # Unbekannt: lieber den technischen Namen zeigen als gar keinen.
    # Er ist wenigstens die Spur, mit der sich suchen lässt.
    return roh


def schluesselbund_name():
    """Welcher Schlüsselbund benutzt wird — oder "" wenn keiner.

    Für die Oberfläche: »KWallet ist da« beantwortet die Frage, ob
    man denn überhaupt einen Schlüsselbund hat, besser als ein Haken.
    """
    try:
        import keyring
        import keyring.backends.fail
    except ImportError:
        return ""
    try:
        gefunden = keyring.get_keyring()
        if isinstance(gefunden, keyring.backends.fail.Keyring):
            return ""
        # **Der Chainer ist kein Schlüsselbund, sondern eine Liste.**
        # Ist sie leer, gibt es auch keinen; sonst zählt das erste
        # Glied. Sein eigener Name wäre »chainer ChainerBackend« — das
        # beantwortet keine Frage, die jemand hat.
        kette = getattr(gefunden, "backends", None)
        if kette is not None:
            if not kette:
                return ""
            gefunden = kette[0]
        roh = getattr(gefunden, "name", None) or type(gefunden).__name__
        return _verstaendlich(roh)
    except Exception as fehler:
        logger.warning("Der Schlüsselbund ließ sich nicht ermitteln: %s",
                       fehler)
        return ""


def _kennung(server, benutzer):
    return "%s@%s" % (benutzer, (server or "").rstrip("/"))


def passwort_merken(server, benutzer, passwort):
    """Das Passwort im Schlüsselbund ablegen."""
    try:
        import keyring
    except ImportError as fehler:
        raise CloudFehler(
            "Zum Speichern des Passworts fehlt das Paket keyring. "
            "Ohne es lässt sich der WebDAV-Zugang nicht einrichten."
        ) from fehler
    try:
        keyring.set_password(SCHLUESSELBUND_DIENST,
                             _kennung(server, benutzer), passwort)
    except Exception as fehler:
        raise CloudFehler(
            "Der Schlüsselbund hat das Passwort nicht angenommen: %s"
            % fehler) from fehler


def passwort_holen(server, benutzer):
    """Das Passwort aus dem Schlüsselbund, oder None."""
    try:
        import keyring
        import keyring.errors
    except ImportError:
        return None
    try:
        return keyring.get_password(SCHLUESSELBUND_DIENST,
                                    _kennung(server, benutzer))
    except keyring.errors.KeyringError as fehler:
        # **Eng gefangen.** Ein gesperrter Schlüsselbund ist etwas
        # anderes als ein fehlendes Passwort; wer das verwechselt,
        # trägt es ein zweites Mal ein.
        logger.warning("Der Schlüsselbund antwortet nicht: %s", fehler)
        return None


def passwort_vergessen(server, benutzer):
    """Das Passwort wieder entfernen."""
    try:
        import keyring
        import keyring.errors
        keyring.delete_password(SCHLUESSELBUND_DIENST,
                                _kennung(server, benutzer))
        return True
    except Exception:
        return False


def kurzform(ort):
    """Der Ordner, in dem die Datei gelandet ist — kurz und lesbar.

    **Eine WebDAV-Adresse ist 120 Zeichen lang.** In einer Meldung
    drängt sie alles andere weg: Am 02.12.2026 zeigte die Kopfzeile
    die volle Adresse, und der Gerätename daneben war nur noch ein
    Rest. Die vollständige Adresse steht im Protokoll.

    **Nur der Ordner, nicht die Datei.** Ihr Name steht in derselben
    Meldung schon davor; zweimal gelesen wird er nicht besser.
    """
    ort = str(ort or "")
    if not ort:
        return ""

    vorsatz = ""
    if "://" in ort:
        pfad = urllib.parse.urlparse(ort).path
        # Alles bis einschließlich des Benutzernamens ist Technik.
        marke = "/remote.php/dav/files/"
        if marke in pfad:
            rest = pfad.split(marke, 1)[1]
            ort = rest.split("/", 1)[1] if "/" in rest else ""
        else:
            ort = pfad.lstrip("/")
        ort = urllib.parse.unquote(ort)
    elif ":" in ort.split("/", 1)[0]:
        # Ein rclone-Ziel: »fern:Scans/S.pdf«. Der Teil vor dem
        # Doppelpunkt ist der Name des Ziels und gehört dazu.
        vorsatz, ort = ort.split(":", 1)
        vorsatz += ":"

    teile = [t for t in ort.replace("\\", "/").split("/") if t]
    # Das letzte Stück ist der Dateiname.
    ordner = teile[:-1]
    if not ordner:
        return vorsatz + "Hauptordner" if not vorsatz else vorsatz
    if len(ordner) > 3:
        # Nicht den ganzen Pfad: Die letzten Stufen sagen genug.
        return vorsatz + ".../" + "/".join(ordner[-3:])
    return vorsatz + "/".join(ordner)


def lade_hoch(quelle, art, ziel):
    """Eine Datei in die Cloud legen.

    Gibt zurück, wo sie gelandet ist — als Pfad oder als
    rclone-Adresse.
    """
    if not os.path.isfile(quelle):
        raise CloudFehler("Die Datei %s gibt es nicht." % quelle)
    if art == ORDNER:
        return _in_ordner(quelle, ziel)
    if art == RCLONE:
        return _mit_rclone(quelle, ziel)
    if art == WEBDAV:
        return _mit_webdav(quelle, ziel)
    raise CloudFehler("Unbekannter Weg in die Cloud: %r" % art)


def bereit(art, ziel):
    """Ob dieser Weg benutzbar ist — ohne etwas hochzuladen.

    Für die Oberfläche: Eine Taste, die ins Leere führt, soll gar
    nicht erst angeboten werden.
    """
    if art == ORDNER:
        return bool(ziel) and Path(ziel).expanduser().is_dir()
    if art == RCLONE:
        return (shutil.which("rclone") is not None
                and bool(ziel) and ":" in ziel)
    if art == WEBDAV:
        if not isinstance(ziel, dict):
            return False
        return bool(ziel.get("server")) and bool(ziel.get("benutzer")) \
            and schluesselbund_da() \
            and passwort_holen(ziel["server"], ziel["benutzer"]) is not None
    return False
