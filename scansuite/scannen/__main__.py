"""Scannen von der Kommandozeile prüfen.

    python3 -m scansuite.scannen --liste
    python3 -m scansuite.scannen --ziel seite.png --aufloesung 150
    python3 -m scansuite.scannen --ziel heft.pdf --seiten 2
"""

import argparse
import logging
import sys
import time
from pathlib import Path

from .bild import speichere_pdf, zu_bild
from .sane import SaneFehler, SaneSitzung


def zeige_geraete(sitzung):
    geraete = sitzung.geraete()
    if not geraete:
        print("Kein Scanner gefunden.")
        return 1
    print("Gefundene Geräte:")
    for g in geraete:
        print("  %s" % g["name"])
        print("      %s %s (%s)" % (g["hersteller"], g["modell"], g["art"]))
    return 0


def zeige_optionen(geraet):
    print("Optionen von %s:" % geraet.name)
    for name, option in geraet.optionen().items():
        zustand = []
        if option.inaktiv:
            zustand.append("inaktiv")
        if not option.setzbar:
            zustand.append("nur lesbar")
        try:
            wert = geraet.lies(name) if not option.inaktiv else "—"
        except SaneFehler:
            wert = "?"
        print("  %-18s = %-14s %s"
              % (name, wert, "(%s)" % ", ".join(zustand) if zustand else ""))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="python3 -m scansuite.scannen",
        description="Scannen über die SANE-Anbindung von SCANSuite.")
    p.add_argument("--liste", action="store_true",
                   help="nur die gefundenen Geräte zeigen")
    p.add_argument("--optionen", action="store_true",
                   help="die Optionen des Geräts zeigen")
    p.add_argument("--geraet", help="SANE-Name, sonst das erste gefundene")
    p.add_argument("--ziel", type=Path, help="Zieldatei, .png oder .pdf")
    p.add_argument("--aufloesung", type=int, default=150)
    p.add_argument("--modus", default="Color",
                   help="Color, Gray oder Lineart")
    p.add_argument("--breite", type=float, default=None,
                   help="Breite in mm, sonst das Maximum")
    p.add_argument("--hoehe", type=float, default=None,
                   help="Höhe in mm, sonst das Maximum")
    p.add_argument("--seiten", type=int, default=1,
                   help="mehrere Seiten nacheinander, nur bei PDF sinnvoll")
    p.add_argument("--ausfuehrlich", action="store_true")
    args = p.parse_args(argv)

    try:
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:
        pass

    logging.basicConfig(
        level=logging.DEBUG if args.ausfuehrlich else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s")

    try:
        with SaneSitzung() as sitzung:
            print("SANE %d.%d.%d über %s"
                  % (sitzung.version + (sitzung.pfad,)))

            if args.liste:
                return zeige_geraete(sitzung)

            name = args.geraet
            if not name:
                geraete = sitzung.geraete()
                scanner = [g for g in geraete
                           if not g["name"].startswith("v4l:")]
                if not scanner:
                    print("Kein Scanner gefunden.")
                    return 1
                name = scanner[0]["name"]

            print("Gerät: %s" % name)
            with sitzung.oeffne(name) as geraet:
                if args.optionen:
                    return zeige_optionen(geraet)

                if not args.ziel:
                    print("Kein Ziel angegeben. --ziel seite.png")
                    return 1

                gesetzt = geraet.setze("resolution", args.aufloesung)
                print("Auflösung: %s dpi" % gesetzt)
                try:
                    print("Modus:     %s" % geraet.setze("mode", args.modus))
                except SaneFehler as fehler:
                    print("Modus nicht gesetzt: %s" % fehler)

                if args.breite is not None:
                    print("Breite:    %s mm" % geraet.setze("br-x",
                                                            args.breite))
                if args.hoehe is not None:
                    print("Höhe:      %s mm" % geraet.setze("br-y",
                                                            args.hoehe))

                seiten = []
                for n in range(args.seiten):
                    if args.seiten > 1:
                        input("Seite %d einlegen, dann Eingabetaste ..."
                              % (n + 1))
                    begonnen = time.monotonic()
                    daten, parameter = geraet.scanne()
                    dauer = time.monotonic() - begonnen
                    bild = zu_bild(daten, parameter)
                    seiten.append(bild)
                    print("Seite %d: %dx%d, %s, %d Byte, %.1f s"
                          % (n + 1, bild.size[0], bild.size[1], bild.mode,
                             len(daten), dauer))

                if args.ziel.suffix.lower() == ".pdf":
                    speichere_pdf(seiten, args.ziel,
                                  aufloesung=args.aufloesung)
                else:
                    seiten[0].save(args.ziel)
                print("Gespeichert: %s (%d Byte)"
                      % (args.ziel, args.ziel.stat().st_size))
                return 0

    except SaneFehler as fehler:
        print("Fehler: %s" % fehler, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
