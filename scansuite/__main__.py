"""SCANSuite von der Kommandozeile.

    python3 -m scansuite              Dienst starten, auf Tasten warten
    python3 -m scansuite --fenster    Einstellungen öffnen
    python3 -m scansuite --zeigen     nur sagen, was erkannt wurde
"""

import argparse
import logging
import signal
import sys
import threading
import time

from . import aktionen as aktionen_modul
from . import einstellungen as einstellungen_modul
from . import texterkennung
from .dienst import Dienst
from .melden import Benachrichtiger
from .tasten.geraete import finde_scanner
from .tasten.usb import UsbFehler


def _scanner_oder_meldung():
    try:
        gefunden = finde_scanner()
    except UsbFehler as fehler:
        print("Fehler beim Suchen: %s" % fehler, file=sys.stderr)
        return None
    if not gefunden:
        print("Kein Scanner gefunden.", file=sys.stderr)
        print("Hängt das Gerät am USB? Reichen die Rechte "
              "(Gruppe lp, scanner oder plugdev)?", file=sys.stderr)
        return None
    return gefunden[0]


def zeigen(scanner, einstellungen):
    print("Scanner:  %s" % scanner)
    print("Kennung:  %s" % scanner.kennung)
    print("Ablage:   %s" % einstellungen.ziel_pfad)
    print("Scannen:  %d dpi, %s"
          % (einstellungen.scan.aufloesung, einstellungen.scan.modus))

    lage = texterkennung.pruefe()
    print("Text:     %s" % lage.meldung)

    print("Tasten:")
    for taste in scanner.profil.tasten:
        kennung = einstellungen.aktion_fuer(taste.code)
        aktion = aktionen_modul.aktion_fuer(kennung)
        print("  %-22s 0x%02x  ->  %s" % (taste.name, taste.code,
                                          aktion.name))
    if not scanner.profil.bestaetigt:
        print("\nHinweis: Dieses Geräteprofil ist an keinem Gerät geprüft.")
    return 0


def geraete_zeigen():
    """Jedes USB-Gerät und was SCANSuite davon hält.

    **Für den Fall, dass ein Scanner nicht gefunden wird.** Ohne das
    bleibt nur Raten: Liegt es an den Rechten, an der Geräteklasse,
    am fehlenden Interrupt-Endpunkt? Hier steht es Gerät für Gerät.
    """
    from .tasten.geraete import (KLASSENNAMEN, sicher_kein_scanner,
                                 warum_kein_scanner)
    from .tasten.usb import UsbFehler, UsbKontext

    try:
        with UsbKontext() as kontext:
            alle = kontext.geraete()
    except UsbFehler as fehler:
        print("Die USB-Geräte ließen sich nicht auflisten: %s" % fehler)
        return 1

    print("%-11s  %-24s  %-26s  %s"
          % ("USB-Kennung", "Name", "Interface-Klassen", "Urteil"))
    kandidaten = 0
    for geraet in sorted(alle, key=lambda g: (g.hersteller_id,
                                              g.produkt_id)):
        klassen = ", ".join(
            KLASSENNAMEN.get(k, "Klasse %d" % k)
            for k in sorted(geraet.klassen)) or "nicht lesbar"
        if sicher_kein_scanner(geraet):
            urteil = "kein Scanner (%s)" % warum_kein_scanner(geraet)
        elif geraet.lauschstelle is None:
            urteil = "könnte scannen, meldet aber keine Tasten"
            kandidaten += 1
        else:
            urteil = "Kandidat — Tasten an Endpunkt 0x%02x" % \
                geraet.lauschstelle.endpunkt
            kandidaten += 1
        print("%04x:%04x    %-24s  %-26s  %s"
              % (geraet.hersteller_id, geraet.produkt_id,
                 (geraet.modell or "—")[:24], klassen[:26], urteil))

    print("\n%d Geräte, davon %d Kandidat(en)." % (len(alle), kandidaten))

    _sane_zeigen(alle)

    if not kandidaten:
        print("\nKein Kandidat am USB. Hängt der Scanner an und ist er\n"
              "eingeschaltet? Steht er oben als »kein Scanner«, obwohl\n"
              "er einer ist, melden Sie das bitte — dann stimmt die\n"
              "Klassenliste nicht.")
    return 0


