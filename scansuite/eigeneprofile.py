"""Selbst angelernte Geräteprofile aufbewahren.

Ohne das wäre das Anlernen wertlos: Wer seinen Scanner einmal angelernt
hat, müsste es bei jedem Start wiederholen.

Die Profile liegen neben den Einstellungen in
`~/.config/scansuite/profile.json` und werden beim Erkennen eines
Geräts **vor** den mitgelieferten Profilen gefragt. Das ist Absicht:
Wer sein Gerät selbst angelernt hat, weiß besser, wie seine Tasten
heißen, als eine Tabelle, die aus einem fremden Quelltext stammt.
"""

import json
import logging
import os
import shutil
import tempfile
from pathlib import Path

from .einstellungen import konfigverzeichnis
from .tasten.profile import Profil, Taste

logger = logging.getLogger(__name__)

DATEINAME = "profile.json"

#: Fassung des Dateiformats. Wird sie erhöht, kann eine ältere Datei
#: gezielt umgesetzt werden, statt stillschweigend falsch gelesen.
FASSUNG = 1


def pfad():
    return konfigverzeichnis() / DATEINAME


def _als_dict(profil, produkt_id, hersteller_id):
    return {
        "hersteller_id": hersteller_id,
        "produkt_id": produkt_id,
        "kennung": profil.kennung,
        "bezeichnung": profil.bezeichnung,
        "art": profil.art,
        "endpunkt": profil.endpunkt,
        "schnittstelle": profil.schnittstelle,
        "anmerkung": profil.anmerkung,
        "tasten": [{"code": t.code, "name": t.name, "knopf": t.knopf}
                   for t in profil.tasten],
    }


def _aus_dict(daten):
    tasten = tuple(
        Taste(code=int(t["code"]), name=str(t["name"]),
              knopf=int(t.get("knopf", 1)))
        for t in daten.get("tasten", []))
    return Profil(
        kennung=str(daten.get("kennung", "angelernt")),
        bezeichnung=str(daten.get("bezeichnung", "Selbst angelernt")),
        art=str(daten.get("art", "tastenbyte")),
        produkte=(int(daten["produkt_id"]),),
        tasten=tasten,
        endpunkt=int(daten.get("endpunkt", 0x81)),
        schnittstelle=int(daten.get("schnittstelle", 0)),
        # **Nie bestätigt.** Angelernt heißt vom Benutzer gemessen, nicht
        # von uns geprüft — und das soll man dem Profil ansehen.
        bestaetigt=False,
        anmerkung=str(daten.get("anmerkung", "")),
    )


def lade():
    """Alle gespeicherten Profile, nach (Hersteller, Produkt).

    Bei jedem Problem kommt eine leere Sammlung zurück: Ein kaputtes
    Profil darf den Start nicht verhindern — ohne es greift einfach
    wieder das mitgelieferte.
    """
    datei = pfad()
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (json.JSONDecodeError, UnicodeDecodeError) as fehler:
        beiseite = datei.with_suffix(".json.kaputt")
        logger.error(
            "Die angelernten Profile in %s sind unlesbar (%s). Die Datei "
            "wird als %s beiseitegelegt.", datei, fehler, beiseite.name)
        try:
            shutil.move(str(datei), str(beiseite))
        except OSError:
            pass
        return {}
    except OSError as fehler:
        logger.error("Profile nicht lesbar: %s", fehler)
        return {}

    if not isinstance(daten, dict):
        return {}
    if daten.get("fassung") != FASSUNG:
        logger.warning("Profildatei hat Fassung %r, erwartet wird %d — "
                       "sie wird übergangen.", daten.get("fassung"), FASSUNG)
        return {}

    gefunden = {}
    for eintrag in daten.get("profile", []):
        try:
            schluessel = (int(eintrag["hersteller_id"]),
                          int(eintrag["produkt_id"]))
            gefunden[schluessel] = _aus_dict(eintrag)
        except (KeyError, TypeError, ValueError) as fehler:
            logger.warning("Ein Profil wird übergangen: %s", fehler)
    return gefunden


def speichere(profil, hersteller_id, produkt_id):
    """Ein angelerntes Profil ablegen und das vorherige ersetzen."""
    vorhandene = lade()
    vorhandene[(hersteller_id, produkt_id)] = profil

    inhalt = {
        "fassung": FASSUNG,
        "profile": [
            _als_dict(p, produkt_id=pid, hersteller_id=hid)
            for (hid, pid), p in sorted(vorhandene.items())
        ],
    }

    datei = pfad()
    datei.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(inhalt, indent=2, ensure_ascii=False)

    # Erst vollständig schreiben, dann umbenennen - sonst bleibt bei
    # einem Absturz eine halbe Datei zurück.
    griff, zwischenname = tempfile.mkstemp(
        dir=str(datei.parent), prefix=".profile-", suffix=".json")
    try:
        with os.fdopen(griff, "w", encoding="utf-8") as f:
            f.write(text + "\n")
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


def profil_fuer(hersteller_id, produkt_id):
    """Das angelernte Profil zu diesem Gerät, oder None."""
    return lade().get((hersteller_id, produkt_id))


def vergiss(hersteller_id, produkt_id):
    """Ein angelerntes Profil wieder löschen.

    Danach gilt wieder das mitgelieferte — wer sich beim Anlernen
    vertan hat, soll zurückkönnen.
    """
    vorhandene = lade()
    if (hersteller_id, produkt_id) not in vorhandene:
        return False
    del vorhandene[(hersteller_id, produkt_id)]

    datei = pfad()
    inhalt = {
        "fassung": FASSUNG,
        "profile": [
            _als_dict(p, produkt_id=pid, hersteller_id=hid)
            for (hid, pid), p in sorted(vorhandene.items())
        ],
    }
    datei.write_text(json.dumps(inhalt, indent=2, ensure_ascii=False) + "\n",
                     encoding="utf-8")
    return True
