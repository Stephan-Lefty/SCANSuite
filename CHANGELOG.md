[Deutsch](README.md) | [English](README.en.md) | [Änderungsprotokoll](CHANGELOG.md) | [TODO](TODO.md) | [Anleitungen](docs/README.md) | [Geräteprofile](scansuite/geraeteprofile/README.md) | [Datenschutz](DATENSCHUTZ.md)

# Änderungen

Alle bemerkenswerten Änderungen an SCANSuite.
Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
die Versionierung [Semantic Versioning](https://semver.org/lang/de/).

## [0.2.0] – 2026-12-05

**SCANSuite fragt jetzt erst, was Ihr Scanner hergibt, und wählt
danach den Weg zu den Tasten.** Für Besitzer älterer CanoScan-Modelle
ist das der Unterschied zwischen »tut nichts« und »funktioniert«.

### Der Grund für diese Fassung

Bis 0.1.6 las SCANSuite die Tasten auf **genau eine Art**: am
USB-Interrupt-Endpunkt. Das war an einer CanoScan LiDE 400 gemessen
und als allgemein ausgegeben. Vier Anwender aus der
Linux-Guides-Community haben andere Geräte ausprobiert, und bei drei
von ihnen kam nie ein Tastendruck an — sie saßen vor einem Programm,
das auf etwas wartete, was es nicht geben konnte, und jeder hielt
zuerst sich oder seine Installation für die Ursache.

Die Annahme war nicht falsch, sondern **zu schmal**. Die Messung aller
installierten SANE-Treiber (`forschung/treiberwege.md`) ergab vier
verschiedene Wege — und keinen Treiber, der alle anbietet.

### Neu

- **Tasten über den Treiber lesen.** Viele Scanner melden ihre Tasten
  nicht von selbst, führen sie aber als eigene Treibereinstellung.
  SCANSuite fragt sie dann dreimal pro Sekunde ab. Jede Taste lässt
  sich einzeln belegen — mit dem Unterschied, dass der Scanner
  währenddessen belegt bleibt.

  **An einer CanoScan LiDE 35 belegt** (05.12.2026, gemessen von einem
  Anwender): vier Tasten, 25 Tastendrücke in 60 Sekunden, alle einzeln
  erkannt. Das betrifft die älteren CanoScan-Modelle (LiDE 35 bis 220,
  500F, 700F) sowie Plustek, HP ScanJet, Medion, Xerox, Syscan, Pentax
  und Visioneer.

- **»Ohne Tasten« ist eine Betriebsart, keine Fehlermeldung.** Gibt
  ein Gerät seine Tasten nicht her, sagt SCANSuite das — und dass
  Scannen, Texterkennung, Cloud und die Benennung aus dem Dokument
  unabhängig davon arbeiten. Die Einrichtung läuft weiter und
  überspringt nur den Schritt, in dem es nichts zuzuordnen gibt.

- **`scansuite --geraete` misst statt zu schätzen.** Die Auskunft
  öffnet das Gerät und fragt es; wo das nicht geht, steht
  »(geschätzt)« dabei.

- **`werkzeuge/tastenprobe.py`** — ein eigenständiges Prüfskript, das
  nur Python und libsane braucht. Es hält eine Verbindung offen und
  fragt zyklisch ab; `scanimage -A` kann diese Frage grundsätzlich
  nicht beantworten, weil es das Gerät je Aufruf öffnet und schließt.

### Behoben

- **Der Dienst lauschte an Endpunkten, die nie etwas melden.** Jetzt
  prüft er vorher und sagt es, statt ins Leere zu warten.

- **Die Einrichtung blieb bei tastenlosen Geräten stehen.** Der
  »Weiter«-Knopf hing an den gefundenen Tasten; ohne sie kam niemand
  zu Ablage, Cloud, Auflösung und Testscan — also nicht an die Teile,
  die bei ihm funktionieren.

- **Eine Behauptung über fremde Hardware.** Ließ sich ein Gerät nicht
  befragen, stand dort »Ihr Scanner gibt seine Tasten nicht her«.
  Jetzt steht da, dass SCANSuite nicht nachsehen konnte, mit dem
  häufigsten Grund: Es läuft schon und hält das Gerät selbst.

- **Ein Weg, den der Dienst nur halb kannte.** »Auf Tastendruck
  warten« ist gebaut und am Gerät belegt, aber der Dienst kann ihn
  nicht ausführen — er hätte stattdessen am USB-Interrupt gelauscht,
  also genau der Fehler, den diese Fassung behebt. Solche Geräte
  bekommen jetzt »ohne Tasten« und damit die ehrliche Auskunft, bis
  der Weg vollständig ist. Gefunden hat ihn keine Testzeile, sondern
  der Versuch, einem Anwender zu erklären, was seine Fassung für ihn
  tut.

- **Eine falsche Aussage in der Dokumentation.** Hier stand, die
  SANE-Spezifikation kenne für Tasten keinen Standard. Sie kennt die
  Fähigkeitsfahne `SANE_CAP_HARD_SELECT`; nur die Namen sind nicht
  vorgeschrieben. Diese Behauptung hat eine Woche lang einen
  Alleingang begründet.

### Für Entwickler

- `Taste.code` darf eine Zahl oder ein Name sein; `codetext` macht
  daraus die Anzeige. Sensortasten heißen in der Einstellungsdatei
  `copy` statt `0x05` — künstliche Nummern hingen an der Reihenfolge,
  in der der Treiber seine Optionen aufzählt.
- Der Dienst und die geführte Einrichtung waren von **keinem** der 758
  Tests angefasst. Jetzt liegen 46 Tests darauf.
- 824 Tests, weiter ohne Scanner lauffähig.

## [0.1.6] – 2026-12-04

**Behebt den Grund, warum SCANSuite an fremden Scannern scheiterte.**
Wer 0.1.5 oder älter hat, sollte wechseln.

### Behoben

- **Die Tasten wurden an einem geratenen USB-Endpunkt gelesen.** Von
  Harry am 04.12.2026 gemeldet: Seine CanoScan LiDE 110 wird gefunden,
  das Lauschen scheitert zwanzigmal hintereinander mit »Input/Output
  Error« an Endpunkt 0x89 — danach gibt SCANSuite auf.

  Jedes mitgelieferte Profil trägt Endpunkt 0x89 und Schnittstelle 0,
  abgeleitet von der einen CanoScan LiDE 400, an der entwickelt wurde.
  Die LiDE 110 steht in keinem Profil und bekommt deshalb das
  generische — also dieselbe Vermutung.

  **Dabei liest SCANSuite die richtige Stelle längst aus dem
  USB-Deskriptor** und hatte sie beim Lauschen weggeworfen. Am eigenen
  Gerät fällt das nie auf, weil Vermutung und Wirklichkeit dort
  übereinstimmen. Es ist dieselbe Art Fehler wie der Herstellerfilter
  in 0.1.4: eine Annahme, an einem einzigen Gerät gemessen.

  Jetzt gewinnt das Gerät; das Profil bleibt der Rückfall, wenn sich
  nichts ermitteln lässt. Weichen beide voneinander ab, steht das im
  Protokoll.

- **Zwanzig Lesefehler in derselben Sekunde.** In Harrys Protokoll
  standen alle bei 7,5 s: Ein Endpunkt, der sofort »Input/Output
  Error« liefert, wartet nicht auf das Zeitlimit, und die Schleife
  verbrennt eine Viertelsekunde lang einen Rechenkern. Jetzt liegen
  0,2 Sekunden dazwischen.

- **Das Paket ließ sich auf älteren Systemen nicht installieren**, und
  nichts sagte warum. `python3-pyside6` gibt es erst ab Debian 13
  (trixie) und Ubuntu 24.04; davor meldet `apt` nur »ist aber nicht
  installierbar« für vier Pakete. Beide README nennen jetzt die
  Voraussetzung und den Weg über `install.sh`, das PySide6 bei Bedarf
  selbst holt.

### Geändert

- **Jede Datei trägt eine zweistellige Zählnummer**, auch die erste:
  `Stadtwerke Musterstadt-20261127-01.pdf`.

  Zwei Stellen, weil der Dateimanager sonst »-10« vor »-2« stellt — er
  vergleicht Zeichen und nicht Zahlen.

  **Und die Nummer ab der ersten Datei**, weil der zweite Brief
  derselben Stelle erst Wochen später kommen kann. Ohne sie müsste die
  erste dann nachträglich umbenannt werden — und sie kann längst
  verschickt oder in einer Cloud liegen. Wer irgendwann alle Belege
  einscannt, hat die Nummer als Normalfall und nicht als Ausnahme.

  Überschrieben wurde auch vorher nie; der Kollisionsschutz greift
  seit der ersten Fassung. Er war nur unsichtbar, und die Ordnung
  stimmte nicht.

- **Der Empfänger wird über die Lage erkannt, nicht über eine
  Namensliste.** Stephans Einwand am 03.12.2026: Er verwaltet auch die
  Post seiner Eltern, mit anderer Anschrift — eine Liste eigener
  Anschriften wird so nie vollständig, und für jeden anderen Anwender
  ist sie eine Hürde, die er nicht versteht.

  Nach DIN 5008 hat das Anschriftenfeld einen festen Platz: links,
  unterhalb der kleingedruckten Absenderzeile. Wer dort steht, ist der
  Empfänger — **ganz gleich wie er heißt und ohne dass jemand etwas
  einträgt.**

  Gerechnet wird von der Absenderzeile aus, nicht von festen
  Prozentwerten: An echter Post lagen die beiden nur vier
  Prozentpunkte auseinander, und eine feste Grenze hätte das eine für
  das andere genommen.

  An den sechs Dokumenten gemessen, **mit leerem Adressfeld**: fünf
  benannt, keiner nach dem Empfänger. Das Feld in den Einstellungen
  bleibt als Rückfall für den Fall ohne Koordinaten — etwa eine
  Textdatei oder ein PDF, das keine hergibt.

  Offen: Ob das Feld in der Oberfläche überhaupt noch angeboten werden
  soll. Das wird in Ruhe entschieden.

## [0.1.5] – 2026-12-03

### Behoben

- **Das Fenster ging im Sieben-Sekunden-Takt auf und zu**, solange ein
  Handy am USB hing. Am 03.12.2026 am eigenen Rechner gefunden.

  Ein angestecktes Handy gilt als Scanner-Kandidat: Es meldet sich als
  »herstellereigen« und hat einen Interrupt-Endpunkt — beides trifft
  auf Scanner zu. Sein USB-Interface lässt es aber nicht belegen, weil
  es für den Dateizugriff festgehalten wird. Der Dienst scheiterte,
  das Gerät galt als weg, die Hotplug-Ausschau aus 0.1.4 fand es drei
  Sekunden später wieder und baute das Fenster neu auf. Und wieder.

  **Die Kehrseite der Ausschau war schlimmer als das Problem, das sie
  löste.** Jetzt wird ein Gerät, bei dem der Dienst zweimal sofort
  endet, in Ruhe gelassen — mit einer Meldung, die sagt, woran es
  liegt und dass es bei einem Handy der Normalfall ist. Beim Abziehen
  bekommt es eine neue Chance. Gezählt wird unabhängig vom Grund:
  »Resource busy« ist nur einer von vielen.

- **Beim Beenden per SIGTERM blieb das USB-Interface belegt.** Über
  das Tray-Menü wurde der Dienstfaden angehalten, über
  `systemctl --user stop` nicht: Qt bekam das Signal nie zu sehen,
  `aboutToQuit` lief nicht, und ein laufender `QThread` wurde
  zerstört — in der Rückverfolgung
  `QThread::~QThread → QMessageLogger::fatal → abort`.

  Schlimmer als der Abbruch ist, was er hinterlässt: Das nächste
  Programm — auch SCANSuite selbst beim Neustart — findet den Scanner
  belegt.

### Neu

- **Benennung »Aus dem Dokument«.** Absender und Briefdatum werden aus
  dem erkannten Text gelesen; die Datei heißt dann etwa
  `Stadtwerke Musterstadt-20261127.pdf` statt
  `Scan-20261203-101544.pdf`. Wer einen Stapel Post abarbeitet, hat
  sonst zwanzig Dateien, die alle auf dieselbe Viertelstunde datiert
  sind — der Scanzeitpunkt ist die unwichtigste Angabe an einem Brief.

  Das Datum steht hinten, nicht vorn: Vorn sortierte der Dateimanager
  nach Datum, so stehen alle Briefe derselben Stelle beieinander.

  **Erst schreiben, dann benennen.** Der Name steht erst fest, wenn
  der Text erkannt ist, und erkannt wird erst, wenn die Datei
  geschrieben ist. Scheitert etwas daran — kein Text, kein Absender,
  kein Datum, ein Dateisystem, das nicht umbenennen mag —, behält die
  Datei den Namen aus der Vorgabe. Ein Scan geht an einem Dateinamen
  nicht verloren.

  Gelesen wird der Text, den `ocrmypdf` ohnehin erzeugt
  (`--sidecar`); ein zweiter Erkennungslauf hätte die Scandauer
  verdoppelt. Nur beim PNG wird eigens `tesseract` angesetzt, weil
  dort kein `ocrmypdf` läuft — und nur bei diesem einen Schema.
- **Feld »Meine Anschrift«** in Einrichtung und Einstellungen. Die
  eigene Anschrift steht in jedem Brief, den man bekommt, und meist
  ordentlicher gedruckt als der Briefkopf des Absenders: **die
  teuerste Verwechslung, die hier möglich ist.** Ohne diese Angabe
  hieße jede zweite Datei nach dem Anwender selbst. Sie verlässt den
  Rechner nicht und wird auch beim Beisteuern eines Profils nicht
  mitgeschickt.
- **`scansuite --brief DATEI`** zeigt, welcher Name aus einem Dokument
  entstünde: den erkannten Text, alle Kandidaten für Absender und
  Datum mit ihrer Bewertung, und das Ergebnis. Liest PDF, Bild oder
  Textdatei; die Vorlage wird nicht angefasst. Ohne dieses Werkzeug
  wäre die Erkennung nur über Scannen und Namendeuten zu prüfen.

### An echter Post nachgezogen

**Von fünf echten Briefen traf die erste Fassung einen.** Alle sechs
nachgestellten Briefe hatte sie getroffen — das ist der Beleg dafür,
dass erdachte Testfälle hier nicht reichen. Nach den folgenden
Behebungen sind es vier von fünf; der fünfte fällt zu Recht durch, weil
die Texterkennung den Briefkopf zerstört hat (aus dem Namen der Bank
wurde ein unlesbares Fragment).

- **Die Absenderzeile braucht kein Trennzeichen.** Gesucht wurde nach
  »·«, die Briefe trugen »Musterkammer Bayern 81920 Musterstadt« und
  »Landesmusteramt Musterstadt » 10700 Musterstadt«. Das tragfähige Merkmal ist
  nicht das Zeichen, sondern der Bau: ein Name, dahinter Postleitzahl
  und Ort, in einer Zeile. Das ist das verlässlichste Feld im ganzen
  Brief — es ist für Maschinen gesetzt.
- **Das Briefdatum hat oft keinen Tag.** »Im November 2026«,
  »12/2026« — Serienbriefe datieren auf den Monat, weil sie über Tage
  verschickt werden. Der Dateiname endet dann auf `JJJJMM`: Einen Tag
  dazuzuschreiben, der im Brief nicht steht, wäre eine Behauptung.
- **»Seite 1/2« fraß »12/2026«.** Das Muster für Seitenzahlen war
  `\d+/\d+` und traf auch Monat/Jahr. Ein Versorgungsnachweis lief
  auf »kein Datum erkannt«, obwohl das Format beherrscht wurde.
- **»Schreiben vom« stand in der Liste der *guten* Signalwörter.** In
  »ich möchte Sie an mein Schreiben vom 06.08.2026 erinnern« gehört
  das Datum einem anderen Brief. Verweise zählen jetzt dagegen.
- **Der Punkt nach der Tageszahl darf ein Doppelpunkt sein.** Ein
  Behördenbrief war auf »3: November 2026« datiert; ohne das fiel sein
  Datum durch, und genommen wurde der Verweis von oben.
- **Behördennamen ergänzt** — Landesverwaltungsamt, Versorgungskammer,
  Versorgungsservice und weitere. Dazu zählen Branchenwörter
  (»Versicherung«, »Bank«) jetzt **schwächer** als Behördennamen:
  »Allgemeine Versicherung AG« bekam mehr Punkte als »Musterka« und wäre
  als Dateiname genommen worden.
- **Die Webadresse belegt den Namen.** Ein Briefkopf ist typografisch
  gesetzt; die Texterkennung zerlegt ihn in Zeilen und verliest
  Zeichen (»Musterka« / »Mus%« / »Allgemeine Versicherung AG«).
  `www.musterka.de` dagegen ist ASCII und fehlerfrei gelesen — sie zeigt,
  welches Wort im Kopf der Name ist. Der Beleg greift nur, wenn er
  weiter oben steht *und* der Punktsieger den Namen nicht schon trägt;
  ohne die zweite Bedingung verdrängte er den besseren Kandidaten.
- **`scansuite --brief` liest vorhandene Textebenen.** Ein PDF, das
  SCANSuite mit Texterkennung geschrieben hat, trägt den Text schon;
  `pdftotext` holt ihn in Millisekunden statt in Minuten. Und es ist
  derselbe Text, mit dem SCANSuite im Betrieb arbeitet — wer beim
  Prüfen einen neu erkannten liest, prüft das falsche.

### Die Rechnung nachgezogen

Eine echte dreiseitige Mobilfunkrechnung, 738 Zeilen Text. Der
Absender saß sofort, das Datum war **richtig aus Zufall**: Sechs
Kandidaten hatten genau gleich viele Punkte, und das Rechnungsdatum
gewann allein, weil es weiter oben stand. Drei Ursachen:

- **Die Beschriftung steht über dem Wert.** »Datum« in einer Zeile,
  »31.07.2026« in der nächsten — bei Spaltensatz trennt die
  Texterkennung Feldname und Inhalt. Gesucht wurde nur in derselben
  Zeile. Jetzt zählt die Zeile darüber mit, positiv wie negativ.
- **Zwei Daten mit Bindestrich sind ein Zeitraum.** Ein strukturelles
  Merkmal statt eines Signalworts: »01.07.26-31.07.26« stand unter
  einer Tabellenüberschrift »Zeitraum«, die *vier* Zeilen entfernt
  war. Das Fenster für Beschriftungen so weit zu öffnen, hätte
  überall Fehltreffer erzeugt; die Form der Zeile sagt es ohne Wort.
- **Die Position wird absolut gemessen, nicht als Anteil.** Bei 738
  Zeilen waren »die ersten 25 Prozent« noch 184 Zeilen — mitten im
  Einzelverbindungsnachweis. Jedes Gesprächsdatum dort bekam die
  Punkte der Briefkopfzone, und eine Zeile mit nur einem Datum galt
  als Datumszeile statt als Tabellenzelle. Ohne die Beschriftung
  »Datum« hätte das erste Telefonat den Dateinamen bestimmt.

Das Rechnungsdatum gewinnt jetzt mit 7 Punkten gegen 0 — begründet,
nicht zufällig.

### Die Lage auf dem Blatt

**Ein deutscher Geschäftsbrief ist genormt — und diese Information war
da und wurde weggeworfen.** Die Erkennung las nur Zeilen in
Leserichtung und musste aus Wörtern erraten, was die Anordnung längst
sagt. An den sechs Dokumenten gemessen:

| | Schrift | von links | von oben |
|---|---|---|---|
| Absenderzeile (3 von 6 hatten eine) | 6,5–8,4 pt | 8–11 % | 11–16 % |
| Briefdatum (5 von 6) | | 50–71 % | 2–31 % |

Der Fließtext derselben Briefe hat 10–14 pt. Die Absenderzeile ist
also nicht nur *irgendwo* oben links, sie ist **kleiner gesetzt als
alles andere auf dem Blatt** — ein Merkmal, das kein Wort verrät.

Gelesen werden die Koordinaten aus dem fertigen PDF (`pdftotext
-bbox-layout`) oder bei einem PNG aus tesseract. Als Anteile der
Seite, nicht in Punkten: Ein Scan in 200 dpi und einer in 600 dpi
ergeben dasselbe Verhältnis.

Beim Brief der Bank, dessen Briefkopf die Texterkennung zerstört
hatte, **findet SCANSuite jetzt wenigstens das Datum** — es steht bei
71 % von links, 8 % von oben.

Zwei Dinge dabei gelernt:

- **Die Lage bestätigt, sie erzeugt nicht.** Das Anschriftenfeld liegt
  direkt unter der Absenderzeile und ist genauso klein gesetzt; die
  Zeilen der Empfängeradresse bekamen die Lage-Punkte und lagen damit
  genau auf der Schwelle. Bei einem Brief ohne erkennbaren Absender
  wäre die eigene Anschrift genommen worden — die teuerste
  Verwechslung, die hier möglich ist. Jetzt zählt die Lage nur, wo der
  Text schon eine Absenderzeile hergibt (Postleitzahl *und* Name).
- **Entweder Lage oder Zeilenindex, nie beides.** Sie messen dasselbe;
  doppelt gezählt bekam eine Zeile zweimal Punkte für eine
  Eigenschaft.

Ohne `pdftotext` arbeitet alles weiter, nur schlechter — deshalb steht
`poppler-utils` unter *Recommends* und nicht unter *Depends*. Ein
neuer Test vergleicht jedes aufgerufene Fremdprogramm mit beiden
Paketlisten; derselbe Fehlertyp hatte 0.1.2 und 0.1.3 gekostet.

### Bekannte Grenzen

- Die Erkennung ist auf **deutsche Geschäftsbriefe** gebaut — DIN
  5008, deutsche Rechtsformen und Datumsformate. Briefe aus anderen
  Konventionen fallen meist auf die Vorgabe zurück.
- Gemessen an sechs echten Dokumenten (fünf benannt) und sieben
  nachgestellten. Sechs Dokumente sind kein Beleg für eine
  Trefferquote; die Schwellen können sich an weiterer Post noch
  ändern.
- **Zerstörte Briefköpfe sind nicht zu retten.** Ist der Name Teil
  einer Logo-Grafik, liest ihn keine Texterkennung richtig. Dann
  bleibt es beim Namen aus der Vorgabe.

## [0.1.4] – 2026-12-03

**Behebt zwei Fehler, an denen SCANSuite bei den ersten Anwendern
scheiterte.** Wer 0.1.2 oder 0.1.3 hat, sollte wechseln.

### Behoben

- **Nur Canon-Geräte wurden gefunden.** Die Suche fragte libusb nach
  der Hersteller-ID 0x04A9 — ein Epson, ein Brother, auch ein Canon
  *DR*-Dokumentenscanner (0x1083, »Canon Electronics«) wurde
  verworfen, bevor SANE überhaupt gefragt wurde. Gemeldet von einem
  Anwender mit einem DR-M1060II.

  Jetzt entscheidet die USB-Klasse der Interfaces, und zwar als
  **Ausschlussliste**: Was nur Eingabegerät, Verteiler, Speicher,
  Audio, Video oder Funk ist, fällt weg; alles andere darf in die
  Auswahl. Eine Liste der *erlaubten* Klassen hätte das nächste
  Modell wieder ausgesperrt — und hätte »Drucker« darin gestanden,
  wäre die getestete LiDE 400 verschwunden: Die meldet sich als
  Drucker **und** herstellereigen.
- **Ein angesteckter Scanner wurde nicht bemerkt.** Gesucht wurde
  genau einmal, beim Start. Wer das Gerät später anschloss, musste
  SCANSuite schließen und neu starten. Die udev-Regel half nicht —
  sie startet SCANSuite, und die Einmalwache beendet diesen Start
  sofort wieder. Jetzt wird nachgesehen, solange keiner da ist, und
  nach dem Abziehen erneut.

### Neu

- **`scansuite --geraete`** listet jedes USB-Gerät mit seinen
  Interface-Klassen und dem Urteil: Kandidat, »meldet keine Tasten«
  oder »kein Scanner, weil …«. Für den Fall, dass ein Gerät nicht
  gefunden wird — ohne das bleibt nur Raten.
- Unter **GNOME** sagt SCANSuite beim Schließen, dass es damit
  beendet wird und die Scannertasten nicht mehr reagieren. Dort gibt
  es ohne Erweiterung keine Symbolablage; der Hinweis kam bisher nur
  dort, wo er *nicht* gebraucht wurde.
- Die Einrichtung unterscheidet drei Fälle statt zwei: bekanntes
  Gerät, bekanntes mit ungeprüftem Profil, und »könnte ein Scanner
  sein«. Letzteres als Scanner auszugeben wäre eine Behauptung.
- Eine Übersicht **»Getestet auf«** in beiden README — mit dem, was
  die jeweilige Prüfung aussagt, und was ungeprüft bleibt.
- Die Arch-Anleitung holt jetzt auch `base-devel` und `git`; auf
  einem frischen Arch fehlen sie, und der Bau brach ab, bevor er
  anfing.
- **`--geraete` zeigt auch, was SANE kennt** — und vermerkt, welches
  Gerät im Netz steht. »scanimage findet meinen Scanner, SCANSuite
  nicht« hat zwei mögliche Gründe, und nur einer ist ein Fehler:
  Hängt das Gerät am USB, stimmt etwas nicht; steht es im Netz, ist
  es die Bauart. SCANSuite liest Tasten am USB-Interrupt-Endpunkt,
  und den hat ein Netzgerät nicht. Beide README und die Hilfe sagen
  das jetzt auch.

## [0.1.3] – 2026-12-02

**Behebt einen Fehler, der SCANSuite auf Debian gar nicht starten
ließ.** Wer 0.1.2 als `.deb` installiert hat, sollte wechseln.

### Behoben

- **SCANSuite startete auf Debian nicht.** Im Paket fehlte
  `python3-pyside6.qtnetwork`; der Start brach mit »No module named
  'PySide6.QtNetwork'« ab, mitten in der Einmalwache. Auf Arch ist
  PySide6 ein einziges Paket, auf Debian sind es Dutzende — und
  `QtCore` und `QtGui` kamen über `qtwidgets` mit, `QtNetwork` nicht.
  Jetzt steht jedes benutzte Modul einzeln unter `Depends`.
- **Warum die CI das nicht fand:** Sie rief `scansuite --help`, also
  den Dienst *ohne* Fenster — und der braucht `QtNetwork` gar nicht.
  Die Paketprüfung lädt jetzt auch die Oberfläche. Ein Test im Repo
  vergleicht außerdem jeden `PySide6`-Import mit `debian/control`.

### Einfacher installieren

- **Ein Befehl für Debian, Ubuntu und GuideOS** — er holt die neueste
  Fassung und installiert sie, ohne dass vorher jemand eine Datei
  herunterladen muss:

  ```
  cd /tmp && wget -q https://github.com/Stephan-Lefty/SCANSuite/releases/latest/download/scansuite.deb && sudo apt install ./scansuite.deb
  ```

- Dafür hängt an jedem Release jetzt **zusätzlich eine Datei ohne
  Versionsnummer** (`scansuite.deb`). Ohne sie müsste im README bei
  jeder Fassung die Nummer nachgezogen werden — und genau das
  vergisst man, worauf Leute einen Befehl kopieren, der ins Leere
  führt.
- Das README nennt jetzt auch die irreführendste Meldung von `apt`:
  »Nicht unterstützte Datei« heißt meist, dass die Datei gar nicht im
  aktuellen Verzeichnis liegt.

## [0.1.2] – 2026-12-02

Geräteprofile teilen — damit niemand zweimal dieselbe Arbeit macht.

### Neu: Geräteprofile teilen

- **Knopf *Profil beisteuern …*** im Reiter *Tasten* — sichtbar nur
  bei einem selbst angelernten Gerät. Wer einen Scanner anlernt, muss
  die Arbeit nicht für sich behalten.
- **Vier Wege, und keiner im Hintergrund:** per Mail (**ohne
  GitHub-Konto**), als vorbereitetes Issue, in die Zwischenablage oder
  als Datei. Der Text steht sichtbar im Fenster, bevor etwas passiert;
  abgeschickt wird er von einem Menschen.
- **Was hinausginge, wird geprüft — nicht behauptet.** Eine
  Erlaubnisliste lässt nur Modellkennung, Tastennamen und Anmerkung
  durch; zusätzlich durchsucht SCANSuite jedes Feld nach Mailadressen,
  Benutzerpfaden und Seriennummern. Findet sich etwas, verweigert es
  die Meldung — statt stillschweigend zu löschen, was der Benutzer
  dann nicht mehr sähe.
- **Auswahl geprüfter Geräte** in der Einrichtung, nach Hersteller und
  Typ sortiert. Steht das eigene Modell dabei, lässt sich das Profil
  übernehmen, statt jede Taste einzeln anzulernen. Nur nachgemessene
  Geräte stehen darin — eine Liste, in der Vermutungen neben Messungen
  stehen, sagt dem Suchenden das Falsche.
- Die geprüften Geräte stehen auch in beiden README. Ein Test hält
  Tabelle und Programm zusammen.
- Issue-Vorlage für Geräteprofile.

### Geändert: Profile sind jetzt Daten

- **Die Geräteprofile liegen als Dateien** in
  `scansuite/geraeteprofile/`, eine je Gerät. Der Modulkopf von
  `profile.py` versprach das schon lange — »die Dekodierung steckt
  bewusst in Daten, nicht in Code« — über einer Tabelle aus 110 Zeilen
  Python. Aufgefallen ist der Widerspruch, als der Weg zum Beisteuern
  entstand: Eine Zuschrift hätte jemand von Hand nach Python
  übersetzen müssen.
- Ein neues Gerät ist damit ein Dateieintrag, keine Programmfassung.
  Was SCANSuite beim Beisteuern erzeugt, ist bis auf vier Felder schon
  der fertige Eintrag; was ergänzt werden muss, entscheidet ohnehin
  ein Mensch. Eine Anleitung liegt im Ordner.
- Beim Umzug wurde Feld für Feld verglichen — die fünf Profile sind
  nachweislich dieselben wie vorher.
- **Die Dateien sind im Paket**, und das prüft `paket_pruefen.py` am
  installierten Stand. Daten bleiben beim Paketieren am leichtesten
  liegen; in MailBurg ist so einmal die AppStream-Datei verlorengegangen.
- Eine unlesbare Profildatei wird übergangen, nicht zum Startfehler:
  Ohne passendes Profil greift `generisch`, und die Tasten lassen sich
  anlernen.

## [0.1.1] – 2026-12-01

Scans in die Cloud — und alles, was am ersten Tag im Betrieb auffiel.

### Neu: Scans in die Cloud

- **Die Sendetaste fragt jetzt, wohin.** Neue Aktion *Verschicken —
  nachfragen, wohin*: Gescannt wird sofort, danach erscheint die Frage
  *Mailprogramm oder Cloud?*. Was nicht geht, wird nicht angeboten —
  und darunter steht, warum. Bleibt die Frage zwei Minuten
  unbeantwortet, liegt der Scan im Zielordner. Das muss so sein:
  Solange die Frage offen steht, hört SCANSuite auf keine Taste.
- Neue Aktion **In die Cloud hochladen** — ohne Rückfrage.
- **Drei Wege in die Cloud**: in einen synchronisierten Ordner (der
  verlässlichste — er kann an keinem Netzwerkfehler scheitern), direkt
  über **Nextcloud/WebDAV**, oder mit **rclone**.
- **Der Ordner auf dem Server wird geholt, nicht getippt** — mit
  Durchsteigen und einem Knopf zum **Anlegen**. Wer einen Pfad tippt,
  vertippt sich und merkt es erst beim ersten Scan.
- **Das Passwort liegt im Schlüsselbund, nie in der
  Einstellungsdatei.** Die ist Klartext und landet in jeder Sicherung.
  Fehlt die Anbindung (`keyring`), bietet SCANSuite den WebDAV-Weg gar
  nicht erst an — und einen Knopf, sie nachzurüsten.
- Die geführte Einrichtung hat einen **achten Schritt** dafür. Er ist
  der einzige, den man ohne jede Eingabe überspringen kann.
- **Hochgeladen wird zusätzlich, nicht stattdessen.** Die Datei liegt
  in jedem Fall im Zielordner; scheitert das Hochladen, nennt die
  Meldung den Dateinamen — damit niemand ein zweites Mal scannt.
- Neues Hilfekapitel *Scans in die Cloud* (F1).

### Behoben, noch vor dem ersten Einsatz

- **Es kam keine Rückmeldung.** Der erste echte Upload lief sauber
  durch — in die Cloud, mit Textebene — und auf dem Bildschirm stand
  nichts. Die Desktop-Benachrichtigung war gebaut, wurde aber nur vom
  Dienst *ohne* Oberfläche gerufen; gerade die Fassung mit Fenster
  läuft als Dienst. Jetzt meldet sie sich, wenn das Fenster nicht vorn
  ist, kürzt lange WebDAV-Adressen und reißt nichts mit, wenn
  `notify-send` stolpert.
- **Und dann kam sie trotzdem nicht** — weil »wenn das Fenster nicht
  vorn ist« die falsche Bedingung war. Wer eine Taste *am Gerät*
  drückt, schaut auf das Papier; ob das Fenster vorn steht, sagt
  nichts darüber, ob jemand hinsieht. Die Blase kommt jetzt immer.
- **Die Meldung nennt den Ordner statt der ganzen Adresse.** Eine
  WebDAV-Adresse ist 120 Zeichen lang und drängte in der Kopfzeile
  sogar den Gerätenamen an den Rand. Aus »… ist in der Cloud:
  https://…/remote.php/dav/files/…/Documents/Scans/Scan-1.pdf« wird
  »… ist in der Cloud (Documents/Scans)«; vollständig steht sie im
  Protokoll.
- **Die Arbeitsumgebung wusste nicht, von wem die Meldung kommt.** Der
  Hinweis auf die Desktop-Datei fehlte; unter KDE tauchte SCANSuite
  deshalb nicht in der Liste unter »Benachrichtigungen« auf — in
  `plasmanotifyrc` stand jede andere Anwendung, SCANSuite nicht. Wer
  die Meldungen dort einstellen wollte, fand sie nie.
- Lehnt die Arbeitsumgebung eine Benachrichtigung ab, steht das jetzt
  im Protokoll — an beiden Stellen. Eine davon schrieb nach `debug`,
  und der Dienst protokolliert auf `info`: Wäre dort etwas
  schiefgegangen, hätte im `journalctl` keine Zeile gestanden.
- Die Blase trägt jetzt **das Symbol von SCANSuite**. Vorher stand
  dort `scanner` aus dem Symbolthema — das haben nicht alle Themen,
  und wo es fehlt, erscheint irgendein fremdes Symbol.

- **Der vorgeschlagene Sync-Ordner war geraten.** Gesucht wurde nach
  Ordnernamen im Home — bei einem Nextcloud-Client, der in Wahrheit
  anderswo synchronisiert, führt das in einen Ordner, der nie
  hochgeladen wird. Und das merkt niemand, weil das Ablegen ja
  klappt. Jetzt wird die Einrichtung des Clients gelesen; die
  Vorschläge sind anklickbar und sagen, ob sie belastbar oder nur
  geraten sind.

- **»Es fehlt der Schlüsselbund« war die falsche Auskunft.** KDE hat
  KWallet, GNOME seine Passwortverwaltung — was fehlt, ist die
  Anbindung daran. Wer das verwechselt, sucht an der falschen Stelle.
  Steht die Anbindung, nennt SCANSuite jetzt den Schlüsselbund beim
  Namen — und zwar so, wie der Anwender ihn kennt: *Das Passwort wird
  abgelegt in: KWallet (die Passwortverwaltung von KDE)*. Was `keyring`
  meldet, heißt »kwallet DBusKeyring« und beantwortet keine Frage, die
  jemand hat.
- **Ein installiertes `keyring` ohne brauchbares Backend galt als
  benutzbar.** Es fällt dann auf `fail.Keyring` zurück und wirft bei
  jedem Speichern — bemerkt hätte man das erst, wenn alles eingetippt
  war. Geprüft wird jetzt das Backend, nicht der Import.

### Behoben

- **Die Texterkennung lief nie.** `ocrmypdf` wurde im Suchpfad gesucht
  statt in der eigenen Umgebung, wohin SCANSuite es selbst holt. Das
  Scheitern blieb dabei unsichtbar: Die Meldung lautete »1 Seite
  gespeichert«, obwohl keine Textebene entstand. Sie sagt jetzt
  »(durchsuchbar)« oder nennt das Scheitern.
- **Speicherleck:** Gescannte Seiten wurden nie freigegeben — rund
  34 MB je Durchgang. Pillow gibt den Puffer eines Bildes erst beim
  Schließen frei.
- SCANSuite ließ sich **mehrfach starten**. Die überzähligen Instanzen
  waren unsichtbar und hielten den Scanner belegt.
- Der Assistent ging **zu schmal auf**; bei 16 pt war das Fenster
  schmaler als sein Inhalt.
- Der Testscan im Assistenten gab den Scanner nicht frei.
- Im Dienstbetrieb stand **nichts im Protokoll**.
- Eine Anmeldeseite statt einer WebDAV-Antwort lief als »keine Ordner
  vorhanden« durch — gültiges XML ist sie ja. Jetzt sagt SCANSuite,
  dass die Adresse nicht stimmt.
- Fehlerantworten des Servers blieben als offener Datenstrom liegen.
- Der Ordnerwähler konnte das Programm mit einem Speicherauszug
  beenden, wenn er geschlossen wurde, während eine Abfrage lief.

### Neu

- **Start, sobald der Scanner angesteckt wird** —
  `./install.sh --nur-mit-scanner`. Ein Tastendruck kann SCANSuite
  nicht starten: Wer nicht läuft, lauscht nicht.
- Hilfe im Programm mit **F1**, acht Kapitel
- Die Texterkennung lässt sich **wieder entfernen** — nur das, was
  SCANSuite selbst geholt hat; Systempakete bleiben unangetastet
- udev-Regel und systemd-Unit liegen bei
- Die Tasten sind nummeriert, in der Reihenfolge am Gerät

### Belegt

Alle fünf Tasten der LiDE 400 am Gerät: Bilddatei, mehrseitiges PDF,
Texterkennung, Kopie an einen Netzwerkdrucker, Anhang an Thunderbird.

**Noch nicht am Gerät belegt:** das Hochladen in eine Cloud. Geprüft
sind die Abläufe mit nachgestellten Serverantworten, auch die Fälle,
die man am eigenen Konto nicht herbeiführen möchte — falsches
Passwort, voller Speicher, Server weg.

## [0.1.0] – 2026-12-01

Erste Fassung. An einem Tag entstanden, an einem Gerät belegt.

### Neu

- **Tastenerkennung** über den USB-Interrupt-Endpunkt. Alle fünf Tasten
  der Canon CanoScan LiDE 400 am Gerät gemessen, Wiederholungen
  bestätigt.
- **Geräteprofile** als Datenschicht: fünf Profile nach dem Quelltext
  des SANE-Treibers, erweiterbar ohne Codeänderung.
- **Anlernen unbekannter Geräte**: Der Assistent vergleicht die Pakete
  mehrerer Tastendrücke und findet selbst, an welcher Stelle der
  Tastencode steht.
- **Scannen** über eine eigene SANE-Anbindung: Farbe, Graustufen,
  Strichzeichnung, Ausgabe als PNG oder mehrseitiges PDF.
- **Aktionen**: ablegen, PDF sammeln, PDF abschließen, Kopie an den
  Drucker, Anhang an Thunderbird.
- **Oberfläche** mit PySide6 im Design von MailBurg; Farben aus der
  Systempalette, damit helle, dunkle und Hochkontrast-Themen tragen.
- **Geführte Einrichtung** in sieben Schritten, mit Testscan am Ende.
- **Texterkennung** über ocrmypdf, freiwillig — fehlt sie, bietet
  SCANSuite an, sie per Klick nachzurüsten, ohne Terminal.
- **Vier Namensschemata** mit fortlaufender Nummer aus dem Zielordner.
- **Tray-Symbol** mit Pause-Schalter, damit andere Scanprogramme an
  das Gerät kommen.
- **Desktop-Benachrichtigungen** — ohne sie merkt niemand, dass der
  Dienst arbeitet.

### Bekannte Einschränkungen

- Nur die **CanoScan LiDE 400** ist am Gerät geprüft. Alle anderen
  Profile stammen aus dem Treiberquelltext und sind ungeprüft; das
  Programm sagt das auch.
- Die Aktionen **Kopie an den Drucker** und **Anhang an Thunderbird**
  sind gebaut und in Tests geprüft, aber nie an echter Hardware
  ausgelöst worden.
- Die **Texterkennung** ist gebaut und ungetestet: ocrmypdf war auf dem
  Entwicklungsrechner nicht installiert.
- Während eines Scans hört SCANSuite **keine Tasten** — das USB-Interface
  ist dann an SANE abgegeben. Ein Scan dauert rund zehn Sekunden.

[Unveröffentlicht]: https://github.com/Stephan-Lefty/SCANSuite/compare/v0.1.4...HEAD
[0.1.4]: https://github.com/Stephan-Lefty/SCANSuite/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/Stephan-Lefty/SCANSuite/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/Stephan-Lefty/SCANSuite/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/Stephan-Lefty/SCANSuite/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Stephan-Lefty/SCANSuite/releases/tag/v0.1.0
