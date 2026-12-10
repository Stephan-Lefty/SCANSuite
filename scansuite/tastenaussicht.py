"""Kann dieses Gerät seine Tasten überhaupt melden?

**Die Frage, die SCANSuite bisher nicht gestellt hat.** Es bot das
Anlernen jedem Gerät an, und wenn nichts kam, stand der Anwender vor
einem Fenster, das auf einen Tastendruck wartete, der nie ankommt.
Drei von vier Anwendern ist das am 04.12.2026 passiert.

Der Grund liegt tiefer als ein Fehler: SCANSuite liest die Tasten am
**USB-Interrupt-Endpunkt**, und das ist eine Entscheidung, die an
genau einem Gerät gemessen wurde. Die pixma-Dokumentation sagt
selbst, dass dieses Backend die Tasten so liest — »disabled on MAC
OS X due to darwin libusb not handling timeouts in usb interrupt
reads«. Für andere Treiber gilt das nicht.

**Korrektur vom 05.12.2026:** Hier stand, die SANE-Spezifikation
kenne für Tasten überhaupt keinen Standard. Das ist falsch. Es gibt
die Fähigkeitsfahne `SANE_CAP_HARD_SELECT` für Optionen, die der
Anwender am Gerät auslöst; `genesys` kennzeichnet damit vier Tasten,
in `scanimage` sichtbar als `[hardware]`. Was fehlt, ist nur eine
Vorschrift für die **Namen**. Die falsche Behauptung hat eine Woche
lang einen Alleingang begründet — siehe `tastensensor.py`.

Dieses Modul sagt vorher, was zu erwarten ist. **Es rät nicht, es
unterscheidet vier Fälle:**

*belegt* — jemand hat es an echter Hardware gesehen, auf einem der
beiden gebauten Wege.

*noch nicht gebaut* — der Treiber kann es, SCANSuite nicht. Der
ehrlichste Fall: Wer das liest, muss weder seine Installation prüfen
noch sein Gerät für untauglich halten.

*voraussichtlich nicht* — eine Rückmeldung ohne Erfolg liegt vor.

*unbekannt* — der häufigste, und er muss auch so heißen. »Unbekannt«
ist eine ehrliche Auskunft, »geht nicht« wäre eine Behauptung über
Geräte, die niemand geprüft hat.
"""

import re

#: Treiber, bei denen das Lesen am Interrupt-Endpunkt **belegt** ist.
#:
#: Nur, was jemand an echter Hardware gesehen hat. `pixma` steht hier,
#: weil die CanoScan LiDE 400 damit läuft und weil die Dokumentation
#: des Backends den Interrupt-Weg ausdrücklich nennt.
MELDET_TASTEN = {
    "pixma": "An der CanoScan LiDE 400 belegt.",
}

#: Treiber, die ihre Tasten über **SANE-Optionen** hergeben — belegt.
#:
#: Das ist ein anderer Weg als der Interrupt-Endpunkt, und für diese
#: Treiber der richtige. `genesys` steht hier, weil ein Anwender am
#: 05.12.2026 an einer CanoScan LiDE 35 gemessen hat: 25 Tastendrücke
#: in 60 Sekunden, alle vier Tasten einzeln unterschieden.
MELDET_UEBER_SANE = {
    "genesys": ("An einer CanoScan LiDE 35 gemessen — vier Tasten "
                "einzeln, über den Treiber statt über USB."),
}

#: Treiber, bei denen nach Rückmeldungen **nichts** ankommt.
#:
#: Hier steht nur, was Anwender gemeldet haben — nicht, was ich
#: vermute. **Derzeit ist die Liste leer**, und das ist eine gute
#: Nachricht: Für jeden Treiber, von dem eine Rückmeldung vorliegt,
#: gibt es einen Weg oder zumindest einen gemessenen Befund.
#:
#: **`genesys` stand hier und steht es nicht mehr.** Am Interrupt-Endpunkt meldet
#: es tatsächlich nichts — aber über SANE-Optionen schon, und das ist
#: seit 05.12.2026 belegt. Es in dieser Liste zu führen hieße, zwei
#: Anwendern zu sagen, ihr Gerät könne nichts, während es gerade
#: funktioniert. Siehe `MELDET_UEBER_SANE`.
#:
#: **`epson` stand hier falsch.** Der Eintrag berief sich auf einen
#: Anwender mit einem Epson Perfection 1240U — dessen Gerät läuft
#: aber über `epson2`, nicht über das alte `epson`. Für `epson`
#: selbst liegt damit keine Rückmeldung vor, und eine Behauptung
#: darüber wäre erfunden. Siehe `KANN_SCANSUITE_NOCH_NICHT`.
MELDET_NICHTS = {}

