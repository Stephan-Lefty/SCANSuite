"""Anbindung an libsane über ctypes.

Warum nicht python-sane: Das Paket liegt nicht auf jeder Distribution, und
wir brauchen ohnehin nur einen kleinen Ausschnitt. libsane selbst ist überall
da, wo überhaupt gescannt wird.

Warum nicht scanimage als Unterprozess: Jeder Aufruf kostet die
Geräteabfrage von rund vier Sekunden. Beim mehrseitigen PDF-Scan soll das
Gerät zwischen den Seiten offen bleiben — das ist nachweislich speicherstabil
(siehe forschung/messprotokoll.md).

Zwei Fallstricke, beide am 30.11.2026 gemessen:

1. `sane_get_devices()` muss vor `sane_open()` laufen. Das pixma-Backend baut
   seine Geräteliste erst dort auf; sonst scheitert das Öffnen mit
   SANE_STATUS_INVAL, also der wenig sprechenden Meldung "Invalid argument".
2. Eine offene Verbindung kostet keinen Speicher. Das frühere OOM-Problem kam
   vom wiederholten Öffnen, nicht vom Offenhalten.
"""

import ctypes
import ctypes.util
import functools
import logging
import threading

logger = logging.getLogger(__name__)

# SANE_Status
STATUS_GOOD = 0
STATUS_UNSUPPORTED = 1
STATUS_CANCELLED = 2
STATUS_DEVICE_BUSY = 3
STATUS_INVAL = 4
STATUS_EOF = 5
STATUS_JAMMED = 6
STATUS_NO_DOCS = 7
STATUS_COVER_OPEN = 8
STATUS_IO_ERROR = 9
STATUS_NO_MEM = 10
STATUS_ACCESS_DENIED = 11

# SANE_Action
AKTION_LESEN = 0
AKTION_SETZEN = 1
AKTION_AUTOMATISCH = 2

# SANE_Value_Type
TYP_BOOL = 0
TYP_INT = 1
TYP_FESTKOMMA = 2
TYP_STRING = 3
TYP_KNOPF = 4
TYP_GRUPPE = 5

# SANE_Frame
RAHMEN_GRAU = 0
RAHMEN_RGB = 1

# SANE_Capability
CAP_SOFT_SELECT = 1 << 0
CAP_HARD_SELECT = 1 << 1
CAP_SOFT_DETECT = 1 << 2
CAP_EMULATED = 1 << 3
CAP_AUTOMATIC = 1 << 4
CAP_INACTIVE = 1 << 5

MELDUNGEN = {
    STATUS_DEVICE_BUSY: "Der Scanner ist belegt. Läuft noch ein anderer "
                        "Scan, oder hält ein anderes Programm das Gerät?",
    STATUS_INVAL: "Ungültige Angabe. Oft heißt das in Wahrheit: Das Gerät "
                  "wurde nicht gefunden oder ist bereits belegt.",
    STATUS_COVER_OPEN: "Der Deckel steht offen.",
    STATUS_JAMMED: "Papierstau im Einzug.",
    STATUS_NO_DOCS: "Kein Blatt im Einzug.",
    STATUS_ACCESS_DENIED: "Zugriff verweigert. Reichen die Rechte am Gerät?",
    STATUS_IO_ERROR: "Ein- oder Ausgabefehler am Gerät.",
    STATUS_NO_MEM: "Dem Backend ist der Speicher ausgegangen.",
}


class SaneFehler(Exception):
    def __init__(self, text, status=None):
        self.status = status
        super().__init__(text)


class GeraetBelegt(SaneFehler):
    pass


class ScanAbgebrochen(SaneFehler):
    pass


def festkomma_zu_zahl(wert):
    """SANE_Fixed ist Festkomma mit 16 Nachkommabits."""
    return wert / 65536.0


def zahl_zu_festkomma(wert):
    return int(round(wert * 65536.0))


class SaneGeraetebeschreibung(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("vendor", ctypes.c_char_p),
        ("model", ctypes.c_char_p),
        ("type", ctypes.c_char_p),
    ]


