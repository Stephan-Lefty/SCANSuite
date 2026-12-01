"""Prüft den Weg in die Cloud — ohne Netz und ohne Cloud.

Ein Test, der wirklich hochlädt, prüft die Leitung und das Konto,
nicht den Code. Hier wird stattdessen nachgestellt, was ein Server
antworten würde — auch die Fälle, die man am eigenen Konto nicht
herbeiführen möchte: falsches Passwort, voller Speicher, Server weg.
"""

import logging
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from scansuite import cloud

#: Eine PROPFIND-Antwort, wie Nextcloud sie schickt.
ANTWORT = b"""<?xml version="1.0"?>
<d:multistatus xmlns:d="DAV:">
  <d:response>
    <d:href>/remote.php/dav/files/stephan/</d:href>
    <d:propstat><d:prop><d:resourcetype><d:collection/>
    </d:resourcetype></d:prop></d:propstat>
  </d:response>
  <d:response>
    <d:href>/remote.php/dav/files/stephan/Dokumente/</d:href>
    <d:propstat><d:prop><d:resourcetype><d:collection/>
    </d:resourcetype></d:prop></d:propstat>
  </d:response>
  <d:response>
    <d:href>/remote.php/dav/files/stephan/Rechnungen%202026/</d:href>
    <d:propstat><d:prop><d:resourcetype><d:collection/>
    </d:resourcetype></d:prop></d:propstat>
  </d:response>
  <d:response>
    <d:href>/remote.php/dav/files/stephan/notiz.txt</d:href>
    <d:propstat><d:prop><d:resourcetype/></d:prop></d:propstat>
  </d:response>
</d:multistatus>"""


class _Antwort:
    """Was urlopen zurückgibt, so weit wir es brauchen."""

    def __init__(self, inhalt=b""):
        self.inhalt = inhalt

    def read(self):
        return self.inhalt

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def http_fehler(code, grund="Fehler"):
    return urllib.error.HTTPError("https://x.example", code, grund,
                                  {}, None)


class TestAdressbildung(unittest.TestCase):

    def test_nextcloud_adresse_wird_gebaut(self):
        self.assertEqual(
            cloud.webdav_wurzel("https://wolke.example.org", "stephan"),
            "https://wolke.example.org/remote.php/dav/files/stephan/")

    def test_schraegstrich_am_ende_stoert_nicht(self):
        self.assertEqual(
            cloud.webdav_wurzel("https://wolke.example.org/", "stephan"),
            "https://wolke.example.org/remote.php/dav/files/stephan/")

    def test_vollstaendige_adresse_bleibt(self):
        """Damit auch andere Server als Nextcloud gehen."""
        fertig = "https://x.example/remote.php/dav/files/s"
        self.assertEqual(cloud.webdav_wurzel(fertig, "egal"), fertig + "/")

    def test_benutzername_wird_kodiert(self):
        self.assertIn("a%20b", cloud.webdav_wurzel("https://x.example",
                                                   "a b"))

    def test_ohne_server_keine_adresse(self):
        self.assertEqual(cloud.webdav_wurzel("", "stephan"), "")


class TestOrdnerliste(unittest.TestCase):

    def _ordner(self, antwort=ANTWORT):
        with mock.patch("urllib.request.urlopen",
                        return_value=_Antwort(antwort)):
            return cloud.webdav_ordner("https://x.example", "stephan", "pw")

    def test_findet_die_unterordner(self):
        self.assertEqual(self._ordner(), ["Dokumente", "Rechnungen 2026"])

    def test_dateien_zaehlen_nicht_als_ordner(self):
        self.assertNotIn("notiz.txt", self._ordner())

    def test_der_ordner_selbst_zaehlt_nicht_mit(self):
        self.assertNotIn("stephan", self._ordner())

    def test_umlaute_und_leerzeichen_werden_entschluesselt(self):
        self.assertIn("Rechnungen 2026", self._ordner())

    def test_leerer_ordner_ist_kein_fehler(self):
        leer = (b'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">'
                b"</d:multistatus>")
        self.assertEqual(self._ordner(leer), [])

    def test_unlesbare_antwort_wird_gemeldet(self):
        with self.assertRaises(cloud.CloudFehler) as gefangen:
            self._ordner(b"<html>Anmeldeseite</html>")
        self.assertIn("WebDAV", str(gefangen.exception))


