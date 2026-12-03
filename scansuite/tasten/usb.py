"""Schmale Anbindung an libusb-1.0 über ctypes.

Bewusst kein pyusb: libusb-1.0 liegt auf jeder Linux-Installation, pyusb
dagegen nicht. Eine Abhängigkeit weniger, die bei der Paketierung für fremde
Distributionen Ärger machen könnte.

Hier steht nur, was SCANSuite wirklich braucht: Geräte auflisten, eines
öffnen, ein Interface belegen und am Interrupt-Endpunkt lesen.
"""

import ctypes
import ctypes.util

# Rückgabewerte von libusb, siehe libusb.h
ERFOLG = 0
FEHLER_IO = -1
FEHLER_ZUGRIFF = -3
FEHLER_KEIN_GERAET = -4
FEHLER_BELEGT = -6
FEHLER_ZEITUEBERSCHREITUNG = -7
FEHLER_UNTERBROCHEN = -10


class UsbFehler(Exception):
    """Ein libusb-Aufruf ist fehlgeschlagen."""

    def __init__(self, text, code=None):
        self.code = code
        super().__init__(text)


class GeraetBelegt(UsbFehler):
    """Ein anderes Programm hält das Interface."""


class ZugriffVerweigert(UsbFehler):
    """Die Rechte am Gerät reichen nicht."""


class GeraetVerschwunden(UsbFehler):
    """Das Gerät wurde abgezogen."""


def _passende_ausnahme(code, text):
    if code == FEHLER_BELEGT:
        return GeraetBelegt(text, code)
    if code == FEHLER_ZUGRIFF:
        return ZugriffVerweigert(text, code)
    if code == FEHLER_KEIN_GERAET:
        return GeraetVerschwunden(text, code)
    return UsbFehler(text, code)


#: bmAttributes, untere zwei Bit: 0 Control, 1 Isochron, 2 Bulk, 3 Interrupt
UEBERTRAGUNG_INTERRUPT = 3
UEBERTRAGUNG_MASKE = 0x03

#: Bit 7 von bEndpointAddress: gesetzt heißt »vom Gerät zum Rechner«.
RICHTUNG_EIN = 0x80


class Endpunktbeschreibung(ctypes.Structure):
    _fields_ = [
        ("bLength", ctypes.c_uint8),
        ("bDescriptorType", ctypes.c_uint8),
        ("bEndpointAddress", ctypes.c_uint8),
        ("bmAttributes", ctypes.c_uint8),
        ("wMaxPacketSize", ctypes.c_uint16),
        ("bInterval", ctypes.c_uint8),
        ("bRefresh", ctypes.c_uint8),
        ("bSynchAddress", ctypes.c_uint8),
        ("extra", ctypes.c_void_p),
        ("extra_length", ctypes.c_int),
    ]


class Schnittstellenbeschreibung(ctypes.Structure):
    _fields_ = [
        ("bLength", ctypes.c_uint8),
        ("bDescriptorType", ctypes.c_uint8),
        ("bInterfaceNumber", ctypes.c_uint8),
        ("bAlternateSetting", ctypes.c_uint8),
        ("bNumEndpoints", ctypes.c_uint8),
        ("bInterfaceClass", ctypes.c_uint8),
        ("bInterfaceSubClass", ctypes.c_uint8),
        ("bInterfaceProtocol", ctypes.c_uint8),
        ("iInterface", ctypes.c_uint8),
        ("endpoint", ctypes.POINTER(Endpunktbeschreibung)),
        ("extra", ctypes.c_void_p),
        ("extra_length", ctypes.c_int),
    ]


class Schnittstelle(ctypes.Structure):
    _fields_ = [
        ("altsetting", ctypes.POINTER(Schnittstellenbeschreibung)),
        ("num_altsetting", ctypes.c_int),
    ]


