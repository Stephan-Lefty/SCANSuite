[Deutsch](README.md) | [English](README.en.md) | [Änderungsprotokoll](CHANGELOG.md) | [TODO](TODO.md) | [Anleitungen](docs/README.md) | [Geräteprofile](scansuite/geraeteprofile/README.md) | [Datenschutz](DATENSCHUTZ.md)

# TODO — SCANSuite

SCANSuite für Linux: fragt die Tasten angeschlossener Scanner ab und belegt
sie mit frei wählbaren Funktionen. Mit Oberfläche, geführter Einrichtung,
optionaler Texterkennung und Scans in die Cloud.

Stand: 05.12.2026, nach Fassung 0.2.0 — **der Umbau auf Betriebsarten
ist durch.** Die Veröffentlichung läuft wieder.

---

## Erledigt

### Forschung

- [x] Speicherstabilität einer dauerhaft offenen SANE-Verbindung gemessen —
      null Byte Zuwachs. Das alte OOM kam vom wiederholten `sane_open`.
- [x] Ursache gefunden, warum die Tastenabfrage über SANE nicht trägt:
      Fehler in `update_button_state()` des pixma-Backends, nach dem Öffnen
      sind nur zwei Ereignisse empfangbar.
- [x] Entscheidung: Tasten am USB-Interrupt-Endpunkt lesen, nicht über SANE
- [x] Alle fünf Tasten der LiDE 400 am Gerät gemessen, Wiederholungen bestätigt
- [x] Gerätekonflikt geklärt: Der Zyklus abgeben → scannen → zurücknehmen trägt

### Gebaut und am Gerät belegt

- [x] Profilschicht, Paketdekodierung, Lauscher, Geräteerkennung
- [x] Scannen über eigene SANE-Anbindung: Farbe, Graustufen, PNG und PDF
- [x] Der Dienst, der alles verbindet — **Tastendruck löst Scan aus**,
      belegt für AUTO SCAN und für mehrseitiges PDF
- [x] Oberfläche mit PySide6 im Design von MailBurg, Farben aus der
      Systempalette, Kontraste in den Tests
- [x] Tray-Symbol mit Pause-Schalter
- [x] Desktop-Benachrichtigungen (ohne sie merkt niemand, dass etwas läuft)
- [x] Vier Namensschemata, fortlaufende Nummer aus dem Zielordner
- [x] Zielordner wählbar
- [x] Installation: `install.sh`, Startmenü, Symbole, AppStream
- [x] Geführte Einrichtung in sieben Schritten
- [x] Anlernen unbekannter Geräte — findet die Tastenstelle selbst
- [x] Lauschstelle (Interface und Endpunkt) wird automatisch ermittelt
- [x] Nachrüsten per Klick, ohne Terminal
- [x] README zweisprachig, CHANGELOG, LICENSE
- [x] Angelernte Profile überleben den Neustart (`~/.config/scansuite/profile.json`)
      und haben Vorrang vor den mitgelieferten
- [x] Geführte Einrichtung am Gerät durchlaufen, Testscan inbegriffen
- [x] Nachrüsten per Klick gelaufen — ocrmypdf aus PyPI, ohne sudo
- [x] Einmalstart: SCANSuite lässt sich nicht mehr mehrfach starten
- [x] 359 Tests, laufen ohne Scanner

### Gebaut, aber noch nicht am Gerät belegt

- [x] **Sendetaste aufgeteilt**: Auswahl Mailprogramm oder Cloud, mit
      Wartezeit — solange die Frage offen steht, hört SCANSuite auf keine
      Taste
- [x] Drei Wege in die Cloud: synchronisierter Ordner, Nextcloud/WebDAV,
      rclone
- [x] Nextcloud-Zugang in der Oberfläche, Passwort im Schlüsselbund
- [x] Ordnerauswahl **vom Server**, mit Durchsteigen und Anlegen
- [x] Achter Schritt in der geführten Einrichtung (überspringbar)
- [x] Hilfekapitel *Scans in die Cloud*

## Der Umbau auf Betriebsarten (05.12.2026) — **durch**