#: Treiber, deren Weg zu den Tasten **gemessen, aber nicht gebaut** ist.
#:
#: Der ehrlichste Fall von allen: Das Gerät kann es, SCANSuite nicht.
#: Wer das liest, weiß, dass er auf eine neue Fassung warten kann statt
#: sein Gerät für untauglich zu halten.
#:
#: `epson2` am 06.12.2026 belegt: Ein Anwender mit einem Epson
#: Perfection 1240U hat die Optionsliste geschickt. `wait-for-button`
#: ist vorhanden und setzbar (nicht `[inactive]`), eine Sensoroption
#: mit `[hardware]` gibt es dagegen nicht. Für dieses Gerät wäre das
#: Warten also der einzige Weg — und genau der ist im Dienst nicht
#: eingebaut, weil dort das Warten Teil des Scans ist. Siehe
#: `betriebsart.IM_DIENST`.
KANN_SCANSUITE_NOCH_NICHT = {
    "epson2": ("Dieser Treiber kann »warten, bis am Gerät gedrückt "
               "wird« — an einem Epson Perfection 1240U gemessen. "
               "SCANSuite beherrscht diesen Weg noch nicht; er "
               "unterscheidet keine einzelnen Tasten und verlangt "
               "einen anderen Ablauf als die beiden gebauten Wege."),
}

#: Treiber, die SANE-Optionen für Tasten anbieten.
#:
#: Die Angabe macht die Auskunft genauer: Wer weiß, dass sein Treiber
#: die Tasten grundsätzlich kennt, hält sein Gerät nicht für kaputt.
#:
#: **Nur als Vorschau gedacht.** Was wirklich geht, wird am offenen
#: Gerät gemessen (`betriebsart.moeglich`) — diese Tabelle ist der
#: Rückfall für den Fall, dass sich das Gerät nicht öffnen lässt.
#: Eine Tabelle weiß nichts über das Gerät, das gerade angesteckt
#: ist.
UEBER_SANE = {
    "pixma": ("»auf Tastendruck warten« (button-controlled); die "
              "Leseoptionen button-1 und button-2 sind im Backend "
              "defekt"),
    "epson2": "»auf Tastendruck warten«, ohne die Tasten zu unterscheiden",
    "genesys": ("vier Tasten als eigene Optionen — scan, file, email "
                "und copy"),
    "plustek": "die Tasten als eigene Optionen",
    "hp5590": "»auf Tastendruck warten«, ohne die Tasten zu unterscheiden",
}

#: Wie die Antwort ausfällt.
BELEGT = "belegt"
VORAUSSICHTLICH_NICHT = "voraussichtlich nicht"
UNBEKANNT = "unbekannt"

#: **Das Gerät kann es, SCANSuite nicht.**
#:
#: Ein eigenes Urteil, weil es weder »belegt« noch »geht nicht« ist.
#: Für den Anwender ist der Unterschied der wichtigste von allen: Er
#: muss weder seine Installation prüfen noch sein Gerät für untauglich
#: halten — es fehlt eine Fassung von SCANSuite.
NOCH_NICHT_GEBAUT = "noch nicht gebaut"


def treiber_aus_sane_name(name):
    """Welcher SANE-Treiber steckt hinter diesem Gerätenamen?

    Ein SANE-Name beginnt mit dem Backend: »genesys:libusb:001:003«,
    »pixma:04A91912«, »epson2:libusb:002:004«. Alles vor dem ersten
    Doppelpunkt ist der Treiber.
    """
    if not name or ":" not in name:
        return None
    treiber = name.split(":", 1)[0].strip().lower()
    return treiber or None


#: »genesys:libusb:001:003« — Bus und Gerätenummer, wie libusb sie
#: zählt. Darüber lässt sich ein SANE-Gerät einem USB-Gerät zuordnen,
#: auch wenn der Name keine Hersteller- und Produktkennung enthält.
LIBUSB_STELLE = re.compile(r"libusb:(\d{3}):(\d{3})")


