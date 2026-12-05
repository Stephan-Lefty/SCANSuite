"""Tastenerkennung von der Kommandozeile prüfen.

    python3 -m scansuite.tasten              angeschlossene Scanner zeigen
    python3 -m scansuite.tasten --lausche    Tasten melden, bis Strg+C
"""

import argparse
import logging
import signal
import sys
import threading
import time

from .geraete import finde_scanner
from .lauscher import lausche_auf
from .usb import UsbFehler, UsbKontext


def zeige_scanner(scanner_liste):
    if not scanner_liste:
        print("Kein Scanner gefunden.")
        print("Hängt das Gerät am USB? Reichen die Rechte "
              "(Gruppe lp, scanner oder plugdev)?")
        return 1

    print("Gefundene Scanner:")
    for scanner in scanner_liste:
        print("  %s" % scanner)
        print("    Kennung:   %s" % scanner.kennung)
        print("    Profil:    %s (%s)"
              % (scanner.profil.bezeichnung, scanner.profil.kennung))
        print("    Endpunkt:  0x%02x an Interface %d"
              % (scanner.profil.endpunkt, scanner.profil.schnittstelle))
        if scanner.tasten_bekannt:
            print("    Tasten:    %s"
                  % ", ".join("%s (%s)" % (t.name, t.codetext)
                              for t in scanner.profil.tasten))
        else:
            print("    Tasten:    unbekannt, Codes werden durchgereicht")
        if not scanner.profil.bestaetigt:
            print("    Hinweis:   Dieses Profil ist an keinem Gerät geprüft.")
        if scanner.profil.anmerkung:
            print("    Anmerkung: %s" % scanner.profil.anmerkung)
    return 0


def lausche(scanner, kontext):
    abbruch = threading.Event()

    def aufhoeren(*_):
        print("\nWird beendet ...")
        abbruch.set()

    signal.signal(signal.SIGINT, aufhoeren)
    signal.signal(signal.SIGTERM, aufhoeren)

    print("Lausche an %s. Tasten drücken, Strg+C beendet." % scanner.name)
    begonnen = time.monotonic()

    def gemeldet(ereignis):
        print("  [%6.1fs] %-22s Code 0x%02x  Button-%d%s"
              % (time.monotonic() - begonnen, ereignis.name, ereignis.code,
                 ereignis.knopf, "" if ereignis.bekannt else "   UNBEKANNT"))

    zaehlwerk = lausche_auf(scanner, gemeldet, abbruch=abbruch,
                            kontext=kontext)
    print(zaehlwerk)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="python3 -m scansuite.tasten",
        description="Scannertasten erkennen und melden.")
    p.add_argument("--lausche", action="store_true",
                   help="auf Tastendrücke warten statt nur zu zeigen")
    p.add_argument("--ausfuehrlich", action="store_true",
                   help="Protokollmeldungen mit ausgeben")
    args = p.parse_args(argv)

    # Ohne das erscheinen die Treffer erst beim Beenden, sobald die Ausgabe
    # in eine Datei oder durch eine Pipe geht. Bei einem Werkzeug, mit dem
    # man Tasten ausprobiert, wäre das die denkbar schlechteste Eigenschaft.
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:  # pragma: no cover - nur bei exotischen Streams
        pass

    logging.basicConfig(
        level=logging.DEBUG if args.ausfuehrlich else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s")

    try:
        with UsbKontext() as kontext:
            scanner_liste = finde_scanner(kontext=kontext)
            if not args.lausche:
                return zeige_scanner(scanner_liste)
            if not scanner_liste:
                return zeige_scanner(scanner_liste)
            return lausche(scanner_liste[0], kontext)
    except UsbFehler as fehler:
        print("Fehler: %s" % fehler, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