class Konfigurationsbeschreibung(ctypes.Structure):
    _fields_ = [
        ("bLength", ctypes.c_uint8),
        ("bDescriptorType", ctypes.c_uint8),
        ("wTotalLength", ctypes.c_uint16),
        ("bNumInterfaces", ctypes.c_uint8),
        ("bConfigurationValue", ctypes.c_uint8),
        ("iConfiguration", ctypes.c_uint8),
        ("bmAttributes", ctypes.c_uint8),
        ("MaxPower", ctypes.c_uint8),
        ("interface", ctypes.POINTER(Schnittstelle)),
        ("extra", ctypes.c_void_p),
        ("extra_length", ctypes.c_int),
    ]


class Geraetebeschreibung(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("bLength", ctypes.c_uint8),
        ("bDescriptorType", ctypes.c_uint8),
        ("bcdUSB", ctypes.c_uint16),
        ("bDeviceClass", ctypes.c_uint8),
        ("bDeviceSubClass", ctypes.c_uint8),
        ("bDeviceProtocol", ctypes.c_uint8),
        ("bMaxPacketSize0", ctypes.c_uint8),
        ("idVendor", ctypes.c_uint16),
        ("idProduct", ctypes.c_uint16),
        ("bcdDevice", ctypes.c_uint16),
        ("iManufacturer", ctypes.c_uint8),
        ("iProduct", ctypes.c_uint8),
        ("iSerialNumber", ctypes.c_uint8),
        ("bNumConfigurations", ctypes.c_uint8),
    ]


def _binde(lib):
    v = ctypes.c_void_p
    i = ctypes.c_int

    lib.libusb_init.argtypes = [ctypes.POINTER(v)]
    lib.libusb_init.restype = i
    lib.libusb_exit.argtypes = [v]
    lib.libusb_exit.restype = None

    lib.libusb_get_device_list.argtypes = [v, ctypes.POINTER(ctypes.POINTER(v))]
    lib.libusb_get_device_list.restype = ctypes.c_ssize_t
    lib.libusb_free_device_list.argtypes = [ctypes.POINTER(v), i]
    lib.libusb_free_device_list.restype = None

    lib.libusb_get_device_descriptor.argtypes = [
        v, ctypes.POINTER(Geraetebeschreibung)]
    lib.libusb_get_device_descriptor.restype = i

    lib.libusb_get_active_config_descriptor.argtypes = [
        v, ctypes.POINTER(ctypes.POINTER(Konfigurationsbeschreibung))]
    lib.libusb_get_active_config_descriptor.restype = i
    lib.libusb_free_config_descriptor.argtypes = [
        ctypes.POINTER(Konfigurationsbeschreibung)]
    lib.libusb_free_config_descriptor.restype = None

    lib.libusb_get_bus_number.argtypes = [v]
    lib.libusb_get_bus_number.restype = ctypes.c_uint8
    lib.libusb_get_device_address.argtypes = [v]
    lib.libusb_get_device_address.restype = ctypes.c_uint8

    lib.libusb_open.argtypes = [v, ctypes.POINTER(v)]
    lib.libusb_open.restype = i
    lib.libusb_open_device_with_vid_pid.argtypes = [
        v, ctypes.c_uint16, ctypes.c_uint16]
    lib.libusb_open_device_with_vid_pid.restype = v
    lib.libusb_close.argtypes = [v]
    lib.libusb_close.restype = None

    lib.libusb_get_string_descriptor_ascii.argtypes = [
        v, ctypes.c_uint8, ctypes.POINTER(ctypes.c_ubyte), i]
    lib.libusb_get_string_descriptor_ascii.restype = i

    lib.libusb_kernel_driver_active.argtypes = [v, i]
    lib.libusb_kernel_driver_active.restype = i
    lib.libusb_detach_kernel_driver.argtypes = [v, i]
    lib.libusb_detach_kernel_driver.restype = i
    lib.libusb_attach_kernel_driver.argtypes = [v, i]
    lib.libusb_attach_kernel_driver.restype = i

    lib.libusb_claim_interface.argtypes = [v, i]
    lib.libusb_claim_interface.restype = i
    lib.libusb_release_interface.argtypes = [v, i]
    lib.libusb_release_interface.restype = i

    lib.libusb_interrupt_transfer.argtypes = [
        v, ctypes.c_ubyte, ctypes.POINTER(ctypes.c_ubyte), i,
        ctypes.POINTER(i), ctypes.c_uint]
    lib.libusb_interrupt_transfer.restype = i

    lib.libusb_strerror.argtypes = [i]
    lib.libusb_strerror.restype = ctypes.c_char_p
    return lib


