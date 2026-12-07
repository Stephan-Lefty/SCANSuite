"""Angeschlossene Scanner finden und ihrem Profil zuordnen.

**Die Suche war bis zum 03.12.2026 auf Canon festgenagelt** — sie
fragte libusb nur nach Geräten mit der Herstellerkennung 0x04A9. Das
hatte zwei Seiten, und beide waren falsch:

*Zu eng.* Ein Epson- oder HP-Scanner wurde nie gefunden, obwohl das
Anlernen genau für unbekannte Geräte gebaut ist. Wer ein fremdes
Modell hat, kam gar nicht erst bis zum Anlernen.

*Zu weit.* Jedes Canon-Gerät galt als Scanner — eine Kamera, ein
Drucker ohne Scaneinheit. Und ohne den Herstellerfilter stünden
plötzlich Mäuse, Tastaturen und USB-Verteiler in der Liste; die
melden alle Interrupt-Ereignisse und sehen für SCANSuite zunächst
aus wie Tastenleisten.

Jetzt entscheidet die **USB-Klasse** der Interfaces: Was nur Audio,
Eingabe, Speicher, Video, Funk oder Verteiler ist, ist sicher kein
Scanner. Alles andere darf in die Liste — im Zweifel lieber ein Gerät
zu viel zur Auswahl stellen als den Scanner des Anwenders
verschweigen.
"""

import dataclasses
from dataclasses import dataclass

from . import profile as profile_modul
from .usb import GefundenesGeraet, UsbKontext

#: USB-Klassen, hinter denen sicher kein Scanner steckt.
#:
#: **Als Ausschluss-, nicht als Einschlussliste.** Scanner melden sich
#: höchst unterschiedlich: meist 255 (herstellereigen), manche 6
#: (Bildgerät), Multifunktionsgeräte zusätzlich 7 (Drucker). Eine
#: Liste der erlaubten Klassen würde das nächste Modell aussperren;
#: eine Liste der ausgeschlossenen lässt es durch.
KEIN_SCANNER = {
    1: "Audio",
    3: "Eingabegerät",
    8: "Massenspeicher",
    9: "USB-Verteiler",
    14: "Video",
    224: "Funk",
}

#: Wie die übrigen Klassen heißen — nur für die Anzeige.
#:
#: **Gerade die Scanner-Klassen gehören dazu.** Ohne sie stand in der
#: Geräteübersicht »Klasse 7, Klasse 255« ausgerechnet bei dem Gerät,
#: um das es geht. Wer eine Fehlersuche beginnt, soll lesen können,
#: was er sieht.
KLASSENNAMEN = {
    **KEIN_SCANNER,
    0: "je Interface",
    2: "Kommunikation",
    5: "Physik",
    6: "Bildgerät",
    7: "Drucker",
    10: "CDC-Daten",
    11: "Chipkarte",
    13: "Inhaltsschutz",
    15: "Gesundheit",
    16: "Audio/Video",
    17: "Faltanzeige",
    18: "USB-C-Brücke",
    220: "Diagnose",
    239: "Sammelgerät",
    254: "anwendungsspezifisch",
    255: "herstellereigen",
}


