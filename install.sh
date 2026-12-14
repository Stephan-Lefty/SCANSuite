#!/usr/bin/env bash
#
# SCANSuite einrichten.
#
# Legt eine eigene venv unter ~/.local/share/scansuite an und verbindet
# sie mit den Systempaketen. Das hat auf Arch, Manjaro und Debian 12
# aufwärts einen handfesten Grund: Dort ist das System-Python nach
# PEP 668 »extern verwaltet«, und `pip install --user` verweigert den
# Dienst. Mit --system-site-packages kommen PySide6 und Pillow weiter
# vom Paketmanager und bekommen dessen Sicherheitsupdates; nur
# SCANSuite selbst liegt in der venv.
#
set -euo pipefail

ZIEL="${XDG_DATA_HOME:-$HOME/.local/share}/scansuite"
VENV="$ZIEL/venv"
BIN="$HOME/.local/bin"
ANWENDUNGEN="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
SYMBOLE="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor"
METADATEN="${XDG_DATA_HOME:-$HOME/.local/share}/metainfo"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"

QUELLE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

sage() { printf '%s\n' "$*"; }
warne() { printf 'Achtung: %s\n' "$*" >&2; }

# ---------------------------------------------------------- Voraussetzungen

sage "SCANSuite wird eingerichtet."
sage ""

if ! command -v python3 >/dev/null; then
    warne "python3 fehlt. Ohne das geht nichts."
    exit 1
fi

fehlt=()
python3 -c "import PySide6" 2>/dev/null || fehlt+=("PySide6")
python3 -c "import PIL" 2>/dev/null || fehlt+=("Pillow")

if [ ${#fehlt[@]} -gt 0 ]; then
    sage "Diese Pakete fehlen im System: ${fehlt[*]}"
    sage "Sie werden gleich in die venv geholt. Schneller und besser"
    sage "gepflegt wäre es über den Paketmanager:"
    sage ""
    sage "  Debian, Ubuntu und GuideOS"
    sage "  sudo apt install python3-pyside6.qtwidgets python3-pil"
    sage ""
    sage "  Arch und Manjaro"
    sage "  sudo pacman -S pyside6 python-pillow"
    sage ""
fi

# **Nur eine Warnung, kein Abbruch.** Ohne libusb läuft die
# Tastenerkennung nicht, ohne libsane das Scannen - aber die
# Einstellungen lassen sich trotzdem öffnen, und die Meldung im
# Programm ist deutlicher als ein abgebrochenes Installationsskript.
# **Gefragt wird Python, nicht ldconfig.** Am 04.12.2026 unter
# Fedora 44 gemeldet: Die Warnung kam, obwohl libusb1 und
# sane-backends-libs installiert waren — und SCANSuite fand den
# Scanner anschließend problemlos. `ldconfig` liegt dort in
# /usr/sbin und ist für einen normalen Benutzer nicht im Suchpfad;
# der Aufruf scheiterte still, und `grep` fand nichts.
#
# Jetzt wird genau das geprüft, worauf es ankommt: ob *Python* die
# Bibliothek laden kann. Das ist derselbe Weg, den SCANSuite selbst
# geht — eine Prüfung, die etwas anderes misst als das Programm,
# meldet Fehler, die keine sind.
for lib in libusb-1.0.so.0 libsane.so.1; do
    if ! python3 -c "import ctypes, sys
try:
    ctypes.CDLL('$lib')
except OSError:
    sys.exit(1)" 2>/dev/null; then
        warne "$lib wurde nicht gefunden."
        case "$lib" in
            libusb*) warne "  Ohne sie werden die Scannertasten nicht erkannt." ;;
            libsane*) warne "  Ohne sie lässt sich nicht scannen." ;;
        esac
    fi
done

# -------------------------------------------------------------------- venv

sage "Umgebung unter $VENV …"
mkdir -p "$ZIEL"
if [ ! -d "$VENV" ]; then
    python3 -m venv --system-site-packages "$VENV"
fi

# Ohne -q zieht pip bei fehlendem PySide6 minutenlang schweigend
# Pakete - in MailBurg hat das jemand für einen Absturz gehalten.
"$VENV/bin/pip" install --upgrade pip >/dev/null 2>&1 || true
sage "SCANSuite wird installiert (das kann beim ersten Mal dauern) …"
"$VENV/bin/pip" install "$QUELLE"