class SaneBereich(ctypes.Structure):
    _fields_ = [
        ("min", ctypes.c_int),
        ("max", ctypes.c_int),
        ("quant", ctypes.c_int),
    ]


class _Einschraenkung(ctypes.Union):
    _fields_ = [
        ("string_list", ctypes.POINTER(ctypes.c_char_p)),
        ("word_list", ctypes.POINTER(ctypes.c_int)),
        ("range", ctypes.POINTER(SaneBereich)),
    ]


class SaneOptionsbeschreibung(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("title", ctypes.c_char_p),
        ("desc", ctypes.c_char_p),
        ("type", ctypes.c_int),
        ("unit", ctypes.c_int),
        ("size", ctypes.c_int),
        ("cap", ctypes.c_int),
        ("constraint_type", ctypes.c_int),
        ("constraint", _Einschraenkung),
    ]


class SaneParameter(ctypes.Structure):
    _fields_ = [
        ("format", ctypes.c_int),
        ("last_frame", ctypes.c_int),
        ("bytes_per_line", ctypes.c_int),
        ("pixels_per_line", ctypes.c_int),
        ("lines", ctypes.c_int),
        ("depth", ctypes.c_int),
    ]


def _binde(lib):
    v = ctypes.c_void_p
    i = ctypes.c_int

    lib.sane_init.argtypes = [ctypes.POINTER(i), v]
    lib.sane_init.restype = i
    lib.sane_exit.argtypes = []
    lib.sane_exit.restype = None

    lib.sane_get_devices.argtypes = [
        ctypes.POINTER(ctypes.POINTER(ctypes.POINTER(
            SaneGeraetebeschreibung))), i]
    lib.sane_get_devices.restype = i

    lib.sane_open.argtypes = [ctypes.c_char_p, ctypes.POINTER(v)]
    lib.sane_open.restype = i
    lib.sane_close.argtypes = [v]
    lib.sane_close.restype = None

    lib.sane_get_option_descriptor.argtypes = [v, i]
    lib.sane_get_option_descriptor.restype = ctypes.POINTER(
        SaneOptionsbeschreibung)

    lib.sane_control_option.argtypes = [v, i, i, v, ctypes.POINTER(i)]
    lib.sane_control_option.restype = i

    lib.sane_get_parameters.argtypes = [v, ctypes.POINTER(SaneParameter)]
    lib.sane_get_parameters.restype = i

    lib.sane_start.argtypes = [v]
    lib.sane_start.restype = i
    lib.sane_read.argtypes = [v, ctypes.POINTER(ctypes.c_ubyte), i,
                              ctypes.POINTER(i)]
    lib.sane_read.restype = i
    lib.sane_cancel.argtypes = [v]
    lib.sane_cancel.restype = None

    lib.sane_strstatus.argtypes = [i]
    lib.sane_strstatus.restype = ctypes.c_char_p
    return lib


def lade_libsane():
    pfad = ctypes.util.find_library("sane") or "libsane.so.1"
    try:
        lib = ctypes.CDLL(pfad)
    except OSError as fehler:
        raise SaneFehler(
            "libsane lässt sich nicht laden (%s). Auf Debian und Ubuntu liegt "
            "sie im Paket libsane1, auf Arch in sane." % fehler)
    return _binde(lib), pfad


#: Wie viele Sitzungen gerade offen sind, und die Sperre dazu.
#:
#: **SANE hat genau einen Zustand je Prozess.** `sane_init()` und
#: `sane_exit()` wirken global; die Spezifikation verlangt, dass nach
#: einem Init genau ein Exit kommt und dazwischen kein zweites Init.
#:
#: SCANSuite erzeugt `SaneSitzung` aber an sechs Stellen, und
#: mindestens drei davon können gleichzeitig laufen: der Dienst in
#: seinem Faden, der Scanfaden beim Testscan und die
#: Betriebsartmessung im Assistenten. Verließ eine davon ihren Block,
#: rief sie `sane_exit()` — und zog den anderen den Boden weg.
#:
#: Genau das haben zwei Anwender am 05./06.12.2026 als
#: Segmentierungsfehler gemeldet. Im Protokoll des einen steht
#: »Tasten über SANE gefunden« zweimal, unmittelbar vor dem Absturz:
#: zwei Sitzungen, eine davon beim Aufräumen.
#:
#: Deshalb wird gezählt. `sane_init()` läuft beim ersten Eintritt,
#: `sane_exit()` beim letzten Austritt.
_sitzungen = 0
_sitzungssperre = threading.Lock()

