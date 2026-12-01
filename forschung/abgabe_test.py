#!/usr/bin/env python3
"""Kann SCANSuite das USB-Interface abgeben, scannen lassen und es
zurücknehmen?

Das ist die tragende Architekturfrage. Solange der Lauscher das Interface
hält, kann SANE das Gerät nicht öffnen — belegt am 01.12.2026. Ein Dienst,
der auf Tastendruck scannen soll, muss also abgeben können und danach
zuverlässig wieder übernehmen.

Geprüft wird der volle Zyklus:
    belegen -> lauschen -> freigeben -> scannen -> wieder belegen -> lauschen
"""

import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scansuite.tasten.geraete import finde_scanner       # noqa: E402
from scansuite.tasten.usb import UsbFehler, UsbKontext   # noqa: E402

SCANBEFEHL = [
    "scanimage", "--format=pnm", "--resolution", "75",
    "-x", "20", "-y", "20",
]


def sag(text):
    print("%s  %s" % (time.strftime("%H:%M:%S"), text), flush=True)


def kurz_lauschen(geraet, profil, sekunden):
    """Ein paar Sekunden lesen, nur um zu zeigen, dass es geht."""
    ende = time.monotonic() + sekunden
    runden = 0
    while time.monotonic() < ende:
        geraet.lies_interrupt(profil.endpunkt, zeitlimit_ms=500)
        runden += 1
    return runden


def scanversuch(geraetename):
    befehl = SCANBEFEHL + ["-d", geraetename]
    fertig = subprocess.run(befehl, capture_output=True, timeout=120)
    meldung = fertig.stderr.decode(errors="replace")
    meldung = "\n".join(z for z in meldung.splitlines() if "bjnp" not in z)
    return fertig.returncode, len(fertig.stdout), meldung.strip()


def main():
    scanner_liste = finde_scanner()
    if not scanner_liste:
        sag("Kein Scanner gefunden.")
        return 1
    scanner = scanner_liste[0]
    profil = scanner.profil
    sag("Scanner: %s" % scanner)

    # Der SANE-Name unterscheidet sich vom USB-Namen. Über die Seriennummer
    # lässt er sich zusammensetzen, wie das pixma-Backend ihn bildet.
    sane_name = "pixma:%04X%04X_%s" % (
        scanner.geraet.hersteller_id, scanner.geraet.produkt_id,
        scanner.geraet.seriennummer)
    sag("SANE-Name: %s" % sane_name)

    with UsbKontext() as kontext:
        geraet = kontext.oeffne(scanner.geraet.hersteller_id,
                                scanner.geraet.produkt_id)
        try:
            sag("1. Interface belegen")
            geraet.belege(profil.schnittstelle)
            runden = kurz_lauschen(geraet, profil, 2)
            sag("   gelauscht, %d Runden, keine Störung" % runden)

            sag("2. Scan versuchen, WÄHREND das Interface belegt ist")
            code, bytes_, meldung = scanversuch(sane_name)
            if code == 0:
                sag("   ÜBERRASCHUNG: Scan gelang trotz belegtem Interface "
                    "(%d Byte). Dann gibt es gar keinen Konflikt." % bytes_)
            else:
                sag("   wie erwartet gescheitert: %s" % meldung)

            sag("3. Interface freigeben")
            geraet.schliessen()
            sag("   freigegeben")

            sag("4. Scan ohne belegtes Interface")
            code, bytes_, meldung = scanversuch(sane_name)
            if code == 0:
                sag("   Scan gelungen, %d Byte empfangen" % bytes_)
            else:
                sag("   FEHLGESCHLAGEN: %s" % meldung)
                return 1

            sag("5. Interface zurücknehmen")
            geraet = kontext.oeffne(scanner.geraet.hersteller_id,
                                    scanner.geraet.produkt_id)
            geraet.belege(profil.schnittstelle)
            runden = kurz_lauschen(geraet, profil, 2)
            sag("   zurückgenommen, %d Runden gelauscht" % runden)

            sag("ERGEBNIS: Der Zyklus trägt. SCANSuite kann abgeben, "
                "scannen lassen und weiterlauschen.")
            return 0

        except UsbFehler as fehler:
            sag("FEHLER: %s" % fehler)
            return 1
        finally:
            geraet.schliessen()


if __name__ == "__main__":
    raise SystemExit(main())
