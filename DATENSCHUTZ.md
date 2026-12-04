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

## Wenn der Dateiname aus dem Dokument kommt

Beim Namensschema **»Aus dem Dokument«** liest SCANSuite Absender und
Briefdatum aus dem erkannten Text und benennt die Datei danach. Auch
das geschieht vollständig auf Ihrem Rechner: Gelesen wird derselbe
Text, den `tesseract` ohnehin erzeugt — es kommt kein weiterer Dienst
und keine Netzverbindung hinzu.

Gelesen wird dabei auch, **wo** auf dem Blatt eine Zeile steht: Ein
deutscher Geschäftsbrief ist genormt, und die Absenderzeile über dem
Anschriftenfeld ist daran sicherer zu erkennen als an Wörtern. Diese
Koordinaten stehen in der Textebene des PDF, die Sie mit der
Texterkennung ohnehin erzeugen — es wird nichts zusätzlich
gespeichert und nichts verschickt.

Der erkannte Text wird **nicht aufbewahrt**. Er liegt für die Dauer
des Scans in einem Wegwerfordner unter `/tmp` und ist danach weg. Was
bleibt, ist die Textebene im PDF — die wollten Sie, als Sie die
Texterkennung eingeschaltet haben — und der Dateiname.

Für dieses Schema können Sie **Ihre eigene Anschrift** eintragen. Sie
dient einem einzigen Zweck: den Absender vom Empfänger zu
unterscheiden. **Meist ist sie nicht nötig** — SCANSuite erkennt den
Empfänger an der Lage des Anschriftenfelds auf dem Blatt. Die Angabe
ist der Rückfall, wenn sich diese Lage nicht ermitteln lässt.

Diese Angabe **verlässt Ihren Rechner nicht** und wird nirgends
mitgeschickt — auch nicht, wenn Sie ein Geräteprofil beisteuern. Sie
steht aber in der Einstellungsdatei, und die ist Klartext (siehe
unten). Wer das nicht möchte, lässt das Feld leer: Dann greifen nur
die übrigen Regeln, und im Zweifel bleibt es beim Namen
`Scan-Datum-Uhrzeit`.

## Was in der Einstellungsdatei steht

Zielordner, Tastenbelegung, Auflösung, Serveradresse und
Benutzername für die Cloud. Lesbar, zum Nachsehen gedacht — und
deshalb ohne Passwort.

Dazu, **falls Sie sie eingetragen haben**, Ihre eigene Anschrift für
das Namensschema »Aus dem Dokument«. `einstellungen.json` ist
Klartext und landet in jeder Sicherung; das ist bei einer
Postanschrift meist unbedenklich, aber Sie sollen es wissen und nicht
später entdecken.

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
