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

from pathlib import Path

from . import aktionen as aktionen_modul
from . import einstellungen as einstellungen_modul
from . import namen
from . import texterkennung
from .dienst import Dienst
from .melden import Benachrichtiger
from .tasten.geraete import finde_scanner
from .tasten.usb import UsbFehler

logger = logging.getLogger(__name__)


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
        print("  %-22s %-8s  ->  %s" % (taste.name, taste.codetext,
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

    # **Zum Schluss**, weil sich die Auskunft auf die Liste darüber
    # bezieht: Welcher Treiber bedient welches Gerät, und was heißt
    # das für die Tasten.
    _tastenaussicht_zeigen(usb_geraete, geraete)


def _betriebsart_messen(usb_geraet, sane_name):
    """Das Gerät öffnen und fragen, was es hergibt.

    Gibt `(wege, tasten, warteoption)` zurück, oder `None`, wenn es
    sich nicht öffnen lässt — meistens, weil SCANSuite selbst läuft
    und es hält. Dann bleibt nur die Treibertabelle, und das sagt die
    Ausgabe auch so.

    **Alles passiert im offenen Block.** Die Verbindung wieder
    zuzumachen ist hier wichtiger als bequem: Solange sie steht,
    kommt kein anderes Scanprogramm an das Gerät — und das wäre ein
    hoher Preis dafür, dass eine Auskunft auf dem Bildschirm steht.
    """
    from . import betriebsart, tastensensor, tastenwarten
    from .scannen import sane as sanemodul

    try:
        with sanemodul.SaneSitzung() as sitzung:
            with sitzung.oeffne(sane_name) as offen:
                return (betriebsart.moeglich(usb_geraet, offen),
                        tastensensor.tasten(offen),
                        tastenwarten.warteoption(offen))
    except Exception:
        logger.debug("Gerät %r nicht zu öffnen", sane_name, exc_info=True)
        return None


def _tastenaussicht_zeigen(usb_geraete, sane_geraete):
    """Sagen, auf welchem Weg SCANSuite an die Tasten kommt.

    **Die Auskunft, die bisher fehlte.** SCANSuite bot das Anlernen
    jedem Gerät an; kam nichts, stand der Anwender vor einem Fenster,
    das auf einen Tastendruck wartete, der nie ankommt. Drei von vier
    Anwendern ist das am 04.12.2026 passiert.

    **Seit 05.12.2026 wird gemessen statt geraten.** Die erste Fassung
    schlug die Aussicht in einer Treibertabelle nach — und eine
    Tabelle weiß nichts über das Gerät, das gerade angesteckt ist.
    Jetzt wird das Gerät geöffnet und gefragt; die Tabelle ist nur
    noch der Rückfall, wenn das nicht geht.

    Und: **Geräte ohne Interrupt-Endpunkt wurden übersprungen.** Also
    genau die, für die der Weg über den Treiber gebaut wurde.
    """
    from . import betriebsart, tastenaussicht

    if not sane_geraete:
        return

    zeilen = []
    for geraet in usb_geraete:
        treiber = tastenaussicht.treiber_fuer_geraet(geraet, sane_geraete)
        sane_name = tastenaussicht.sane_name_fuer_geraet(
            geraet, sane_geraete)
        name = geraet.modell or "%04x:%04x" % (
            geraet.hersteller_id, geraet.produkt_id)

        gemessen = (_betriebsart_messen(geraet, sane_name)
                    if sane_name else None)
        if gemessen is None:
            # Nur die Tabelle. Ohne Endpunkt und ohne Messung gibt es
            # nichts zu sagen, was nicht geraten wäre.
            if geraet.lauschstelle is None or treiber is None:
                continue
            urteil, grund = tastenaussicht.aussicht(treiber)
            zeilen.append((name, treiber, urteil, grund, None, True))
            continue

        wege, tasten, warteoption = gemessen
        zeilen.append((name, treiber or "?", betriebsart.name(wege[0]),
                       betriebsart.erklaerung(wege[0]).split("\n")[0],
                       (tasten, warteoption), False))

    if not zeilen:
        return

    print("\nWie kommt SCANSuite an die Tasten?")
    for name, treiber, urteil, grund, mess, geraten in zeilen:
        print("  %-24s Treiber %-10s %s%s"
              % (name[:24], treiber, urteil,
                 "  (geschätzt)" if geraten else ""))
        print("    %s" % grund)
        if mess:
            tasten, warteoption = mess
            if tasten:
                print("    Tasten über den Treiber: %s"
                      % ", ".join(sorted(tasten)))
            if warteoption:
                print("    Warteoption: %s" % warteoption)

    if any(geraten for *_, geraten in zeilen):
        print("\nWo »(geschätzt)« steht, ließ sich das Gerät nicht "
              "öffnen — meistens, weil\nSCANSuite läuft und es hält. "
              "Beenden Sie es und fragen Sie noch einmal, dann\nwird "
              "gemessen statt geschätzt.")

    if any(u == betriebsart.name(betriebsart.OHNE_TASTEN)
           for _, _, u, *_ in zeilen):
        print("\n**Das liegt nicht an Ihrem Scanner.** Nicht jeder "
              "Treiber gibt die Tasten\nher — weder am "
              "USB-Interrupt-Endpunkt noch als eigene Option. Das "
              "Scannen\nselbst ist davon nicht berührt: Auflösung, "
              "PDF, Texterkennung, Cloud und die\nBenennung aus dem "
              "Dokument arbeiten unabhängig von den Tasten.")


def brief_lesen(pfade, eigene_anschrift=()):
    """Zeigen, was SCANSuite aus einem Dokument herausliest.

    **Ein Messinstrument, keine Funktion für den Alltag.** Die
    Erkennung von Absender und Briefdatum ist eine Schätzung mit
    Punkten, und eine Schätzung lässt sich nur an echter Post
    einstellen. Ohne dieses Werkzeug müsste man zum Prüfen jedes Mal
    scannen, benennen lassen und den Dateinamen deuten — mit ihm
    stehen die Kandidaten samt Begründung auf dem Bildschirm.

    Gelesen wird aus PDF, Bild oder Textdatei. Eine Textdatei ist der
    schnelle Weg: Wer einen Brief einmal erkannt hat, kann an seinem
    Text beliebig oft prüfen, ohne tesseract erneut zu bemühen.
    """
    from . import briefkopf
    from . import seitenlage
    from .texterkennung import finde, text_aus_bild

    fehler = 0
    for pfad in pfade:
        pfad = Path(pfad)
        print("=" * 72)
        print(pfad.name)
        print("=" * 72)
        if not pfad.is_file():
            print("  Datei nicht gefunden.")
            fehler = 1
            continue

        # **Erst die Lage versuchen.** Ein deutscher Geschäftsbrief
        # ist genormt; wo das Datum steht, sagt mehr als jedes Wort
        # darin. Nur wenn keine Koordinaten zu holen sind — bei einer
        # Textdatei etwa —, bleibt der Text allein.
        vermessen = seitenlage.aus_datei(pfad)
        if vermessen:
            quelle = vermessen
            text = "\n".join(z.text for z in vermessen)
        elif pfad.suffix.lower() in (".txt", ".text"):
            text = pfad.read_text(encoding="utf-8", errors="replace")
            quelle = text
        elif pfad.suffix.lower() == ".pdf":
            text = _text_aus_pdf(pfad, finde)
            quelle = text
        else:
            text = text_aus_bild(pfad)
            quelle = text

        if not text.strip():
            print("  Kein Text erkannt. Ohne Text gibt es nichts zu "
                  "benennen — die Datei behielte ihren Namen.")
            fehler = 1
            continue

        alle = briefkopf.zeilen(quelle)
        print("\n  Erkannt: %d Zeilen%s. Die ersten zehn:"
              % (len(alle), " mit Lage" if vermessen else " ohne Lage"))
        for nummer, zeile in enumerate(alle[:10]):
            if zeile.vermessen:
                print("    %2d  [%3.0f%% von links, %3.0f%% von oben, "
                      "%.1f%% hoch]  %s"
                      % (nummer, 100 * zeile.links, 100 * zeile.oben,
                         100 * (zeile.hoehe or 0), zeile.text[:34]))
            else:
                print("    %2d  %s" % (nummer, zeile.text[:66]))

        brief = briefkopf.lies(quelle, eigene_anschrift=eigene_anschrift)

        print("\n  Absender — Kandidaten (Schwelle %d):"
              % briefkopf.SCHWELLE_ABSENDER)
        _kandidaten_zeigen(brief.absender_kandidaten,
                           briefkopf.SCHWELLE_ABSENDER)
        print("\n  Datum — Kandidaten (Schwelle %d):"
              % briefkopf.SCHWELLE_DATUM)
        _kandidaten_zeigen(brief.datum_kandidaten, briefkopf.SCHWELLE_DATUM)

        print()
        if brief.taugt:
            print("  ERGEBNIS  %s%s"
                  % (namen.aus_brief(brief.absender, brief.datum,
                                     genau=brief.datum_genau),
                     pfad.suffix))
        else:
            fehlt = []
            if not brief.absender:
                fehlt.append("Absender")
            if brief.datum is None:
                fehlt.append("Datum")
            print("  ERGEBNIS  kein Name — %s fehlt. Die Datei behielte "
                  "ihren bisherigen." % " und ".join(fehlt))
        print()
    return fehler


def _text_aus_pdf(pfad, finde):
    """Den Text eines PDF holen, ohne es zu verändern.

    **Zuerst die Textebene, die schon drin ist.** Ein PDF, das
    SCANSuite mit eingeschalteter Texterkennung geschrieben hat, trägt
    den Text bereits — `pdftotext` holt ihn in Millisekunden. Ihn neu
    zu erkennen hieße, dieselbe Arbeit zehn Sekunden pro Seite lang zu
    wiederholen, und zwar für ein *schlechteres* Ergebnis: Der
    vorhandene Text ist genau der, mit dem SCANSuite im Betrieb
    arbeitet. Wer beim Prüfen einen anderen liest, prüft das falsche.
    """
    import subprocess
    import tempfile

    vorhanden = _vorhandene_textebene(pfad)
    if vorhanden.strip():
        return vorhanden

    programm = finde("ocrmypdf")
    if programm is None:
        print("  ocrmypdf fehlt — ohne es ist aus einem PDF kein Text "
              "zu holen.")
        return ""
    with tempfile.TemporaryDirectory(prefix="scansuite-pruef-") as ordner:
        nebenbei = Path(ordner) / "text.txt"
        try:
            fertig = subprocess.run(
                [programm, "--language", "deu", "--sidecar", str(nebenbei),
                 "--output-type", "none", "--force-ocr", str(pfad), "-"],
                capture_output=True, timeout=900, check=False)
        except (OSError, subprocess.SubprocessError) as problem:
            print("  ocrmypdf scheiterte: %s" % problem)
            return ""
        if fertig.returncode != 0:
            print("  ocrmypdf scheiterte: %s"
                  % fertig.stderr.decode(errors="replace").strip()[:300])
            return ""
        try:
            return nebenbei.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""


def _vorhandene_textebene(pfad):
    """Die Textebene eines PDF auslesen, falls es eine hat.

    Leerer String, wenn `pdftotext` fehlt oder das PDF nur Bilder
    enthält. Beides ist kein Fehler — dann wird eben erkannt.
    """
    import shutil
    import subprocess

    programm = shutil.which("pdftotext")
    if programm is None:
        return ""
    try:
        fertig = subprocess.run(
            # **Ohne `-layout`.** Das erhält die Spalten des
            # Druckbilds und schiebt dafür Leerzeichen zwischen die
            # Wörter — aus »Stadtwerke GmbH« wird dann eine Zeile mit
            # dem Empfängerfeld daneben. Die Erkennung sucht Zeilen,
            # die *ein* Feld enthalten, nicht zwei nebeneinander.
            [programm, "-enc", "UTF-8", str(pfad), "-"],
            capture_output=True, timeout=120, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    if fertig.returncode != 0:
        return ""
    return fertig.stdout.decode("utf-8", errors="replace")


def _kandidaten_zeigen(kandidaten, schwelle):
    if not kandidaten:
        print("    (keine)")
        return
    for kandidat in kandidaten[:6]:
        marke = "->" if kandidat.punkte >= schwelle else "  "
        print("    %s %3d Punkte  Zeile %2d  %-28s %s"
              % (marke, kandidat.punkte, kandidat.zeile,
                 str(kandidat.wert)[:28], kandidat.grund[:60]))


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
    p.add_argument("--brief", metavar="DATEI", nargs="+",
                   help="zeigen, welcher Dateiname aus einem Dokument "
                        "entstünde (PDF, Bild oder Textdatei)")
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

    # Ebenfalls vor der Scannersuche: Geprüft wird an Dateien, die
    # schon da sind. Dafür muss kein Gerät angeschlossen sein.
    if args.brief:
        return brief_lesen(
            args.brief,
            eigene_anschrift=einstellungen_modul.lade().eigene_anschrift)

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
