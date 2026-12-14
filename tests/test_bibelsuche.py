"""Bibelverse über den Wortlaut finden (ungenau, beide Sprachen) und Zitate im Text erkennen."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import bibelsuche  # noqa: E402


def erste(text):
    r = bibelsuche.suche(text, 1)
    return r[0]["stelle_ro"] if r else None


class Suche(unittest.TestCase):
    def test_rumaenisch_ohne_diakritika(self):
        self.assertEqual(erste("atat de mult a iubit dumnezeu lumea"), "Ioan 3:16")

    def test_deutsch(self):
        self.assertEqual(erste("denn also hat gott die welt geliebt"), "Ioan 3:16")

    def test_andere_wortformen_und_tippfehler(self):
        self.assertEqual(erste("dragostea e rabdatoare si plina de bunatate"), "1 Corinteni 13:4")
        self.assertEqual(erste("eu sunt calea adevarull si viata"), "Ioan 14:6")
        self.assertEqual(erste("der herr ist mein hirte"), "Psalmi 23:1")

    def test_deutscher_treffer_hat_rumaenische_zaehlung(self):
        # Luther zählt Psalm-Überschriften mit: Ps 23,1 (DE) == Psalmi 23:1 (RO)
        r = bibelsuche.suche("mir wird nichts mangeln", 1)[0]
        self.assertEqual((r["kapitel"], r["vers"]), (23, 1))
        self.assertTrue(r["de"].startswith("Der HERR ist mein Hirte") or "mangeln" in r["de"])

    def test_leer(self):
        self.assertEqual(bibelsuche.suche("   "), [])


class Zitate(unittest.TestCase):
    def test_zitat_in_predigtnotiz(self):
        text = ("Bine ați venit la serviciul de azi. Fratele Ionel ne va citi.\n"
                "Căci atât de mult a iubit Dumnezeu lumea, că a dat pe singurul Lui Fiu.\n"
                "După aceea avem cina.")
        z = bibelsuche.erkenne_zitate(text)
        self.assertEqual([x["stelle_ro"] for x in z], ["Ioan 3:16"])

    def test_kurzer_satz_davor_stoert_nicht(self):
        text = "Azi avem Cina Domnului. Căci atât de mult a iubit Dumnezeu lumea, că a dat pe singurul Lui Fiu."
        self.assertEqual([x["stelle_ro"] for x in bibelsuche.erkenne_zitate(text)], ["Ioan 3:16"])

    def test_liedzeilen_mit_umbruch(self):
        text = "Domnul este Păstorul meu\nnu voi duce lipsă de nimic"
        self.assertEqual([x["stelle_ro"] for x in bibelsuche.erkenne_zitate(text)], ["Psalmi 23:1"])

    def test_kein_falscher_alarm(self):
        text = "Nächsten Sonntag treffen wir uns um zehn Uhr. Bitte Kuchen für das Gemeindefest mitbringen."
        self.assertEqual(bibelsuche.erkenne_zitate(text), [])


if __name__ == "__main__":
    unittest.main()
