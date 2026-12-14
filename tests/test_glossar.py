"""Tests für das Glossar (arbeitet in einem Temp-Ordner, nicht im echten Glossar)."""
import os
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp()
os.environ["GU_CONFIG_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import glossar  # noqa: E402

glossar.DATEI = os.path.join(TMP, "glossary.json")
glossar.SICHERUNG = os.path.join(TMP, "glossary.sicherung.json")


class Papierkorb(unittest.TestCase):
    def test_loeschen_wiederherstellen_endgueltig(self):
        e = glossar.hinzufuegen({"ro": "pocăință", "de": "Buße"})
        glossar.loeschen(e["id"])
        self.assertNotIn(e["id"], [x["id"] for x in glossar.alle()])
        self.assertIn(e["id"], [x["id"] for x in glossar.papierkorb()])
        glossar.wiederherstellen(e["id"])
        self.assertIn(e["id"], [x["id"] for x in glossar.alle()])
        glossar.loeschen(e["id"])
        glossar.hinzufuegen({"ro": "pocăință", "de": "Buße"})          # neu angelegt, während der alte im Korb liegt
        with self.assertRaises(glossar.GlossarFehler):
            glossar.wiederherstellen(e["id"])                          # → wäre doppelt
        glossar.endgueltig_loeschen(e["id"])
        self.assertNotIn(e["id"], [x["id"] for x in glossar.papierkorb()])
        with self.assertRaises(glossar.GlossarFehler):
            glossar.endgueltig_loeschen(glossar.alle()[0]["id"])        # nur aus dem Papierkorb


class Glossar(unittest.TestCase):
    def setUp(self):
        if os.path.exists(glossar.DATEI):
            os.remove(glossar.DATEI)

    def test_start_glossar_wird_kopiert(self):
        alle = glossar.alle()
        self.assertGreaterEqual(len(alle), 80)
        self.assertTrue(all("id" in e for e in alle))

    def test_hinzufuegen_aendern_loeschen(self):
        n = len(glossar.alle())
        e = glossar.hinzufuegen({"ro": "  ușierul ", "de": "der Ordner", "notiz": ""})
        self.assertEqual(e["ro"], "ușierul")
        self.assertNotIn("notiz", e)
        self.assertEqual(len(glossar.alle()), n + 1)
        with self.assertRaises(glossar.GlossarFehler):  # doppelt, auch mit Cedille statt Komma
            glossar.hinzufuegen({"ro": "uşierul", "de": "der ordner"})
        glossar.aendern(e["id"], {"ro": "ușier", "de": "der Platzanweiser"})
        self.assertIn("der Platzanweiser", [x["de"] for x in glossar.alle()])
        glossar.loeschen(e["id"])
        self.assertEqual(len(glossar.alle()), n)
        self.assertTrue(os.path.exists(glossar.SICHERUNG))

    def test_pflichtfelder(self):
        with self.assertRaises(glossar.GlossarFehler):
            glossar.hinzufuegen({"ro": "har"})

    def test_namen(self):
        e = glossar.hinzufuegen({"ro": "Betel", "de": "", "art": "name"})
        self.assertEqual((e["ro"], e["de"], e["art"]), ("Betel", "Betel", "name"))
        self.assertIn(e["id"], [n["id"] for n in glossar.namen()])
        stellen = glossar.feste_stellen("Biserica BETEL din oraș", "ro")
        self.assertEqual([(s[3]) for s in stellen if s[2]["id"] == e["id"]], ["Betel"])
        with self.assertRaises(glossar.GlossarFehler):
            glossar.hinzufuegen({"ro": "", "de": "", "art": "name"})
        glossar.loeschen(e["id"])

    def test_import(self):
        daten = {"eintraege": [dict(e) for e in glossar.alle()]}
        daten["eintraege"].append({"ro": "cuvânt nou", "de": "neues Wort"})
        daten["eintraege"].append({"ro": "kaputt"})
        r = glossar.importieren(daten)
        self.assertEqual(r["neu"], 1)
        self.assertEqual(r["fehlerhaft"], 1)
        self.assertGreater(r["doppelt"], 50)
        with self.assertRaises(glossar.GlossarFehler):
            glossar.importieren({"etwas": "anderes"})


if __name__ == "__main__":
    unittest.main()