class TestFehlerdeutung(unittest.TestCase):
    """Aus einer HTTP-Nummer wird ein Satz, der weiterhilft."""

    def _fehler(self, code):
        with mock.patch("urllib.request.urlopen",
                        side_effect=http_fehler(code)):
            with self.assertRaises(cloud.CloudFehler) as gefangen:
                cloud.webdav_ordner("https://x.example", "s", "pw")
        return str(gefangen.exception)

    def test_401_nennt_das_app_passwort(self):
        """Der häufigste Fehler bei Nextcloud."""
        self.assertIn("App-Passwort", self._fehler(401))

    def test_403_spricht_von_rechten(self):
        self.assertIn("schreiben", self._fehler(403))

    def test_404_nennt_die_adresse(self):
        self.assertIn("gibt es auf dem Server nicht", self._fehler(404))

    def test_507_spricht_von_platz(self):
        self.assertIn("Platz", self._fehler(507))

    def test_server_nicht_erreichbar(self):
        with mock.patch("urllib.request.urlopen",
                        side_effect=urllib.error.URLError("Name unbekannt")):
            with self.assertRaises(cloud.CloudFehler) as gefangen:
                cloud.webdav_ordner("https://x.example", "s", "pw")
        self.assertIn("nicht erreichbar", str(gefangen.exception))


class TestInOrdner(unittest.TestCase):

    def setUp(self):
        self.quelle = tempfile.TemporaryDirectory()
        self.ziel = tempfile.TemporaryDirectory()
        self.datei = Path(self.quelle.name) / "Scan-1.pdf"
        self.datei.write_bytes(b"%PDF-1.4 Inhalt")

    def tearDown(self):
        self.quelle.cleanup()
        self.ziel.cleanup()

    def test_datei_landet_im_ordner(self):
        ergebnis = cloud.lade_hoch(self.datei, cloud.ORDNER, self.ziel.name)
        self.assertTrue(Path(ergebnis).is_file())
        self.assertEqual(Path(ergebnis).read_bytes(), b"%PDF-1.4 Inhalt")

    def test_nichts_wird_ueberschrieben(self):
        """In einem synchronisierten Ordner wäre eine überschriebene
        Datei gleich überall weg."""
        (Path(self.ziel.name) / "Scan-1.pdf").write_bytes("älter".encode())
        ergebnis = cloud.lade_hoch(self.datei, cloud.ORDNER, self.ziel.name)
        self.assertEqual(Path(ergebnis).name, "Scan-1-2.pdf")
        self.assertEqual(
            (Path(self.ziel.name) / "Scan-1.pdf").read_bytes(),
            "älter".encode())

    def test_fehlender_ordner_wird_gemeldet(self):
        with self.assertRaises(cloud.CloudFehler) as gefangen:
            cloud.lade_hoch(self.datei, cloud.ORDNER, "/gibt/es/nicht")
        self.assertIn("gibt es nicht", str(gefangen.exception))

    def test_fehlende_quelldatei_wird_gemeldet(self):
        with self.assertRaises(cloud.CloudFehler):
            cloud.lade_hoch("/weg.pdf", cloud.ORDNER, self.ziel.name)