#: Eine Sperre um **jeden** Aufruf in die Bibliothek.
#:
#: **SANE ist nicht threadsicher, und das ist kein Versehen des
#: Backends.** Die Spezifikation verlangt von einem Backend keine
#: Reentranz; wer aus zwei Fäden gleichzeitig hineinruft, bekommt
#: undefiniertes Verhalten.
#:
#: Am 07.12.2026 auf dem Entwicklungsrechner reproduziert: vier Fäden,
#: die gleichzeitig `sane_get_devices()` auf **derselben** Sitzung
#: rufen, erzeugen einen Speicherauszug. Zuverlässig, bei jedem
#: Versuch.
#:
#: SCANSuite ruft aus drei Fäden hinein — dem Dienstfaden, dem
#: Scanfaden beim Testscan und dem Hauptfaden bei der
#: Betriebsartmessung. Zwei Anwender haben dort
#: Segmentierungsfehler gemeldet, und im Protokoll des einen steht
#: »Tasten über SANE gefunden« zweimal unmittelbar davor.
#:
#: **Die Sperre deckt auch den Scan ab**, und das ist Absicht: Während
#: gescannt wird, darf niemand sonst in die Bibliothek. Das Gerät ist
#: ohnehin belegt; wer wartet, verliert nichts, was er sonst bekommen
#: hätte.
_biblioteksperre = threading.RLock()


def _unter_sperre(f):
    """Jeden Aufruf in die Bibliothek serialisieren.

    Als Dekorator statt `with` in jeder Methode: So lässt sich an der
    Zeile darüber sehen, dass eine Methode in die Bibliothek ruft —
    und es ist schwerer, beim Hinzufügen einer neuen die Sperre zu
    vergessen.

    `RLock` und nicht `Lock`, weil Methoden sich gegenseitig rufen:
    `oeffne()` braucht `geraete()`, `setze()` braucht `optionen()`.
    Mit einer einfachen Sperre liefe das in eine Verklemmung.
    """
    @functools.wraps(f)
    def innen(*args, **kw):
        with _biblioteksperre:
            return f(*args, **kw)
    return innen


