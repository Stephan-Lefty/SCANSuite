[Übersicht](../README.md) | [English](../README.en.md) | [Änderungsprotokoll](../CHANGELOG.md) | [TODO](../TODO.md) | [Anleitungen](../docs/README.md) | [Datenschutz](../DATENSCHUTZ.md)

# Pakete bauen

## Debian, Ubuntu, GuideOS

Das `.deb` entsteht aus dem Verzeichnis `debian/` im Wurzelverzeichnis:

```
dpkg-buildpackage -us -uc -b
```

Gebaut wird in der CI in einem `debian:trixie`-Container, **nicht** auf
Ubuntu. Der Grund ist nicht Pedanterie: Die Paketnamen unterscheiden
sich, Ubuntu 24.04 kennt PySide6 gar nicht als Paket. Auf dem falschen
System zu prüfen wäre schlimmer als gar nicht zu prüfen — der Lauf
würde grün, und das Paket hätte beim Anwender trotzdem kein Fenster.

Geprüft wird in der CI das **installierte Paket**, nicht der Bau:
Dateien an ihren Plätzen, Programmaufruf, Symbolsuche, Fassungsnummer
— und das Deinstallieren.

## Arch, Manjaro, EndeavourOS

`arch/PKGBUILD`. Aus dem Verzeichnis heraus:

```
makepkg -si
```

Ein Hinweis, der sonst Zeit kostet: **`ocrmypdf` gibt es in den
offiziellen Arch-Repos nicht**, es liegt im AUR. Deshalb steht es hier
nicht unter `depends`. SCANSuite holt es bei Bedarf selbst aus PyPI in
seine eigene Umgebung — ohne Verwalterrechte.

## Andere Distributionen

`./install.sh` aus dem Wurzelverzeichnis. Das legt eine eigene
Umgebung unter `~/.local/share/scansuite` an und verbindet sie mit den
Systempaketen. Auf Arch, Manjaro und Debian 12 aufwärts ist das der
einzige gangbare Weg ohne Paket: Dort ist das System-Python nach
PEP 668 »extern verwaltet«, und `pip install --user` verweigert den
Dienst.

## Warum kein Flatpak

Erwogen und verworfen. SCANSuite braucht die SANE-Backends des
Systems, direkten Zugriff auf das USB-Gerät und passende
udev-Regeln. Was davon in einer Sandbox nachzubilden wäre, stünde in
keinem Verhältnis — und ein Flatpak, das den Scanner nicht findet,
wäre schlechter als kein Flatpak.
