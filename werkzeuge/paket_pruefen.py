#!/usr/bin/env python3
"""Prüft ein *installiertes* SCANSuite, nicht den Quelltext.

**Muss außerhalb des Quellverzeichnisses laufen.** Darin findet Python
die Dateien im Repo, und die Prüfung sagt nichts über das Paket aus.
In MailBurg ist genau so das Wappen beim Anwender nie angekommen: Auf
einem Rechner mit Quelltext war alles grün, im Paket fehlte es.

Aufruf (aus einem beliebigen anderen Verzeichnis):

    cd /tmp && python3 /pfad/zu/werkzeuge/paket_pruefen.py
"""

import os
import sys
from pathlib import Path

#: Wo ein installiertes SCANSuite liegen darf.
#:
#: **Zwei gültige Fälle, nicht einer.** Das Debian-Paket legt alles
#: unter /usr ab, `install.sh` dagegen in die Benutzerumgebung. Ein
#: Prüfwerkzeug, das den zweiten Fall als Fehler meldet, entwertet
#: seine übrigen Befunde — in MailBurg ist genau das passiert.
def _erlaubte_orte():
    import os
    orte = ["/usr/", "/opt/"]
    daten = os.environ.get("XDG_DATA_HOME")
    orte.append(daten if daten else str(Path.home() / ".local" / "share"))
    return tuple(orte)


def _datenorte():
    """Wo Startmenü, AppStream und Symbole liegen dürfen."""
    import os
    orte = ["/usr/share", "/usr/local/share"]
    daten = os.environ.get("XDG_DATA_HOME")
    orte.append(daten if daten else str(Path.home() / ".local" / "share"))
    return orte

befunde = []


def pruefe(was, bedingung, hinweis=""):
    zeichen = "ok  " if bedingung else "FEHLT"
    print("%s  %s%s" % (zeichen, was, (" — " + hinweis) if hinweis else ""))
    if not bedingung:
        befunde.append(was)


def main():
    hier = Path.cwd()
    if (hier / "scansuite" / "__init__.py").is_file():
        print("Dieses Werkzeug misst im Quellverzeichnis die Arbeitskopie "
              "statt das Paket.\nBitte aus einem anderen Verzeichnis "
              "aufrufen, etwa /tmp.")
        return 2

    import scansuite
    from scansuite import bilder

    print("SCANSuite %s" % scansuite.__version__)
    ort = Path(scansuite.__file__).parent
    print("liegt in %s\n" % ort)

    pruefe("Das Paket liegt an einem Installationsort",
           str(ort).startswith(_erlaubte_orte()),
           "gefunden in %s" % ort)

    symbol = bilder.bestes_symbol()
    pruefe("Ein Symbol ist mitgeliefert", symbol is not None)
    if symbol:
        pruefe("Das Symbol kommt aus der Installation",
               str(symbol).startswith(_erlaubte_orte()), str(symbol))

    pruefe("Symbole in mehreren Größen", len(bilder.groessen()) >= 5,
           "%s" % bilder.groessen())

    # Je nach Installationsart liegen diese Dateien unter /usr oder in
    # der Benutzerumgebung. Gesucht wird an allen gültigen Orten.
    for teilpfad, zweck in (
        ("applications/org.scansuite.SCANSuite.desktop", "Startmenü"),
        ("metainfo/org.scansuite.SCANSuite.metainfo.xml",
         "Software-Verwaltung"),
        ("icons/hicolor/48x48/apps/scansuite.png", "Symbolthema"),
    ):
        gefunden = [o for o in _datenorte()
                    if os.path.isfile(os.path.join(o, teilpfad))]
        pruefe("%s (%s)" % (zweck, teilpfad), bool(gefunden),
               gefunden[0] if gefunden else
               "an keinem von %s" % ", ".join(_datenorte()))

    # **Die Geräteprofile sind Daten im Paket** - und Daten sind das,
    # was beim Paketieren am leichtesten liegenbleibt. Fehlen sie,
    # startet SCANSuite trotzdem und kennt einfach kein Gerät mehr:
    # Jeder Scanner sähe aus wie ein unbekannter, und niemand käme auf
    # die Idee, das an einer fehlenden Datei festzumachen.
    from scansuite.tasten import profile as profilmodul

    pruefe("Der Profilordner liegt im Paket",
           profilmodul.PROFILORDNER.is_dir(),
           str(profilmodul.PROFILORDNER))
    pruefe("Profile sind mitgeliefert",
           len(profilmodul.ALLE_PROFILE) >= 5,
           "%d gefunden" % len(profilmodul.ALLE_PROFILE))
    pruefe("Mindestens ein geprüftes Gerät ist dabei",
           bool(profilmodul.geprueft()),
           ", ".join(p.bezeichnung for p in profilmodul.geprueft()))
    pruefe("Die Profile kommen aus der Installation",
           str(profilmodul.PROFILORDNER).startswith(_erlaubte_orte()),
           str(profilmodul.PROFILORDNER))

    # **Auch die Oberfläche, nicht nur der Kern.** Bis zum 02.12.2026
    # prüfte die CI mit `scansuite --help` den Dienst ohne Fenster -
    # und der braucht QtNetwork nicht. Auf GuideOS brach SCANSuite
    # dann beim Start ab: »No module named 'PySide6.QtNetwork'«.
    # Gefunden hat es Stephan, nicht der grüne Lauf.
    #
    # Importieren reicht und braucht keine Anzeige; erst ein
    # QApplication() bräuchte eine. Genau der Import war das, was
    # fehlschlug.
    for modul in ("scansuite.ui.app", "scansuite.ui.einmalstart",
                  "scansuite.ui.fenster", "scansuite.ui.assistent",
                  "scansuite.ui.cloudseite", "scansuite.ui.sendefrage",
                  "scansuite.ui.beisteuern", "scansuite.ui.hilfe",
                  "scansuite.ui.tray"):
        try:
            __import__(modul)
            pruefe("Oberfläche: %s lädt" % modul, True)
        except Exception as fehler:
            pruefe("Oberfläche: %s lädt" % modul, False, str(fehler))

    # Die Kernmodule müssen sich laden lassen, ohne dass ein Scanner
    # da ist - auf einem Bauserver gibt es keinen.
    for modul in ("scansuite.tasten.profile", "scansuite.tasten.dekoder",
                  "scansuite.namen", "scansuite.einstellungen",
                  "scansuite.nachruesten"):
        try:
            __import__(modul)
            pruefe("Modul %s lädt" % modul, True)
        except Exception as fehler:
            pruefe("Modul %s lädt" % modul, False, str(fehler))

    print()
    if befunde:
        print("%d Befund(e): %s" % (len(befunde), ", ".join(befunde)))
        return 1
    print("Das Paket ist vollständig.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