def lade_libusb():
    """libusb-1.0 laden und die benötigten Signaturen festlegen."""
    pfad = ctypes.util.find_library("usb-1.0") or "libusb-1.0.so.0"
    try:
        lib = ctypes.CDLL(pfad)
    except OSError as fehler:
        raise UsbFehler(
            "libusb-1.0 lässt sich nicht laden (%s). Auf Debian und Ubuntu "
            "liegt sie im Paket libusb-1.0-0, auf Arch in libusb." % fehler)
    return _binde(lib), pfad


class Lauschstelle:
    """Wo an einem Gerät Tastenereignisse zu holen sind."""

    def __init__(self, schnittstelle, endpunkt, paketgroesse):
        self.schnittstelle = schnittstelle
        self.endpunkt = endpunkt
        self.paketgroesse = paketgroesse

    def __repr__(self):
        return ("<Lauschstelle Interface %d, Endpunkt 0x%02x, %d Byte>"
                % (self.schnittstelle, self.endpunkt, self.paketgroesse))

    def __eq__(self, andere):
        return (isinstance(andere, Lauschstelle)
                and (self.schnittstelle, self.endpunkt)
                == (andere.schnittstelle, andere.endpunkt))


class GefundenesGeraet:
    """Ein angeschlossenes USB-Gerät, noch nicht geöffnet."""

    def __init__(self, hersteller_id, produkt_id, bus, adresse,
                 modell="", seriennummer="", lauschstelle=None,
                 klassen=frozenset()):
        self.hersteller_id = hersteller_id
        self.produkt_id = produkt_id
        self.bus = bus
        self.adresse = adresse
        self.modell = modell
        self.seriennummer = seriennummer
        self.lauschstelle = lauschstelle
        """Wo die Tasten zu holen sind, oder None - dann meldet das
        Gerät gar keine Interrupt-Ereignisse und hat keine Tasten."""
        self.klassen = frozenset(klassen)
        """Die USB-Klassen der Interfaces. Damit lässt sich eine Maus
        von einem Scanner unterscheiden - siehe `geraete.py`. Leer
        heißt: nicht lesbar, und dann wird nicht ausgeschlossen."""

    @property
    def kennung(self):
        """Stabile Kennung über An- und Abstecken hinweg, sofern das Gerät
        eine Seriennummer meldet."""
        if self.seriennummer:
            return "%04x:%04x:%s" % (self.hersteller_id, self.produkt_id,
                                     self.seriennummer)
        return "%04x:%04x@%d.%d" % (self.hersteller_id, self.produkt_id,
                                    self.bus, self.adresse)

    def __repr__(self):
        return "<GefundenesGeraet %s %s>" % (self.kennung, self.modell)


