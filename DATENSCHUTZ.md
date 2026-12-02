[Deutsch](README.md) | [English](README.en.md) | [Änderungsprotokoll](CHANGELOG.md) | [TODO](TODO.md) | [Anleitungen](docs/README.md) | [Geräteprofile](scansuite/geraeteprofile/README.md) | [Datenschutz](DATENSCHUTZ.md)

# Datenschutz

Was SCANSuite mit Ihren Daten tut — und was nicht.

## Das Wichtigste zuerst: SCANSuite sammelt nichts

Keine Nutzungsstatistik, keine Absturzberichte, keine Prüfung auf
Aktualisierungen. **SCANSuite baut von sich aus keine Verbindung ins
Internet auf.** Es gibt keinen Server, der etwas von Ihnen erfährt.

Verbindungen entstehen nur dort, wo Sie es eingerichtet haben:

| Wobei | Wohin |
|---|---|
| Scan in die Cloud | Zu **Ihrem** Server, den Sie eingetragen haben |
| Profil beisteuern | Erst, wenn Sie den Knopf drücken — und Sie sehen vorher, was hinausgeht |
| Fehlendes nachrüsten | Zur Paketverwaltung Ihrer Distribution, nach Ihrer Zustimmung |

## Wo Ihre Scans liegen

Im Zielordner, den Sie gewählt haben. SCANSuite legt sie dort ab und
rührt sie danach nicht mehr an — **eine vorhandene Datei wird nie
überschrieben.**

Ist eine Cloud eingerichtet, geht eine Kopie **zusätzlich** dorthin,
nie stattdessen. Scheitert das Hochladen, bleibt der Scan im
Zielordner, und die Meldung nennt den Dateinamen.

## Die Texterkennung läuft auf Ihrem Rechner

`ocrmypdf` und `tesseract` arbeiten lokal. **Kein Scan verlässt für die
Texterkennung Ihren Rechner** — es gibt keinen Cloud-Dienst dahinter,
und es ist auch keiner vorgesehen.

## Wo das Cloud-Passwort liegt

Im Schlüsselbund Ihres Systems — KWallet unter KDE, die
Passwortverwaltung unter GNOME. **Nie in der Einstellungsdatei.**

Das ist kein Detail: `~/.config/scansuite/einstellungen.json` ist
Klartext und landet in jeder Sicherung. Fehlt die Anbindung an den
Schlüsselbund, bietet SCANSuite den WebDAV-Zugang deshalb gar nicht
erst an, statt das Passwort irgendwohin zu schreiben.

Für Nextcloud gehört dort ein **App-Passwort** hinein, nicht Ihr
eigenes: Es lässt sich einzeln widerrufen und taugt nicht zum Anmelden
an der Weboberfläche.

## Was in der Einstellungsdatei steht

Zielordner, Tastenbelegung, Auflösung, Serveradresse und
Benutzername für die Cloud. Lesbar, zum Nachsehen gedacht — und
deshalb ohne Passwort.

Dazu kommen angelernte Geräteprofile in
`~/.config/scansuite/profile.json`: USB-Kennung des Geräts und die
Tastennamen, die Sie eingetragen haben.

## Was beim Beisteuern eines Profils hinausgeht

Nur, wenn Sie den Knopf drücken — und Sie sehen den vollständigen Text
vorher im Fenster.

Enthalten sind: USB-Hersteller- und Produktkennung, die Bezeichnung
des Geräts, die Tastennamen und wie das USB-Paket aufgebaut ist.
**Keine Seriennummer, kein Benutzername, kein Pfad.** Die Kennungen
trägt jedes Gerät desselben Typs.

Darauf wird nicht vertraut, sondern geprüft: Eine Erlaubnisliste lässt
nur die bekannten Felder durch, und jedes davon wird nach
Mailadressen, Benutzerpfaden und Seriennummern durchsucht — auch die
Tastennamen, denn die tippen Sie von Hand ein. Findet sich etwas,
**verweigert SCANSuite die Meldung** und sagt, wo. Stillschweigend zu
löschen wäre falsch: Was wegfiele, wüssten Sie sonst nicht.

## Das Protokoll

Läuft SCANSuite als Dienst, schreibt es eine Zeile je Tastendruck ins
Journal Ihres Systems: welche Taste, welche Aktion, welche Datei. Bei
einem Upload steht dort auch die vollständige Zieladresse.

Das bleibt auf Ihrem Rechner und unterliegt den Aufräumregeln Ihres
Systems (`journalctl --vacuum-time`).

## Verantwortlich

SCANSuite ist freie Software unter der [MIT-Lizenz](LICENSE), ohne
Gewährleistung. Es gibt keinen Betreiber und keine Stelle, die Daten
erhebt — die Verantwortung für Ihre Scans und Ihren Cloud-Zugang liegt
bei Ihnen.

Fragen und Befunde: [Issues](https://github.com/Stephan-Lefty/SCANSuite/issues).
