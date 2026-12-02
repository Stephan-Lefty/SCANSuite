"""Ein angelerntes Profil anderen zur Verfügung stellen.

Wer einen Scanner anlernt, den SCANSuite noch nicht kennt, hat Arbeit
investiert, von der alle etwas hätten. Dieses Modul bereitet das vor —
es **verschickt nichts**.

**Nichts geht ungefragt hinaus.** Ein Programm, das im Hintergrund
Daten ins Netz lädt, hat sein Vertrauen verspielt, auch wenn nichts
Persönliches darin steht. Hier entsteht nur ein Text; wer ihn
abschickt, ist ein Mensch, und er hat ihn vorher gesehen.

**Was darin steht, ist unverfänglich** — und das wird geprüft, nicht
behauptet: USB-Hersteller- und Produktkennung sind Modellkennungen,
die jedes Gerät desselben Typs trägt. Keine Seriennummer, kein
Benutzername, kein Pfad. `pruefe_unbedenklich()` sieht jedes Feld
daraufhin durch, bevor der Text entsteht.
"""

import json
import re
import urllib.parse

#: Wohin ein Profil gemeldet wird.
REPO = "Stephan-Lefty/SCANSuite"

#: Die Marke, unter der solche Meldungen im Repo laufen.
MARKE = "geraeteprofil"

#: Wohin ein Profil per Mail gehen kann — **der Weg ohne
#: GitHub-Konto**.
#:
#: Dieselbe Adresse steht ohnehin in jedem Commit dieses Repos; sie
#: hier zu nennen, legt nichts offen, was nicht schon offen wäre.
MAILADRESSE = "stephan-lefty@protonmail.com"

#: Der Betreff. Fest, damit sich die Zuschriften von selbst sortieren.
MAILBETREFF = "SCANSuite - neuer Scanner!"

#: Wie lang eine mailto-Adresse werden darf.
#:
#: Kürzer als bei einem Browser: Mailprogramme setzen eigene,
#: niedrigere Grenzen, und was darüber liegt, wird je nach Programm
#: stillschweigend abgeschnitten. Eine Meldung mit halbem Profil ist
#: schlimmer als keine — sie sieht vollständig aus.
HOECHSTLAENGE_MAILTO = 1900

#: Wie lang eine Adresse werden darf, die an einen Browser geht.
#:
#: Browser und Server setzen unterschiedliche Grenzen; 8000 Zeichen
#: trägt jeder, darüber wird es unsicher. Ein Profil mit fünf Tasten
#: braucht rund 1500 — Platz ist also reichlich, aber ein Gerät mit
#: dreißig Tasten und langen Namen soll nicht an einer abgeschnittenen
#: Adresse scheitern, von der niemand etwas merkt.
HOECHSTLAENGE_ADRESSE = 8000

#: Felder, in denen nichts Persönliches stehen darf — und wonach
#: gesucht wird. Die Muster sind absichtlich grob: Lieber einmal zu
#: oft nachfragen als eine Seriennummer veröffentlichen.
VERDAECHTIG = (
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "sieht aus wie eine "
     "Mailadresse"),
    (re.compile(r"(?:/home/|/Users/|C:\\\\Users)"), "enthält einen "
     "Pfad zu einem Benutzerordner"),
    (re.compile(r"https?://(?!github\.com)"), "enthält eine "
     "Internetadresse"),
    (re.compile(r"\b[A-Z]{2}\d{6,}\b"), "sieht aus wie eine "
     "Seriennummer"),
)

#: Welche Schlüssel überhaupt hinausgehen. **Eine Erlaubnisliste, keine
#: Verbotsliste**: Kommt dem Profilformat später ein Feld hinzu, landet
#: es nicht versehentlich mit im Netz.
ERLAUBTE_FELDER = (
    "hersteller_id", "produkt_id", "kennung", "bezeichnung", "art",
    "endpunkt", "schnittstelle", "anmerkung", "tasten",
)
ERLAUBTE_TASTENFELDER = ("code", "name", "knopf")


class NichtUnbedenklich(Exception):
    """Im Profil steht etwas, das nicht nach draußen gehört."""


def saubere_daten(daten):
    """Nur die Felder behalten, die hinausgehen dürfen."""
    rein = {k: v for k, v in daten.items() if k in ERLAUBTE_FELDER}
    rein["tasten"] = [
        {k: v for k, v in taste.items() if k in ERLAUBTE_TASTENFELDER}
        for taste in daten.get("tasten", [])
    ]
    return rein


def pruefe_unbedenklich(daten):
    """Nachsehen, ob etwas Persönliches im Profil steht.

    Gibt eine Liste von Beanstandungen zurück — leer heißt: in
    Ordnung. **Geprüft statt behauptet:** Dass im Profilformat nichts
    Persönliches vorgesehen ist, heißt nicht, dass nichts darin
    gelandet ist; `bezeichnung` und `anmerkung` kann jemand von Hand
    gefüllt haben.
    """
    beanstandet = []
    for schluessel, wert in sorted(daten.items()):
        if schluessel == "tasten":
            for nummer, taste in enumerate(wert or [], 1):
                beanstandet += [
                    "Taste %d (%s): %s" % (nummer, k, grund)
                    for k, grund in _durchsehen(taste)
                ]
            continue
        for grund in _gruende(wert):
            beanstandet.append("%s: %s" % (schluessel, grund))
    return beanstandet