class SaneSitzung:
    """Eine SANE-Sitzung. Als Kontextverwalter zu benutzen.

    **Mehrere gleichzeitig sind erlaubt** — sie teilen sich den einen
    SANE-Zustand des Prozesses. Siehe `_sitzungen`.
    """

    def __init__(self):
        global _sitzungen

        self.lib, self.pfad = lade_libsane()
        with _sitzungssperre:
            # **`<= 0`, nicht `== 0`.** Ein Zähler, der durch einen
            # Fehler ins Negative gerutscht ist, hätte sonst die
            # Initialisierung verhindert — und diese Sitzung liefe
            # gegen ein nicht gestartetes SANE. Ein Test hat genau
            # das am 07.12.2026 gefunden.
            if _sitzungen <= 0:
                _sitzungen = 0
                version = ctypes.c_int(0)
                status = self.lib.sane_init(ctypes.byref(version), None)
                if status != STATUS_GOOD:
                    raise self._fehler("sane_init", status)
                v = version.value
                SaneSitzung._version = (
                    (v >> 24) & 0xFF, (v >> 16) & 0xFF, v & 0xFFFF)
            _sitzungen += 1
        self._bereit = True
        self.version = SaneSitzung._version
        self._geraeteliste_geholt = False

    #: Die Fassung der Bibliothek, einmal beim ersten Init gelesen.
    _version = (0, 0, 0)

    def _text(self, status):
        rueck = self.lib.sane_strstatus(status)
        grund = rueck.decode(errors="replace") if rueck else "Fehler %d" % status
        zusatz = MELDUNGEN.get(status)
        return "%s%s" % (grund, " — " + zusatz if zusatz else "")

    def _fehler(self, was, status):
        text = "%s: %s" % (was, self._text(status))
        if status == STATUS_DEVICE_BUSY:
            return GeraetBelegt(text, status)
        if status == STATUS_CANCELLED:
            return ScanAbgebrochen(text, status)
        return SaneFehler(text, status)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.beenden()
        return False

    def beenden(self):
        """Diese Sitzung schließen — `sane_exit()` nur bei der letzten.

        **Zweimal zu beenden darf nichts tun.** `__exit__` ruft diese
        Methode, und manche Stellen rufen sie zusätzlich von Hand;
        ohne `self._bereit` sänke der Zähler doppelt, und die nächste
        Sitzung liefe gegen ein beendetes SANE.
        """
        global _sitzungen

        if not self._bereit:
            return
        self._bereit = False
        with _sitzungssperre:
            _sitzungen -= 1
            if _sitzungen <= 0:
                _sitzungen = 0
                self.lib.sane_exit()

    @_unter_sperre
    def geraete(self):
        """Geräteliste abfragen.

        Muss einmal laufen, bevor `oeffne()` benutzt werden kann — sonst
        kennt das pixma-Backend den Gerätenamen nicht.
        """
        liste = ctypes.POINTER(ctypes.POINTER(SaneGeraetebeschreibung))()
        status = self.lib.sane_get_devices(ctypes.byref(liste), 0)
        if status != STATUS_GOOD:
            raise self._fehler("sane_get_devices", status)

        gefunden = []
        n = 0
        while liste[n]:
            d = liste[n].contents
            gefunden.append({
                "name": d.name.decode() if d.name else "",
                "hersteller": d.vendor.decode() if d.vendor else "",
                "modell": d.model.decode() if d.model else "",
                "art": d.type.decode() if d.type else "",
            })
            n += 1
        self._geraeteliste_geholt = True
        return gefunden

    @_unter_sperre
    def oeffne(self, name):
        """Ein Gerät öffnen. Holt bei Bedarf vorher die Geräteliste."""
        if not self._geraeteliste_geholt:
            # Ohne das scheitert sane_open beim pixma-Backend mit
            # "Invalid argument". Am 30.11.2026 gemessen.
            self.geraete()

        handle = ctypes.c_void_p()
        status = self.lib.sane_open(name.encode(), ctypes.byref(handle))
        if status != STATUS_GOOD:
            raise self._fehler("Gerät %r öffnen" % name, status)
        return ScanGeraet(self, handle, name)


class Option:
    """Eine Geräteoption, lesbar und oft auch setzbar."""

    def __init__(self, index, beschreibung):
        self.index = index
        b = beschreibung
        self.name = b.name.decode() if b.name else ""
        self.titel = b.title.decode() if b.title else ""
        self.beschreibung = b.desc.decode() if b.desc else ""
        self.typ = b.type
        self.einheit = b.unit
        self.groesse = b.size
        self.faehigkeiten = b.cap

    @property
    def setzbar(self):
        return bool(self.faehigkeiten & CAP_SOFT_SELECT) and not self.inaktiv

    @property
    def inaktiv(self):
        return bool(self.faehigkeiten & CAP_INACTIVE)

    def __repr__(self):
        return "<Option %s typ=%d%s>" % (
            self.name, self.typ, " inaktiv" if self.inaktiv else "")


