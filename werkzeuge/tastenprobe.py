#!/usr/bin/env python3
"""Prüft, ob ein Scanner seine Tasten über SANE hergibt.

**Eigenständig.** Dieses Skript braucht nur Python 3 und die
SANE-Bibliothek, die jeder hat, der scannen kann. Es gehört zwar zu
SCANSuite, lässt sich aber einzeln herunterladen und ausführen —
gedacht für Anwender, die messen sollen, ohne etwas zu installieren.

**Warum `scanimage -A` dafür nicht reicht.** Dieser Befehl öffnet das
Gerät, liest alle Optionen und schließt es wieder. Behält ein Treiber
den Tastenstand nur bis zum Schließen — oder setzt er ihn beim Öffnen
zurück —, sieht man mit zwei Aufrufen nie einen Unterschied. Genau
dieser Fehler steckt im `pixma`-Backend und war der Anlass, SCANSuite
überhaupt mit einem eigenen USB-Weg zu bauen.

Dieses Skript hält **eine** Sitzung offen und fragt darin zyklisch ab.
Das ist, was SCANSuite später tun wird — die Messung prüft also den
echten Weg und keinen Ersatz.

Aufruf:

    python3 tastenprobe.py
    python3 tastenprobe.py genesys:libusb:AAA:BBB

Ohne Gerätenamen nimmt es den ersten Scanner, der kein v4l-Gerät ist.

Es wird **nicht gescannt**, und keine Einstellung wird verändert: Das
Skript liest nur.
"""

import ctypes
import ctypes.util
import sys
import time

TYP_BOOL, TYP_INT = 0, 1
AKTION_LESEN = 0
STATUS_GOOD = 0

CAP_SOFT_SELECT = 1 << 0
CAP_HARD_SELECT = 1 << 1
CAP_SOFT_DETECT = 1 << 2
CAP_INACTIVE = 1 << 5

#: Optionen, die die Fahne tragen können, aber keine Tasten sind.
#: `page-loaded` ist der Papiersensor im Einzug.
KEINE_TASTEN = {"page-loaded", "need-calibration", "cover-open"}

#: Wie oft in der Sekunde gefragt wird.
TAKT_S = 0.3

#: Wie lange gemessen wird, wenn nichts anderes gesagt wird.
DAUER_S = 60


class Beschreibung(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("title", ctypes.c_char_p),
        ("desc", ctypes.c_char_p),
        ("type", ctypes.c_int),
        ("unit", ctypes.c_int),
        ("size", ctypes.c_int),
        ("cap", ctypes.c_int),
        ("constraint_type", ctypes.c_int),
        ("constraint", ctypes.c_void_p),
    ]


class Geraetezeile(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("vendor", ctypes.c_char_p),
        ("model", ctypes.c_char_p),
        ("type", ctypes.c_char_p),
    ]


def lade_sane():
    name = ctypes.util.find_library("sane")
    if not name:
        for versuch in ("libsane.so.1", "libsane.so"):
            try:
                return ctypes.CDLL(versuch)
            except OSError:
                continue
        raise SystemExit(
            "Die SANE-Bibliothek ist nicht zu finden. Unter Debian und "
            "Ubuntu liegt sie in libsane1, unter Fedora in sane-backends-libs,\n"
            "unter Arch in sane.")
    lib = ctypes.CDLL(name)
    lib.sane_get_option_descriptor.restype = ctypes.POINTER(Beschreibung)
    lib.sane_get_devices.argtypes = [
        ctypes.POINTER(ctypes.POINTER(ctypes.POINTER(Geraetezeile))),
        ctypes.c_int]
    return lib


def geraete(lib):
    liste = ctypes.POINTER(ctypes.POINTER(Geraetezeile))()
    if lib.sane_get_devices(ctypes.byref(liste), 0) != STATUS_GOOD:
        return []
    gefunden = []
    i = 0
    while liste[i]:
        g = liste[i].contents
        gefunden.append((g.name.decode(),
                         "%s %s" % (g.vendor.decode(), g.model.decode())))
        i += 1
    return gefunden


def optionen(lib, handle):
    anzahl = ctypes.c_int(0)
    if lib.sane_control_option(handle, 0, AKTION_LESEN,
                               ctypes.byref(anzahl), None) != STATUS_GOOD:
        raise SystemExit("Die Optionen des Geräts sind nicht lesbar.")
    gefunden = []
    for index in range(1, anzahl.value):
        zeiger = lib.sane_get_option_descriptor(handle, index)
        if not zeiger:
            continue
        b = zeiger.contents
        gefunden.append((index,
                         b.name.decode() if b.name else "",
                         b.title.decode() if b.title else "",
                         b.type, b.cap))
    return gefunden


