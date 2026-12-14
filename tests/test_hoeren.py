"""Spracherkennung gegen einen nachgebauten whisper.cpp-Server (POST /inference, multipart/form-data)."""
import email.parser
import email.policy
import json
import os
import struct
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TMP = tempfile.mkdtemp()
os.environ["GU_CONFIG_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import einstellungen, glossar, hoeren  # noqa: E402

einstellungen.DATEI = os.path.join(TMP, "config.json")
glossar.DATEI = os.path.join(TMP, "glossary.json")
glossar.SICHERUNG = os.path.join(TMP, "glossary.sicherung.json")
hoeren.ZEITLIMIT_VERBINDUNG = 0.5


def wav(sekunden=1.0):
    n = int(16000 * sekunden)
    kopf = b"RIFF" + struct.pack("<I", 36 + n * 2) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16)
    return kopf + b"data" + struct.pack("<I", n * 2) + b"\0\0" * n


class FakeWhisper(BaseHTTPRequestHandler):
    antwort = {"text": " Dumnezeu este bun."}
    empfangen = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = b"<html>whisper.cpp server</html>"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        roh = self.rfile.read(int(self.headers["Content-Length"]))
        nachricht = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
            b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + roh)
        felder = {}
        for teil in nachricht.iter_parts():
            name = teil.get_param("name", header="content-disposition")
            felder[name] = teil.get_payload(decode=True)
        FakeWhisper.empfangen = {"pfad": self.path, "felder": felder}
        body = json.dumps(FakeWhisper.antwort).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Hoeren(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeWhisper)
        cls.adresse = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        einstellungen.setze(whisper_server=f"http://127.0.0.1:9\n{self.adresse}/")
        FakeWhisper.antwort = {"text": " Dumnezeu este bun."}
        with open(glossar.DATEI, "w", encoding="utf-8") as f:
            json.dump({"eintraege": [{"id": "a1", "ro": "Duhul Sfânt", "de": "der Heilige Geist"}]}, f)

    def test_schickt_wav_und_optionen(self):
        aufnahme = wav()
        r = hoeren.erkenne(aufnahme, "ro")
        self.assertEqual(r, {"text": "Dumnezeu este bun.", "sprache": "ro"})
        e = FakeWhisper.empfangen
        self.assertEqual(e["pfad"], "/inference")
        self.assertEqual(e["felder"]["file"], aufnahme)
        self.assertEqual(e["felder"]["language"], b"ro")
        self.assertEqual(e["felder"]["response_format"], b"json")
        self.assertNotIn("prompt", e)   # ohne Namen im Glossar keine Hörhilfe (sonst plappert Whisper sie nach)

    def test_namen_als_hoerhilfe_und_kein_nachplappern(self):
        glossar.hinzufuegen({"ro": "Betel", "art": "name"})
        glossar.hinzufuegen({"ro": "Andrei Popescu", "art": "name"})
        try:
            FakeWhisper.antwort = {"text": " Betel, Andrei Popes. Fraților, bine ați venit la Betel!"}
            r = hoeren.erkenne(wav(), "ro")
            self.assertIn("Betel, Andrei Popescu", FakeWhisper.empfangen["felder"]["prompt"].decode())
            self.assertNotIn("Duhul Sfânt", FakeWhisper.empfangen["felder"]["prompt"].decode())
            self.assertEqual(r["text"], "Fraților, bine ați venit la Betel!")
            FakeWhisper.antwort = {"text": "Betel Andrei Popescu"}   # nur nachgeplappert → nichts
            self.assertEqual(hoeren.erkenne(wav(), "ro")["text"], "")
        finally:
            for e in glossar.alle():
                if glossar.ist_name(e):
                    glossar.loeschen(e["id"])

    def test_echo_filter_laesst_normale_saetze(self):
        h = "Betel, Andrei Popescu, Sfânta Treime, Mântuitorul"
        self.assertEqual(hoeren.ohne_echo("Sfânta Treime, Mântu. Fraților, astăzi.", h), "Fraților, astăzi.")
        self.assertEqual(hoeren.ohne_echo("Andrei Popescu și Betel", h), "Andrei Popescu și Betel")
        self.assertEqual(hoeren.ohne_echo("Bine ați venit la Betel.", h), "Bine ați venit la Betel.")

    def test_sprache_automatisch(self):
        FakeWhisper.antwort = {"text": "Der Herr ist mein Hirte, mir wird nichts mangeln."}
        r = hoeren.erkenne(wav(), "auto")
        self.assertEqual(r["sprache"], "de")
        self.assertEqual(FakeWhisper.empfangen["felder"]["language"], b"auto")
        self.assertNotIn("prompt", FakeWhisper.empfangen["felder"])

    def test_phantomsaetze_werden_verworfen(self):
        for t in ["Mulțumesc pentru vizionare!", "Untertitel im Auftrag des ZDF, 2021", "[Musik]", " ... "]:
            FakeWhisper.antwort = {"text": t}
            self.assertEqual(hoeren.erkenne(wav(), "ro")["text"], "", t)

    def test_kein_wav(self):
        with self.assertRaises(hoeren.HoerFehler):
            hoeren.erkenne(b"nicht audio", "ro")

    def test_nicht_erreichbar(self):
        einstellungen.setze(whisper_server="http://127.0.0.1:9")
        with self.assertRaises(hoeren.HoerFehler) as ctx:
            hoeren.erkenne(wav(), "ro")
        self.assertIn("nicht erreichbar", ctx.exception.meldung)

    def test_nicht_eingerichtet(self):
        einstellungen.setze(whisper_server="")
        self.assertFalse(hoeren.eingerichtet())
        with self.assertRaises(hoeren.HoerFehler) as ctx:
            hoeren.erkenne(wav(), "ro")
        self.assertEqual(ctx.exception.status, 400)

    def test_server_fehler(self):
        FakeWhisper.antwort = {"error": "failed to read audio data"}
        with self.assertRaises(hoeren.HoerFehler) as ctx:
            hoeren.erkenne(wav(), "ro")
        self.assertIn("failed to read", ctx.exception.meldung)


if __name__ == "__main__":
    unittest.main()
