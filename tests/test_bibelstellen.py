"""Tests für den Bibelstellen-Parser.  Aufruf:  python3 -m unittest discover tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend.bibel import StellenFehler, nachschlagen, zerlege  # noqa: E402

JOH, PS, KOR1, JOEL, MAL = 42, 18, 45, 28, 38


class Zerlegen(unittest.TestCase):
    def pruefe(self, text, buch, kap, von=None, bis=None):
        st = zerlege(text)
        self.assertEqual((st["buch"], st["kap"], st["von"], st["bis"]), (buch, kap, von, bis), text)

    def test_beispiele_aus_der_vorgabe(self):
        self.pruefe("Joh 3,16", JOH, 3, 16, 16)
        self.pruefe("Johannes 3:16-18", JOH, 3, 16, 18)
        self.pruefe("Ioan 3:16", JOH, 3, 16, 16)
        self.pruefe("Ps 23", PS, 23)
        self.pruefe("1 Kor 13", KOR1, 13)
        self.pruefe("1 Corinteni 13", KOR1, 13)

    def test_schreibweisen(self):
        self.pruefe("1. Korinther 13,4-7", KOR1, 13, 4, 7)
        self.pruefe("1Kor13", KOR1, 13)
        self.pruefe("I Corinteni 13:1", KOR1, 13, 1, 1)
        self.pruefe("  joh   3 , 16 – 18 ", JOH, 3, 16, 18)
        self.pruefe("JOH 3.16", JOH, 3, 16, 16)
        self.pruefe("Joh 3 16", JOH, 3, 16, 16)
        self.pruefe("Psalmul 23", PS, 23)
        self.pruefe("Matthäus 5,3", 39, 5, 3, 3)
        self.pruefe("Matthaus 5,3", 39, 5, 3, 3)
        self.pruefe("Römer 8,28", 44, 8, 28, 28)
        self.pruefe("Faptele Apostolilor 2:38", 43, 2, 38, 38)
        self.pruefe("Cântarea Cântărilor 2", 21, 2)
        self.pruefe("Tefania 3:17", 35, 3, 17, 17)
        self.pruefe("Ţefania 3:17", 35, 3, 17, 17)
        self.pruefe("Țefania 3:17", 35, 3, 17, 17)
        self.pruefe("Judecători 6", 6, 6)
        self.pruefe("Offb 21,4", 65, 21, 4, 4)
        self.pruefe("Apocalipsa 21:4", 65, 21, 4, 4)
        self.pruefe("1 Mose 1", 0, 1)
        self.pruefe("Geneza 1:1", 0, 1, 1, 1)
        self.pruefe("2 Împăraţi 5", 11, 5)
        self.pruefe("1 Ioan 1:9", 61, 1, 9, 9)
        self.pruefe("Philemon", 56, 1)
        self.pruefe("Apostelgesch 2", 43, 2)   # eindeutiger Anfang
        self.pruefe("Joh 3,18-16", JOH, 3, 16, 18)

    def test_ohne_nummer_und_tippfehler(self):
        # „cor“ / „Kor“ / „corinteni“: erst 1. Korinther, die anderen als Vorschlag
        for text in ["cor 13", "Kor 13", "corinteni 13", "corintenii 13", "Korinter 13"]:
            st = zerlege(text)
            self.assertEqual((st["buch"], st["kap"], st["alternativen"]), (45, 13, [46]), text)
        self.assertEqual(zerlege("efesenii 2")["buch"], 48)
        self.assertEqual(zerlege("Philiper 4")["buch"], 49)
        self.assertEqual(zerlege("Mose 20")["buch"], 0)
        self.assertEqual(nachschlagen("cor 13")["alternativen"], ["2 Corinteni 13"])
        self.assertEqual(nachschlagen("Korinther 13")["alternativen"], ["2. Korinther 13"])
        self.assertEqual(nachschlagen("Ioan 3")["alternativen"], [])        # genauer Name: kein Vorschlag

    def test_fehler(self):
        for text in ["", "Hallo Welt", "Jo 3", "Co 13", "Xyz 1,1", "3,16"]:
            with self.assertRaises(StellenFehler, msg=text):
                zerlege(text)
        with self.assertRaises(StellenFehler):
            nachschlagen("Joh 30")


class Nachschlagen(unittest.TestCase):
    def test_johannes(self):
        e = nachschlagen("Joh 3,16")
        self.assertEqual((e["kapitel"], e["von"], e["bis"]), (3, 16, 16))
        z = e["zeilen"][15]
        self.assertTrue(z["de"].startswith("Also hat Gott die Welt geliebt"))
        self.assertTrue(z["ro"].startswith("Fiindcă atât de mult"))

    def test_psalm_ueberschrift_wird_zusammengelegt(self):
        e = nachschlagen("Psalmul 51:1")
        z = e["zeilen"][0]
        self.assertEqual(z["de_nr"], "1–3")
        self.assertIn("Gott, sei mir gnädig", z["de"])
        self.assertIn("Ai milă de mine", z["ro"])

    def test_psalm_deutsche_zaehlung(self):
        e = nachschlagen("Psalm 51,3")      # Psalm ist auch rumänisch -> RO-Zählung
        self.assertEqual(e["von"], 3)
        e = nachschlagen("Psalmen 51,3")    # nur deutsch -> DE-Zählung
        self.assertEqual(e["von"], 1)

    def test_joel_und_maleachi(self):
        e = nachschlagen("Joel 3,1")        # Luther Joel 3,1 = Cornilescu Ioel 2:28
        self.assertEqual((e["kapitel"], e["von"]), (2, 28))
        self.assertEqual(e["zeilen"][27]["de_nr"], "3,1")
        e = nachschlagen("Maleahi 4:2")
        self.assertEqual(e["zeilen"][1]["de_nr"], "3,20")
        e = nachschlagen("Mal 3,20")        # nur in deutscher Zählung gültig
        self.assertEqual((e["kapitel"], e["von"]), (4, 2))

    def test_zusaetzliche_deutsche_verse(self):
        e = nachschlagen("1 Mose 32")
        self.assertIsNone(e["zeilen"][-1]["ro_nr"])
        self.assertTrue(e["hinweis"])

    def test_vers_zu_gross(self):
        e = nachschlagen("Joh 3,99")
        self.assertIsNone(e["von"])
        self.assertIn("gibt es", e["hinweis"])

    def test_direkt_per_index(self):
        e = nachschlagen(buch=JOH, kap=1)
        self.assertEqual(e["titel_ro"], "Ioan 1")
        self.assertEqual(e["titel_de"], "Johannes 1")


if __name__ == "__main__":
    unittest.main()
