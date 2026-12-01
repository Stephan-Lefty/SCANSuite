"""Der Dienst: lauschen, bei Tastendruck handeln, weiterlauschen.

**Der Kern ist ein Wechsel.** Solange SCANSuite das USB-Interface hält,
kann SANE das Gerät nicht öffnen — am 01.12.2026 gemessen: `scanimage`
scheitert dann mit »Invalid argument«. Für einen Scan muss das
Interface also abgegeben und danach zurückgenommen werden. Dass dieser
Zyklus trägt, ist belegt (forschung/abgabe_test.py).

Daraus folgt der Aufbau der Schleife: Der Rückruf des Lauschers merkt
sich das Ereignis nur und beendet das Lauschen. Ausgeführt wird
danach, wenn das Interface frei ist. Wer die Aktion im Rückruf
ausführte, hielte das Interface noch — und der Scan scheiterte.

Während eines Scans ist SCANSuite taub. Das ist hinnehmbar: Der
Scanner ist dann ohnehin beschäftigt.
"""

import logging

from . import aktionen as aktionen_modul
from .ausfuehrung import AktionGescheitert, Werkstatt
from .scannen import sane as sane_modul
from .scannen.bild import zu_bild
from .tasten.lauscher import Tastenlauscher
from .tasten.usb import GeraetVerschwunden, UsbFehler, UsbKontext

logger = logging.getLogger(__name__)


class _BisZumEreignis:
    """Beendet das Lauschen, sobald eine Taste kam — oder von außen."""

    def __init__(self, aussen):
        self.aussen = aussen
        self.ereignis = None

    def merke(self, ereignis):
        self.ereignis = ereignis

    def is_set(self):
        if self.ereignis is not None:
            return True
        return self.aussen is not None and self.aussen.is_set()


class Dienst:
    """Verbindet Tastenerkennung, Scannen und Aktionen."""

    def __init__(self, scanner, einstellungen, melde=None,
                 frage_senden=None):
        self.scanner = scanner
        self.einstellungen = einstellungen
        self.melde = melde or (lambda text, gut=True: None)
        self.frage_senden = frage_senden
        """Wie »Mail oder Cloud?« geklärt wird — siehe
        `scansuite/ui/sendefrage.py`. Ohne Oberfläche gibt es das
        nicht; dann wird abgelegt."""
        self.werkstatt = None
        self._sane_name = sane_modul.sane_name_aus_usb(
            scanner.geraet.hersteller_id,
            scanner.geraet.produkt_id,
            scanner.geraet.seriennummer)

    # -------------------------------------------------------------- Scan

    def _scanne_eine_seite(self, sitzung):
        """Eine Seite holen. Das USB-Interface muss frei sein."""
        name = self._sane_name
        if not name:
            # Ohne Seriennummer lässt sich der SANE-Name nicht bilden.
            # Dann hilft nur die Geräteliste.
            gefunden = [g["name"] for g in sitzung.geraete()
                        if not g["name"].startswith("v4l:")]
            if not gefunden:
                raise AktionGescheitert(
                    "SANE findet keinen Scanner. Hält ihn noch ein "
                    "anderes Programm?")
            name = gefunden[0]

        vorgaben = self.einstellungen.scan
        try:
            with sitzung.oeffne(name) as geraet:
                geraet.setze("resolution", vorgaben.aufloesung)
                try:
                    geraet.setze("mode", vorgaben.modus)
                except sane_modul.SaneFehler as fehler:
                    # Nicht jedes Gerät kennt jeden Modus. Lieber in der
                    # Vorgabe scannen als gar nicht.
                    logger.warning("Farbmodus %r nicht gesetzt: %s",
                                   vorgaben.modus, fehler)
                if vorgaben.breite_mm:
                    geraet.setze("br-x", vorgaben.breite_mm)
                if vorgaben.hoehe_mm:
                    geraet.setze("br-y", vorgaben.hoehe_mm)

                daten, parameter = geraet.scanne()
            return zu_bild(daten, parameter)
        except sane_modul.SaneFehler as fehler:
            raise AktionGescheitert("Der Scan ist gescheitert: %s"
                                    % fehler) from fehler

    # ----------------------------------------------------------- Schleife

    def _warte_auf_taste(self, usb, abbruch):
        """Interface belegen, lauschen, Interface wieder freigeben.

        Gibt das Tastenereignis zurück, oder None bei Abbruch.
        """
        sammler = _BisZumEreignis(abbruch)
        with usb.oeffne(self.scanner.geraet.hersteller_id,
                        self.scanner.geraet.produkt_id) as geraet:
            geraet.belege(self.scanner.profil.schnittstelle)
            lauscher = Tastenlauscher(geraet, self.scanner.profil)
            lauscher.lausche(sammler.merke, abbruch=sammler)
        # Hier ist das Interface frei - erst jetzt darf gescannt werden.
        return sammler.ereignis

    def laufe(self, abbruch=None):
        """Lauschen und handeln, bis abgebrochen wird."""
        with UsbKontext() as usb, sane_modul.SaneSitzung() as sitzung:
            # Einmal pro Dienstlauf, nicht pro Scan: Die Geraeteliste
            # kostet rund vier Sekunden, und ohne sie scheitert
            # sane_open beim pixma-Backend.
            sitzung.geraete()

            self.werkstatt = Werkstatt(
                self.einstellungen,
                scanne=lambda: self._scanne_eine_seite(sitzung),
                frage_senden=self.frage_senden)

            self.melde("Lausche an %s." % self.scanner.name)

            while abbruch is None or not abbruch.is_set():
                try:
                    ereignis = self._warte_auf_taste(usb, abbruch)
                except GeraetVerschwunden:
                    self.melde("Der Scanner wurde abgezogen.", gut=False)
                    return
                except UsbFehler as fehler:
                    self.melde("Zugriff auf den Scanner gescheitert: %s"
                               % fehler, gut=False)
                    return

                if ereignis is None:
                    return
                self._handle(ereignis)

    def _handle(self, ereignis):
        """Die Aktion zu einem Tastendruck ausführen.

        Scheitert sie, läuft der Dienst weiter. Ein klemmender Drucker
        darf nicht dazu führen, dass die übrigen Tasten tot sind.
        """
        kennung = self.einstellungen.aktion_fuer(ereignis.code)
        aktion = aktionen_modul.aktion_fuer(kennung)
        logger.info("Taste %s (0x%02x) -> %s",
                    ereignis.name, ereignis.code, aktion.name)

        if kennung == "nichts":
            self.melde("%s: keine Aktion zugeordnet." % ereignis.name)
            return

        self.melde("%s: %s …" % (ereignis.name, aktion.name))
        try:
            ergebnis = self.werkstatt.fuehre_aus(kennung)
        except AktionGescheitert as fehler:
            self.melde("%s: %s" % (ereignis.name, fehler), gut=False)
            return
        except Exception:
            logger.exception("Unerwarteter Fehler bei %r", kennung)
            self.melde("%s: unerwarteter Fehler, siehe Protokoll."
                       % ereignis.name, gut=False)
            return
        self.melde("%s: %s" % (ereignis.name, ergebnis))
