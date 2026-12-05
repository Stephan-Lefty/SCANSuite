#!/usr/bin/env bash
#
# SCANSuite restlos entfernen.
#
# **Dieses Skript hat gefehlt, und das war ein Fehler.** Am 04.12.2026
# fragte ein Anwender, wie er SCANSuite »sauber und rückstandslos« von
# seinem System bekommt — nachdem es bei ihm nicht funktioniert hatte.
# Wer ein Programm ausprobiert, muss es ohne Suchen wieder loswerden
# können; alles andere ist eine Zumutung.
#
# Entfernt wird nur, was `install.sh` angelegt hat. Die Einstellungen
# bleiben, sofern nicht --mit-einstellungen angegeben ist: Wer neu
# installiert, will seine Tastenbelegung behalten.
#
# **Ihre Scans werden nie angefasst.** Sie liegen im Zielordner, den
# Sie gewählt haben, und gehören Ihnen.

set -euo pipefail

ZIEL="${XDG_DATA_HOME:-$HOME/.local/share}/scansuite"
BIN="$HOME/.local/bin"
ANWENDUNGEN="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
SYMBOLE="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor"
METADATEN="${XDG_DATA_HOME:-$HOME/.local/share}/metainfo"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
SYSTEMDZIEL="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
EINSTELLUNGEN="${XDG_CONFIG_HOME:-$HOME/.config}/scansuite"

sage() { printf '%s\n' "$*"; }
weg() {
    if [ -e "$1" ] || [ -L "$1" ]; then
        rm -rf -- "$1"
        sage "  entfernt: $1"
    fi
}

sage "SCANSuite wird entfernt."
sage ""

# ------------------------------------------------- erst den Dienst anhalten
#
# **Vor dem Löschen.** Ein laufender Dienst hält das USB-Interface;
# wird seine Umgebung unter ihm weggeräumt, bleibt der Scanner für
# andere Programme belegt, bis jemand den Prozess findet.
if command -v systemctl >/dev/null; then
    systemctl --user stop scansuite.service 2>/dev/null || true
    systemctl --user disable scansuite.service 2>/dev/null || true
fi
pkill -f 'scansuite-fenster' 2>/dev/null || true
pkill -f 'scansuite\.ui' 2>/dev/null || true

sage "Dateien:"
weg "$ZIEL"
weg "$BIN/scansuite"
weg "$BIN/scansuite-fenster"
weg "$ANWENDUNGEN/org.scansuite.SCANSuite.desktop"
weg "$METADATEN/org.scansuite.SCANSuite.metainfo.xml"
weg "$AUTOSTART/scansuite.desktop"
weg "$SYSTEMDZIEL/scansuite.service"

for pfad in "$SYMBOLE"/*/apps/scansuite.png; do
    [ -e "$pfad" ] || continue
    weg "$pfad"
done

command -v systemctl >/dev/null && \
    systemctl --user daemon-reload 2>/dev/null || true
command -v update-desktop-database >/dev/null && \
    update-desktop-database "$ANWENDUNGEN" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null && \
    gtk-update-icon-cache -qtf "$SYMBOLE" 2>/dev/null || true

# ------------------------------------------------------------ Einstellungen
case "${1:-}" in
--mit-einstellungen)
    sage ""
    sage "Einstellungen und angelernte Profile:"
    weg "$EINSTELLUNGEN"
    ;;
*)
    if [ -d "$EINSTELLUNGEN" ]; then
        sage ""
        sage "Ihre Einstellungen bleiben in $EINSTELLUNGEN."
        sage "Mit --mit-einstellungen werden auch die entfernt."
    fi
    ;;
esac

# --------------------------------------------------- was Rechte braucht
#
# Die udev-Regel liegt außerhalb des Benutzerverzeichnisses. Sie hier
# ungefragt zu löschen hieße, mit Verwalterrechten zu hantieren, ohne
# danach gefragt worden zu sein.
if [ -e /etc/udev/rules.d/70-scansuite.rules ]; then
    sage ""
    sage "Eine udev-Regel liegt noch im System. Sie gehört nicht dem"
    sage "Benutzer; wenn Sie sie loswerden wollen:"
    sage ""
    sage "  sudo rm /etc/udev/rules.d/70-scansuite.rules"
    sage "  sudo udevadm control --reload-rules"
fi

sage ""
sage "Fertig. **Ihre Scans sind unberührt** — sie liegen in dem"
sage "Ordner, den Sie gewählt hatten."
