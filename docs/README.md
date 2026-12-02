[Übersicht](../README.md) | [English](../README.en.md) | [Änderungsprotokoll](../CHANGELOG.md) | [TODO](../TODO.md) | [Geräteprofile](../scansuite/geraeteprofile/README.md) | [Datenschutz](../DATENSCHUTZ.md)

# Anleitungen

**Die ausführliche Anleitung steckt im Programm** — Taste **F1**, acht
Kapitel. Dort steht sie richtig: Wer nicht weiterkommt, klickt auf
Hilfe und sucht nicht in einem Repository.

Hier liegt, was darüber hinausgeht — für alle, die bauen, paketieren
oder nachvollziehen wollen, warum SCANSuite ist, wie es ist.

## Für Anwender

- **[Übersicht und Installation](../README.md)** – was SCANSuite tut,
  wie es auf Debian, Arch und allem anderen hineinkommt, welche
  Scanner geprüft sind.
- **[Datenschutz](../DATENSCHUTZ.md)** – was SCANSuite sammelt
  (nichts), wo das Cloud-Passwort liegt und was beim Beisteuern eines
  Profils hinausgeht.
- **[Änderungsprotokoll](../CHANGELOG.md)** – was sich mit jeder
  Fassung geändert hat, und warum.

## Für Mitwirkende

- **[Geräteprofile einpflegen](../scansuite/geraeteprofile/README.md)** –
  was eine Zuschrift mitbringt, welche vier Felder ergänzt werden
  müssen, und warum `bestaetigt` eine Zusage ist.
- **[Pakete bauen](../paketierung/README.md)** – das `.deb`, das
  PKGBUILD für Arch, und warum es kein Flatpak gibt.
- **[Messprotokoll](../forschung/messprotokoll.md)** – die Messungen,
  auf denen SCANSuite steht: warum die Tastenabfrage über SANE nicht
  trägt, wie der Wechsel zwischen USB und SANE gemessen wurde, und was
  im Betrieb schiefging.
- **[TODO](../TODO.md)** – was ansteht und was offen geblieben ist.

## Dateien, die mitgeliefert werden

- **[udev-Regel](../udev/70-scansuite.rules)** – Zugriff auf den
  Scanner für Systeme, auf denen `uaccess` nicht greift.
- **[systemd-Unit](../systemd/scansuite.service)** – SCANSuite als
  Nutzerdienst, der startet, sobald ein Scanner angesteckt wird.

## Tests

Sie laufen ohne Scanner:

```
python3 -m unittest discover -s tests
```