def bus_und_adresse(name):
    """Bus und Adresse aus einem SANE-Namen, oder None.

    **Für die Treiber, die keine USB-Kennung in den Namen schreiben.**
    `pixma` tut es (»pixma:04A91912«), `genesys` nicht — dort steht
    die Stelle am Bus. Ohne diese Zuordnung ließe sich bei einem
    genesys-Gerät nicht sagen, welcher Treiber zu welchem USB-Gerät
    gehört.
    """
    treffer = LIBUSB_STELLE.search(name or "")
    if not treffer:
        return None
    return int(treffer.group(1)), int(treffer.group(2))


def aussicht(treiber):
    """Was von den Tasten dieses Treibers zu erwarten ist.

    Gibt ein Paar aus Urteil und Begründung zurück. Ohne Treibernamen
    ist die Antwort `UNBEKANNT` — und das ist richtig so: Nicht jedes
    Gerät, das SANE nicht kennt, ist tastenlos.
    """
    if not treiber:
        return UNBEKANNT, ("Der Treiber ist nicht bekannt — SANE "
                           "kennt dieses Gerät nicht.")
    treiber = treiber.lower()
    if treiber in MELDET_TASTEN:
        return BELEGT, MELDET_TASTEN[treiber]
    if treiber in MELDET_UEBER_SANE:
        # **Belegt, nur auf dem anderen Weg.** Für den Anwender ist
        # das dasselbe Ergebnis: Seine Tasten funktionieren.
        return BELEGT, MELDET_UEBER_SANE[treiber]
    if treiber in KANN_SCANSUITE_NOCH_NICHT:
        return NOCH_NICHT_GEBAUT, KANN_SCANSUITE_NOCH_NICHT[treiber]
    if treiber in MELDET_NICHTS:
        return VORAUSSICHTLICH_NICHT, MELDET_NICHTS[treiber]
    return UNBEKANNT, ("Für diesen Treiber liegt keine Rückmeldung "
                       "vor. Das Anlernen kann klappen oder nichts "
                       "finden.")


def satz_fuer(treiber):
    """Ein Satz für die Oberfläche, fertig zum Anzeigen."""
    urteil, grund = aussicht(treiber)
    name = treiber or "unbekannt"

    if urteil == BELEGT:
        return ("Ihr Gerät läuft über den Treiber »%s«. Dort ist das "
                "Lesen der Tasten belegt: %s" % (name, grund))

    if urteil == NOCH_NICHT_GEBAUT:
        # **Kein »liegt nicht an Ihnen«.** Dieser Satz gehört dorthin,
        # wo das Gerät schuld sein könnte. Hier ist klar, wer es ist:
        # SCANSuite. Das auszusprechen ist mehr wert als jede
        # Beruhigung.
        return ("**Ihr Gerät könnte seine Tasten melden — SCANSuite "
                "kann diesen Weg noch nicht gehen.** %s\n\n"
                "Es liegt also nicht an Ihrem Scanner und nicht an "
                "Ihrer Installation, sondern an SCANSuite. Eine "
                "Rückmeldung mit Ihrem Modell hilft bei der "
                "Entscheidung, ob sich der Einbau lohnt.\n\n"
                "Scannen können Sie in der Zwischenzeit vollständig: "
                "Auflösung, mehrseitige PDF, Texterkennung, Cloud und "
                "die Benennung nach Absender und Datum arbeiten "
                "unabhängig von den Tasten." % grund)

    if urteil == VORAUSSICHTLICH_NICHT:
        text = ("**Ihr Gerät läuft über den Treiber »%s«, und dort "
                "wird das Anlernen voraussichtlich nichts finden.** "
                "%s\n\n"
                "Das liegt nicht an Ihnen und nicht an Ihrem Scanner: "
                "SCANSuite liest die Tasten an einem "
                "USB-Interrupt-Endpunkt, und nicht jeder Treiber "
                "meldet sie dort. Sie können es trotzdem versuchen — "
                "kaputtgehen kann nichts." % (name, grund))
        return text + _sane_zusatz(name)

    return ("Ihr Gerät läuft über den Treiber »%s«. %s Wenn es bei "
            "Ihnen klappt — oder eben nicht —, ist eine Rückmeldung "
            "sehr willkommen." % (name, grund)) + _sane_zusatz(name)


