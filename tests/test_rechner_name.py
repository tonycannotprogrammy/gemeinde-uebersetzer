"""Anzeigename der KI-Rechner (oben rechts) und Namen hinter den Server-Adressen."""
import os
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp()
os.environ["GU_CONFIG_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import einstellungen, hoeren, lokal  # noqa: E402


class RechnerName(unittest.TestCase):
    def setUp(self):
        einstellungen.speichere_json(einstellungen.DATEI, {})

    def test_ohne_name(self):
        einstellungen.setze(llm_server="http://192.168.1.50:11434 translategemma:12b")
        self.assertEqual(einstellungen.rechner_name("http://192.168.1.50:11434"), "KI-PC")
        self.assertEqual(einstellungen.rechner_name("http://127.0.0.1:11434"), "dieser Laptop")

    def test_name_gilt_fuer_ganzen_rechner(self):
        einstellungen.setze(llm_server="http://192.168.1.50:11434 translategemma:12b\nhttp://127.0.0.1:11434 translategemma:4b",
                            whisper_server="http://192.168.1.50:8080\nhttp://192.168.1.60:8080",
                            rechner_namen={"192.168.1.50": "Stream PC", "192.168.1.60": "Beamer-PC", "127.0.0.1": "  "})
        self.assertEqual(einstellungen.rechner_name("http://192.168.1.50:11434"), "Stream PC")
        self.assertEqual(einstellungen.rechner_name("http://192.168.1.50:8080"), "Stream PC")   # gleicher Rechner
        self.assertEqual(einstellungen.rechner_name("http://192.168.1.60:8080"), "Beamer-PC")
        self.assertEqual(einstellungen.rechner_name("http://127.0.0.1:11434"), "dieser Laptop")  # leer = Standard

    def test_kaputte_einstellung(self):
        einstellungen.setze(rechner_namen="Unsinn")
        self.assertEqual(einstellungen.rechner_name("http://192.168.1.50:11434"), "KI-PC")


if __name__ == "__main__":
    unittest.main()
