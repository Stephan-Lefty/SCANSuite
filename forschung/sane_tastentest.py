#!/usr/bin/env python3
"""Messung: bleibt eine dauerhaft offene SANE-Verbindung speicherstabil?

Oeffnet das Gerat EINMAL und halt es offen. In der Schleife wird nur
die Option --button-update gesetzt und danach werden die read-only
Tastenwerte gelesen. Kein erneutes sane_open, kein Unterprozess.

Nebenbei wird jeder Tastendruck protokolliert, damit die Zuordnung
Wert -> Taste gleich mitgemessen werden kann.

Aufruf (mit harter Speichergrenze):
  systemd-run --user -p MemoryMax=200M --scope -- \
      python3 sane_dauertest.py --dauer 60
"""

import argparse
import ctypes
import ctypes.util
import os
import signal
import sys
import time

# ---------------------------------------------------------------- SANE-Typen

SANE_STATUS_GOOD = 0

SANE_ACTION_GET_VALUE = 0
SANE_ACTION_SET_VALUE = 1

SANE_TYPE_BOOL = 0
SANE_TYPE_INT = 1
SANE_TYPE_FIXED = 2
SANE_TYPE_STRING = 3
SANE_TYPE_BUTTON = 4
SANE_TYPE_GROUP = 5

SANE_CAP_SOFT_SELECT = 1 << 0
SANE_CAP_HARD_SELECT = 1 << 1
SANE_CAP_SOFT_DETECT = 1 << 2
SANE_CAP_INACTIVE = 1 << 4


class SANE_Range(ctypes.Structure):
    _fields_ = [
        ("min", ctypes.c_int),
        ("max", ctypes.c_int),
        ("quant", ctypes.c_int),
    ]


class _Constraint(ctypes.Union):
    _fields_ = [
        ("string_list", ctypes.POINTER(ctypes.c_char_p)),
        ("word_list", ctypes.POINTER(ctypes.c_int)),
        ("range", ctypes.POINTER(SANE_Range)),
    ]


class SANE_Device(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("vendor", ctypes.c_char_p),
        ("model", ctypes.c_char_p),
        ("type", ctypes.c_char_p),
    ]


class SANE_Option_Descriptor(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("title", ctypes.c_char_p),
        ("desc", ctypes.c_char_p),
        ("type", ctypes.c_int),
        ("unit", ctypes.c_int),
        ("size", ctypes.c_int),
        ("cap", ctypes.c_int),
        ("constraint_type", ctypes.c_int),
        ("constraint", _Constraint),
    ]


def lade_libsane():
    pfad = ctypes.util.find_library("sane") or "libsane.so.1"
    lib = ctypes.CDLL(pfad)

    lib.sane_init.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.c_void_p]
    lib.sane_init.restype = ctypes.c_int

    lib.sane_get_devices.argtypes = [
        ctypes.POINTER(ctypes.POINTER(ctypes.POINTER(SANE_Device))),
        ctypes.c_int,
    ]
    lib.sane_get_devices.restype = ctypes.c_int

    lib.sane_open.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
    lib.sane_open.restype = ctypes.c_int

    lib.sane_get_option_descriptor.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.sane_get_option_descriptor.restype = ctypes.POINTER(SANE_Option_Descriptor)

    lib.sane_control_option.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_int),
    ]
    lib.sane_control_option.restype = ctypes.c_int

    lib.sane_close.argtypes = [ctypes.c_void_p]
    lib.sane_close.restype = None

    lib.sane_exit.argtypes = []
    lib.sane_exit.restype = None

    lib.sane_strstatus.argtypes = [ctypes.c_int]
    lib.sane_strstatus.restype = ctypes.c_char_p

    return lib, pfad


# ------------------------------------------------------------- Speichermessung


def vm_rss_kb():
    """Resident Set Size des eigenen Prozesses in kB."""
    with open("/proc/self/status", "rb") as f:
        for zeile in f:
            if zeile.startswith(b"VmRSS:"):
                return int(zeile.split()[1])
    return -1


def cgroup_bytes():
    """Speicherverbrauch der eigenen cgroup, falls lesbar (systemd-run scope)."""
    try:
        with open("/proc/self/cgroup", "r") as f:
            eintrag = f.read().strip().split(":")[-1]
        pfad = os.path.join("/sys/fs/cgroup", eintrag.lstrip("/"), "memory.current")
        with open(pfad, "r") as f:
            return int(f.read().strip())
    except Exception:
        return -1


# -------------------------------------------------------------------- Hauptlauf