def _sane_zusatz(treiber):
    """Was SANE selbst über die Tasten dieses Treibers weiß.

    **Gilt für jedes Urteil außer »belegt«.** Der Hinweis stand
    zuerst nur beim Urteil »voraussichtlich nicht« — und fehlte damit
    ausgerechnet dort, wo er am meisten hilft: Wer »unbekannt« liest
    und zugleich erfährt, dass SANE die Tasten kennt, weiß, dass sein
    Gerät nicht hoffnungslos ist.
    """
    if treiber not in UEBER_SANE:
        return ""
    return ("\n\nImmerhin: SANE selbst kennt bei diesem Treiber "
            "Tasten — %s. SCANSuite kann diesen Weg inzwischen "
            "gehen." % UEBER_SANE[treiber])


def sane_name_fuer_geraet(geraet, sane_geraete):
    """Unter welchem Namen SANE dieses USB-Gerät kennt.

    Zwei Wege, weil die Treiber ihre Namen verschieden bilden:

    *Über die USB-Kennung* — `pixma:04A91912` nennt Hersteller und
    Produkt. Das ist der sichere Weg, denn die Kennung ist eindeutig.

    *Über Bus und Adresse* — `genesys:libusb:001:003` nennt nur die
    Stelle am Bus. Weniger schön, weil sie sich beim Umstecken
    ändert, aber für den Augenblick der Abfrage ist sie richtig.

    **Der ganze Name wird gebraucht, nicht nur der Treiber**, um das
    Gerät zu öffnen und zu messen, was es hergibt.

    **Der Name wechselt, und zwar nicht zufällig.** Am 05.12.2026
    gemessen: Ist das USB-Interface frei, nennt `pixma` das Gerät
    `pixma:04A91912_ABCDEF` — mit Seriennummer. Hält SCANSuite das
    Interface, heißt dasselbe Gerät `pixma:04A91912`. Der Treiber
    kommt dann nicht an die Seriennummer heran und bildet den kurzen
    Namen.

    Daraus folgt zweierlei: **Gespeichert werden darf dieser Name
    nicht** — er gilt für den Augenblick der Abfrage. Und ein
    Vergleich zweier Namen aus verschiedenen Zuständen schlägt fehl,
    obwohl es dasselbe Gerät ist; deshalb wird hier über USB-Kennung
    und Busadresse zugeordnet und nicht über den Namen.

    (Zuerst stand hier »nach einem Neustart geändert«. Das war eine
    erfundene Ursache für eine richtige Beobachtung — nachgemessen
    mit belegtem und freiem Interface, zweimal reproduziert.)

    Gibt den Namen zurück oder None.
    """
    from .scannen.sane import usb_kennung_aus_sane_name

    kennung = (geraet.hersteller_id, geraet.produkt_id)
    stelle = (geraet.bus, geraet.adresse)

    for eintrag in sane_geraete or ():
        name = eintrag.get("name", "") if isinstance(eintrag, dict) \
            else str(eintrag)
        if usb_kennung_aus_sane_name(name) == kennung:
            return name
        if bus_und_adresse(name) == stelle:
            return name
    return None


def treiber_fuer_geraet(geraet, sane_geraete):
    """Welcher SANE-Treiber bedient dieses USB-Gerät?

    Gibt den Treibernamen zurück oder None; die Zuordnung macht
    `sane_name_fuer_geraet`.
    """
    name = sane_name_fuer_geraet(geraet, sane_geraete)
    return treiber_aus_sane_name(name) if name else None


def sane_modell_fuer(sane_name, sane_geraete):
    """Wie SANE ein Gerät nennt — »Canon LiDE 35/40/50«.

    **Nimmt den SANE-Namen, nicht das USB-Gerät.** Die erste Fassung
    ordnete über Bus und Adresse zu und griff bei einem Anwender
    nicht; warum, ließ sich ohne sein Gerät nicht klären. Wer diese
    Funktion ruft, hat den Namen aber ohnehin — er hat das Gerät damit
    gerade geöffnet. Eine zweite Zuordnung ist dann eine
    Fehlerquelle ohne Gegenwert.

    Leer, wenn der Name nicht in der Liste steht.
    """
    for eintrag in sane_geraete or ():
        if not isinstance(eintrag, dict):
            continue
        if eintrag.get("name", "") != sane_name:
            continue
        teile = [eintrag.get("hersteller", ""), eintrag.get("modell", "")]
        return " ".join(t for t in teile if t).strip()
    return ""