@dataclass(frozen=True)
class Scanner:
    """Ein erkannter Scanner samt der Information, wie seine Tasten zu lesen
    sind."""

    geraet: GefundenesGeraet
    profil: profile_modul.Profil

    sane_modell: str = ""
    """Wie SANE dieses Gerät nennt, falls bekannt.

    **Wird nachgetragen, nicht beim Finden gesetzt.** Die
    Geräteerkennung läuft über USB und kennt SANE nicht; erst wer das
    Gerät öffnet — der Dienst oder der Assistent bei der
    Betriebsartmessung — erfährt den Namen und reicht ihn über
    `mit_sane_modell()` nach.
    """

    def mit_sane_modell(self, modell):
        """Eine Kopie mit dem Namen, den SANE kennt."""
        if not modell or modell == self.sane_modell:
            return self
        return dataclasses.replace(self, sane_modell=modell.strip())

    @property
    def name(self):
        """Was in der Oberfläche stehen soll.

        **Der Name von SANE zuerst.** Ein Anwender mit einer CanoScan
        LiDE 35 las am 06.12.2026 »Canon PIXMA, allgemein« — sein
        Gerät gibt über USB keinen Modellnamen her, also griff die
        Bezeichnung des generischen Profils. Dass SANE es längst als
        »Canon LiDE 35/40/50« kannte, half nichts: Hier fragte
        niemand danach.

        Die Profilbezeichnung bleibt der letzte Ausweg. Sie benennt
        eine Geräteklasse, kein Gerät — und als Gerätename gezeigt
        behauptet sie ein Modell, das der Anwender nicht hat.
        """
        if self.sane_modell:
            return self.sane_modell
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

    @property
    def sicher_erkannt(self):
        """Ob dieses Gerät in einer Profiltabelle steht.

        **Der Unterschied gehört in die Oberfläche.** Ein Gerät mit
        eigenem Profil ist als Scanner bekannt; eines, das nur den
        Klassenfilter überstanden hat, könnte auch etwas anderes sein.
        Wer beides gleich darstellt, lässt den Anwender raten.
        """
        return bool(self.profil.produkte)

    @property
    def meldet_tasten(self):
        """Ob das Gerät überhaupt Tastendrücke schicken kann.

        Ohne Interrupt-Endpunkt in Richtung Rechner gibt es nichts zu
        hören — scannen ließe sich damit, aber die Tasten blieben
        stumm. Das soll die Oberfläche sagen können, statt den
        Anwender auf einen Tastendruck warten zu lassen, der nie
        ankommt.
        """
        return self.geraet.lauschstelle is not None

    def __str__(self):
        zusatz = "" if self.profil.bestaetigt else " (Profil ungeprüft)"
        return "%s [%s]%s" % (self.name, self.profil.kennung, zusatz)


def sicher_kein_scanner(geraet):
    """Steht hinter diesem Gerät sicher kein Scanner?

    Nur wenn **alle** Interfaces in `KEIN_SCANNER` stehen. Ein
    Multifunktionsdrucker meldet Drucker *und* herstellereigen — der
    soll nicht an seiner Druckerhälfte scheitern.

    Lässt sich die Beschreibung nicht lesen (keine Rechte, Gerät
    gerade belegt), ist die Antwort **nein**: Lieber ein Gerät zu viel
    zur Auswahl stellen als den Scanner des Anwenders verschweigen.
    """
    if not geraet.klassen:
        return False
    return set(geraet.klassen) <= set(KEIN_SCANNER)


def warum_kein_scanner(geraet):
    """Wofür SCANSuite dieses Gerät hält — für Protokoll und Fehlersuche."""
    namen = sorted(KEIN_SCANNER[k] for k in geraet.klassen
                   if k in KEIN_SCANNER)
    return " und ".join(namen) if namen else ""


def finde_scanner(kontext=None, nur_bekannte=False):
    """Alle Geräte auflisten, hinter denen ein Scanner stecken kann.

    Mit `nur_bekannte=True` bleiben nur Geräte übrig, die in einer
    Profiltabelle stehen — deren Tastennamen kennt SCANSuite. Alle
    anderen ließen sich anlernen.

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
        for geraet in kontext.geraete():
            if sicher_kein_scanner(geraet):
                continue

            profil = eigene.get((geraet.hersteller_id, geraet.produkt_id))
            if profil is None:
                profil = profile_modul.profil_fuer(geraet.produkt_id,
                                                   geraet.hersteller_id)
            if nur_bekannte and not profil.produkte:
                continue
            gefunden.append(Scanner(geraet=geraet, profil=profil))

        # **Bekannte zuerst.** Wer sein Gerät in der Liste sucht, soll
        # es oben finden und nicht zwischen Kandidaten.
        gefunden.sort(key=lambda s: (not s.sicher_erkannt,
                                     not s.meldet_tasten,
                                     s.name.casefold()))
        return gefunden
    finally:
        if eigener:
            kontext.schliessen()
