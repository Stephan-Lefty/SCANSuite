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