Stephan hatte in der Community gebeten, mit der Installation zu
warten. Der Hinweis ist mit 0.2.0 wieder entfernt: Der Umbau trägt,
und der Durchstich am Gerät ist gelaufen — Messung, Betriebsartwahl,
Tastendruck, Aktion.

Der Grund: SCANSuite las Tasten auf **genau eine Art** — am
USB-Interrupt-Endpunkt, gemessen an einem einzigen Gerät und als
allgemein ausgegeben. Drei von vier Rückmeldungen beschrieben
daraufhin ein Programm, das auf Tastendrücke wartet, die nie ankommen.
Die Annahme war nicht falsch, sondern **zu schmal**.

Die Messung aller installierten Treiber steht in
[forschung/treiberwege.md](forschung/treiberwege.md) — mit den
Befehlen, damit sie wiederholbar ist.

- [x] `betriebsart.moeglich()` fragt je Gerät, was es hergibt, statt
      einen Weg zu unterstellen. `OHNE_TASTEN` ist dort eine
      Betriebsart und keine Fehlermeldung: Scannen, Texterkennung,
      Cloud und die Benennung aus dem Dokument arbeiten unabhängig
      von den Tasten.
- [x] Weg C gebaut (`button-controlled` / `wait-for-button`) und am
      eigenen Gerät belegt — der Scan blieb 90 s stehen, die
      PDF-Taste löste ihn aus.
- [x] **Weg D: Sensoroptionen über `CAP_HARD_SELECT`.** Generisch
      über die Fähigkeitsfahne, nicht über eine Namensliste. **An
      einer CanoScan LiDE 35 belegt** (05.12.2026, gemessen von einem
      Forum-Anwender): vier Tasten, 25 Tastendrücke in 60 Sekunden,
      alle einzeln erkannt.
- [x] Dienst und Assistent auf die Betriebsarten umgebaut. Dabei
      kam heraus, dass **beide von keinem der 758 Tests angefasst
      wurden** — jetzt liegen 46 darauf.
- [ ] Betriebsart je Gerät in den Einstellungen behalten. Der
      Vorschlag ist die beste verfügbare, aber nicht erzwungen: Wer
      den Scanner mit einem anderen Programm teilt, will vielleicht
      nicht, dass SCANSuite ihn beim Warten festhält.
- [x] `--geraete` misst die Betriebsart am Gerät, statt sie aus einer
      Treibertabelle zu schätzen.

### Worauf dieser Umbau wartet (05.12.2026)

Drei Anwender sind um eine Messung gebeten worden, die **ohne
Installation** läuft:

```
scanimage -L
scanimage -A -d GERÄTENAME > scanner-optionen.txt 2>&1
```

- [x] **El Pollo Diablo** (CanoScan LiDE 35, `genesys`): **Weg D
      funktioniert.** 25 Tastendrücke, vier Tasten einzeln, kein
      Dauerfeuer. Nebenbei belegt: `genesys` setzt den Tastenstand
      beim Auslesen zurück, und der Takt von 0,3 s reicht.
- [ ] Offen geblieben: Wie oft er gedrückt hat. 25 wurden erkannt —
      ob dabei welche durchfielen, sagt das Protokoll nicht.
- [ ] **Harry** (CanoScan LiDE 110, `genesys`): will seinen Scanner
      nicht weiter bemühen, und das ist in Ordnung. `genesys` führt je
      Modell eigene Tastenlisten; bei der LiDE 110 stehen in manchen
      Fassungen »PDF function button 1–4« statt scan/file/email/copy.
      Bleibt voraussichtlich ungemessen.
- [ ] **Nightworker** (Epson Perfection 1240U, `epson2`): Beherrscht
      das Gerät `wait-for-button`? Der Treiber fragt den Scanner, und
      `epson2` kennt auch den Fall »push button status unsupported«.
      Bei 26 Jahren Gerätealter offen.
- [ ] Bei Harry ist außerdem **nie nachgemessen**, ob sein Gerät am
      Interrupt doch meldet. Sein Fehler (20× »Input/Output Error an
      Endpunkt 0x89«) kam vom Endpunkt aus dem Profil statt vom
      Gerät — behoben in 0.1.6, bei ihm nicht geprüft.

