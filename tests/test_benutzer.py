"""Benutzer & Handys (QR-Anmeldung), QR-Code-Erzeugung und Wiederherstellen gelöschter Daten."""
import json
import os
import sys
import tempfile
import time
import unittest

TMP = tempfile.mkdtemp()
os.environ["GU_CONFIG_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import benutzer, einstellungen, glossar, qr, sicherung  # noqa: E402

einstellungen.DATEI = os.path.join(TMP, "config.json")
benutzer.DATEI = os.path.join(TMP, "benutzer.json")
glossar.DATEI = os.path.join(TMP, "glossary.json")
glossar.SICHERUNG = os.path.join(TMP, "glossary.sicherung.json")


def pfade():
    """Andere Testdateien biegen dieselben Pfade um – vor jedem Test wieder auf unseren Ordner setzen."""
    os.environ["GU_CONFIG_DIR"] = TMP
    einstellungen.DATEI = os.path.join(TMP, "config.json")
    benutzer.DATEI = os.path.join(TMP, "benutzer.json")
    glossar.DATEI = os.path.join(TMP, "glossary.json")
    glossar.SICHERUNG = os.path.join(TMP, "glossary.sicherung.json")
    einstellungen.ORDNER = TMP


class Benutzer(unittest.TestCase):
    def setUp(self):
        pfade()
        if os.path.exists(benutzer.DATEI):
            os.remove(benutzer.DATEI)

    def test_einladen_einloesen_einmalig(self):
        b = benutzer.anlegen("Maria")
        code = benutzer.einladen(b["id"])
        zugang = benutzer.einloesen(code, "Android")
        self.assertTrue(zugang)
        self.assertIsNone(benutzer.einloesen(code))            # nur einmal benutzbar
        p = benutzer.pruefe(zugang)
        self.assertEqual((p["name"], p["darf_bearbeiten"]), ("Maria", False))
        self.assertIsNone(benutzer.pruefe("falsch"))
        with open(benutzer.DATEI) as f:                        # nur Prüfsummen in der Datei
            inhalt = f.read()
        self.assertNotIn(zugang, inhalt)
        self.assertNotIn(code, inhalt)

    def test_einladung_laeuft_ab(self):
        b = benutzer.anlegen("Ion")
        code = benutzer.einladen(b["id"])
        daten = json.load(open(benutzer.DATEI))
        daten["benutzer"][0]["einladung"]["bis"] = int(time.time()) - 1
        json.dump(daten, open(benutzer.DATEI, "w"))
        self.assertIsNone(benutzer.einloesen(code))

    def test_rechte_abmelden_loeschen(self):
        b = benutzer.anlegen("Ana")
        z1 = benutzer.einloesen(benutzer.einladen(b["id"]))
        z2 = benutzer.einloesen(benutzer.einladen(b["id"]))
        benutzer.aendern(b["id"], darf_bearbeiten=True)
        self.assertTrue(benutzer.pruefe(z1)["darf_bearbeiten"])
        benutzer.abmelden(z1)                                  # eigenes Gerät abmelden
        self.assertIsNone(benutzer.pruefe(z1))
        self.assertIsNotNone(benutzer.pruefe(z2))
        benutzer.geraet_abmelden(b["id"])                      # Admin: alle Geräte
        self.assertIsNone(benutzer.pruefe(z2))
        z3 = benutzer.einloesen(benutzer.einladen(b["id"]))
        benutzer.loeschen(b["id"])
        self.assertIsNone(benutzer.pruefe(z3))
        self.assertEqual(benutzer.alle(), [])

    def test_name_pflicht_und_einmalig(self):
        with self.assertRaises(benutzer.BenutzerFehler):
            benutzer.anlegen("  ")
        benutzer.anlegen("Petru")
        with self.assertRaises(benutzer.BenutzerFehler):
            benutzer.anlegen("petru")


class QR(unittest.TestCase):
    def test_groesse_und_svg(self):
        self.assertEqual(len(qr.matrix("x")), 21)                                   # Version 1
        url = "http://192.168.1.20:8765/anmelden?t=" + "A" * 24
        self.assertEqual(len(qr.matrix(url)), 33)                                    # Version 4
        self.assertTrue(qr.svg(url).startswith("<svg"))
        m = qr.matrix(url)                                                           # Suchmuster oben links
        self.assertEqual([m[0][i] for i in range(8)], [True] * 7 + [False])
        with self.assertRaises(ValueError):
            qr.matrix("x" * 300)


class Wiederherstellen(unittest.TestCase):
    def setUp(self):
        pfade()

    def test_geloeschtes_glossar_kommt_zurueck(self):
        glossar.hinzufuegen({"ro": "Betel", "art": "name"})
        self.assertTrue(os.path.exists(os.path.join(sicherung.spiegel(), "aktuell", "glossary.json")))
        os.remove(glossar.DATEI)                                                     # „aus Versehen gelöscht“
        self.assertTrue(sicherung.wiederherstellen_falls_noetig(glossar.DATEI, ("glossar", "glossary")))
        self.assertIn("Betel", [e["ro"] for e in glossar.alle()])

    def test_kaputte_datei_wird_beiseitegelegt(self):
        glossar.hinzufuegen({"ro": "Maranata", "art": "name"})
        with open(glossar.DATEI, "w") as f:
            f.write("{kaputt")
        sicherung.wiederherstellen_falls_noetig(glossar.DATEI, ("glossar", "glossary"))
        self.assertIn("Maranata", [e["ro"] for e in glossar.alle()])
        self.assertTrue([d for d in os.listdir(TMP) if ".kaputt-" in d])

    def test_intakte_datei_bleibt(self):
        glossar.alle()
        self.assertIsNone(sicherung.wiederherstellen_falls_noetig(glossar.DATEI, ("glossar",)))


if __name__ == "__main__":
    unittest.main()
