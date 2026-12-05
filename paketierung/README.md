[Übersicht](../README.md) | [English](../README.en.md) | [Änderungsprotokoll](../CHANGELOG.md) | [TODO](../TODO.md) | [Anleitungen](../docs/README.md) | [Datenschutz](../DATENSCHUTZ.md)

# Pakete bauen

## Eine Fassung veröffentlichen

**Das Release legt den Tag an — nicht umgekehrt.** Bis zum 02.12.2026
wurde erst getaggt; der Paketbau startete dann, bevor es ein Release
gab, an das sich etwas hängen ließ. Das war ein Wettrennen, und
zweimal in Folge hat die CI verloren.

1. Version setzen: `scansuite/__init__.py`, `paketierung/arch/PKGBUILD`,
   `debian/changelog`, `CHANGELOG.md` und der Release-Eintrag in
   `scansuite/paketdaten/*.metainfo.xml`. Ein Test meldet sich, wenn
   die AppStream-Datei die Fassung nicht kennt.
2. Installieren und **im Programm nachsehen**, ob die neue Nummer
   dasteht — `./install.sh`, dann Hilfe mit F1. Der Code ist dabei
   selten das Problem; der Stand auf der Platte schon.
3. Alles committen und pushen.
4. Release-Text neben dem Repo ablegen
   (`../.scansuite-releasetexte/vX.Y.Z.md`).
5. Veröffentlichen — **mit `--target main`, ohne vorher zu taggen:**

   ```
   gh release create v0.1.3 --repo Stephan-Lefty/SCANSuite --target main --title "…" --notes-file "../.scansuite-releasetexte/v0.1.3.md"
   ```

   Das legt Tag und Release in einem Schritt an und stößt den
   Paketbau an. Er hängt zwei Dateien an: `scansuite_X.Y.Z_all.deb`
   und dieselbe noch einmal als `scansuite.deb` — nur so bleibt der
   Installationsbefehl im README gültig, ohne dass jemand die Nummer
   nachzieht.
6. Nachsehen, ob das Paket wirklich dranhängt, und hineinschauen:

   ```
   gh release view v0.1.3 --json assets -q '.assets[].name'
   ```

7. **Zuletzt in den Zuschriften-Ordner sehen**
   (`../SCANSuite-Zuschriften/`) — liegt dort ein Geräteprofil, kommt
   es mit der nächsten Fassung mit.


## Debian, Ubuntu, GuideOS

Das `.deb` entsteht aus dem Verzeichnis `debian/` im Wurzelverzeichnis:

```
dpkg-buildpackage -us -uc -b
```

Gebaut wird in der CI in einem `debian:trixie`-Container, **nicht** auf
Ubuntu. Der Grund ist nicht Pedanterie: Die Paketnamen unterscheiden
sich, und Ubuntu kennt `python3-pyside6` erst ab 26.04 —
24.04 und alle Ableger davon (Zorin OS 18, Mint 22) gehen leer aus. Auf dem falschen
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
