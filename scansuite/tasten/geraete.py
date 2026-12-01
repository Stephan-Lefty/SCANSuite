"""Angeschlossene Scanner finden und ihrem Profil zuordnen."""

from dataclasses import dataclass

from . import profile as profile_modul
from .usb import GefundenesGeraet, UsbKontext


@dataclass(frozen=True)
class Scanner:
    """Ein erkannter Scanner samt der Information, wie seine Tasten zu lesen
    sind."""

    geraet: GefundenesGeraet
    profil: profile_modul.Profil

    @property
    def name(self):
        """Was in der Oberfläche stehen soll."""
        if self.geraet.modell:
            return self.geraet.modell
        return self.profil.bezeichnung

    @property
    def kennung(self):
        return self.geraet.kennung

    @property
    def tasten_bekannt(self):
        """Ob wir die Tasten dieses Geräts benennen können."""
        return bool(self.profil.tasten)

    def __str__(self):
        zusatz = "" if self.profil.bestaetigt else " (Profil ungeprüft)"
        return "%s [%s]%s" % (self.name, self.profil.kennung, zusatz)


def finde_scanner(kontext=None, nur_bekannte=False):
    """Alle Scanner auflisten, für die wir ein Profil haben.

    Mit `nur_bekannte=True` werden Geräte übergangen, die nur über die
    generische Rückfallebene laufen — deren Tastennamen kennen wir nicht.

    Wird kein Kontext übergeben, legt die Funktion einen eigenen an und
    schließt ihn wieder.
    """
    eigener = kontext is None
    kontext = kontext or UsbKontext()
    try:
        # **Selbst Angelerntes hat Vorrang.** Wer sein Gerät angelernt
        # hat, weiß besser, wie seine Tasten heißen, als eine Tabelle
        # aus einem fremden Quelltext.
        from .. import eigeneprofile
        eigene = eigeneprofile.lade()

        gefunden = []
        for geraet in kontext.geraete(
                hersteller_id=profile_modul.VENDOR_CANON):
            profil = eigene.get((geraet.hersteller_id, geraet.produkt_id))
            if profil is None:
                profil = profile_modul.profil_fuer(geraet.produkt_id,
                                                   geraet.hersteller_id)
            if nur_bekannte and not profil.produkte:
                continue
            gefunden.append(Scanner(geraet=geraet, profil=profil))
        return gefunden
    finally:
        if eigener:
            kontext.schliessen()