## Als Nächstes

- [ ] **Anlernen an einem fremden Scanner erproben.** Am eigenen Gerät
      greift es nicht, weil das Profil bekannt ist.
- [x] Angelerntes Profil beisteuern (02.12.2026) — vier Wege, einer davon
      ohne GitHub-Konto; Auswahl geprüfter Geräte in der Einrichtung
- [ ] Der Beisteuern-Knopf ist nie gedrückt worden: Dafür braucht es ein
      angelerntes Gerät, und das eigene ist bekannt.
- [x] Kopie an den Drucker: am Brother HL-L2350DW im WLAN belegt
- [x] Anhang an Thunderbird: belegt, mit Textebene im PDF
- [x] Hilfe im Programm (nicht nur README) — acht Kapitel, F1
- [x] **Hochladen an einer echten Nextcloud belegt** (01.12.2026): SEND
      gedrückt, Auswahl erschienen, Datei über WebDAV hochgeladen, mit
      Textebene. Was dabei auffiel: Es kam keine Rückmeldung auf den
      Bildschirm — behoben, in vier Anläufen. Die Blase steht jetzt mit
      Symbol und Namen im Benachrichtigungsverlauf von Plasma.
- [ ] Die Fehlerfälle beim Hochladen sind weiter nur nachgestellt; »voller
      Speicher« und »Server weg« lassen sich am eigenen Konto nicht
      herbeiführen.
- [x] `python-keyring` ist installiert (01.12.2026). SCANSuite findet
      KWallet über das DBus-Backend; Schreiben, Lesen und Löschen in einer
      Wegwerf-Umgebung nachgewiesen. Der WebDAV-Weg ist jetzt offen.
- [ ] Der **Nachrüst-Knopf für den Schlüsselbund** ist gebaut, aber nie
      gedrückt worden — installiert wurde von Hand über pacman.

## Das Handy am USB (03.12.2026)

Stephan steckte sein Handy an, während SCANSuite lief: **Das Fenster
ging im Sieben-Sekunden-Takt auf und zu.** Zwei Fehler, beide in
0.1.4, beide behoben.

Ein Handy gilt als Scanner-Kandidat — es meldet sich als
»herstellereigen« und hat einen Interrupt-Endpunkt. Beides trifft auf
Scanner zu, und die Klassenliste kann daran nichts unterscheiden.

- [x] **Startschleife.** Der Dienst scheiterte am belegten Interface,
      das Gerät galt als weg, die Hotplug-Ausschau aus 0.1.4 fand es
      drei Sekunden später wieder und baute das Fenster neu auf.
      **Die Kehrseite der Ausschau war schlimmer als das Problem, das
      sie löste.** Jetzt: zwei Versuche, dann in Ruhe lassen und
      sagen, warum. Am angesteckten Handy belegt — ein Fensterneubau
      statt vier in zwölf Sekunden.
- [x] **Kein ordentliches Beenden per SIGTERM.** `aboutToQuit` lief
      nie, der Dienstfaden blieb laufen, Qt zerstörte ihn und brach
      ab (`QThread::~QThread → abort`). Folge: Das USB-Interface
      blieb belegt — auch für den nächsten Start von SCANSuite.

- [ ] **Offen: Soll ein unbekanntes Gerät automatisch genommen
      werden?** Heute nimmt SCANSuite den ersten Kandidaten, auch
      wenn er nur die Klassenliste überstanden hat. SANE als
      Prüfstein wäre verlässlich — was SANE nicht kennt, kann
      SCANSuite nicht scannen —, aber die Abfrage dauert Sekunden und
      antwortet nicht, während SCANSuite das Gerät hält. Bis dahin
      trägt die Fehlstart-Sperre.

## Die eigene Anschrift: offen (03.12.2026)

Stephan verwaltet auch die Post seiner Eltern, mit anderer Anschrift.
**Eine Liste eigener Anschriften wird so nie vollständig** — und für
jeden anderen Anwender ist sie eine Hürde, die er nicht versteht.

