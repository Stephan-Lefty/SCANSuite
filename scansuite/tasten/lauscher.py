"""Am Interrupt-Endpunkt lauschen und bei jedem Tastendruck zurückrufen.

Warum nicht über SANE: Das pixma-Backend liefert nach dem Öffnen des Geräts
genau zwei Tastenereignisse und danach keines mehr. In update_button_state()
werden die Fahnen button-1/button-2 mit ihrem alten Wert vorbelegt und können
deshalb nur von 0 auf 1 steigen; die Begleitfelder werden nur geschrieben,
wenn sich eine Fahne gerade geändert hat. Für einen Dienst, der stundenlang
lauschen soll, ist das unbrauchbar. Belege in forschung/messprotokoll.md.

Der Lauscher nimmt sein Gerät als fertiges Objekt entgegen und spricht es nur
über `lies_interrupt()` an. Dadurch lässt er sich ohne Scanner prüfen.
"""

import logging
import time
from dataclasses import dataclass, field

from .dekoder import PaketZuKurz, dekodiere
from .usb import GeraetVerschwunden, UsbFehler, UsbKontext

logger = logging.getLogger(__name__)

# Nach so vielen Lesefehlern hintereinander geben wir auf. Einzelne Fehler
# kommen vor, eine Dauerstörung soll aber nicht endlos Last erzeugen.
FEHLER_HINTEREINANDER_MAX = 20

#: Wie lange nach einem Lesefehler gewartet wird, bevor es weitergeht.
#:
#: **Ohne Pause ist es eine heiße Schleife.** In Harrys Protokoll vom
#: 04.12.2026 standen alle zwanzig Fehler bei derselben Zeitangabe
#: (7,5 s): Ein Endpunkt, der sofort »Input/Output Error« liefert,
#: wartet nicht auf das Zeitlimit — die Schleife dreht mit voller
#: Geschwindigkeit und verbrennt eine Viertelsekunde lang einen
#: Rechenkern.
PAUSE_NACH_FEHLER_S = 0.2


@dataclass
class Zaehlwerk:
    """Was während des Lauschens zusammenkam — für Diagnose und Anzeige."""

    pakete: int = 0
    ereignisse: int = 0
    zeitueberschreitungen: int = 0
    fehler: int = 0
    zu_kurze_pakete: int = 0
    unbekannte_codes: int = 0
    begonnen: float = field(default_factory=time.monotonic)

    @property
    def laufzeit_s(self):
        return time.monotonic() - self.begonnen

    def __str__(self):
        return ("Pakete %d, Ereignisse %d, Zeitüberschreitungen %d, "
                "Fehler %d, Laufzeit %.1f s"
                % (self.pakete, self.ereignisse, self.zeitueberschreitungen,
                   self.fehler, self.laufzeit_s))