class Abbruch(Exception):
    pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--gerat", default="pixma:04A91912_A1B2C3")
    p.add_argument("--dauer", type=float, default=60.0, help="Minuten")
    p.add_argument("--intervall", type=float, default=0.5, help="Sekunden")
    p.add_argument("--bericht", type=float, default=60.0, help="Sekunden")
    p.add_argument("--protokoll", default="sane_dauertest.log")
    p.add_argument("--roh", action="store_true",
                   help="jede einzelne Runde mit allen Werten protokollieren")
    p.add_argument("--update", action="store_true",
                   help="button-update setzen (laut Handbuch veraltet, "
                        "verklemmt die Werte)")
    args = p.parse_args()

    log = open(args.protokoll, "a", buffering=1)

    def sag(text):
        zeile = "%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), text)
        print(zeile, flush=True)
        log.write(zeile + "\n")

    beenden = {"jetzt": False}

    def handler(signum, frame):
        beenden["jetzt"] = True

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)

    lib, pfad = lade_libsane()
    sag("=== Dauertest Start ===")
    sag("libsane: %s   PID %d" % (pfad, os.getpid()))
    sag("Gerat: %s   Intervall %.2fs   Dauer %.0f min"
        % (args.gerat, args.intervall, args.dauer))

    version = ctypes.c_int(0)
    st = lib.sane_init(ctypes.byref(version), None)
    if st != SANE_STATUS_GOOD:
        sag("FEHLER sane_init: %s" % lib.sane_strstatus(st).decode())
        return 1
    v = version.value
    sag("SANE %d.%d.%d" % ((v >> 24) & 0xFF, (v >> 16) & 0xFF, v & 0xFFFF))

    # Geraeteliste MUSS vor sane_open abgefragt werden: das pixma-Backend
    # baut seine interne Liste erst hier auf. Ohne das scheitert sane_open
    # mit SANE_STATUS_INVAL ("Invalid argument").
    liste = ctypes.POINTER(ctypes.POINTER(SANE_Device))()
    st = lib.sane_get_devices(ctypes.byref(liste), 0)
    if st != SANE_STATUS_GOOD:
        sag("FEHLER sane_get_devices: %s" % lib.sane_strstatus(st).decode())
        lib.sane_exit()
        return 1

    gefunden = []
    i = 0
    while liste[i]:
        d = liste[i].contents
        name = d.name.decode() if d.name else ""
        gefunden.append(name)
        sag("  gefunden: %-28s %s %s"
            % (name,
               d.vendor.decode() if d.vendor else "",
               d.model.decode() if d.model else ""))
        i += 1

    ziel = args.gerat
    if ziel not in gefunden:
        passend = [n for n in gefunden if n.startswith("pixma:")]
        if not passend:
            sag("FEHLER: %s nicht gefunden, kein pixma-Ersatz vorhanden" % ziel)
            lib.sane_exit()
            return 1
        sag("HINWEIS: %s nicht in der Liste, nehme %s" % (ziel, passend[0]))
        ziel = passend[0]

    handle = ctypes.c_void_p()
    st = lib.sane_open(ziel.encode(), ctypes.byref(handle))
    if st != SANE_STATUS_GOOD:
        sag("FEHLER sane_open: %s" % lib.sane_strstatus(st).decode())
        lib.sane_exit()
        return 1
    sag("Gerat offen, Handle 0x%x" % (handle.value or 0))

    rueck = 1
    try:
        # Optionszahl steht in Option 0.
        anzahl = ctypes.c_int(0)
        st = lib.sane_control_option(
            handle, 0, SANE_ACTION_GET_VALUE, ctypes.byref(anzahl), None)
        if st != SANE_STATUS_GOOD:
            raise Abbruch("Option 0 nicht lesbar: %s"
                          % lib.sane_strstatus(st).decode())
        sag("Optionen: %d" % anzahl.value)

        # Index der interessanten Optionen einmal auflosen.
        gesucht = ("button-update", "button-1", "button-2", "original",
                   "target", "scan-resolution", "document-type")
        idx = {}
        for i in range(1, anzahl.value):
            d = lib.sane_get_option_descriptor(handle, i)
            if not d:
                continue
            o = d.contents
            if not o.name:
                continue
            name = o.name.decode()
            if name in gesucht:
                idx[name] = (i, o.type, o.cap)

        for name in gesucht:
            if name in idx:
                i, typ, cap = idx[name]
                sag("  #%-3d %-17s typ=%d cap=0x%02x%s"
                    % (i, name, typ, cap,
                       " INACTIVE" if cap & SANE_CAP_INACTIVE else ""))
            else:
                sag("  ---  %-17s nicht vorhanden" % name)

        if args.update and "button-update" not in idx:
            raise Abbruch("button-update verlangt, aber nicht vorhanden")

        upd_idx, upd_typ = idx.get("button-update", (0, 0))[:2]
        lese = [(n, idx[n][0]) for n in
                ("button-1", "button-2", "original", "target",
                 "scan-resolution", "document-type") if n in idx]

        wort = ctypes.c_int(0)
        info = ctypes.c_int(0)

        start = time.monotonic()
        ende = start + args.dauer * 60.0
        rss_start = vm_rss_kb()
        cg_start = cgroup_bytes()
        sag("RSS zu Beginn: %d kB   cgroup: %s"
            % (rss_start,
               "%d kB" % (cg_start // 1024) if cg_start > 0 else "n/a"))
        sag("--- Schleife lauft, Tasten jetzt gerne drucken ---")

        letzte_werte = {}
        naechster_bericht = start + args.bericht
        runden = 0
        fehler = 0
        druecke = 0
        rss_max = rss_start

        while not beenden["jetzt"] and time.monotonic() < ende:
            runden += 1

            # button-update ist laut sane-pixma(5) veraltet und write-only.
            # Das Backend holt frische Tastendaten von selbst. Nur auf
            # ausdruecklichen Wunsch setzen.
            if args.update:
                wort.value = 0
                st = lib.sane_control_option(
                    handle, upd_idx, SANE_ACTION_SET_VALUE,
                    ctypes.byref(wort) if upd_typ != SANE_TYPE_BUTTON else None,
                    ctypes.byref(info))
                if st != SANE_STATUS_GOOD:
                    fehler += 1
                    if fehler <= 5 or fehler % 200 == 0:
                        sag("button-update Status: %s (%d. Fehler)"
                            % (lib.sane_strstatus(st).decode(), fehler))

            werte = {}
            for name, i in lese:
                wort.value = -1
                st = lib.sane_control_option(
                    handle, i, SANE_ACTION_GET_VALUE, ctypes.byref(wort), None)
                werte[name] = wort.value if st == SANE_STATUS_GOOD else None

            alle = "  ".join("%s=%s" % (k, werte[k]) for k, _ in lese)

            if not letzte_werte:
                sag("STARTWERTE  %s" % alle)
            elif args.roh:
                sag("  runde %-5d %s" % (runden, alle))

            # Jede Anderung melden, auch das Zurueckfallen auf 0. Nur daran
            # ist zu erkennen, ob sich die Tasten selbst quittieren.
            geandert = {k: v for k, v in werte.items()
                        if letzte_werte.get(k) != v}
            if geandert and letzte_werte:
                aktiv = any(v for v in geandert.values())
                if aktiv:
                    druecke += 1
                sag("%-10s t=%6.1fs  %s   (voll: %s)"
                    % ("TASTE #%d" % druecke if aktiv else "zurueck",
                       time.monotonic() - start,
                       "  ".join("%s=%s" % (k, v)
                                 for k, v in sorted(geandert.items())),
                       "  ".join("%s=%s" % (k, werte[k])
                                 for k, _ in lese)))
            letzte_werte = werte

            rss = vm_rss_kb()
            rss_max = max(rss_max, rss)

            jetzt = time.monotonic()
            if jetzt >= naechster_bericht:
                cg = cgroup_bytes()
                sag("[%5.1f min] RSS %d kB (%+d seit Start, max %d)  "
                    "Runden %d  Fehler %d  Tasten %d%s"
                    % ((jetzt - start) / 60.0, rss, rss - rss_start, rss_max,
                       runden, fehler, druecke,
                       "  cgroup %d kB" % (cg // 1024) if cg > 0 else ""))
                naechster_bericht += args.bericht

            time.sleep(args.intervall)

        laufzeit = (time.monotonic() - start) / 60.0
        rss_ende = vm_rss_kb()
        sag("=== Ende nach %.1f min ===" % laufzeit)
        sag("Runden %d   Fehler %d   erkannte Tastendrucke %d"
            % (runden, fehler, druecke))
        sag("RSS %d -> %d kB  (%+d kB, max %d kB)"
            % (rss_start, rss_ende, rss_ende - rss_start, rss_max))
        if laufzeit > 0:
            sag("Zuwachs: %.1f kB/min  bzw. %.4f kB je Runde"
                % ((rss_ende - rss_start) / laufzeit,
                   (rss_ende - rss_start) / max(runden, 1)))
        sag("URTEIL: %s" % ("stabil" if rss_ende - rss_start < 2048
                            else "VERDACHT auf Leck"))
        rueck = 0

    except Abbruch as e:
        sag("ABBRUCH: %s" % e)
    except Exception as e:
        sag("AUSNAHME: %r" % (e,))
    finally:
        sag("sane_close ...")
        lib.sane_close(handle)
        sag("sane_exit ...")
        lib.sane_exit()
        sag("Gerat freigegeben.")
        log.close()

    return rueck


if __name__ == "__main__":
    sys.exit(main())