- [x] **Gebaut: Der Empfänger wird über die Lage erkannt.** Nach DIN
      5008 steht das Anschriftenfeld links unterhalb der
      Absenderzeile; wer dort steht, ist der Empfänger, ganz gleich
      wie er heißt. An den sechs Dokumenten mit **leerem Adressfeld**
      gemessen: fünf benannt, keiner nach dem Empfänger.
- [ ] **Offen: Soll das Feld in der Oberfläche bleiben?** Es ist der
      Rückfall, wenn keine Koordinaten vorliegen — bei einer
      Textdatei oder einem PDF, das keine hergibt. Als Pflichtangabe
      taugt es nicht mehr; als stiller Zusatz vielleicht. Wird in Ruhe
      entschieden.
- [ ] Dazu gehört die Frage, ob die Hinweistexte in Einrichtung und
      Hilfe noch stimmen: Sie sagen derzeit, ohne die Angabe hieße
      jede zweite Datei nach dem Anwender selbst. Mit der Lage-
      Erkennung gilt das nicht mehr.

## Dateiname aus dem Dokument (03.12.2026)

Gebaut und an nachgestellten Briefen gemessen, **aber nicht an echter
Post.** Stephan scannt einen Stapel ein; daran wird nachjustiert.

So wird gemessen — ohne Installation, ohne Dienst:

```
python3 -m scansuite --brief brief1.pdf brief2.pdf
```

Das zeigt je Brief den erkannten Text, alle Kandidaten mit ihrer
Bewertung und den Namen, der entstünde. Die Vorlagen werden nicht
angefasst.

- [x] **An fünf echten Briefen gemessen (03.12.2026).** Erste Fassung:
      **1 von 5**. Alle sechs nachgestellten Briefe hatte sie
      getroffen — der Beleg dafür, dass erdachte Testfälle hier nicht
      reichen. Nach den Behebungen: **4 von 5**.

      Der fünfte fällt zu Recht durch: Die Texterkennung hat den
      Briefkopf zerstört (der Name der Bank wurde zu einem unlesbaren Fragment). Da ist
      nichts zu retten, und ein geratener Name wäre schlechter als
      keiner.

      Sechs Befunde, alle als Test festgehalten in
      `tests/test_briefkopf.py`, Klasse `TestAnEchterPostGelernt`:
      Absenderzeile ohne Trennzeichen · Datum ohne Tag (»Im November
      2026«, »12/2026«) · Seitenzahlmuster fraß das Datum ·
      »Schreiben vom« verweist auf *andere* Post · Punkt als
      Doppelpunkt gelesen · Behördennamen fehlten.

- [x] **Rechnung nachgezogen (03.12.2026).** Eine echte dreiseitige
      Mobilfunkrechnung, 738 Zeilen. Der Absender saß sofort; das
      Datum war **richtig aus Zufall** — sechs Kandidaten mit gleich
      vielen Punkten, und das Rechnungsdatum gewann allein, weil es
      oben stand. Drei Ursachen behoben: Beschriftung steht über dem
      Wert · zwei Daten mit Bindestrich sind ein Zeitraum · die
      Position muss absolut gemessen werden, nicht als Anteil (bei 738
      Zeilen waren »die ersten 25 Prozent« noch 184 Zeilen, mitten im
      Einzelverbindungsnachweis).

      Jetzt 7 Punkte gegen 0 — begründet statt zufällig.

- [x] **Die Lage auf dem Blatt wird genutzt (03.12.2026).** Stephans
      Frage — »Schreiben sind doch immer gleich aufgebaut« — traf
      einen Punkt: Die Erkennung las nur Zeilen in Leserichtung und
      warf die Koordinaten weg, die im PDF stehen. Gemessen an den
      sechs Dokumenten: Absenderzeile bei 8–11 % von links, 11–16 %
      von oben, 6,5–8,4 pt (Fließtext: 10–14 pt); Briefdatum bei fünf
      von sechs rechts der Mitte im oberen Drittel.

      Zwei Fallen dabei: Das **Anschriftenfeld** liegt direkt unter der
      Absenderzeile und ist genauso klein gesetzt — die Lage darf also
      nur bestätigen, was der Text schon hergibt, sonst wird die
      eigene Anschrift zum Absender. Und Lage **oder** Zeilenindex, nie
      beides: Sie messen dasselbe.

      `poppler-utils` steht jetzt in beiden Paketlisten, und ein Test
      vergleicht jedes aufgerufene Fremdprogramm damit.