def _durchsehen(zuordnung):
    for schluessel, wert in sorted(zuordnung.items()):
        for grund in _gruende(wert):
            yield schluessel, grund


def _gruende(wert):
    if not isinstance(wert, str):
        return
    for muster, grund in VERDAECHTIG:
        if muster.search(wert):
            yield grund


def als_text(daten):
    """Das Profil als JSON, wie es in die Meldung kommt.

    Wirft `NichtUnbedenklich`, wenn etwas beanstandet wurde — der
    Aufrufer soll das dem Benutzer zeigen, statt es stillschweigend zu
    entfernen. Was hier ausgefiltert würde, wüsste er sonst nicht.
    """
    rein = saubere_daten(daten)
    beanstandet = pruefe_unbedenklich(rein)
    if beanstandet:
        raise NichtUnbedenklich(
            "Im Profil steht etwas, das nicht veröffentlicht werden "
            "sollte:\n• " + "\n• ".join(beanstandet))
    return json.dumps(rein, indent=2, ensure_ascii=False, sort_keys=True)


def titel(daten):
    """Die Betreffzeile der Meldung."""
    name = (daten.get("bezeichnung") or "").strip() or "Unbekanntes Gerät"
    return "Geräteprofil: %s" % name


def rumpf(daten, fassung=""):
    """Der Text der Meldung, mit dem Profil darin.

    **Eine Fassung für alle Wege.** Erst gab es zwei — eine mit
    Markdown fürs Issue, eine knappe für die Mail. Damit zeigte der
    Dialog etwas anderes, als er verschickte, und genau das soll er
    nicht: »Hier steht alles, was hinausgehen würde« muss stimmen.

    Also Klartext, mit dem Profil in einem Codeblock. In einer Mail
    liest sich das sauber, und GitHub macht daraus von selbst eine
    gesetzte Darstellung.
    """
    name = (daten.get("bezeichnung") or "").strip() or "Unbekanntes Gerät"
    tasten = daten.get("tasten") or []
    aufzaehlung = "\n".join(
        "  %d. %s (Code 0x%02x)" % (n, t.get("name", "?"),
                                    int(t.get("code", 0)))
        for n, t in enumerate(tasten, 1)) or "  (keine Tasten erkannt)"

    return """\
Dieses Geräteprofil ist mit dem Anlernen in SCANSuite entstanden.

Gerät:        %s
USB-Kennung:  %04x:%04x

Tasten, in der Reihenfolge am Gerät (von links nach rechts):
%s

Bitte vor dem Übernehmen prüfen: Die Reihenfolge der Tasten ist eine
Zusage an die Oberfläche — sie nummeriert danach durch.

```json
%s
```
%s""" % (name,
         int(daten.get("hersteller_id", 0)), int(daten.get("produkt_id", 0)),
         aufzaehlung, als_text(daten),
         ("\nGemeldet mit SCANSuite %s.\n" % fassung) if fassung else "")


def issue_adresse(daten, fassung=""):
    """Eine Adresse, die im Browser ein vorbereitetes Issue öffnet.

    Gibt `""` zurück, wenn der Text zu lang für eine Adresse wird —
    dann bleibt der Weg über die Zwischenablage. **Lieber kein Knopf
    als einer, der eine abgeschnittene Meldung öffnet.**
    """
    adresse = "https://github.com/%s/issues/new?%s" % (REPO, urllib.parse.urlencode({
        "title": titel(daten),
        "body": rumpf(daten, fassung),
        "labels": MARKE,
    }))
    return adresse if len(adresse) <= HOECHSTLAENGE_ADRESSE else ""


def mail_adresse(daten, fassung=""):
    """Eine `mailto`-Adresse mit Betreff und Profil im Text.

    **Der Weg ohne GitHub-Konto.** Gibt `""` zurück, wenn der Text zu
    lang wird — dann bleibt »Als Datei speichern«, und die Datei lässt
    sich von Hand anhängen.
    """
    adresse = "mailto:%s?%s" % (MAILADRESSE, urllib.parse.urlencode({
        "subject": MAILBETREFF,
        "body": rumpf(daten, fassung),
    }))
    return adresse if len(adresse) <= HOECHSTLAENGE_MAILTO else ""


def dateiname(daten):
    """Ein Dateiname zum Speichern, ohne Überraschungen darin.

    **Auch Punkte fliegen raus, nicht nur Schrägstriche.** Ohne
    Schrägstrich ist ein Name zwar kein Pfad mehr, aber aus
    »../../etc/passwd« wurde »..-..-etc-passwd« — ein Name, der nichts
    zu suchen hat und auf manchem System Ärger macht. Die Bezeichnung
    kommt aus einem Feld, das jemand von Hand füllt; sie ist eine
    Eingabe und wird auch so behandelt.
    """
    name = (daten.get("bezeichnung") or "profil").strip()
    name = re.sub(r"[^\w-]+", "-", name, flags=re.UNICODE).strip("-_")
    return "%s.json" % (name or "profil")