def ist_taste(name, typ, cap):
    """Dieselbe Prüfung, die SCANSuite anwendet."""
    if name in KEINE_TASTEN or not name:
        return False
    if typ not in (TYP_BOOL, TYP_INT):
        return False
    if cap & CAP_INACTIVE:
        return False
    if not cap & CAP_HARD_SELECT:
        return False
    return bool(cap & CAP_SOFT_DETECT)


def lies(lib, handle, index):
    wort = ctypes.c_int(0)
    if lib.sane_control_option(handle, index, AKTION_LESEN,
                               ctypes.byref(wort), None) != STATUS_GOOD:
        return None
    return wort.value


def main():
    wunsch = sys.argv[1] if len(sys.argv) > 1 else None
    dauer = int(sys.argv[2]) if len(sys.argv) > 2 else DAUER_S

    lib = lade_sane()
    if lib.sane_init(None, None) != STATUS_GOOD:
        raise SystemExit("SANE ließ sich nicht starten.")

    try:
        alle = geraete(lib)
        if not alle:
            raise SystemExit(
                "Kein Scanner gefunden. Steckt er, und zeigt »scanimage -L« "
                "ihn an?")

        if wunsch:
            ziel = wunsch
        else:
            echte = [n for n, _ in alle if not n.startswith("v4l")]
            if not echte:
                raise SystemExit(
                    "Nur Kameras gefunden, keinen Scanner. Gerätenamen bitte "
                    "angeben:\n  " + "\n  ".join(n for n, _ in alle))
            ziel = echte[0]

        print("Gerät:", ziel)
        for name, modell in alle:
            if name == ziel:
                print("Modell:", modell)

        handle = ctypes.c_void_p()
        status = lib.sane_open(ziel.encode(), ctypes.byref(handle))
        if status != STATUS_GOOD:
            raise SystemExit(
                "Das Gerät ließ sich nicht öffnen (Status %d).\n"
                "Läuft gerade ein anderes Scanprogramm?" % status)

        try:
            alles = optionen(lib, handle)
            tasten = [(i, n, t) for i, n, t, typ, cap in alles
                      if ist_taste(n, typ, cap)]

            if not tasten:
                print()
                print("Dieses Gerät gibt über SANE keine Tasten her.")
                print()
                print("Gefunden wurden %d Optionen, aber keine mit der "
                      "Kennzeichnung" % len(alles))
                print("»hardware« (in scanimage sichtbar als [hardware]).")
                nahe = [(n, t) for _, n, t, typ, cap in alles
                        if cap & CAP_SOFT_DETECT
                        and not cap & CAP_SOFT_SELECT
                        and typ in (TYP_BOOL, TYP_INT)]
                if nahe:
                    print()
                    print("Nur lesbar, aber ohne die Kennzeichnung sind:")
                    for n, t in nahe:
                        print("   %-24s %s" % (n, t))
                    print()
                    print("Das ist der Fall, in dem SCANSuite einen anderen "
                          "Weg braucht.")
                return

            print()
            print("%d Tasten über SANE gefunden:" % len(tasten))
            for _, n, t in tasten:
                print("   %-24s %s" % (n, t or "(ohne Beschriftung)"))

            print()
            print("Jetzt %d Sekunden lang messen." % dauer)
            print("Bitte die Tasten am Gerät drücken — eine nach der "
                  "anderen, ruhig mehrfach.")
            print("Abbrechen mit Strg+C.")
            print()

            vorher = {}
            ereignisse = []
            beginn = time.monotonic()
            try:
                while time.monotonic() - beginn < dauer:
                    jetzt = {}
                    for index, name, _ in tasten:
                        wert = lies(lib, handle, index)
                        if wert is not None:
                            jetzt[name] = wert

                    for name, wert in jetzt.items():
                        if name in vorher and wert != vorher[name] and wert:
                            sekunde = time.monotonic() - beginn
                            print("   %6.1fs  %-24s %s"
                                  % (sekunde, name, wert))
                            ereignisse.append(name)
                    vorher = jetzt
                    time.sleep(TAKT_S)
            except KeyboardInterrupt:
                print()

            print()
            if ereignisse:
                print("ERGEBNIS: Dieser Weg funktioniert.")
                print("%d Tastendrücke erkannt, auf %d verschiedenen Tasten:"
                      % (len(ereignisse), len(set(ereignisse))))
                for name in sorted(set(ereignisse)):
                    print("   %-24s %dx" % (name, ereignisse.count(name)))
            else:
                print("ERGEBNIS: Die Tasten sind da, melden aber nichts.")
                print()
                print("Die Optionen existieren und sind richtig "
                      "gekennzeichnet, aber ihr Wert hat sich in der "
                      "Messzeit nie geändert.")
                print("Falls dabei keine Taste gedrückt wurde: bitte noch "
                      "einmal, dann ist die Messung erst aussagekräftig.")
                print("Sonst ist es derselbe Treiberfehler, der auch "
                      "»pixma« betrifft.")
        finally:
            lib.sane_close(handle)
    finally:
        lib.sane_exit()


if __name__ == "__main__":
    main()