- [ ] **Noch keine Handwerkerrechnung.** Die geprüfte war eine
      Mobilfunkrechnung mit Spaltensatz. Eine Rechnung mit
      »Rechnungsdatum« / »Fällig bis« in Fließtextform ist nur
      nachgestellt geprüft.
- [ ] **Schwellen bleiben am Schreibtisch gesetzt.**
      `SCHWELLE_ABSENDER = 5`, `SCHWELLE_DATUM = 2`. Fünf Briefe sind
      kein Beleg für eine Trefferquote.
- [ ] Offen: Soll bei mehrseitigen PDF nur die *erste* Seite
      ausgewertet werden? Derzeit geht der Text aller Seiten in die
      Bewertung, und `KOPFZEILEN = 30` begrenzt nur die Zeilenzahl —
      bei einem Brief mit kurzer erster Seite kann der Briefkopf der
      zweiten Seite mitreden.
- [ ] Offen: **Mehrzeilige Briefköpfe zusammensetzen.** »Bayerische« /
      »Versorgungskammer« in zwei Zeilen ist der Normalfall, nicht die
      Ausnahme — der Logoschriftzug wird zerlegt. Gelöst ist das hier
      nur, weil die Absenderzeile den vollen Namen trug. Fehlt sie,
      bleibt es bei einem Wortfragment.

**Was ohne echte Post auffiel:**

- Der Herstellerfilter-Fehler wiederholte sich im Kleinen: Der Schutz
  vor der eigenen Anschrift verglich Teilstrings und hätte bei einem
  Anwender »Rösner«, der Post von »Rösner & Partner GmbH« bekommt, den
  richtigen Absender weggeworfen. Jetzt zählt der Anteil an der Zeile.
- **tesseract liest den DIN-5008-Trenner »·« als Bindestrich** — an
  echter Post dann auch als »»«. Nur im Erkennungslauf zu sehen, nicht
  an einer Textdatei. Deshalb wird gegen ein *gerendertes* Bild
  geprüft, nicht nur gegen Text.
- Der Reiter »Scannen« wächst mit dem Anschriftkasten von 282 auf
  513 px — auf einem Laptop abgeschnitten. Jetzt rollt er, und der
  Assistent rechnet beim Schemawechsel nach.

## Auflösung und die Absenderzeile (04.12.2026)

Stephans Frage: Mit wie viel dpi soll man Briefe scannen? Gemessen an
seinen sechs Dokumenten — alle mit **300 dpi** gescannt, fünf davon
benannt.

300 dpi ist tesseracts eigene Empfehlung (»works best on images which
have a DPI of at least 300 dpi«). Aber die Rechnung zeigt, wo es eng
wird:

| | 200 dpi | 300 dpi | 400 dpi | 600 dpi |
|---|---|---|---|---|
| Absenderzeile (6,5 pt) | 18 | **27** | 36 | 54 |
| Fließtext (10–14 pt) | 28–39 | **42–58** | 56–78 | 83–117 |

*Zeilenhöhe in Bildpunkten*

**Die Absenderzeile ist die kleinste Schrift auf dem Blatt** — und
genau sie braucht die Erkennung für den Absender. Bei 300 dpi sind
ihre Großbuchstaben rund 19 Bildpunkte hoch, der Fließtext daneben
hat das Doppelte.

