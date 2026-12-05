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
reads«. Für andere Treiber gilt das nicht, und die
SANE-Spezifikation kennt für Tasten **überhaupt keinen Standard**:
Jedes Backend macht es anders oder gar nicht.

Dieses Modul sagt vorher, was zu erwarten ist. **Es rät nicht, es
unterscheidet drei Fälle** — belegt, voraussichtlich nicht, und
unbekannt. Der dritte ist der häufigste und muss auch so heißen:
»unbekannt« ist eine ehrliche Auskunft, »geht nicht« wäre eine
Behauptung über Geräte, die niemand geprüft hat.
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

#: Treiber, bei denen nach Rückmeldungen **nichts** ankommt.
#:
#: Hier steht nur, was Anwender gemeldet haben — nicht, was ich
#: vermute. `genesys`: zwei CanoScan (LiDE 110 und LiDE 35), bei
#: beiden registrierte das Anlernen keinen einzigen Tastendruck. Der
#: Interrupt-Endpunkt ist im Gerät vorhanden und wird gefunden; er
#: liefert nur nichts.
MELDET_NICHTS = {
    "genesys": ("Zwei Anwender mit CanoScan-Geräten (LiDE 110, "
                "LiDE 35) haben gemeldet, dass kein Tastendruck "
                "ankommt."),
    "epson": ("Ein Anwender mit einem Epson 1240U hat gemeldet, dass "
              "keine Taste gefunden wird."),
}

#: Treiber, die SANE-Optionen für Tasten anbieten.
#:
#: **Noch nicht benutzt** — der zweite Weg ist nicht gebaut. Die
#: Angabe steht hier, weil sie die Auskunft genauer macht: Wer weiß,
#: dass sein Treiber die Tasten grundsätzlich kennt, wartet lieber
#: auf eine neue Fassung, als sein Gerät für kaputt zu halten.
UEBER_SANE = {
    "pixma": "button-1 und button-2 als Leseoptionen",
    "epson2": "nur »auf Tastendruck warten«, ohne zu unterscheiden",
}

#: Wie die Antwort ausfällt.
BELEGT = "belegt"
VORAUSSICHTLICH_NICHT = "voraussichtlich nicht"
UNBEKANNT = "unbekannt"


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
            "Tasten (%s). Ein zweiter Weg darüber ist in Arbeit."
            % UEBER_SANE[treiber])


def treiber_fuer_geraet(geraet, sane_geraete):
    """Welcher SANE-Treiber bedient dieses USB-Gerät?

    Zwei Wege, weil die Treiber ihre Namen verschieden bilden:

    *Über die USB-Kennung* — `pixma:04A91912` nennt Hersteller und
    Produkt. Das ist der sichere Weg, denn die Kennung ist eindeutig.

    *Über Bus und Adresse* — `genesys:libusb:001:003` nennt nur die
    Stelle am Bus. Weniger schön, weil sie sich beim Umstecken
    ändert, aber für den Augenblick der Abfrage ist sie richtig.

    Gibt den Treibernamen zurück oder None.
    """
    from .scannen.sane import usb_kennung_aus_sane_name

    kennung = (geraet.hersteller_id, geraet.produkt_id)
    stelle = (geraet.bus, geraet.adresse)

    for eintrag in sane_geraete or ():
        name = eintrag.get("name", "") if isinstance(eintrag, dict) \
            else str(eintrag)
        if usb_kennung_aus_sane_name(name) == kennung:
            return treiber_aus_sane_name(name)
        if bus_und_adresse(name) == stelle:
            return treiber_aus_sane_name(name)
    return None
