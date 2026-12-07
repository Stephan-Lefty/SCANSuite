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

**Zwei Wege zu den Tasten, seit 05.12.2026.** Der Dienst fragt beim
Start, was das Gerät hergibt, und wählt danach:

*Am USB-Interrupt-Endpunkt* — das Gerät meldet von selbst. Belegt für
den Treiber `pixma`.

*Über SANE-Sensoroptionen* — zyklisch gefragt, weil es dort kein
Melden gibt. Für `genesys`-Geräte der einzige Weg; siehe
`sensorlauscher.py`.

Der Wechsel ist in beiden Fällen derselbe, nur die Sperre ist eine
andere: beim ersten das USB-Interface, beim zweiten die
SANE-Verbindung.

**Und wenn beides nicht geht, läuft der Dienst nicht.** Bis zu diesem
Tag lauschte er auch an einem Endpunkt, der nie etwas melden kann —
drei Anwender saßen vor einem Programm, das auf Tastendrücke wartete,
die es nicht geben konnte. Jetzt sagt es das und beendet sich; alles
andere (Scannen, Texterkennung, Cloud, Benennung) arbeitet über das
Fenster weiter.
"""

import logging

from . import aktionen as aktionen_modul
from . import betriebsart
from .ausfuehrung import AktionGescheitert, Werkstatt
from .scannen import sane as sane_modul
from .scannen.bild import zu_bild
from .sensorlauscher import Sensorlauscher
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
        self.betriebsart = None
        """Auf welchem Weg die Tasten kommen — erst in `laufe()`
        bekannt, weil dafür das Gerät befragt werden muss."""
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

    def _warte_auf_sensortaste(self, sitzung, abbruch):
        """Dasselbe über SANE-Optionen — für Geräte ohne Interrupt.

        **Derselbe Wechsel wie beim USB-Weg, nur mit SANE.** Während
        gelauscht wird, ist das Gerät offen; zum Scannen muss es
        geschlossen sein. Der Lauscher gibt deshalb nach einem
        Ereignis zurück, und die Verbindung endet mit dem `with`.

        Gibt das Ereignis zurück, oder None, wenn in dieser Runde
        nichts kam. **None heißt hier nicht »aufhören«**, anders als
        beim USB-Weg: Der Lauscher kehrt planmäßig nach `RUNDE_S`
        zurück, damit das Gerät regelmäßig freikommt.
        """
        name = self._sane_name_ermitteln(sitzung)
        if not name:
            raise AktionGescheitert(
                "SANE findet den Scanner nicht mehr.")

        sammler = _BisZumEreignis(abbruch)
        with sitzung.oeffne(name) as geraet:
            lauscher = Sensorlauscher(geraet)
            if not lauscher.tasten:
                raise AktionGescheitert(
                    "Dieses Gerät meldet über den Treiber keine Tasten "
                    "mehr. Hat sich der Treiber geändert?")
            lauscher.lausche(sammler.merke, abbruch=sammler)
        return sammler.ereignis

    def _sane_name_ermitteln(self, sitzung):
        """Unter welchem Namen SANE den Scanner gerade kennt.

        **Der Name ist nicht konstant.** Am 05.12.2026 gemessen: Bei
        freiem USB-Interface heißt das Gerät `pixma:04A91912_<serie>`,
        bei belegtem `pixma:04A91912` — der Treiber kommt dann nicht
        an die Seriennummer. Gespeichert werden darf er also nicht.
        """
        if self._sane_name:
            return self._sane_name
        gefunden = [g["name"] for g in sitzung.geraete()
                    if not g["name"].startswith("v4l:")]
        return gefunden[0] if gefunden else None

    def _betriebsart_bestimmen(self, sitzung):
        """Auf welchem Weg dieses Gerät seine Tasten hergibt.

        **Einmal beim Start, nicht bei jeder Runde.** Die Auskunft
        kostet ein Öffnen des Geräts, und sie ändert sich nicht,
        solange dasselbe Gerät am selben Treiber hängt.

        Gemessen wird am offenen Gerät — nicht aus einer Treiberliste
        abgeleitet. Eine Liste weiß nichts über das Gerät, das gerade
        angesteckt ist.
        """
        name = self._sane_name_ermitteln(sitzung)
        if not name:
            return betriebsart.OHNE_TASTEN

        # **Den Namen nachtragen, den SANE kennt.** Geräte ohne
        # USB-Modellnamen hießen in der Oberfläche nach ihrem
        # generischen Profil — »Canon PIXMA, allgemein« bei einer
        # CanoScan LiDE 35.
        from .tastenaussicht import sane_modell_fuer
        self.scanner = self.scanner.mit_sane_modell(
            sane_modell_fuer(self.scanner.geraet, sitzung.geraete()))

        try:
            with sitzung.oeffne(name) as geraet:
                wege = betriebsart.moeglich_im_dienst(
                    self.scanner.geraet, geraet)
        except sane_modul.SaneFehler as fehler:
            # Das Gerät gab keine Auskunft. Dann bleibt der Weg, den
            # SCANSuite ohne SANE gehen kann.
            logger.info("Betriebsart nicht messbar: %s", fehler)
            wege = betriebsart.moeglich_im_dienst(
                self.scanner.geraet, None)

        gewaehlt = wege[0]
        logger.info("Betriebsart %s (möglich: %s)",
                    gewaehlt, ", ".join(wege))
        return gewaehlt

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

            self.betriebsart = self._betriebsart_bestimmen(sitzung)

            if self.betriebsart == betriebsart.OHNE_TASTEN:
                # **Kein Leerlauf.** Bis zum 05.12.2026 lauschte der
                # Dienst auch dann an einem Endpunkt, der nie etwas
                # meldet — drei Anwender saßen vor einem Programm, das
                # auf Tastendrücke wartete, die nicht kommen können.
                self.melde(
                    "%s gibt seine Tasten nicht her — Scannen über das "
                    "Fenster geht trotzdem." % self.scanner.name,
                    gut=False)
                return

            self.melde("Lausche an %s." % self.scanner.name)

            while abbruch is None or not abbruch.is_set():
                try:
                    if self.betriebsart == betriebsart.SENSORTASTEN:
                        ereignis = self._warte_auf_sensortaste(
                            sitzung, abbruch)
                        if ereignis is None:
                            # Runde planmäßig zu Ende, das Gerät war
                            # kurz frei. Weiterlauschen.
                            continue
                    else:
                        ereignis = self._warte_auf_taste(usb, abbruch)
                        if ereignis is None:
                            return
                except GeraetVerschwunden:
                    self.melde("Der Scanner wurde abgezogen.", gut=False)
                    return
                except UsbFehler as fehler:
                    self.melde("Zugriff auf den Scanner gescheitert: %s"
                               % fehler, gut=False)
                    return
                except AktionGescheitert as fehler:
                    self.melde(str(fehler), gut=False)
                    return

                self._handle(ereignis)

    def _handle(self, ereignis):
        """Die Aktion zu einem Tastendruck ausführen.

        Scheitert sie, läuft der Dienst weiter. Ein klemmender Drucker
        darf nicht dazu führen, dass die übrigen Tasten tot sind.
        """
        kennung = self.einstellungen.aktion_fuer(ereignis.code)
        aktion = aktionen_modul.aktion_fuer(kennung)
        # **`codetext`, nicht `code`.** Bei Sensortasten ist der Code
        # ein Name — ein »0x%02x« wäre ein TypeError mitten im
        # Protokoll und hätte den Tastendruck verschluckt. Ein
        # schlichtes »%s« verlor dafür die Hex-Schreibweise, in der
        # dieselben Codes in Treiberquellen stehen.
        logger.info("Taste %s (%s) -> %s",
                    ereignis.name, ereignis.codetext, aktion.name)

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