class UsbKontext:
    """Eine libusb-Sitzung. Als Kontextverwalter zu benutzen."""

    def __init__(self):
        self.lib, self.pfad = lade_libusb()
        self._ctx = ctypes.c_void_p()
        code = self.lib.libusb_init(ctypes.byref(self._ctx))
        if code != ERFOLG:
            raise _passende_ausnahme(code, "libusb_init: %s" % self._text(code))

    def _text(self, code):
        rueck = self.lib.libusb_strerror(code)
        return rueck.decode(errors="replace") if rueck else "Fehler %d" % code

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.schliessen()
        return False

    def schliessen(self):
        if self._ctx:
            self.lib.libusb_exit(self._ctx)
            self._ctx = ctypes.c_void_p()

    def _text_vom_geraet(self, handle, index):
        if not index:
            return ""
        puffer = (ctypes.c_ubyte * 256)()
        länge = self.lib.libusb_get_string_descriptor_ascii(
            handle, index, puffer, 256)
        if länge <= 0:
            return ""
        return bytes(puffer[:länge]).decode("ascii", errors="replace")

    def lauschstelle(self, dev):
        """Wo an diesem Gerät Tastenereignisse zu holen sind.

        Gesucht wird der erste Interrupt-Endpunkt, der vom Gerät zum
        Rechner führt. **Das ersetzt die festen Werte**, mit denen
        SCANSuite begann: Interface 0 und Endpunkt 0x89 gelten für die
        Canon LiDE, nicht allgemein. Ohne diese Suche wäre jedes
        fremde Modell von Hand einzutragen.

        Gibt None zurück, wenn das Gerät keinen solchen Endpunkt hat —
        dann meldet es keine Tastendrücke, und daran lässt sich nichts
        ändern.
        """
        zeiger = ctypes.POINTER(Konfigurationsbeschreibung)()
        if self.lib.libusb_get_active_config_descriptor(
                dev, ctypes.byref(zeiger)) != ERFOLG:
            return None

        try:
            konfig = zeiger.contents
            for n in range(konfig.bNumInterfaces):
                schnittstelle = konfig.interface[n]
                for a in range(schnittstelle.num_altsetting):
                    beschreibung = schnittstelle.altsetting[a]
                    for e in range(beschreibung.bNumEndpoints):
                        endpunkt = beschreibung.endpoint[e]
                        art = endpunkt.bmAttributes & UEBERTRAGUNG_MASKE
                        if art != UEBERTRAGUNG_INTERRUPT:
                            continue
                        if not endpunkt.bEndpointAddress & RICHTUNG_EIN:
                            continue
                        return Lauschstelle(
                            schnittstelle=beschreibung.bInterfaceNumber,
                            endpunkt=endpunkt.bEndpointAddress,
                            paketgroesse=endpunkt.wMaxPacketSize)
            return None
        finally:
            self.lib.libusb_free_config_descriptor(zeiger)

    def klassen(self, dev):
        """Die USB-Klassen aller Interfaces dieses Geräts.

        **Damit lässt sich eine Maus von einem Scanner unterscheiden.**
        Ein Scanner meldet meist 255 (herstellereigen) oder 6
        (Bildgerät); eine Tastatur meldet 3, ein Verteiler 9.

        Leer, wenn sich die Beschreibung nicht lesen lässt — dann
        entscheidet der Aufrufer, und zwar im Zweifel für das Gerät:
        Lieber eines zu viel zur Auswahl stellen als den Scanner des
        Anwenders verschweigen.
        """
        zeiger = ctypes.POINTER(Konfigurationsbeschreibung)()
        if self.lib.libusb_get_active_config_descriptor(
                dev, ctypes.byref(zeiger)) != ERFOLG:
            return frozenset()
        try:
            konfig = zeiger.contents
            gefunden = set()
            for n in range(konfig.bNumInterfaces):
                schnittstelle = konfig.interface[n]
                for a in range(schnittstelle.num_altsetting):
                    gefunden.add(
                        schnittstelle.altsetting[a].bInterfaceClass)
            return frozenset(gefunden)
        finally:
            self.lib.libusb_free_config_descriptor(zeiger)

    def geraete(self, hersteller_id=None):
        """Angeschlossene Geräte auflisten.

        Modellname und Seriennummer werden nur mitgelesen, wenn sich das Gerät
        öffnen lässt — ohne passende Rechte bleiben sie leer. Das ist kein
        Fehler, die Kennung funktioniert dann über Bus und Adresse.
        """
        liste = ctypes.POINTER(ctypes.c_void_p)()
        anzahl = self.lib.libusb_get_device_list(self._ctx, ctypes.byref(liste))
        if anzahl < 0:
            raise _passende_ausnahme(
                anzahl, "libusb_get_device_list: %s" % self._text(anzahl))

        gefunden = []
        try:
            for n in range(anzahl):
                dev = liste[n]
                beschreibung = Geraetebeschreibung()
                if self.lib.libusb_get_device_descriptor(
                        dev, ctypes.byref(beschreibung)) != ERFOLG:
                    continue
                if (hersteller_id is not None
                        and beschreibung.idVendor != hersteller_id):
                    continue

                modell = seriennummer = ""
                handle = ctypes.c_void_p()
                if self.lib.libusb_open(dev, ctypes.byref(handle)) == ERFOLG:
                    try:
                        modell = self._text_vom_geraet(
                            handle, beschreibung.iProduct)
                        seriennummer = self._text_vom_geraet(
                            handle, beschreibung.iSerialNumber)
                    finally:
                        self.lib.libusb_close(handle)

                gefunden.append(GefundenesGeraet(
                    hersteller_id=beschreibung.idVendor,
                    produkt_id=beschreibung.idProduct,
                    bus=self.lib.libusb_get_bus_number(dev),
                    adresse=self.lib.libusb_get_device_address(dev),
                    modell=modell,
                    seriennummer=seriennummer,
                    lauschstelle=self.lauschstelle(dev),
                    klassen=self.klassen(dev),
                ))
        finally:
            self.lib.libusb_free_device_list(liste, 1)
        return gefunden

    def oeffne(self, hersteller_id, produkt_id):
        """Ein Gerät öffnen. Gibt ein `OffenesGeraet` zurück."""
        handle = self.lib.libusb_open_device_with_vid_pid(
            self._ctx, hersteller_id, produkt_id)
        if not handle:
            raise GeraetVerschwunden(
                "Gerät %04x:%04x nicht gefunden oder nicht zu öffnen"
                % (hersteller_id, produkt_id))
        return OffenesGeraet(self, handle)