class ScanGeraet:
    """Ein geöffnetes Scangerät."""

    def __init__(self, sitzung, handle, name):
        self._s = sitzung
        self._handle = handle
        self.name = name
        self._optionen = None

    # ---------------------------------------------------------- Optionen

    @_unter_sperre
    def optionen(self):
        """Alle Optionen des Geräts, nach Namen."""
        if self._optionen is not None:
            return self._optionen

        anzahl = ctypes.c_int(0)
        status = self._s.lib.sane_control_option(
            self._handle, 0, AKTION_LESEN, ctypes.byref(anzahl), None)
        if status != STATUS_GOOD:
            raise self._s._fehler("Optionszahl lesen", status)

        gefunden = {}
        for index in range(1, anzahl.value):
            zeiger = self._s.lib.sane_get_option_descriptor(
                self._handle, index)
            if not zeiger:
                continue
            option = Option(index, zeiger.contents)
            if option.name:
                gefunden[option.name] = option
        self._optionen = gefunden
        return gefunden

    @_unter_sperre
    def lies(self, name):
        """Den Wert einer Option lesen."""
        option = self.optionen().get(name)
        if option is None:
            raise SaneFehler("Das Gerät kennt keine Option %r" % name)

        if option.typ == TYP_STRING:
            puffer = ctypes.create_string_buffer(max(option.groesse, 2))
            status = self._s.lib.sane_control_option(
                self._handle, option.index, AKTION_LESEN, puffer, None)
            if status != STATUS_GOOD:
                raise self._s._fehler("Option %r lesen" % name, status)
            return puffer.value.decode(errors="replace")

        wort = ctypes.c_int(0)
        status = self._s.lib.sane_control_option(
            self._handle, option.index, AKTION_LESEN, ctypes.byref(wort), None)
        if status != STATUS_GOOD:
            raise self._s._fehler("Option %r lesen" % name, status)
        if option.typ == TYP_FESTKOMMA:
            return festkomma_zu_zahl(wort.value)
        if option.typ == TYP_BOOL:
            return bool(wort.value)
        return wort.value

    @_unter_sperre
    def setze(self, name, wert):
        """Eine Option setzen. Kümmert sich selbst um den richtigen Typ."""
        option = self.optionen().get(name)
        if option is None:
            raise SaneFehler("Das Gerät kennt keine Option %r" % name)
        if not option.setzbar:
            raise SaneFehler(
                "Option %r lässt sich nicht setzen%s"
                % (name, " (gerade inaktiv)" if option.inaktiv else ""))

        if option.typ == TYP_STRING:
            roh = str(wert).encode()
            puffer = ctypes.create_string_buffer(
                roh, max(option.groesse, len(roh) + 1))
            zeiger = ctypes.cast(puffer, ctypes.c_void_p)
        else:
            if option.typ == TYP_FESTKOMMA:
                zahl = zahl_zu_festkomma(float(wert))
            elif option.typ == TYP_BOOL:
                zahl = 1 if wert else 0
            else:
                zahl = int(wert)
            wort = ctypes.c_int(zahl)
            zeiger = ctypes.cast(ctypes.byref(wort), ctypes.c_void_p)

        info = ctypes.c_int(0)
        status = self._s.lib.sane_control_option(
            self._handle, option.index, AKTION_SETZEN, zeiger,
            ctypes.byref(info))
        if status != STATUS_GOOD:
            raise self._s._fehler("Option %r auf %r setzen" % (name, wert),
                                  status)

        # Das Backend darf Werte anpassen und andere Optionen umstellen.
        if info.value & 2:  # SANE_INFO_RELOAD_OPTIONS
            self._optionen = None
        return self.lies(name) if option.typ != TYP_KNOPF else None

    # ------------------------------------------------------------ Scannen

    def parameter(self):
        p = SaneParameter()
        status = self._s.lib.sane_get_parameters(self._handle,
                                                 ctypes.byref(p))
        if status != STATUS_GOOD:
            raise self._s._fehler("Scanparameter lesen", status)
        return p

    @_unter_sperre
    def scanne(self, blockgroesse=65536, abbruch=None):
        """Eine Seite einlesen.

        Gibt (Rohbytes, SaneParameter) zurück. Die Umwandlung in ein Bild
        macht `bild.py` — hier bleibt alles bei den nackten Daten.
        """
        status = self._s.lib.sane_start(self._handle)
        if status != STATUS_GOOD:
            raise self._s._fehler("Scan starten", status)

        try:
            p = self.parameter()
            teile = []
            puffer = (ctypes.c_ubyte * blockgroesse)()
            gelesen = ctypes.c_int(0)

            while True:
                if abbruch is not None and abbruch.is_set():
                    raise ScanAbgebrochen("Scan wurde abgebrochen",
                                          STATUS_CANCELLED)
                status = self._s.lib.sane_read(
                    self._handle, puffer, blockgroesse,
                    ctypes.byref(gelesen))
                if status == STATUS_EOF:
                    break
                if status != STATUS_GOOD:
                    raise self._s._fehler("Bilddaten lesen", status)
                if gelesen.value:
                    teile.append(bytes(puffer[:gelesen.value]))

            daten = b"".join(teile)
            logger.debug("Scan fertig: %d Byte, %dx%d, %d bpp, Format %d",
                         len(daten), p.pixels_per_line, p.lines, p.depth,
                         p.format)
            return daten, p
        finally:
            self._s.lib.sane_cancel(self._handle)

    @_unter_sperre
    def schliessen(self):
        if self._handle:
            self._s.lib.sane_close(self._handle)
            self._handle = ctypes.c_void_p()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.schliessen()
        return False