- [x] **Hypothese geprüft und widerlegt (05.12.2026).** Derselbe
      Brief mit 600 dpi gescannt. Dieselbe Zeile:

          300 dpi:   Musterstadt Bank XY e.V,. Musterstadt 2
          600 dpi:  IMusterstadt Bank XY e.V.  Musterstadt 2

      (Name und Ort ersetzt — es war echte Post.)

      Die doppelte Auflösung verbesserte **ein** Zeichen (»e.V,.« zu
      »e.V.«) und **erfand ein neues** — das »I« vor dem Ortsnamen,
      vermutlich ein Teil des Logos, das erst bei 600 dpi als
      Buchstabe durchgeht. Entscheidend: Der ausgeschriebene Name der
      Bank bleibt auch bei 600 dpi ein Kürzel.

      **Mehr Auflösung macht aus einem Logo keinen Text.** Die
      Erklärung »zerstörter Briefkopf« in CHANGELOG, README und
      Release-Text stimmt und bleibt stehen. Kein Hinweis in die
      Hilfe, dass höhere Auflösung hilft — er wäre falsch gewesen.

- [ ] **Neuer Befund daraus: ein einzelner Großbuchstabe, der an ein
      Wort klebt.** »IMusterstadt« (Ortsname ersetzt) ist ein
      typischer Lesefehler an
      Logos. Ein Wort, das mit zwei Großbuchstaben beginnt und dann
      klein weitergeht, trägt vorn vermutlich Müll. Vorsichtig
      prüfen — »IBM« und »DVag« dürfen nicht darunter leiden.

## Worauf wir warten (04.12.2026, nach 0.1.6)

Drei Rückmeldungen kamen am 04.12.2026, drei verschiedene Fehler —
alle drei in 0.1.6 behoben oder erklärt. Antworten sind raus.

- [ ] **Harry (CanoScan LiDE 110, LMDE 7).** Hatte den geratenen
      Endpunkt: 20× »Input/Output Error« an 0x89. Behoben. **Was
      seine Rückmeldung klären soll:** ob das Lauschen jetzt trägt —
      und ob seine Ausgabe von `scansuite --geraete` für ein
      geprüftes LiDE-110-Profil reicht. Das wäre die erste Zuschrift
      überhaupt und der erste Einsatz des Beisteuern-Knopfs.
- [ ] **Nightwalker/Markus (Epson, USB).** Hatte die Startschleife
      aus 0.1.4 (»ständige Meldung, dass nicht zugegriffen werden
      kann«) — in 0.1.5 behoben. Ob sein *eigentliches*
      Zugriffsproblem der geratene Endpunkt war, zeigt erst 0.1.6.
- [ ] **Linuxonaut/Holger (Installation).** Kein Programmfehler,
      sondern eine fehlende Angabe: Das .deb braucht Debian 13.
      **Der Weg über `install.sh` ohne PySide6 im System ist nie
      durchgespielt worden** — das Skript zieht es aus PyPI, aber
      belegt ist das nicht. Seine Rückmeldung ist der erste echte
      Test dieses Wegs.

**Was zweimal in drei Tagen passiert ist:** eine Annahme, an einem
einzigen Gerät gemessen — erst der Herstellerfilter (0x04A9), dann
der Endpunkt (0x89). Beide Male lag der richtige Wert schon im
Programm vor und wurde zugunsten einer Tabelle ignoriert. Bei der
nächsten Tabelle zuerst fragen: Gibt es die Auskunft am Gerät?

## Worauf wir warten (03.12.2026, Forum linuxguides.de)

Vier Anwender haben SCANSuite ausprobiert. Zwei scheiterten an
Fehlern, die 0.1.4 behebt; von allen vieren steht die Rückmeldung
aus.

- [ ] **Nightwalker (Markus)** — Ricoh MP 307 im Netz. Startete nicht
      (QtNetwork, 0.1.2). Erwartung: läuft jetzt, findet aber sein
      Gerät nicht — Netzgeräte melden keine Tasten. Gebeten um
      `scansuite --geraete`, um zu sehen, wie SANE den Ricoh benennt.
- [ ] **Harry** — Canon LiDE 110 am USB, LMDE 7. Startete nicht
      (derselbe Fehler). **Der interessanteste Fall:** Ein
      USB-Scanner mit Tasten, den SCANSuite nicht kennt. Wenn das
      Anlernen dort trägt, ist zum ersten Mal belegt, dass es an
      fremder Hardware funktioniert — und das Profil wäre die erste
      echte Zuschrift.
- [ ] **Mastertac** — Canon DR-M1060II (1083:1657). Hat den
      Herstellerfilter selbst diagnostiziert. Erwartung: wird jetzt
      gefunden; ob ein Dokumentenscanner brauchbare Tastencodes
      schickt, ist offen.