class OffenesGeraet:
    """Ein geöffnetes Gerät mit belegtem Interface."""

    def __init__(self, kontext, handle):
        self._k = kontext
        self._handle = ctypes.c_void_p(handle)
        self._interface = None
        self._kerntreiber_abgeloest = False

    def belege(self, interface):
        """Ein Interface für uns beanspruchen."""
        lib = self._k.lib
        if lib.libusb_kernel_driver_active(self._handle, interface) == 1:
            if lib.libusb_detach_kernel_driver(self._handle, interface) == ERFOLG:
                self._kerntreiber_abgeloest = True

        code = lib.libusb_claim_interface(self._handle, interface)
        if code != ERFOLG:
            text = "Interface %d nicht zu belegen: %s" % (
                interface, self._k._text(code))
            if code == FEHLER_BELEGT:
                text += (" — hält ein anderes Programm den Scanner fest? "
                         "Skanpage oder ein laufender Scan?")
            elif code == FEHLER_ZUGRIFF:
                text += (" — fehlende Rechte am Gerät. Gehört es einer Gruppe, "
                         "in der du nicht bist?")
            raise _passende_ausnahme(code, text)
        self._interface = interface

    def lies_interrupt(self, endpunkt, laenge=64, zeitlimit_ms=1000):
        """Ein Paket vom Interrupt-Endpunkt holen.

        Gibt die gelesenen Bytes zurück, oder None bei Zeitüberschreitung —
        und die ist der Normalfall, nicht der Fehlerfall.
        """
        puffer = (ctypes.c_ubyte * laenge)()
        gelesen = ctypes.c_int(0)
        code = self._k.lib.libusb_interrupt_transfer(
            self._handle, endpunkt, puffer, laenge,
            ctypes.byref(gelesen), zeitlimit_ms)

        if code == FEHLER_ZEITUEBERSCHREITUNG:
            return None
        if code == FEHLER_UNTERBROCHEN:
            return None
        if code != ERFOLG:
            raise _passende_ausnahme(
                code, "Lesen am Endpunkt 0x%02x: %s"
                      % (endpunkt, self._k._text(code)))
        return bytes(puffer[:gelesen.value])

    def schliessen(self):
        lib = self._k.lib
        if self._interface is not None:
            lib.libusb_release_interface(self._handle, self._interface)
            if self._kerntreiber_abgeloest:
                lib.libusb_attach_kernel_driver(self._handle, self._interface)
            self._interface = None
        if self._handle:
            lib.libusb_close(self._handle)
            self._handle = ctypes.c_void_p()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.schliessen()
        return False