class TestRclone(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.datei = Path(self.ordner.name) / "Scan.pdf"
        self.datei.write_bytes(b"x")

    def tearDown(self):
        self.ordner.cleanup()

    def test_ziel_ohne_doppelpunkt_wird_gemeldet(self):
        with mock.patch("shutil.which", return_value="/usr/bin/rclone"):
            with self.assertRaises(cloud.CloudFehler) as gefangen:
                cloud.lade_hoch(self.datei, cloud.RCLONE, "Scans")
        self.assertIn("rclone config", str(gefangen.exception))

    def test_fehlendes_rclone_wird_gemeldet(self):
        with mock.patch("shutil.which", return_value=None):
            with self.assertRaises(cloud.CloudFehler) as gefangen:
                cloud.lade_hoch(self.datei, cloud.RCLONE, "ziel:Scans")
        self.assertIn("nicht installiert", str(gefangen.exception))

    def test_erfolg_nennt_den_ort(self):
        fertig = mock.Mock(returncode=0, stderr=b"")
        with mock.patch("shutil.which", return_value="/usr/bin/rclone"), \
             mock.patch("subprocess.run", return_value=fertig):
            ergebnis = cloud.lade_hoch(self.datei, cloud.RCLONE,
                                       "ziel:Scans")
        self.assertEqual(ergebnis, "ziel:Scans/Scan.pdf")

    def test_die_letzte_fehlerzeile_wird_gezeigt(self):
        fertig = mock.Mock(returncode=1,
                           stderr=b"viel Rauschen\nFatal: kein Zugriff")
        with mock.patch("shutil.which", return_value="/usr/bin/rclone"), \
             mock.patch("subprocess.run", return_value=fertig):
            with self.assertRaises(cloud.CloudFehler) as gefangen:
                cloud.lade_hoch(self.datei, cloud.RCLONE, "ziel:Scans")
        self.assertIn("kein Zugriff", str(gefangen.exception))


class TestBereit(unittest.TestCase):
    """Eine Taste, die ins Leere führt, soll nicht angeboten werden."""

    def test_ordner_muss_es_geben(self):
        with tempfile.TemporaryDirectory() as da:
            self.assertTrue(cloud.bereit(cloud.ORDNER, da))
        self.assertFalse(cloud.bereit(cloud.ORDNER, "/gibt/es/nicht"))

    def test_rclone_braucht_ein_ziel_mit_doppelpunkt(self):
        with mock.patch("shutil.which", return_value="/usr/bin/rclone"):
            self.assertTrue(cloud.bereit(cloud.RCLONE, "ziel:Scans"))
            self.assertFalse(cloud.bereit(cloud.RCLONE, "Scans"))

    def test_webdav_braucht_ein_passwort(self):
        ziel = {"server": "https://x.example", "benutzer": "s"}
        with mock.patch("scansuite.cloud.schluesselbund_da",
                        return_value=True), \
             mock.patch("scansuite.cloud.passwort_holen",
                        return_value=None):
            self.assertFalse(cloud.bereit(cloud.WEBDAV, ziel))
        with mock.patch("scansuite.cloud.schluesselbund_da",
                        return_value=True), \
             mock.patch("scansuite.cloud.passwort_holen",
                        return_value="geheim"):
            self.assertTrue(cloud.bereit(cloud.WEBDAV, ziel))

    def test_ohne_schluesselbund_kein_webdav(self):
        ziel = {"server": "https://x.example", "benutzer": "s"}
        with mock.patch("scansuite.cloud.schluesselbund_da",
                        return_value=False):
            self.assertFalse(cloud.bereit(cloud.WEBDAV, ziel))

    def test_unbekannte_art_ist_nicht_bereit(self):
        self.assertFalse(cloud.bereit("telepathie", "irgendwas"))


class TestWebdavUpload(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.datei = Path(self.ordner.name) / "Scan.pdf"
        self.datei.write_bytes(b"%PDF")
        self.ziel = {"server": "https://x.example", "benutzer": "stephan",
                     "ordner": "Scans"}

    def tearDown(self):
        self.ordner.cleanup()

    def _hochladen(self, vorhanden=False):
        def antwort(anfrage, *a, **k):
            if anfrage.get_method() == "HEAD":
                if vorhanden:
                    return _Antwort()
                raise http_fehler(404, "weg")
            return _Antwort()

        with mock.patch("scansuite.cloud.passwort_holen",
                        return_value="geheim"), \
             mock.patch("urllib.request.urlopen", side_effect=antwort):
            return cloud.lade_hoch(self.datei, cloud.WEBDAV, self.ziel)

    def test_landet_im_gewaehlten_ordner(self):
        self.assertEqual(
            self._hochladen(),
            "https://x.example/remote.php/dav/files/stephan/Scans/Scan.pdf")

    def test_vorhandene_datei_wird_nicht_ueberschrieben(self):
        # HEAD sagt immer »da« - dann muss hochgezählt werden.
        def immer_da(anfrage, *a, **k):
            if anfrage.get_method() == "HEAD":
                return _Antwort() if "Scan.pdf" in anfrage.full_url \
                    else (_ for _ in ()).throw(http_fehler(404))
            return _Antwort()

        with mock.patch("scansuite.cloud.passwort_holen",
                        return_value="geheim"), \
             mock.patch("urllib.request.urlopen", side_effect=immer_da):
            ergebnis = cloud.lade_hoch(self.datei, cloud.WEBDAV, self.ziel)
        self.assertTrue(ergebnis.endswith("Scan-2.pdf"), ergebnis)

    def test_ohne_passwort_wird_gemeldet(self):
        with mock.patch("scansuite.cloud.passwort_holen",
                        return_value=None):
            with self.assertRaises(cloud.CloudFehler) as gefangen:
                cloud.lade_hoch(self.datei, cloud.WEBDAV, self.ziel)
        self.assertIn("Schlüsselbund", str(gefangen.exception))

    def test_ohne_zugangsdaten_wird_gemeldet(self):
        with self.assertRaises(cloud.CloudFehler):
            cloud.lade_hoch(self.datei, cloud.WEBDAV, "nur ein Text")


class TestVorschlaege(unittest.TestCase):

    def test_ordnervorschlaege_sind_vorhandene_ordner(self):
        for pfad, _woher in cloud.ordner_vorschlaege():
            self.assertTrue(pfad.is_dir())

    def test_die_clientkonfiguration_schlaegt_den_namen(self):
        """**Der Befund vom 01.12.2026.** Auf Stephans Rechner lag im
        Home ein Ordner »Nextcloud«, synchronisiert wurde aber
        »/mnt/raid/Nextcloud GuideOS«. Wer nach dem Namen rät, schickt
        die Scans in einen Ordner, der nie hochgeladen wird — und das
        merkt niemand, weil das Ablegen ja klappt."""
        with tempfile.TemporaryDirectory() as heim:
            heim = Path(heim)
            # Der geratene Ordner: heißt richtig, wird nicht benutzt.
            (heim / "Nextcloud").mkdir()
            # Der echte: heißt anders, steht in der Konfiguration.
            echt = heim / "woanders" / "Cloud GuideOS"
            echt.mkdir(parents=True)
            konfig = heim / ".config" / "Nextcloud"
            konfig.mkdir(parents=True)
            (konfig / "nextcloud.cfg").write_text(
                "[Accounts]\n0\\Folders\\1\\localPath=%s/\n"
                "0\\Folders\\1\\targetPath=/\n" % echt,
                encoding="utf-8")

            with mock.patch.object(Path, "home", return_value=heim):
                gefunden = cloud.ordner_vorschlaege()

        pfade = [p for p, _ in gefunden]
        self.assertIn(echt, pfade)
        # Der echte zuerst — er ist der belastbare.
        self.assertEqual(pfade[0], echt)
        self.assertEqual(gefunden[0][1], "Nextcloud")

    def test_geratene_ordner_sagen_dass_sie_geraten_sind(self):
        with tempfile.TemporaryDirectory() as heim:
            heim = Path(heim)
            (heim / "Dropbox").mkdir()
            with mock.patch.object(Path, "home", return_value=heim):
                gefunden = cloud.ordner_vorschlaege()
        self.assertEqual(gefunden, [(heim / "Dropbox", "")])

    def test_ein_eingetragener_ordner_der_fehlt_wird_nicht_genannt(self):
        """Ein Pfad in der Konfiguration heißt nicht, dass es ihn
        noch gibt — eine abgehängte Platte zum Beispiel."""
        with tempfile.TemporaryDirectory() as heim:
            heim = Path(heim)
            konfig = heim / ".config" / "Nextcloud"
            konfig.mkdir(parents=True)
            (konfig / "nextcloud.cfg").write_text(
                "0\\Folders\\1\\localPath=/gibt/es/nicht/\n",
                encoding="utf-8")
            with mock.patch.object(Path, "home", return_value=heim):
                self.assertEqual(cloud.ordner_vorschlaege(), [])

    def test_eine_unlesbare_konfiguration_stuerzt_nicht_ab(self):
        with tempfile.TemporaryDirectory() as heim:
            heim = Path(heim)
            konfig = heim / ".config" / "Nextcloud"
            konfig.mkdir(parents=True)
            (konfig / "nextcloud.cfg").write_bytes(b"\xff\xfe kein Text")
            with mock.patch.object(Path, "home", return_value=heim):
                self.assertEqual(cloud.ordner_vorschlaege(), [])

    def test_rclone_ziele_enden_mit_doppelpunkt(self):
        for ziel in cloud.rclone_ziele():
            self.assertTrue(ziel.endswith(":"))

    def test_jede_art_hat_eine_erklaerung(self):
        for kennung, name, erklaerung in cloud.ARTEN:
            with self.subTest(art=kennung):
                self.assertTrue(name and erklaerung)
                self.assertGreater(len(erklaerung), 30)


if __name__ == "__main__":
    unittest.main()


class TestOrdnernamen(unittest.TestCase):
    """Was als Ordnername durchgeht — geprüft, bevor gefragt wird.

    Ein Server antwortet auf einen unmöglichen Namen mit einer Nummer,
    aus der niemand liest, was eigentlich falsch war.
    """

    def test_normaler_name_geht(self):
        self.assertEqual(cloud.ordnername_pruefen("Rechnungen 2026"), "")

    def test_umlaute_gehen(self):
        self.assertEqual(cloud.ordnername_pruefen("Belege für Juli"), "")

    def test_leer_geht_nicht(self):
        self.assertIn("leer", cloud.ordnername_pruefen("   "))

    def test_schraegstrich_geht_nicht(self):
        """MKCOL legt keine Zwischenebenen an und scheitert mit 409."""
        self.assertIn("Schrägstrich", cloud.ordnername_pruefen("a/b"))

    def test_rueckwaerts_auch_nicht(self):
        self.assertIn("Schrägstrich", cloud.ordnername_pruefen("a\\b"))

    def test_punkt_und_doppelpunkt_gehen_nicht(self):
        self.assertIn("kein Ordnername", cloud.ordnername_pruefen(".."))

    def test_zeichen_die_windows_nicht_mag(self):
        """Der Ordner wird synchronisiert — auch auf Rechner, die das
        nicht als Dateinamen ablegen können."""
        self.assertIn("gehen nicht", cloud.ordnername_pruefen('Juli?'))

    def test_punkt_am_ende_geht_nicht(self):
        self.assertIn("enden", cloud.ordnername_pruefen("Belege."))

    def test_zu_lang(self):
        self.assertIn("zu lang", cloud.ordnername_pruefen("x" * 201))


class TestAnlegen(unittest.TestCase):

    def _anlegen(self, pfad="Scans", antwort=None):
        with mock.patch("urllib.request.urlopen",
                        return_value=antwort or _Antwort()) as gerufen:
            ergebnis = cloud.webdav_anlegen("https://x.example", "s", "pw",
                                            pfad)
        return ergebnis, gerufen

    def test_der_ordner_entsteht(self):
        ergebnis, gerufen = self._anlegen()
        self.assertEqual(ergebnis, "Scans")
        anfrage = gerufen.call_args[0][0]
        self.assertEqual(anfrage.method, "MKCOL")
        self.assertTrue(anfrage.full_url.endswith("/Scans/"))

    def test_eine_ebene_tiefer(self):
        ergebnis, gerufen = self._anlegen("Dokumente/Scans")
        self.assertEqual(ergebnis, "Dokumente/Scans")
        self.assertTrue(
            gerufen.call_args[0][0].full_url.endswith("/Dokumente/Scans/"))

    def test_leerzeichen_werden_kodiert(self):
        _ergebnis, gerufen = self._anlegen("Rechnungen 2026")
        self.assertIn("Rechnungen%202026",
                      gerufen.call_args[0][0].full_url)

    def test_schraegstriche_bleiben_schraegstriche(self):
        """Kodiert man sie mit, entsteht ein Ordner mit / im Namen."""
        _ergebnis, gerufen = self._anlegen("a/b")
        self.assertNotIn("%2F", gerufen.call_args[0][0].full_url)

    def test_vorhandener_ordner_ist_kein_fehler(self):
        """405 heißt bei MKCOL: Es gibt ihn schon. Das Ziel ist
        erreicht, und eine Fehlermeldung wäre irritierend."""
        with mock.patch("urllib.request.urlopen",
                        side_effect=http_fehler(405, "Not Allowed")):
            self.assertEqual(
                cloud.webdav_anlegen("https://x.example", "s", "pw", "Da"),
                "Da")

    def test_fehlende_zwischenebene_wird_erklaert(self):
        with mock.patch("urllib.request.urlopen",
                        side_effect=http_fehler(409, "Conflict")):
            with self.assertRaises(cloud.CloudFehler) as gefangen:
                cloud.webdav_anlegen("https://x.example", "s", "pw", "a/b")
        self.assertIn("keine Zwischenebenen", str(gefangen.exception))

    def test_falsches_passwort_wird_erklaert(self):
        with mock.patch("urllib.request.urlopen",
                        side_effect=http_fehler(401)):
            with self.assertRaises(cloud.CloudFehler) as gefangen:
                cloud.webdav_anlegen("https://x.example", "s", "pw", "a")
        self.assertIn("App-Passwort", str(gefangen.exception))

    def test_unmoeglicher_name_wird_vorher_abgefangen(self):
        """Ohne Anfrage — der Server bekommt das gar nicht zu sehen."""
        with mock.patch("urllib.request.urlopen") as gerufen:
            with self.assertRaises(cloud.CloudFehler):
                cloud.webdav_anlegen("https://x.example", "s", "pw", "a/..")
        gerufen.assert_not_called()

    def test_ohne_namen_keine_anfrage(self):
        with mock.patch("urllib.request.urlopen") as gerufen:
            with self.assertRaises(cloud.CloudFehler):
                cloud.webdav_anlegen("https://x.example", "s", "pw", "/")
        gerufen.assert_not_called()

    def test_ohne_server_keine_anfrage(self):
        with mock.patch("urllib.request.urlopen") as gerufen:
            with self.assertRaises(cloud.CloudFehler):
                cloud.webdav_anlegen("", "s", "pw", "Scans")
        gerufen.assert_not_called()


class TestAnmeldeseiteWirdErkannt(unittest.TestCase):
    """Eine HTML-Seite kann gültiges XML sein.

    Dann ist der Baum heil und einfach leer — und der Benutzer sähe
    »keine Ordner vorhanden«, obwohl die Adresse nicht stimmt.
    """

    def test_gueltiges_xml_ohne_multistatus(self):
        with mock.patch("urllib.request.urlopen",
                        return_value=_Antwort(b"<html>Anmeldung</html>")):
            with self.assertRaises(cloud.CloudFehler) as gefangen:
                cloud.webdav_ordner("https://x.example", "s", "pw")
        self.assertIn("WebDAV-Server", str(gefangen.exception))


class TestSchluesselbund(unittest.TestCase):
    """Ob sich Passwörter ablegen lassen — und wo.

    **Der Import allein reicht nicht.** Findet `keyring` keinen
    Schlüsselbund, fällt es auf `fail.Keyring` zurück: Das nimmt
    nichts an und wirft bei jedem Speichern. Wer nur den Import
    prüft, hält den Zugang für benutzbar und merkt das Gegenteil
    erst, wenn der Anwender alles eingetippt hat.
    """

    def setUp(self):
        # Ein Test löst absichtlich einen Fehler aus; sein Protokoll
        # im Testlauf würde einen echten verdecken.
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def _mit_backend(self, backend):
        import sys
        import types

        fail = types.ModuleType("keyring.backends.fail")

        class FailKeyring:
            pass

        fail.Keyring = FailKeyring
        backends = types.ModuleType("keyring.backends")
        backends.fail = fail
        kr = types.ModuleType("keyring")
        kr.backends = backends
        kr.get_keyring = lambda: backend
        kr.errors = types.ModuleType("keyring.errors")
        kr.errors.KeyringError = Exception
        return mock.patch.dict(sys.modules, {
            "keyring": kr, "keyring.backends": backends,
            "keyring.backends.fail": fail, "keyring.errors": kr.errors,
        }), FailKeyring

    def test_ohne_keyring_kein_schluesselbund(self):
        import sys
        with mock.patch.dict(sys.modules, {"keyring": None}):
            self.assertEqual(cloud.schluesselbund_name(), "")
            self.assertFalse(cloud.schluesselbund_da())

    def test_fail_backend_zaehlt_nicht(self):
        flicken, FailKeyring = self._mit_backend(None)
        with flicken:
            import keyring
            keyring.get_keyring = lambda: FailKeyring()
            self.assertEqual(cloud.schluesselbund_name(), "")

    def test_echtes_backend_wird_benannt(self):
        class Echt:
            name = "SecretService Keyring"

        flicken, _ = self._mit_backend(Echt())
        with flicken:
            self.assertIn("Passwortverwaltung", cloud.schluesselbund_name())
            self.assertTrue(cloud.schluesselbund_da())

    def test_kwallet_heisst_kwallet(self):
        """»kwallet DBusKeyring« sagt niemandem etwas, der nur wissen
        will, wo sein Passwort landet. Auf Stephans Manjaro/KDE ist
        das am 01.12.2026 genau der gemeldete Name."""
        class Kwallet:
            name = "kwallet DBusKeyring"

        flicken, _ = self._mit_backend(Kwallet())
        with flicken:
            self.assertEqual(cloud.schluesselbund_name(),
                             "KWallet (die Passwortverwaltung von KDE)")

    def test_unbekanntes_backend_behaelt_seinen_namen(self):
        """Lieber der technische Name als gar keiner — er ist die
        Spur, mit der sich suchen lässt."""
        class Exotisch:
            name = "irgendwas Exotisches"

        flicken, _ = self._mit_backend(Exotisch())
        with flicken:
            self.assertEqual(cloud.schluesselbund_name(),
                             "irgendwas Exotisches")

    def test_eine_kette_nennt_ihr_erstes_glied(self):
        """»chainer ChainerBackend« beantwortet keine Frage, die
        jemand hat. Unter KDE steht dort »SecretService Keyring« —
        und das ist der Weg zu KWallet."""
        class Glied:
            name = "SecretService Keyring"

        class Kette:
            name = "chainer ChainerBackend"
            backends = [Glied()]

        flicken, _ = self._mit_backend(Kette())
        with flicken:
            self.assertIn("Passwortverwaltung", cloud.schluesselbund_name())

    def test_eine_leere_kette_ist_kein_schluesselbund(self):
        class LeereKette:
            name = "chainer ChainerBackend"
            backends = []

        flicken, _ = self._mit_backend(LeereKette())
        with flicken:
            self.assertEqual(cloud.schluesselbund_name(), "")

    def test_ein_stolpernder_schluesselbund_sperrt_nur(self):
        """Keine Ausnahme nach oben: Die Oberfläche fragt das beim
        Aufbauen der Seite ab."""
        class Kaputt:
            @property
            def name(self):
                raise RuntimeError("D-Bus weg")

        flicken, _ = self._mit_backend(Kaputt())
        with flicken:
            self.assertEqual(cloud.schluesselbund_name(), "")


class TestKurzform(unittest.TestCase):
    """Eine WebDAV-Adresse passt in keine Meldung.

    **Am 01.12.2026 im Betrieb gesehen:** Die Kopfzeile zeigte die
    volle Adresse, und der Gerätename daneben war an den Rand
    gedrängt. Die vollständige Adresse steht im Protokoll.
    """

    def test_nextcloud_adresse_wird_zum_ordnerpfad(self):
        self.assertEqual(
            cloud.kurzform("https://x.example/remote.php/dav/files/"
                           "benutzer/Documents/Scans/Scan-1.pdf"),
            "Documents/Scans")

    def test_der_dateiname_steht_nicht_zweimal_da(self):
        """Er steht in derselben Meldung schon davor."""
        self.assertNotIn(
            "Scan-1.pdf",
            cloud.kurzform("https://x.example/remote.php/dav/files/"
                           "b/Scans/Scan-1.pdf"))

    def test_im_hauptordner_heisst_es_hauptordner(self):
        """»« wäre eine leere Klammer in der Meldung."""
        self.assertEqual(
            cloud.kurzform("https://x.example/remote.php/dav/files/"
                           "benutzer/Scan-1.pdf"),
            "Hauptordner")

    def test_der_benutzername_faellt_weg(self):
        """Er steht schon in den Einstellungen und hilft hier nicht."""
        self.assertNotIn(
            "benutzer",
            cloud.kurzform("https://x.example/remote.php/dav/files/"
                           "benutzer/Scans/S.pdf"))

    def test_sehr_tiefe_pfade_werden_gekuerzt(self):
        kurz = cloud.kurzform("https://x.example/remote.php/dav/files/"
                              "b/a/b/c/d/e/Scan.pdf")
        self.assertTrue(kurz.startswith(".../"))
        self.assertTrue(kurz.endswith("c/d/e"))

    def test_prozentzeichen_werden_lesbar(self):
        self.assertEqual(
            cloud.kurzform("https://x.example/remote.php/dav/files/"
                           "b/Rechnungen%202026/S.pdf"),
            "Rechnungen 2026")

    def test_ein_lokaler_pfad_behaelt_die_letzten_stufen(self):
        self.assertEqual(
            cloud.kurzform("/mnt/raid/Wolke/Scans/Scan-1.pdf"),
            ".../raid/Wolke/Scans")

    def test_ein_kurzer_pfad_bleibt_ganz(self):
        self.assertEqual(cloud.kurzform("Wolke/Scan.pdf"), "Wolke")

    def test_ein_rclone_ziel_behaelt_seinen_namen(self):
        """Ohne ihn wüsste niemand, in welche Cloud es ging."""
        self.assertEqual(cloud.kurzform("fern:Scans/S.pdf"), "fern:Scans")

    def test_nichts_bleibt_nichts(self):
        self.assertEqual(cloud.kurzform(""), "")
        self.assertEqual(cloud.kurzform(None), "")
