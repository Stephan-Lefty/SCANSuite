"""Das Handbuch im Programm.

**Wer nicht weiterkommt, klickt auf Hilfe — nicht ins README.** Die
Anleitung gehört deshalb ins Programm und nicht nur ins Repository.

Aufbau wie in MailBurg: Kapitel links, Text rechts. Die Farben kommen
aus der Systempalette; feste Werte säßen im dunklen Thema falsch.

Der Text steht hier als Daten und nicht verstreut im Code, damit sich
beim Nachtragen einer Funktion sehen lässt, was noch fehlt.
"""

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QListWidget, QSplitter,
    QTextBrowser, QVBoxLayout,
)

from .. import FEHLER, REPO, __version__
from . import farben

logger = logging.getLogger(__name__)


def _kapitel():
    """Die Kapitel des Handbuchs.

    Als Funktion und nicht als Konstante: Die Verweisfarbe hängt am
    Thema, und das kann sich zur Laufzeit ändern.
    """
    link = farben.link()
    return [
        ("Was SCANSuite tut", f"""
<h2>Was SCANSuite tut</h2>
<p>Viele Flachbettscanner haben Tasten am Gerät — für PDF, Kopie oder
E-Mail. Unter Linux tun sie meistens nichts. SCANSuite hört auf diese
Tasten und führt aus, was Sie ihnen zugeordnet haben.</p>

<p>Dafür läuft SCANSuite im Hintergrund und belegt den Scanner. Das
Symbol in der Leiste zeigt, dass es arbeitet; ein Klick darauf öffnet
das Fenster.</p>

<p><b>Das Fenster zu schließen beendet SCANSuite nicht.</b> Es läuft
weiter und hört auf die Tasten — sonst wäre es ja nutzlos. Beenden
können Sie es über das Leistensymbol.</p>

<p><b>Unter GNOME ist das anders.</b> Dort gibt es ohne Erweiterung
keine Ablage für Symbole; SCANSuite kann sich nicht verstecken, und
das Schließen beendet es. Soll es im Hintergrund laufen, richten Sie
es als Dienst ein — im Quellverzeichnis
<tt>./install.sh --nur-mit-scanner</tt>. Dann startet es von selbst,
sobald ein Scanner angesteckt wird.</p>
"""),

        ("Die Tasten belegen", """
<h2>Die Tasten belegen</h2>
<p>Im Reiter <i>Tasten</i> steht zu jeder Taste Ihres Scanners ein
Auswahlfeld. Die Vorgabe richtet sich nach der Aufschrift — was
<i>COPY</i> heißt, kopiert.</p>

<p><b>Die Nummern sind die Lage am Gerät, von links nach rechts.</b>
Wenn das bei Ihnen nicht stimmt, ist das Geräteprofil falsch herum —
bitte melden Sie es.</p>

<p>Kennt SCANSuite Ihr Gerät nicht, lernt die Einrichtung die Tasten
an. Dort lässt sich auch <b>ein geprüftes Profil übernehmen</b>, falls
Ihr Modell in der Liste steht — die Geräte darin hat jemand an echter
Hardware nachgemessen.</p>

<h3>Auf welchem Weg Ihre Tasten ankommen</h3>
<p>Scanner melden ihre Tasten nicht alle gleich. <b>SCANSuite fragt
Ihr Gerät beim Start, was es hergibt</b>, und wählt danach — Sie
müssen dazu nichts einstellen. Was gewählt wurde, steht in der
Einrichtung auf der Tastenseite und im Terminal unter
<tt>scansuite --geraete</tt>.</p>

<dl>
<dt><b>Jede Taste einzeln (über USB)</b></dt>
<dd>Ihr Gerät meldet jeden Tastendruck von selbst. Der günstigste
Fall: Jede Taste lässt sich belegen, und andere Scanprogramme kommen
zwischendurch an den Scanner. So arbeiten Canon-Geräte mit dem
Treiber <tt>pixma</tt>.</dd>

<dt><b>Jede Taste einzeln (über den Treiber)</b></dt>
<dd>Ihr Gerät meldet nichts von selbst, aber der Treiber führt jede
Taste als eigene Einstellung — SCANSuite fragt sie dreimal pro
Sekunde ab. Jede Taste lässt sich belegen, <b>aber der Scanner bleibt
dabei belegt</b>: Wollen Sie mit einem anderen Programm scannen,
halten Sie SCANSuite über das Leistensymbol kurz an. So arbeiten die
älteren CanoScan-Modelle und viele Plustek-Geräte.</dd>

<dt><b>Ohne Tasten</b></dt>
<dd>Ihr Gerät gibt seine Tasten nicht her — weder von selbst noch
über den Treiber. <b>Das liegt nicht an Ihnen und nicht an Ihrer
Installation.</b> Scannen können Sie trotzdem, mit allem drum herum:
Auflösung, mehrseitige PDF, Texterkennung, Cloud und die Benennung
nach Absender und Datum. Ausgelöst wird es dann über das Fenster
statt über eine Taste.</dd>
</dl>

<p>Steht dort <i>SCANSuite konnte Ihren Scanner nicht fragen</i>,
hält meist ein anderes Programm das Gerät — oft SCANSuite selbst,
wenn es schon im Hintergrund läuft. Beenden Sie es über das
Leistensymbol und versuchen Sie es noch einmal.</p>

<h3>Was eine Taste auslösen kann</h3>
<dl>
<dt><b>Scannen und ablegen</b></dt>
<dd>Eine Seite als Bilddatei (PNG) im Zielordner. <b>Diese Dateien
sind deutlich größer als PDF</b> — bei A4 und 300 dpi rund 8 MB statt
knapp 1. PNG speichert verlustfrei, Punkt für Punkt; das PDF
komprimiert. Für Fotos und Vorlagen, die weiterverarbeitet werden,
ist das richtig. Wer Papier archiviert, ist mit den PDF-Tasten besser
bedient.</dd>
<dt><b>Seite an PDF anhängen</b></dt>
<dd>Scannt und sammelt die Seite. Es wird noch nichts geschrieben.</dd>
<dt><b>PDF abschließen</b></dt>
<dd>Schreibt die gesammelten Seiten als ein PDF. Ohne gesammelte
Seiten passiert nichts.</dd>
<dt><b>Kopie an den Drucker</b></dt>
<dd>Scannt und schickt es an CUPS, die Druckerverwaltung Ihres
Systems. <b>Ohne Dialog</b> — eine Taste am Gerät soll ohne Rückfrage
auslösen. Welcher Drucker gemeint ist, stellen Sie im Reiter
<i>Scannen</i> ein; die Vorgabe ist Ihr Standarddrucker.</dd>
<dt><b>Als Anhang verschicken</b></dt>
<dd>Scannt, macht ein PDF daraus und öffnet eine neue Nachricht —
<b>in dem Mailprogramm, das Sie als Standard eingestellt haben</b>.
Das kann Thunderbird sein, Evolution, KMail oder Geary.</dd>
<dt><b>In die Cloud hochladen</b></dt>
<dd>Scannt, legt das PDF im Zielordner ab und lädt es zusätzlich
hoch. Dafür muss die Cloud eingerichtet sein — siehe das Kapitel
<i>Scans in die Cloud</i>.</dd>
<dt><b>Verschicken — nachfragen, wohin</b></dt>
<dd>Scannt und fragt dann, ob die Datei ans Mailprogramm oder in die
Cloud geht. Bleibt die Frage unbeantwortet, liegt der Scan im
Zielordner.</dd>
<dt><b>Nichts tun</b></dt>
<dd>Die Taste wird gemeldet, löst aber nichts aus.</dd>
</dl>

<p><b>Gesammelte PDF-Seiten liegen im Arbeitsspeicher.</b> Wer
SCANSuite beendet, bevor er abgeschlossen hat, verliert sie. Das ist
Absicht: Lieber nichts als ein halbes Dokument auf der Platte.</p>

<h3>Ein angelerntes Profil beisteuern</h3>
<p>Haben Sie Ihr Gerät selbst angelernt, steht hier der Knopf
<i>Profil beisteuern …</i>. Damit muss der Nächste mit demselben
Scanner die Arbeit nicht wiederholen.</p>

<p><b>Sie sehen vorher, was hinausginge</b> — Modellkennung und
Tastennamen, sonst nichts. Keine Seriennummer, kein Name, kein Pfad;
die Kennungen darin trägt jedes Gerät dieses Typs. SCANSuite sieht
zusätzlich jedes Feld daraufhin durch und verweigert die Meldung,
wenn doch etwas Persönliches darin steht.</p>

<p><b>Verschickt wird nichts von selbst.</b> Es entsteht nur ein Text;
abgeschickt wird er von Ihnen. Vier Wege stehen zur Wahl: per Mail
(dafür brauchen Sie <i>kein</i> Konto), als vorbereitete Meldung auf
GitHub, in die Zwischenablage oder als Datei zum Weitergeben.</p>
"""),

        ("Wohin die Scans kommen", """
<h2>Wohin die Scans kommen</h2>
<p>Im Reiter <i>Scannen</i> wählen Sie den Ordner und die Benennung.
Der Ordner wird angelegt, falls es ihn noch nicht gibt.</p>

<h3>Die fünf Benennungen</h3>
<table cellpadding="4">
<tr><td><b>Scan-Datum-Uhrzeit</b></td>
    <td><tt>Scan-20261201-103045.png</tt></td></tr>
<tr><td><b>Eigener Name-Nummer</b></td>
    <td><tt>Rechnung-000001.png</tt></td></tr>
<tr><td><b>Eigener Name-Datum-Nummer</b></td>
    <td><tt>Rechnung-20261201-000001.png</tt></td></tr>
<tr><td><b>Eigener Name-Datum-Uhrzeit</b></td>
    <td><tt>Rechnung-20261201-103045.png</tt></td></tr>
<tr><td><b>Aus dem Dokument</b></td>
    <td><tt>Stadtwerke Musterstadt-20261127.pdf</tt></td></tr>
</table>

<p>Unter dem Auswahlfeld sehen Sie, wie die nächste Datei heißen wird.</p>

<p><b>Eine vorhandene Datei wird nie überschrieben.</b> Gibt es den
Namen schon, zählt SCANSuite hoch. Die fortlaufende Nummer kommt dabei
aus dem Zielordner und nicht aus einem gemerkten Zähler — ein Zähler
liefe auseinander, sobald jemand Dateien verschiebt.</p>

<h3>Aus dem Dokument — Absender und Briefdatum</h3>
<p>Wer einen Stapel Post abarbeitet, hat am Ende zwanzig Dateien, die
alle auf dieselbe Viertelstunde datiert sind. Der Scanzeitpunkt ist die
unwichtigste Angabe an einem Brief. Bei dieser Benennung liest
SCANSuite stattdessen <b>Absender und Briefdatum aus dem Brief</b> und
benennt die Datei danach.</p>

<p><b>Das Datum steht hinten.</b> Vorn sortierte Ihr Dateimanager nach
dem Datum; so stehen alle Briefe derselben Stelle beieinander, in
zeitlicher Ordnung.</p>

<p><b>Dafür muss die Texterkennung eingeschaltet sein.</b> Ohne
erkannten Text gibt es nichts zu lesen — dann bleibt es bei
<i>Scan-Datum-Uhrzeit</i>. Steht die Texterkennung nicht bereit, sagt
SCANSuite das unter dem Auswahlfeld.</p>

<p><b>Den Empfänger erkennt SCANSuite an seiner Lage.</b> Nach
DIN 5008 steht das Anschriftenfeld an einem festen Platz: links,
unterhalb der kleingedruckten Absenderzeile. Wer dort steht, bekommt
den Brief — ganz gleich wie er heißt. Das trägt auch für Post, die
Sie für andere verwalten.</p>

<p>Das Feld <i>Meine Anschrift</i> in den Einstellungen können Sie
deshalb <b>leer lassen</b>. Es ist nur der Rückfall, wenn sich die
Lage nicht ermitteln lässt — bei einem PDF ohne Textebene etwa.
Eingetragen bleibt die Angabe auf Ihrem Rechner und wird nirgends
mitgeschickt.</p>

<p><b>Die Anordnung zählt mit, nicht nur die Wörter.</b> Ein
deutscher Geschäftsbrief ist genormt: Über dem Anschriftenfeld steht
klein die Absenderzeile für den Fensterumschlag, das Datum rechts im
oberen Drittel. SCANSuite liest diese Lage aus dem PDF — das ist ein
stärkeres Signal als jedes Wort im Text. Dafür wird
<tt>pdftotext</tt> gebraucht; fehlt es, arbeitet die Benennung
weiter, nur schlechter.</p>

<p><b>Es wird nicht jeder Brief erkannt, und das ist kein Fehler.</b>
Ein Lieferschein, eine Zeichnung, eine Postkarte haben keinen
Briefkopf. Erkennt SCANSuite keinen Absender oder kein Datum, behält
die Datei den Namen aus der Vorgabe — <b>ein Scan geht an einem
Dateinamen nie verloren</b>. Lieber kein Name als ein falscher: Eine
Datei, die <tt>Scan-20261203-101544.pdf</tt> heißt, finden Sie wieder;
eine, die nach dem falschen Absender heißt, suchen Sie unter dem
richtigen Namen und finden sie nie.</p>

<p>Wollen Sie wissen, <i>warum</i> eine Datei so heißt, oder vorher
ausprobieren, was bei einem Brief herauskäme:</p>
<pre>scansuite --brief brief.pdf</pre>
<p>Das zeigt den erkannten Text, alle Kandidaten für Absender und
Datum mit ihrer Bewertung und den Namen, der entstünde. Die Vorlage
wird dabei nicht angefasst.</p>

<h3>Auflösung</h3>
<p><b>300 dpi</b> ist für Papier die übliche Wahl: gut lesbar, auch für
die Texterkennung, und die Datei bleibt handlich. 600 dpi lohnt sich
für Fotos, vervierfacht aber die Dateigröße. Die <i>Dauer</i> eines
Scans hängt kaum von der Auflösung ab — sie geht fast ganz für die
Fahrt des Schlittens drauf.</p>
"""),

        ("Texterkennung", """
<h2>Texterkennung</h2>
<p>Ist sie eingeschaltet, legt SCANSuite den erkannten Text als
unsichtbare Ebene in das PDF. <b>Das Bild bleibt unverändert</b> — das
Dokument wird nur durchsuchbar.</p>

<p><b>Sie wirkt nur bei PDF</b> — also bei <i>PDF abschließen</i>,
<i>Als Anhang verschicken</i>, <i>In die Cloud hochladen</i> und
<i>Verschicken — nachfragen, wohin</i>. <i>Scannen und ablegen</i>
erzeugt eine Bilddatei, und ein Bild kann keinen Text tragen.</p>

<p>Der Abschluss dauert mit Texterkennung spürbar länger — rechnen Sie
mit einer Sekunde je Seite obendrauf, bei hoher Auflösung mehr.</p>

<p>Dafür braucht es <tt>ocrmypdf</tt> und die Sprachdaten von
<tt>tesseract</tt>. Fehlt etwas, sagt SCANSuite das und bietet an, es
nachzurüsten; alles andere arbeitet unverändert weiter.</p>

<h3>Nachrüsten</h3>
<p>Der Knopf <i>Fehlendes nachrüsten …</i> zeigt erst den Befehl und
führt ihn dann in einem sichtbaren Terminal aus. Je nach System wird
dabei nach dem Verwalterpasswort gefragt — oder auch nicht: Lässt sich
etwas in die eigene Umgebung von SCANSuite holen, braucht es keine
Sonderrechte.</p>

<h3>Wieder entfernen</h3>
<p>Der Knopf <i>Texterkennung entfernen …</i> nimmt zurück, was
SCANSuite selbst geholt hat. <b>Pakete, die zu Ihrem System gehören,
bleiben unangetastet</b> — die können andere Programme brauchen. Wollen
Sie die auch loswerden, tun Sie das über Ihre Paketverwaltung.</p>
"""),

        ("Scans in die Cloud", """
<h2>Scans in die Cloud</h2>
<p>Im Reiter <i>Cloud</i> legen Sie fest, wohin ein Scan hochgeladen
wird. Zwei Aktionen benutzen das: <i>In die Cloud hochladen</i> lädt
immer hoch, <i>Verschicken — nachfragen, wohin</i> fragt bei jedem
Tastendruck.</p>

<p><b>Hochgeladen wird zusätzlich, nicht stattdessen.</b> Die Datei
liegt in jedem Fall im Zielordner. Geht das Hochladen schief, sagt
SCANSuite das — und nennt dabei den Dateinamen, damit niemand ein
zweites Mal scannt.</p>

<h3>Die drei Wege</h3>
<dl>
<dt><b>In einen Ordner legen</b></dt>
<dd>Der einfachste und verlässlichste Weg. Wer Nextcloud, Dropbox oder
Seafile benutzt, hat einen Ordner, den ein Client ohnehin hochlädt. Die
Datei dorthin zu legen kann an keinem Netzwerkfehler scheitern,
braucht keine Zugangsdaten und geht auch offline — der Client holt es
nach. <b>Läuft bei Ihnen so ein Client, ist das die bessere Wahl</b>
als der WebDAV-Zugang.</dd>
<dt><b>Nextcloud oder WebDAV</b></dt>
<dd>SCANSuite kennt den Zugang selbst und lädt direkt hoch. Dafür
braucht es Serveradresse, Benutzer und Passwort — und eine
Verbindung.</dd>
<dt><b>Mit rclone hochladen</b></dt>
<dd>Für Ziele ohne Client. Verlangt ein mit <tt>rclone config</tt>
eingerichtetes Ziel; das kann SCANSuite nicht übernehmen, weil dabei
eine Anmeldung im Browser stattfindet.</dd>
</dl>

<h3>Den Ordner finden</h3>
<p>Unter <i>Ordner</i> stehen gefundene Vorschläge zum Anklicken. Was
unter <b>Gefunden</b> steht, hat SCANSuite aus der Einrichtung des
Clients gelesen — dieser Ordner wird wirklich synchronisiert. Was
unter <b>Vielleicht</b> steht, ist nur nach dem Namen gefunden; ob er
hochgeladen wird, weiß SCANSuite nicht.</p>

<p><b>Der Unterschied ist wichtig.</b> Ein Ordner kann »Nextcloud«
heißen und von keinem Client angefasst werden — ein Überbleibsel
etwa. Die Scans landen dann sauber darin und kommen nie in der Cloud
an, und niemand merkt es, weil das Ablegen ja klappt.</p>

<h3>Nextcloud direkt einrichten</h3>
<p>Bei <i>Server</i> genügt die Adresse Ihrer Cloud, also etwa
<tt>https://wolke.beispiel.de</tt> — den WebDAV-Pfad baut SCANSuite
selbst.</p>

<p><b>Bitte ein App-Passwort, nicht Ihr eigenes.</b> In Nextcloud:
<i>Einstellungen</i>, <i>Sicherheit</i>, <i>Neues App-Passwort
erstellen</i>. Es lässt sich einzeln widerrufen, ohne dass Sie Ihr
Hauptpasswort ändern müssen, und es taugt nicht zum Anmelden an der
Weboberfläche.</p>

<p><b>Das Passwort landet im Schlüsselbund Ihres Systems</b>, nicht in
der Einstellungsdatei von SCANSuite. Die ist Klartext und landet in
jeder Sicherung.</p>

<p>Einen Schlüsselbund haben Sie: unter KDE Plasma ist das
<i>KWallet</i>, unter GNOME die eingebaute Passwortverwaltung. Was
fehlen kann, ist die <b>Anbindung</b> daran — das Python-Paket
<tt>keyring</tt>. Fehlt sie, bleibt der WebDAV-Weg zu, und im Reiter
<i>Cloud</i> steht ein Knopf, sie nachzurüsten. Steht dort stattdessen
<i>Das Passwort wird abgelegt in: …</i>, ist alles in Ordnung — dahinter
steht, welcher Schlüsselbund benutzt wird.</p>

<p><i>Zugang prüfen</i> probiert die Verbindung aus, ohne etwas
hochzuladen.</p>

<h3>Den Ordner wählen und anlegen</h3>
<p><i>Vom Server holen …</i> zeigt die Ordner, die es wirklich gibt.
Ein Doppelklick geht hinein, <i>Eine Ebene höher</i> wieder heraus,
und <i>Neuer Ordner …</i> legt einen an — im Ordner, der oben steht.
Gewählt wird immer dieser angezeigte Ordner.</p>

<p>Beim Anlegen entsteht <b>nur die unterste Ebene</b>. Für
<tt>Dokumente/Scans</tt> gehen Sie also erst in <tt>Dokumente</tt> und
legen dort <tt>Scans</tt> an. Das ist keine Einschränkung von
SCANSuite, sondern von WebDAV — und es verhindert, dass ein vertippter
Pfad eine ganze Kette von Ordnern hinterlässt.</p>

<h3>Die Nachfrage beim Verschicken</h3>
<p>Steht eine Taste auf <i>Verschicken — nachfragen, wohin</i>, wird
zuerst gescannt und dann gefragt. <b>Erst scannen, dann fragen</b> ist
Absicht: Wer die Taste am Gerät drückt, erwartet, dass der Scanner
losfährt.</p>

<p>Was nicht geht, wird nicht angeboten — fehlt ein Mailprogramm oder
ist keine Cloud eingerichtet, ist der Knopf grau, und darunter steht
warum. <b>Bleibt die Frage zwei Minuten unbeantwortet</b>, legt
SCANSuite die Datei einfach ab. Das muss so sein: Solange die Frage
offen steht, hört SCANSuite auf keine Taste.</p>
"""),

        ("Mit anderen Programmen scannen", """
<h2>Mit anderen Programmen scannen</h2>
<p>Solange SCANSuite auf die Tasten hört, <b>belegt es den
Scanner</b>. Ein anderes Scanprogramm bekommt ihn dann nicht — und
meldet oft nur »Gerät nicht gefunden« oder »Ungültige Angabe«, was in
die Irre führt.</p>

<h3>Scanner im Netzwerk</h3>
<p><b>Von einem Netzwerkscanner kann SCANSuite die Tasten nicht
lesen.</b> Das ist kein Fehler, sondern die Bauart: Gelesen wird am
USB-Interrupt-Endpunkt, und den hat ein Gerät im Netz nicht. Die
Protokolle dafür kennen gar kein Tastenereignis — das Gerät kann dem
Rechner nicht sagen, dass jemand an seinem Bedienfeld gedrückt hat.</p>

<p>Scannen geht trotzdem, mit Simple Scan, gscan2pdf oder
<tt>scanimage</tt>. Und <tt>scansuite --geraete</tt> im Terminal zeigt
beides nebeneinander: was am USB hängt und was SANE kennt.</p>

<h3>Ein anderes Programm soll scannen</h3>
<p>Halten Sie SCANSuite in diesem Fall an: Rechtsklick auf das
Leistensymbol, dann <i>Anhalten</i>. Der Scanner ist sofort frei. Den
Haken wieder wegnehmen, und SCANSuite hört weiter zu.</p>

<p>Während SCANSuite selbst scannt, gibt es den Scanner kurz ab und
nimmt ihn danach zurück. In dieser Zeit — etwa zehn Sekunden — hört es
keine Tasten. Wer dann drückt, drückt ins Leere.</p>
"""),

        ("Wenn etwas nicht geht", f"""
<h2>Wenn etwas nicht geht</h2>

<h3>Kein Scanner gefunden</h3>
<p>Hängt das Gerät am USB und ist es eingeschaltet? Wenn ja, reichen
vermutlich die Rechte nicht. Je nach Distribution muss Ihr Benutzer in
der Gruppe <tt>lp</tt>, <tt>scanner</tt> oder <tt>plugdev</tt> sein:</p>
<p><tt>sudo usermod -aG lp IHR-BENUTZERNAME</tt></p>
<p>Danach einmal ab- und wieder anmelden — eine neue Gruppenzugehörigkeit
gilt erst in einer neuen Sitzung.</p>

<p>Meistens ist das gar nicht nötig: Auf Systemen mit systemd bekommt
der angemeldete Benutzer automatisch Zugriff, sobald SANE den Scanner
erkennt. Hilft die Gruppe nicht weiter, liegt bei den mitgelieferten
Unterlagen eine udev-Regel samt Anleitung
(<tt>/usr/share/doc/scansuite/70-scansuite.rules</tt>).</p>

<h3>Eine Taste tut nichts</h3>
<p>Läuft gerade ein Scan? Dann ist SCANSuite für etwa zehn Sekunden
taub. Ist das Leistensymbol auf <i>Anhalten</i> gestellt? Dann hört es
gar nicht zu.</p>

<h3>»Ungültige Angabe« oder »Gerät nicht gefunden«</h3>
<p>Das heißt fast immer: Ein anderes Programm hält den Scanner. Das
kann ein Scanprogramm sein — oder SCANSuite selbst, wenn es bereits
läuft.</p>

<h3>Die Tasten werden falsch zugeordnet</h3>
<p>Das Geräteprofil passt dann nicht. Gehen Sie über <i>Einrichtung
wiederholen …</i> und lernen Sie die Tasten neu an; bitte dabei von
links nach rechts drücken.</p>

<h3>Etwas anderes</h3>
<p>Fehler und Vorschläge gehören hierhin:<br>
<a href="{FEHLER}" style="color: {link}">{FEHLER}</a></p>
"""),

        ("Über SCANSuite", f"""
<h2>Über SCANSuite</h2>
<p><b>Fassung {__version__}</b></p>

<p>SCANSuite belegt die Tasten von Flachbettscannern unter Linux mit
frei wählbaren Funktionen.</p>

<table cellpadding="4">
<tr><td><b>Quelltext</b></td>
    <td><a href="{REPO}" style="color: {link}">{REPO}</a></td></tr>
<tr><td><b>Fehler melden</b></td>
    <td><a href="{FEHLER}" style="color: {link}">{FEHLER}</a></td></tr>
<tr><td><b>Lizenz</b></td><td>MIT</td></tr>
</table>

<h3>Womit es arbeitet</h3>
<p>Die Tasten liest SCANSuite unmittelbar am USB-Gerät, gescannt wird
über SANE. Für die Oberfläche sorgt Qt (PySide6), für Bilder und PDF
Pillow, für die Texterkennung ocrmypdf und tesseract.</p>

<h3>Welche Scanner</h3>
<p>Geprüft ist bisher die <b>Canon CanoScan LiDE 400</b>. Weitere
Profile stammen aus dem Quelltext des SANE-Treibers und sind an keinem
Gerät nachgemessen; das Programm sagt es dazu, wo es zutrifft.</p>

<p>Für unbekannte Geräte gibt es das Anlernen in der Einrichtung.
Wenn Sie damit einen Scanner zum Laufen bringen, den SCANSuite noch
nicht kennt, freuen wir uns über eine Meldung — dann haben alle
etwas davon.</p>
"""),
    ]