#: Woran sich ein Gerät erkennen lässt, das übers Netz angesprochen
#: wird. Die Backends benennen sich unterschiedlich; gemeinsam ist,
#: dass eine Adresse oder ein Rechnername im Gerätenamen steht.
NETZ_MERKMALE = ("escl:", "airscan:", "net:", "http://", "https://",
                 "hpaio:", "smfp:")


def ist_netzwerkgeraet(name):
    """Wird dieses SANE-Gerät übers Netz angesprochen?

    **Das entscheidet, ob SCANSuite seine Tasten lesen kann.** Über
    USB lauscht es am Interrupt-Endpunkt; ein Gerät im Netz hat
    keinen. Die Protokolle dafür — eSCL und AirScan — kennen gar
    kein Tastenereignis: Das Gerät kann dem Rechner nicht sagen,
    dass jemand am Bedienfeld gedrückt hat.

    Wer so ein Gerät hat, soll das lesen können, statt zu suchen,
    was bei ihm kaputt ist.
    """
    name = (name or "").lower()
    return any(merkmal in name for merkmal in NETZ_MERKMALE)


def usb_kennung_aus_sane_name(name):
    """Die USB-Kennung aus einem SANE-Namen, oder None.

    Viele Backends setzen sie hinein: »pixma:04A91912« meint
    04a9:1912. Damit lässt sich ein SANE-Gerät einem USB-Gerät
    zuordnen, ohne beide zu öffnen.
    """
    import re
    treffer = re.search(r"[:_]([0-9A-Fa-f]{4})([0-9A-Fa-f]{4})(?:_|$)",
                        name or "")
    if not treffer:
        return None
    return int(treffer.group(1), 16), int(treffer.group(2), 16)


def gefundene_geraete():
    """Was SANE kennt — ohne dass ein Fehler nach oben durchschlägt.

    Gibt eine Liste von Wörterbüchern zurück, leer bei jedem Problem.
    **Das ist für die Diagnose gedacht**, und die darf nicht an dem
    scheitern, was sie untersuchen soll: Hält SCANSuite gerade das
    USB-Interface, meldet SANE »Invalid argument«.
    """
    try:
        with SaneSitzung() as sitzung:
            return list(sitzung.geraete())
    except Exception as fehler:
        logger.info("SANE ließ sich nicht befragen: %s", fehler)
        return []


def sane_name_aus_usb(hersteller_id, produkt_id, seriennummer):
    """Den SANE-Gerätenamen aus den USB-Angaben bilden.

    Das pixma-Backend setzt ihn aus Hersteller- und Produktkennung und der
    Seriennummer zusammen. Am 01.12.2026 gegengeprüft: Für die LiDE 400 mit
    Seriennummer A1B2C3 ergibt sich pixma:04A91912_A1B2C3, genau so, wie
    `scanimage -L` das Gerät nennt.

    Spart die Geräteabfrage von rund vier Sekunden — gilt aber nur für pixma.
    """
    if not seriennummer:
        return None
    return "pixma:%04X%04X_%s" % (hersteller_id, produkt_id, seriennummer)