def _sane_zeigen(usb_geraete):
    """Was SANE kennt — zum Vergleich mit dem, was am USB hängt.

    **Die häufigste Verwirrung überhaupt**: »scanimage findet mein
    Gerät, SCANSuite nicht.« Das kann zwei Gründe haben, und nur
    einer ist ein Fehler.

    Hängt das Gerät am USB und SANE sieht es, SCANSuite aber nicht,
    stimmt etwas nicht. Steht es dagegen im Netz, ist es kein
    Fehler, sondern die Bauart: SCANSuite liest Tasten am
    USB-Interrupt-Endpunkt, und den hat ein Netzgerät nicht.
    """
    from .scannen.sane import (gefundene_geraete, ist_netzwerkgeraet,
                               usb_kennung_aus_sane_name)

    print("\nWas SANE kennt (zum Scannen selbst):")
    geraete = gefundene_geraete()
    if not geraete:
        print("  Nichts — oder SANE war nicht zu sprechen. Läuft "
              "SCANSuite gerade?\n  Dann hält es das USB-Interface, und "
              "SANE meldet »Invalid argument«.")
        return

    am_usb = {(g.hersteller_id, g.produkt_id) for g in usb_geraete}
    netz = 0
    for geraet in geraete:
        name = geraet.get("name", "")
        bezeichnung = ("%s %s" % (geraet.get("hersteller", ""),
                                  geraet.get("modell", ""))).strip()
        if ist_netzwerkgeraet(name):
            netz += 1
            urteil = "im Netz — Tasten nicht lesbar"
        elif usb_kennung_aus_sane_name(name) in am_usb:
            urteil = "hängt am USB, oben gelistet"
        else:
            urteil = "lokal"
        print("  %-30s %-28s %s" % (name[:30], bezeichnung[:28], urteil))

    if netz:
        print("\n%d Gerät(e) im Netz. **Davon kann SCANSuite die Tasten\n"
              "nicht lesen** — und das ist kein Fehler, sondern die\n"
              "Bauart: Gelesen wird am USB-Interrupt-Endpunkt, den ein\n"
              "Netzgerät nicht hat. Die Protokolle dafür (eSCL, AirScan)\n"
              "kennen gar kein Tastenereignis; das Gerät kann dem Rechner\n"
              "nicht sagen, dass jemand an seinem Bedienfeld gedrückt\n"
              "hat.\n\n"
              "Scannen lässt sich damit trotzdem — mit scanimage, Simple\n"
              "Scan oder gscan2pdf." % netz)


def dienst_starten(scanner, einstellungen, still=False):
    abbruch = threading.Event()

    def aufhoeren(*_):
        print("\nWird beendet …", flush=True)
        abbruch.set()

    signal.signal(signal.SIGINT, aufhoeren)
    signal.signal(signal.SIGTERM, aufhoeren)

    begonnen = time.monotonic()
    # **Ohne das merkt niemand, dass der Dienst arbeitet.** Am
    # 01.12.2026 im Betrieb aufgefallen: Der Scan lief zwölf Sekunden
    # und schrieb eine 17-MB-Datei, am Bildschirm war nichts zu sehen.
    bote = Benachrichtiger(aktiv=not still)

    def melde(text, gut=True):
        print("[%7.1fs] %s%s" % (time.monotonic() - begonnen,
                                 "" if gut else "FEHLER: ", text),
              flush=True)
        # Ein laufender Vorgang bleibt stehen, bis das Ergebnis ihn
        # ersetzt — sonst verschwindet »Scannen …« nach sechs Sekunden
        # mitten im Scan und es sieht wieder nach nichts aus.
        bote.melde(text, dringend=not gut, bleibt=text.endswith("…"))

    print("Strg+C beendet. Tasten drücken.", flush=True)
    if not bote.verfuegbar and not still:
        print("Hinweis: notify-send fehlt, es gibt keine Meldungen auf "
              "dem Bildschirm.", flush=True)

    Dienst(scanner, einstellungen, melde=melde).laufe(abbruch)
    bote.schliessen()
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="python3 -m scansuite",
        description="Scannertasten belegen und ausführen.")
    p.add_argument("--fenster", action="store_true",
                   help="die Einstellungen öffnen")
    p.add_argument("--zeigen", action="store_true",
                   help="nur zeigen, was erkannt und eingestellt ist")
    p.add_argument("--geraete", action="store_true",
                   help="jedes USB-Gerät auflisten und warum es als "
                        "Scanner gilt oder nicht")
    p.add_argument("--still", action="store_true",
                   help="keine Meldungen auf dem Bildschirm")
    p.add_argument("--ausfuehrlich", action="store_true")
    args = p.parse_args(argv)

    try:
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:
        pass

    logging.basicConfig(
        level=logging.INFO if args.ausfuehrlich else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s")

    if args.fenster:
        from .ui.app import main as fenster_main
        return fenster_main([sys.argv[0]])

    # **Vor der Scannersuche.** Dieses Werkzeug ist genau für den
    # Fall gebaut, dass keiner gefunden wird — es darf nicht an
    # derselben Hürde scheitern.
    if args.geraete:
        return geraete_zeigen()

    scanner = _scanner_oder_meldung()
    if scanner is None:
        return 1

    einstellungen = einstellungen_modul.lade()
    if not einstellungen.tastenbelegung:
        einstellungen.tastenbelegung = \
            einstellungen_modul.standardbelegung(scanner.profil)

    if args.zeigen:
        return zeigen(scanner, einstellungen)
    return dienst_starten(scanner, einstellungen, still=args.still)


if __name__ == "__main__":
    sys.exit(main())