# ----------------------------------------------------------------- Starter

mkdir -p "$BIN"
for befehl in scansuite scansuite-fenster; do
    ln -sf "$VENV/bin/$befehl" "$BIN/$befehl"
done
sage "Befehle liegen in $BIN"

# ------------------------------------------------------------ Dateien ablegen

DATEN="$("$VENV/bin/python" -c 'import scansuite, pathlib; print(pathlib.Path(scansuite.__file__).parent)')"

mkdir -p "$ANWENDUNGEN" "$METADATEN"
# **Mit vollem Pfad in der Exec-Zeile.**
#
# In der mitgelieferten Datei steht `Exec=scansuite-fenster` — das ist
# für das Debian- und Arch-Paket richtig, dort liegt der Befehl in
# /usr/bin. Bei dieser Installation liegt er in ~/.local/bin, und das
# ist in vielen Arbeitsumgebungen **nicht im Suchpfad**: Die Sitzung
# startet, bevor ~/.profile gelesen wird, oder das Verzeichnis
# existierte beim Anmelden noch gar nicht.
#
# Ein Anwender meldete am 12.12.2026, er vermisse einen Starter und
# müsse SCANSuite vom Terminal aus aufrufen. Der Eintrag war da — nur
# fand die Arbeitsumgebung den Befehl nicht.
sed "s|^Exec=scansuite-fenster$|Exec=$BIN/scansuite-fenster|" \
    "$DATEN/paketdaten/org.scansuite.SCANSuite.desktop" \
    > "$ANWENDUNGEN/org.scansuite.SCANSuite.desktop"
chmod 644 "$ANWENDUNGEN/org.scansuite.SCANSuite.desktop"
install -m644 "$DATEN/paketdaten/org.scansuite.SCANSuite.metainfo.xml" \
    "$METADATEN/org.scansuite.SCANSuite.metainfo.xml"

