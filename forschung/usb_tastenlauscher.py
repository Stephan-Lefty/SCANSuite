#!/usr/bin/env python3
"""Tasten direkt am USB-Interrupt-Endpunkt lesen, am SANE-Backend vorbei.

Hintergrund: Das pixma-Backend ist fuer dauerhaftes Lauschen unbrauchbar.
In update_button_state() werden die Fahnen button-1/button-2 mit ihrem
ALTEN Wert vorbelegt und koennen daher nur von 0 auf 1 steigen. Die Felder
target/original/scan-resolution werden nur geschrieben, wenn sich eine der
Fahnen gerade geaendert hat. Nach genau zwei Ereignissen - einem Button-1
und einem Button-2 - ist die Abfrage fuer immer tot.

Dieses Werkzeug umgeht das: es liest die Interrupt-Pakete selbst.

Paketaufbau laut pixma_mp150.c, handle_interrupt(), Zweig LIDE400_PID:
    buf[0x13]  01 = copy
               02 = auto scan
               03 = send
               05 = start PDF
               06 = finish PDF
    "Finish PDF" meldet sich als Button-2, alle anderen als Button-1.

Aufruf:
    python3 usb_tastenlauscher.py --dauer 5
"""

import argparse
import ctypes
import ctypes.util
import os
import signal
import time

LIBUSB_ERROR_TIMEOUT = -7
LIBUSB_ERROR_BUSY = -6
LIBUSB_ERROR_ACCESS = -3
LIBUSB_ERROR_NO_DEVICE = -4

VENDOR_CANON = 0x04A9
PRODUKT_LIDE400 = 0x1912
INTERFACE = 0
ENDPUNKT_INTERRUPT = 0x89

# buf[0x13] -> Tastenbeschriftung, laut pixma_mp150.c
TASTEN = {
    0x01: "COPY",
    0x02: "AUTO SCAN",
    0x03: "SEND",
    0x05: "PDF (Seite anhaengen)",
    0x06: "PDF-Abschluss",
}


def lade_libusb():
    pfad = ctypes.util.find_library("usb-1.0") or "libusb-1.0.so.0"
    lib = ctypes.CDLL(pfad)

    lib.libusb_init.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
    lib.libusb_init.restype = ctypes.c_int

    lib.libusb_exit.argtypes = [ctypes.c_void_p]
    lib.libusb_exit.restype = None

    lib.libusb_open_device_with_vid_pid.argtypes = [
        ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16]
    lib.libusb_open_device_with_vid_pid.restype = ctypes.c_void_p

    lib.libusb_close.argtypes = [ctypes.c_void_p]
    lib.libusb_close.restype = None

    lib.libusb_kernel_driver_active.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.libusb_kernel_driver_active.restype = ctypes.c_int

    lib.libusb_detach_kernel_driver.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.libusb_detach_kernel_driver.restype = ctypes.c_int

    lib.libusb_attach_kernel_driver.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.libusb_attach_kernel_driver.restype = ctypes.c_int

    lib.libusb_claim_interface.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.libusb_claim_interface.restype = ctypes.c_int

    lib.libusb_release_interface.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.libusb_release_interface.restype = ctypes.c_int

    lib.libusb_interrupt_transfer.argtypes = [
        ctypes.c_void_p, ctypes.c_ubyte, ctypes.POINTER(ctypes.c_ubyte),
        ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.c_uint]
    lib.libusb_interrupt_transfer.restype = ctypes.c_int

    lib.libusb_strerror.argtypes = [ctypes.c_int]
    lib.libusb_strerror.restype = ctypes.c_char_p

    return lib, pfad