- [ ] **Linuxonaut (Holger)** — Epson WorkForce ES-580W, WLAN. Will
      testen. Offen, ob das Gerät auch per USB angeschlossen werden
      kann.

**Was diese Rückmeldungen klären sollen:** Ob die Klassenliste bei
fremden Geräten richtig trennt. Sie ist an genau einem Gerät
gemessen; sortiert sie jemandes Scanner fälschlich aus, ist das der
nächste echte Befund.

## Noch offen

- [ ] Scan dauert in der Kette 10–11,5 s statt 5,5 s, weil das Gerät je Scan
      geöffnet und geschlossen wird. Bei vielen Seiten lohnt eine Messung.
- [ ] Die Gerätesuche findet auch Mäuse und Tastaturen — sie muss auf
      Scanner eingegrenzt werden, wofür SANE die zuverlässigste Quelle ist.
- [ ] Alle Profile außer `lide400` sind aus dem Treiberquelltext übernommen
      und an keinem Gerät geprüft. Die Markierung `bestaetigt` muss ehrlich
      bleiben.
- [ ] Lesbarkeitswerkzeug nach MailBurgs Vorbild, das jedes Fenster bei
      9 bis 24 pt durchspielt
- [x] Übersicht »Getestet auf« in beiden README (03.12.2026) — mit dem,
      was die jeweilige Prüfung aussagt, und was ungeprüft bleibt
- [x] Entschieden (03.12.2026): **kein englisches TODO, keine englische
      Datenschutzerklärung.** Das Programm selbst gibt es nur auf Deutsch;
      eine englische Nebendokumentation würde mehr versprechen, als dahinter
      steht. Das englische README bleibt — es sagt jetzt in der ersten Zeile,
      dass die Oberfläche deutsch ist, damit niemand erst nach der
      Installation darauf stößt.

## Veröffentlichung

- [x] Echte Gerätekennung aus allen Dateien entfernt (ersetzt durch `A1B2C3`)
- [x] Commit-Adresse auf die öffentliche umgeschrieben, solange lokal
- [x] Repo öffentlich, deutsche Beschreibung, englische Themen
- [x] Überall klargestellt, dass es ein Linux-Programm ist: Repo-Beschreibung,
      beide README, Startmenü, AppStream, Debian- und Arch-Paket
- [ ] Offen: ob das Repo selbst von `SCANSuite` in `SCANSuite-fuer-Linux`
      umbenannt wird. Das ändert die URL aller Release-Dateien; GitHub
      leitet zwar um, aber der Strichcode im README zeigt dann ins Leere.
- [x] CI: Tests auf Python 3.11 und 3.13
- [x] `.deb` gebaut, installiert, geprüft und wieder entfernt — in einem
      debian:trixie-Container, nicht auf Ubuntu
- [x] PKGBUILD für Arch
- [x] Release 0.1.0 mit Paket
- [x] **Release 0.1.1 mit Paket** (01.12.2026) — Scans in die Cloud
- [x] Texterkennung am Gerät belegt: 144 Wörter aus einem echten Scan
- [x] Start, sobald der Scanner angesteckt wird (`--nur-mit-scanner`)
- [x] udev-Regel mitgeliefert
- [x] Das `.deb` auf echtem Debian ausprobiert (02.–03.12.2026): GuideOS 1.1
      und Debian 13 mit GNOME, beide in einer VM. Dabei kam der Befund
      heraus, der 0.1.3 nötig machte — `python3-pyside6.qtnetwork` fehlte.
- [x] Arch + GNOME aus dem PKGBUILD gebaut und gestartet (03.12.2026)
- [ ] **Der GNOME-Hinweis beim Schließen ist nie an echtem GNOME gesehen
      worden.** Geprüft sind nur die Code-Pfade mit abgeschalteter
      Symbolablage unter KDE.
- [ ] Kein Flatpak: SANE-Backends, USB-Zugriff und udev-Regeln sind in
      der Sandbox nicht tragfähig. Begründung in `paketierung/README.md`.
