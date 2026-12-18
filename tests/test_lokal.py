"""Eigenes Sprachmodell (Ollama) gegen einen nachgebauten Server: Serverwahl, Streaming, Glossar,
Nachbessern, Namen, Fehler und Ersatz durch DeepL."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ["GU_CONFIG_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import deepl, einstellungen, glossar, lokal, uebersetzen  # noqa: E402

einstellungen.DATEI = os.path.join(TMP, "config.json")
glossar.DATEI = os.path.join(TMP, "glossary.json")
glossar.SICHERUNG = os.path.join(TMP, "glossary.sicherung.json")
deepl.VERBRAUCH = os.path.join(TMP, "verbrauch.json")
lokal.ZEITLIMIT_VERBINDUNG = 0.5

TOTE_ADRESSE = "http://127.0.0.1:9"  # Port 9 (discard) – hier hört niemand zu


class FakeOllama(BaseHTTPRequestHandler):
    antworten = []        # Liste von Texten, eine pro /api/chat-Aufruf
    anfragen = []         # empfangene Anweisungen
    modelle = {"testmodell"}

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in ("/api/version", "/api/tags"):
            body = (b'{"version":"0.0.0"}' if self.path == "/api/version" else
                    json.dumps({"models": [{"name": m + ":latest"} for m in sorted(self.modelle)]}).encode())
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        daten = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if daten["model"] not in self.modelle:
            body = json.dumps({"error": f"model '{daten['model']}' not found"}).encode()
            self.send_response(404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        FakeOllama.anfragen.append(daten["messages"][0]["content"])
        FakeOllama.optionen = daten.get("options")
        text = FakeOllama.antworten.pop(0)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for wort in text.split(" "):  # wortweise streamen wie Ollama
            self.wfile.write(json.dumps({"message": {"content": wort + " "}, "done": False}).encode() + b"\n")
        self.wfile.write(b'{"message":{"content":""},"done":true}\n')


class Lokal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        cls.adresse = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeOllama.antworten, FakeOllama.anfragen = [], []
        einstellungen.setze(llm_server=f"{TOTE_ADRESSE} groß\n{self.adresse} testmodell",
                            deepl_key="")
        if os.path.exists(deepl.VERBRAUCH):
            os.remove(deepl.VERBRAUCH)
        with open(glossar.DATEI, "w", encoding="utf-8") as f:  # leeres Glossar statt Start-Glossar
            json.dump({"eintraege": []}, f)

    # ---------------------------------------------------------------- Einstellungen / Serverwahl
    def test_fehlendes_modell(self):
        self.assertIsNone(lokal.fehlendes_modell(self.adresse, "testmodell"))          # :latest gilt
        self.assertIsNone(lokal.fehlendes_modell(self.adresse, "testmodell:latest"))
        self.assertEqual(lokal.fehlendes_modell(self.adresse, "testmodellStream-PC"), ["testmodell:latest"])
        self.assertIsNone(lokal.fehlendes_modell(TOTE_ADRESSE, "egal"))                 # nicht prüfbar

    def test_server_liste_ignoriert_unsinn(self):
        einstellungen.setze(llm_server="http://a:1 m1\nquatsch\n\nftp://b m2\nhttps://c/ m3")
        self.assertEqual(lokal.server_liste(), [("http://a:1", "m1"), ("https://c", "m3")])

    def test_erster_erreichbarer_server_gewinnt(self):
        self.assertEqual(lokal.waehle_server(), (self.adresse, "testmodell"))

    def test_kein_server_erreichbar(self):
        einstellungen.setze(llm_server=f"{TOTE_ADRESSE} groß")
        with self.assertRaises(lokal.LokalFehler) as ctx:
            lokal.waehle_server()
        self.assertEqual(ctx.exception.status, 503)

    # ---------------------------------------------------------------- Übersetzen
    def test_streamt_stueckweise(self):
        FakeOllama.antworten = ["Gott ist gut"]
        stuecke = []
        r = lokal.uebersetze("Dumnezeu este bun", "ro", "de", stueck=stuecke.append)
        self.assertEqual(r["text"], "Gott ist gut")
        self.assertGreater(len(stuecke), 1)

    def test_glossar_geht_in_die_anweisung(self):
        glossar.hinzufuegen({"ro": "Cina Domnului", "de": "das Abendmahl"})
        FakeOllama.antworten = ["Wir feiern das Abendmahl"]
        r = lokal.uebersetze("Sărbătorim Cina Domnului", "ro", "de")
        self.assertIn("Cina Domnului = das Abendmahl", FakeOllama.anfragen[0])
        self.assertEqual(r["fehlend"], [])
        self.assertEqual(len(FakeOllama.anfragen), 1)  # kein Nachbessern nötig

    def test_nachbessern_wenn_begriff_fehlt(self):
        glossar.hinzufuegen({"ro": "Cina Domnului", "de": "das Abendmahl"})
        FakeOllama.antworten = ["Wir feiern das Mahl des Herrn", "Wir feiern das Abendmahl"]
        meldungen = []
        r = lokal.uebersetze("Sărbătorim Cina Domnului", "ro", "de", melde=meldungen.append)
        self.assertEqual(r["text"], "Wir feiern das Abendmahl")
        self.assertEqual(r["fehlend"], [])
        self.assertTrue(any("nachbessern" in m for m in meldungen))

    def test_schlechteres_nachbessern_wird_verworfen(self):
        glossar.hinzufuegen({"ro": "Cina Domnului", "de": "das Abendmahl"})
        FakeOllama.antworten = ["Wir feiern das Mahl des Herrn", "Hier ist die korrigierte Fassung: " * 5]
        r = lokal.uebersetze("Sărbătorim Cina Domnului", "ro", "de")
        self.assertEqual(r["text"], "Wir feiern das Mahl des Herrn")
        self.assertEqual(len(r["fehlend"]), 1)

    def test_nur_genaue_begriffe_sind_pflicht(self):
        glossar.hinzufuegen({"ro": "Amin", "de": "Amen"})
        glossar.hinzufuegen({"ro": "Domnul", "de": "der Herr"})
        glossar.hinzufuegen({"ro": "Cina Domnului", "de": "das Abendmahl"})
        text = "Îmi aduc aminte de Cina Domnului"
        self.assertEqual([e["ro"] for e in glossar.pflicht_begriffe(text, "ro")], ["Cina Domnului"])
        vorschlag = [e["ro"] for e in glossar.begriffe_im_text(text, "ro")]
        self.assertNotIn("Domnul", vorschlag)  # steckt nur im längeren Begriff
        # „Amen“ fehlt in der Übersetzung – darf aber kein Nachbessern auslösen
        FakeOllama.antworten = ["Ich erinnere mich an das Abendmahl"]
        r = lokal.uebersetze(text, "ro", "de")
        self.assertEqual(len(FakeOllama.anfragen), 1)
        self.assertEqual(r["fehlend"], [])

    def test_kuerzerer_begriff_bleibt_wenn_auch_allein(self):
        glossar.hinzufuegen({"ro": "Domnul", "de": "der Herr"})
        glossar.hinzufuegen({"ro": "Cina Domnului", "de": "das Abendmahl"})
        vorschlag = [e["ro"] for e in glossar.begriffe_im_text("Domnul ne-a dat Cina Domnului", "ro")]
        self.assertIn("Domnul", vorschlag)

    def test_anrede_du_ihr(self):
        self.assertIn("never with 'Sie'", lokal.anweisung("x", "ro", "de", [], "translategemma:12b"))
        self.assertNotIn("'Sie'", lokal.anweisung("x", "de", "ro", [], "translategemma:12b"))

    def test_modell_nicht_installiert(self):
        einstellungen.setze(llm_server=f"{self.adresse} gibtsnicht")
        with self.assertRaises(lokal.LokalFehler) as ctx:
            lokal.uebersetze("Dumnezeu este bun", "ro", "de")
        self.assertIn("ollama pull gibtsnicht", ctx.exception.meldung)
        self.assertEqual(ctx.exception.status, 502)

    # ---------------------------------------------------------------- Namen
    def test_namen_bleiben_unuebersetzt(self):
        glossar.hinzufuegen({"ro": "Betel", "art": "name"})
        glossar.hinzufuegen({"ro": "Dumnezeu", "de": "Gott"})
        FakeOllama.antworten = ["Willkommen in der Gemeinde Betel. Gott ist gut."]
        r = lokal.uebersetze("Bine ați venit la biserica Betel. Dumnezeu e bun.", "ro", "de")
        anweisung = FakeOllama.anfragen[0]
        self.assertIn("Do not translate them; keep them exactly as written: Betel", anweisung)
        self.assertIn("- Dumnezeu = Gott", anweisung)
        self.assertNotIn("- Betel = Betel", anweisung)
        self.assertEqual(r["fehlend"], [])
        self.assertEqual(FakeOllama.optionen["num_ctx"], lokal.KONTEXT)

    # ---------------------------------------------------------------- Zusammenspiel mit DeepL
    def ereignisse(self, text):
        liste = []
        uebersetzen.uebersetze(text, "DE", False, liste.append)
        return liste

    def test_lokal_ist_erste_wahl(self):
        FakeOllama.antworten = ["Gott ist gut"]
        einstellungen.setze(deepl_key="geheim:fx")
        with mock.patch.object(deepl, "uebersetze", side_effect=AssertionError("nicht aufrufen")):
            e = self.ereignisse("Dumnezeu este bun")
        self.assertEqual(e[-1]["fertig"]["text"], "Gott ist gut")
        self.assertIn("testmodell", e[-1]["fertig"]["motor"])

    def test_deepl_springt_ein_wenn_server_aus(self):
        einstellungen.setze(llm_server=f"{TOTE_ADRESSE} groß", deepl_key="geheim:fx")
        with mock.patch.object(deepl, "uebersetze", return_value={"text": "Gott ist gut", "ziel": "DE"}):
            e = self.ereignisse("Dumnezeu este bun")
        self.assertEqual(e[-1]["fertig"]["motor"], "DeepL Free")
        self.assertIn("DeepL", e[-1]["fertig"]["hinweis"])

    def test_ohne_deepl_klare_meldung(self):
        einstellungen.setze(llm_server=f"{TOTE_ADRESSE} groß")
        e = self.ereignisse("Dumnezeu este bun")
        self.assertIn("Kein Sprachmodell-Server erreichbar", e[-1]["fehler"])

    def test_modellfehler_nicht_still_auf_deepl(self):
        # Falsch eingerichtetes Modell soll gemeldet werden, nicht heimlich DeepL-Kontingent verbrauchen.
        einstellungen.setze(llm_server=f"{self.adresse} gibtsnicht", deepl_key="geheim")
        with mock.patch.object(deepl, "uebersetze", side_effect=AssertionError("nicht aufrufen")):
            e = self.ereignisse("Dumnezeu este bun")
        self.assertIn("ollama pull", e[-1]["fehler"])


if __name__ == "__main__":
    unittest.main()
