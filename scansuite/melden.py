"""Rückmeldung dorthin, wo jemand hinsieht.

**Aus dem Betrieb am 01.12.2026.** Der Dienst hat auf einen Tastendruck
zwölf Sekunden lang gescannt und eine 17-MB-Datei geschrieben. Stephans
Rückmeldung: »habe Auto Scan gedrückt – passiert nix«. Gearbeitet hat
er sehr wohl; die Meldungen standen nur auf der Standardausgabe, und
die sieht bei einem Hintergrunddienst niemand.

In MailBurg steht derselbe Satz als Regel: *Eine Auskunft ist erst dann
eine, wenn sie dort landet, wo jemand hinsieht.* Bei einem Dienst ohne
Fenster wiegt das schwerer als dort — man drückt eine Taste und hat
keinerlei Anhalt, ob etwas geschieht, ob es noch läuft oder ob es
schiefgegangen ist.

Deshalb: Desktop-Benachrichtigungen. Sie sind kein Luxus, sondern die
einzige Rückmeldung, die dieser Dienst überhaupt geben kann.

Nichts davon ist Pflicht. Fehlt `notify-send`, läuft SCANSuite weiter
und schreibt nur ins Protokoll — eine fehlende Benachrichtigung darf
keinen Scan verhindern.
"""

import logging
import shutil
import subprocess

logger = logging.getLogger(__name__)

#: Name der Anwendung in der Benachrichtigung.
ANWENDUNG = "SCANSuite"

#: Symbol aus dem Symbolthema. Jedes Thema hat eines für Scanner.
SYMBOL = "scanner"

#: Wie lange eine Meldung stehen bleibt, in Millisekunden.
#: Laufende Arbeit bleibt stehen, bis sie ersetzt wird; Ergebnisse
#: verschwinden von selbst.
DAUER_ERGEBNIS = 6000
DAUER_FEHLER = 12000


class Benachrichtiger:
    """Schickt Meldungen an die Arbeitsumgebung.

    Eine laufende Meldung wird durch die nächste **ersetzt**, statt sich
    zu stapeln: Wer vier Seiten scannt, will am Ende nicht acht
    Benachrichtigungen wegklicken.
    """

    def __init__(self, aktiv=True):
        self.verfuegbar = shutil.which("notify-send") is not None
        self.aktiv = aktiv and self.verfuegbar
        self._letzte_id = None
        if aktiv and not self.verfuegbar:
            logger.info(
                "notify-send ist nicht installiert — SCANSuite meldet "
                "sich dann nur im Protokoll. Unter Debian liegt es in "
                "libnotify-bin, unter Arch in libnotify.")

    def _rufe(self, befehl):
        try:
            return subprocess.run(befehl, capture_output=True, timeout=10,
                                  check=False)
        except (OSError, subprocess.SubprocessError) as fehler:
            # Eine gescheiterte Benachrichtigung ist kein Grund, den
            # Scan abzubrechen.
            logger.debug("Benachrichtigung nicht zugestellt: %s", fehler)
            return None

    def melde(self, text, titel=ANWENDUNG, dringend=False, bleibt=False):
        """Eine Meldung anzeigen und die vorherige ersetzen."""
        if not self.aktiv:
            return False

        befehl = [
            "notify-send",
            "--app-name", ANWENDUNG,
            "--icon", SYMBOL,
            "--print-id",
            "--expire-time",
            str(0 if bleibt else
                (DAUER_FEHLER if dringend else DAUER_ERGEBNIS)),
            "--urgency", "critical" if dringend else "normal",
        ]
        if self._letzte_id:
            befehl += ["--replace-id", str(self._letzte_id)]
        befehl += [titel, text]

        fertig = self._rufe(befehl)
        if fertig is None or fertig.returncode != 0:
            return False

        ausgabe = fertig.stdout.decode(errors="replace").strip()
        if ausgabe.isdigit():
            self._letzte_id = int(ausgabe)
        return True

    def schliessen(self):
        """Die stehende Meldung wegräumen, etwa beim Beenden."""
        self._letzte_id = None