class Tastenlauscher:
    """Lauscht an einem Gerät und ruft bei jedem Tastendruck zurück."""

    def __init__(self, offenes_geraet, profil, zeitlimit_ms=1000,
                 endpunkt=None, pause_nach_fehler_s=PAUSE_NACH_FEHLER_S):
        self.geraet = offenes_geraet
        self.profil = profil
        self.zeitlimit_ms = zeitlimit_ms
        self.zaehlwerk = Zaehlwerk()
        self.pause_nach_fehler_s = pause_nach_fehler_s
        """**Im Test auf 0 setzen.** Zwanzig Fehlversuche mit je
        zwei Zehntelsekunden sind im Betrieb richtig und machen aus
        einem Testlauf von sechs Sekunden einen von fünfzehn."""
        self.endpunkt = endpunkt if endpunkt is not None else profil.endpunkt
        """Woher gelesen wird.

        **Die am Gerät ermittelte Stelle hat Vorrang vor dem Profil.**
        Jedes mitgelieferte Profil trägt Endpunkt 0x89 — abgeleitet
        von der einen CanoScan LiDE 400, an der entwickelt wurde. Für
        ein fremdes Gerät ist das geraten.

        Am 04.12.2026 von Harry gemeldet: Seine LiDE 110 wurde
        gefunden, das Lauschen scheiterte zwanzigmal hintereinander
        mit »Input/Output Error« an Endpunkt 0x89. SCANSuite liest die
        wirkliche Lauschstelle längst aus dem USB-Deskriptor — und
        hatte sie hier weggeworfen.
        """

    def _ein_durchgang(self, rueckruf):
        """Einmal lesen und gegebenenfalls zurückrufen.

        Gibt True zurück, wenn weitergelauscht werden soll.
        """
        paket = self.geraet.lies_interrupt(
            self.endpunkt, zeitlimit_ms=self.zeitlimit_ms)

        if paket is None:
            self.zaehlwerk.zeitueberschreitungen += 1
            return True

        self.zaehlwerk.pakete += 1

        try:
            ereignis = dekodiere(paket, self.profil)
        except PaketZuKurz as fehler:
            # Kein Grund abzubrechen: manche Geräte schicken auch kurze
            # Statuspakete, die uns schlicht nichts angehen.
            self.zaehlwerk.zu_kurze_pakete += 1
            logger.debug("Paket übergangen: %s", fehler)
            return True

        if ereignis is None:
            return True

        self.zaehlwerk.ereignisse += 1
        if not ereignis.bekannt:
            self.zaehlwerk.unbekannte_codes += 1
            logger.info(
                "Unbekannter Tastencode 0x%02x am Profil %r. Bitte melden, "
                "damit das Profil ergänzt werden kann. Paket: %s",
                ereignis.code, self.profil.kennung, ereignis.roh.hex(" "))

        rueckruf(ereignis)
        return True

    def lausche(self, rueckruf, abbruch=None, dauer_s=None):
        """Lauschen, bis abgebrochen wird.

        `rueckruf` wird mit einem `Tastenereignis` aufgerufen.
        `abbruch` ist ein Objekt mit `is_set()`, etwa ein threading.Event.
        `dauer_s` begrenzt die Laufzeit; None heißt unbegrenzt.

        Wirft der Rückruf eine Ausnahme, bricht das Lauschen nicht ab — sonst
        würde ein Fehler in einer einzelnen Aktion den ganzen Dienst
        stilllegen. Der Fehler wird protokolliert.
        """
        self.zaehlwerk = Zaehlwerk()
        ende = None if dauer_s is None else time.monotonic() + dauer_s
        fehler_hintereinander = 0
        sicherer_rueckruf = self._absichern(rueckruf)

        while True:
            if abbruch is not None and abbruch.is_set():
                logger.debug("Lauschen abgebrochen")
                break
            if ende is not None and time.monotonic() >= ende:
                break

            try:
                self._ein_durchgang(sicherer_rueckruf)
                fehler_hintereinander = 0
            except GeraetVerschwunden:
                logger.warning("Scanner wurde abgezogen, Lauschen beendet")
                raise
            except UsbFehler as fehler:
                self.zaehlwerk.fehler += 1
                fehler_hintereinander += 1
                logger.warning("Lesefehler (%d hintereinander): %s",
                               fehler_hintereinander, fehler)
                if fehler_hintereinander >= FEHLER_HINTEREINANDER_MAX:
                    logger.error(
                        "%d Lesefehler hintereinander, Lauschen beendet",
                        fehler_hintereinander)
                    raise
                if self.pause_nach_fehler_s:
                    time.sleep(self.pause_nach_fehler_s)

        return self.zaehlwerk

    @staticmethod
    def _absichern(rueckruf):
        def sicher(ereignis):
            try:
                rueckruf(ereignis)
            except Exception:
                logger.exception(
                    "Die Aktion zur Taste %r ist gescheitert. Es wird "
                    "weitergelauscht.", ereignis.name)
        return sicher


def lausche_auf(scanner, rueckruf, abbruch=None, dauer_s=None,
                zeitlimit_ms=1000, kontext=None):
    """Bequemer Weg: Gerät öffnen, lauschen, sauber wieder freigeben.

    `scanner` ist ein `geraete.Scanner`.
    """
    eigener = kontext is None
    kontext = kontext or UsbKontext()

    # **Was am Gerät steht, schlägt die Tabelle.** Jedes mitgelieferte
    # Profil trägt Schnittstelle 0 und Endpunkt 0x89 — abgeleitet von
    # der einen CanoScan LiDE 400, an der entwickelt wurde. SCANSuite
    # liest die wirkliche Lauschstelle beim Suchen aus dem
    # USB-Deskriptor; sie hier nicht zu benutzen hieß, bei jedem
    # fremden Gerät zu raten.
    stelle = scanner.geraet.lauschstelle
    schnittstelle = (stelle.schnittstelle if stelle is not None
                     else scanner.profil.schnittstelle)
    endpunkt = stelle.endpunkt if stelle is not None else None
    if stelle is not None and (
            stelle.schnittstelle != scanner.profil.schnittstelle
            or stelle.endpunkt != scanner.profil.endpunkt):
        logger.info(
            "Am Gerät gefunden: Interface %d, Endpunkt 0x%02x — das "
            "Profil nennt Interface %d, Endpunkt 0x%02x. Das Gerät "
            "gewinnt.", stelle.schnittstelle, stelle.endpunkt,
            scanner.profil.schnittstelle, scanner.profil.endpunkt)

    try:
        with kontext.oeffne(scanner.geraet.hersteller_id,
                            scanner.geraet.produkt_id) as geraet:
            geraet.belege(schnittstelle)
            lauscher = Tastenlauscher(geraet, scanner.profil,
                                      zeitlimit_ms=zeitlimit_ms,
                                      endpunkt=endpunkt)
            return lauscher.lausche(rueckruf, abbruch=abbruch,
                                    dauer_s=dauer_s)
    finally:
        if eigener:
            kontext.schliessen()