for pfad in "$DATEN"/bilder/hicolor/*/apps/scansuite.png; do
    [ -e "$pfad" ] || continue
    groesse="$(basename "$(dirname "$(dirname "$pfad")")")"
    mkdir -p "$SYMBOLE/$groesse/apps"
    install -m644 "$pfad" "$SYMBOLE/$groesse/apps/scansuite.png"
done

command -v update-desktop-database >/dev/null && \
    update-desktop-database "$ANWENDUNGEN" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null && \
    gtk-update-icon-cache -qtf "$SYMBOLE" 2>/dev/null || true

sage "Startmenü-Eintrag, Symbole und AppStream-Daten sind abgelegt."

# ---------------------------------------------------------------- Autostart

case "${1:-}" in
--mit-autostart)
    mkdir -p "$AUTOSTART"
    # Auch hier der volle Pfad — siehe oben beim Startmenü-Eintrag.
    sed "s|^Exec=scansuite-fenster|Exec=$BIN/scansuite-fenster|" \
        "$DATEN/paketdaten/scansuite-autostart.desktop" \
        > "$AUTOSTART/scansuite.desktop"
    chmod 644 "$AUTOSTART/scansuite.desktop"
    sage "Autostart eingerichtet — SCANSuite startet mit der Anmeldung."
    ;;

--nur-mit-scanner)
    # **Der sparsamere Weg: SCANSuite läuft nur, solange ein Scanner
    # angesteckt ist.** udev meldet das Gerät an systemd, systemd
    # startet den Dienst; beim Abziehen endet er wieder.
    #
    # Ein Tastendruck kann SCANSuite nicht starten - wer nicht läuft,
    # hört auch nichts. Das Anstecken ist der früheste Zeitpunkt.
    SYSTEMDZIEL="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
    mkdir -p "$SYSTEMDZIEL"
    install -m644 "$QUELLE/systemd/scansuite.service" \
        "$SYSTEMDZIEL/scansuite.service"
    systemctl --user daemon-reload 2>/dev/null || true
    sage "Dienst abgelegt in $SYSTEMDZIEL"
    sage ""
    sage "Jetzt fehlt noch die udev-Regel — die braucht Verwalterrechte:"
    sage ""
    sage "  sudo install -m644 $QUELLE/udev/70-scansuite.rules /etc/udev/rules.d/"
    sage "  sudo udevadm control --reload-rules"
    sage "  sudo udevadm trigger"
    sage ""
    sage "Danach den Scanner einmal ab- und wieder anstecken."
    sage "Prüfen lässt sich das mit:"
    sage ""
    sage "  systemctl --user status scansuite.service"
    ;;

*)
    sage ""
    sage "SCANSuite startet derzeit nur, wenn Sie es selbst aufrufen."
    sage "Zwei Wege, das zu ändern:"
    sage ""
    sage "  ./install.sh --mit-autostart     bei jeder Anmeldung"
    sage "  ./install.sh --nur-mit-scanner   nur solange ein Scanner"
    sage "                                   angesteckt ist"
    ;;
esac

# ------------------------------------------------------------------ Rechte
#
# **Gemessen statt vermutet.** Die naheliegende Prüfung wäre, ob der
# Benutzer in der Gruppe lp, scanner oder plugdev ist - aber auf jedem
# System mit systemd gibt es Zugriff ganz ohne Gruppe: systemd setzt
# in 70-uaccess.rules eine ACL für den lokal angemeldeten Benutzer,
# sobald SANE das Gerät erkennt. Wer nach der Gruppe fragt, warnt
# dann vor einem Problem, das es nicht gibt.
#
# Gefragt wird deshalb SCANSuite selbst: Findet es einen Scanner?

sage ""
if "$VENV/bin/python" -c "
import sys
try:
    from scansuite.tasten.geraete import finde_scanner
    gefunden = [s for s in finde_scanner() if s.geraet.lauschstelle]
except Exception:
    sys.exit(2)
sys.exit(0 if gefunden else 1)
" 2>/dev/null; then
    sage "Ein Scanner wurde gefunden und ist zugänglich."
else
    warne "Es wurde kein zugänglicher Scanner gefunden."
    sage ""
    sage "Das kann zweierlei heißen: Es hängt gerade keiner am USB -"
    sage "dann ist nichts zu tun. Oder die Rechte reichen nicht."
    sage ""
    sage "Nachsehen lässt sich das mit:"
    sage ""
    sage "  scansuite --zeigen"
    sage ""
    sage "Reichen die Rechte nicht, hilft meist die Gruppe:"
    sage ""
    case "$(. /etc/os-release 2>/dev/null; echo "${ID_LIKE:-$ID}")" in
        *debian*|*ubuntu*) sage "  sudo usermod -aG scanner $USER" ;;
        *arch*)            sage "  sudo usermod -aG lp $USER" ;;
        *)                 sage "  sudo usermod -aG scanner $USER"
                           sage "  (auf Arch und Manjaro: lp statt scanner)" ;;
    esac
    sage ""
    sage "Danach einmal ab- und wieder anmelden - eine neue"
    sage "Gruppenzugehörigkeit gilt erst in einer neuen Sitzung."
    sage ""
    sage "Hilft auch das nicht, liegt in $QUELLE/udev eine"
    sage "udev-Regel samt Anleitung. Sie wird selten gebraucht:"
    sage "systemd regelt den Zugriff normalerweise von selbst."
fi

# ------------------------------------------------------------------- Schluss

sage ""
sage "Fertig. SCANSuite steht im Startmenü, oder von Hand:"
sage ""
sage "  scansuite-fenster"
sage ""
sage "Ohne Fenster, nur auf Tasten hören:"
sage ""
sage "  scansuite"

if ! printf '%s' ":$PATH:" | grep -q ":$BIN:"; then
    sage ""
    warne "$BIN steht nicht in Ihrem Suchpfad."
    # Geprüft wird die Shell des Anwenders, nicht die dieses Skripts:
    # Viele Distributionen tragen den Ordner in /etc/profile ein, das
    # fish nicht liest - bash fände ihn, fish nicht.
    case "$(basename "${SHELL:-bash}")" in
        fish) sage "  fish_add_path ~/.local/bin" ;;
        zsh)  sage "  echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.zshrc" ;;
        *)    sage "  echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.bashrc" ;;
    esac
fi