class Hilfefenster(QDialog):
    """Das Handbuch. Links die Kapitel, rechts der Text."""

    def __init__(self, eltern=None, kapitel=0):
        super().__init__(eltern)
        self.setWindowTitle("Hilfe zu SCANSuite")

        aufbau = QVBoxLayout(self)
        teiler = QSplitter(Qt.Horizontal)

        self.liste = QListWidget()
        self.inhalte = []
        for titel, text in _kapitel():
            self.liste.addItem(titel)
            self.inhalte.append(text)
        teiler.addWidget(self.liste)

        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(False)
        self.text.anchorClicked.connect(self._verweis)
        teiler.addWidget(self.text)

        # Ein Drittel Kapitel, zwei Drittel Text.
        teiler.setStretchFactor(0, 1)
        teiler.setStretchFactor(1, 2)
        aufbau.addWidget(teiler, 1)

        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        # Qt beschriftet seine Standardknöpfe englisch, solange keine
        # Übersetzung geladen ist. In einem deutschsprachigen Programm
        # ist ein »Close« zwischen lauter deutschen Texten ein Fehler.
        knoepfe.button(QDialogButtonBox.Close).setText("Schließen")
        knoepfe.rejected.connect(self.reject)
        aufbau.addWidget(knoepfe)

        self.liste.currentRowChanged.connect(self._zeigen)
        self.liste.setCurrentRow(max(0, min(kapitel, len(self.inhalte) - 1)))

        self.resize(self._vorgabegroesse())

    def _vorgabegroesse(self):
        """Aus der Schrift gerechnet, nicht in Bildpunkten geraten."""
        from PySide6.QtCore import QSize
        masse = self.fontMetrics()
        return QSize(masse.averageCharWidth() * 100, masse.height() * 32)

    def _zeigen(self, zeile):
        if 0 <= zeile < len(self.inhalte):
            self.text.setHtml(self.inhalte[zeile])
            self.text.verticalScrollBar().setValue(0)

    @staticmethod
    def _verweis(adresse):
        """Verweise im Browser öffnen, nicht im Hilfefenster.

        Ein QTextBrowser würde sonst versuchen, die Seite selbst
        darzustellen — und zeigte eine leere Fläche.
        """
        QDesktopServices.openUrl(adresse)


def hilfe_zeigen(eltern=None, kapitel=0):
    """Das Handbuch öffnen."""
    fenster = Hilfefenster(eltern, kapitel)
    fenster.exec()


def f1_verbinden(fenster, kapitel=0):
    """F1 an ein Fenster hängen.

    Gibt das Kürzel zurück, damit der Aufrufer es behalten kann — ein
    QShortcut, auf den niemand mehr zeigt, wird weggeräumt.
    """
    kuerzel = QShortcut(QKeySequence.HelpContents, fenster)
    kuerzel.activated.connect(lambda: hilfe_zeigen(fenster, kapitel))
    return kuerzel