def vm_rss_kb():
    with open("/proc/self/status", "rb") as f:
        for zeile in f:
            if zeile.startswith(b"VmRSS:"):
                return int(zeile.split()[1])
    return -1


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dauer", type=float, default=5.0, help="Minuten")
    p.add_argument("--timeout", type=int, default=1000,
                   help="Millisekunden je Lesevorgang")
    p.add_argument("--roh", action="store_true",
                   help="vollstaendiges Paket in Hex ausgeben")
    p.add_argument("--protokoll", default="usb_lauscher.log")
    args = p.parse_args()

    log = open(args.protokoll, "a", buffering=1)

    def sag(text):
        zeile = "%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), text)
        print(zeile, flush=True)
        log.write(zeile + "\n")

    beenden = {"jetzt": False}
    signal.signal(signal.SIGINT, lambda s, f: beenden.__setitem__("jetzt", True))
    signal.signal(signal.SIGTERM, lambda s, f: beenden.__setitem__("jetzt", True))

    lib, pfad = lade_libusb()
    sag("=== USB-Tastenlauscher ===")
    sag("libusb: %s   PID %d" % (pfad, os.getpid()))

    ctx = ctypes.c_void_p()
    rc = lib.libusb_init(ctypes.byref(ctx))
    if rc != 0:
        sag("FEHLER libusb_init: %s" % lib.libusb_strerror(rc).decode())
        return 1

    handle = lib.libusb_open_device_with_vid_pid(
        ctx, VENDOR_CANON, PRODUKT_LIDE400)
    if not handle:
        sag("FEHLER: Geraet %04x:%04x nicht geoeffnet. Haengt es am USB, "
            "und bist du in der Gruppe lp?" % (VENDOR_CANON, PRODUKT_LIDE400))
        lib.libusb_exit(ctx)
        return 1
    sag("Geraet geoeffnet (%04x:%04x)" % (VENDOR_CANON, PRODUKT_LIDE400))

    abgeloest = False
    if lib.libusb_kernel_driver_active(handle, INTERFACE) == 1:
        rc = lib.libusb_detach_kernel_driver(handle, INTERFACE)
        if rc != 0:
            sag("WARNUNG detach: %s" % lib.libusb_strerror(rc).decode())
        else:
            abgeloest = True
            sag("Kerneltreiber abgeloest")

    rc = lib.libusb_claim_interface(handle, INTERFACE)
    if rc != 0:
        sag("FEHLER claim_interface %d: %s"
            % (INTERFACE, lib.libusb_strerror(rc).decode()))
        if rc == LIBUSB_ERROR_BUSY:
            sag("  -> Ein anderes Programm haelt den Scanner. "
                "Skanpage oder ein SANE-Lauf offen?")
        lib.libusb_close(handle)
        lib.libusb_exit(ctx)
        return 1
    sag("Interface %d belegt, lausche an Endpunkt 0x%02x"
        % (INTERFACE, ENDPUNKT_INTERRUPT))
    sag("--- Tasten jetzt gerne druecken ---")

    puffer = (ctypes.c_ubyte * 64)()
    gelesen = ctypes.c_int(0)

    start = time.monotonic()
    ende = start + args.dauer * 60.0
    rss_start = vm_rss_kb()
    pakete = 0
    druecke = 0
    timeouts = 0
    fehler = 0
    gesehen = {}

    try:
        while not beenden["jetzt"] and time.monotonic() < ende:
            rc = lib.libusb_interrupt_transfer(
                handle, ENDPUNKT_INTERRUPT, puffer, 64,
                ctypes.byref(gelesen), args.timeout)

            if rc == LIBUSB_ERROR_TIMEOUT:
                timeouts += 1
                continue
            if rc != 0:
                fehler += 1
                sag("Lesefehler: %s" % lib.libusb_strerror(rc).decode())
                if rc == LIBUSB_ERROR_NO_DEVICE:
                    sag("Geraet verschwunden, Abbruch.")
                    break
                continue

            n = gelesen.value
            pakete += 1
            roh = bytes(puffer[:n])
            t = time.monotonic() - start

            if args.roh:
                sag("  Paket %d Byte: %s" % (n, roh.hex(" ")))

            if n <= 0x13:
                sag("Paket zu kurz (%d Byte), kein Tastenbyte enthalten" % n)
                continue

            code = roh[0x13]
            if code == 0:
                continue

            druecke += 1
            gesehen[code] = gesehen.get(code, 0) + 1
            name = TASTEN.get(code, "UNBEKANNT")
            knopf = 2 if code == 0x06 else 1
            sag("TASTE #%-3d t=%6.1fs  buf[0x13]=0x%02x  Button-%d  %s"
                % (druecke, t, code, knopf, name))

    finally:
        laufzeit = (time.monotonic() - start) / 60.0
        sag("=== Ende nach %.1f min ===" % laufzeit)
        sag("Pakete %d   Tastendruecke %d   Timeouts %d   Fehler %d"
            % (pakete, druecke, timeouts, fehler))
        if gesehen:
            sag("Verteilung: %s"
                % "  ".join("0x%02x %s x%d" % (c, TASTEN.get(c, "?"), n)
                            for c, n in sorted(gesehen.items())))
        rss = vm_rss_kb()
        sag("RSS %d -> %d kB  (%+d kB)" % (rss_start, rss, rss - rss_start))

        lib.libusb_release_interface(handle, INTERFACE)
        if abgeloest:
            lib.libusb_attach_kernel_driver(handle, INTERFACE)
        lib.libusb_close(handle)
        lib.libusb_exit(ctx)
        sag("Geraet freigegeben.")
        log.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
