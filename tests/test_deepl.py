"""DeepL ohne echtes Netz: Free/Pro-Adresse, Schlüssel, Kontingent, kein Internet, eigenes Limit, Glossar/Namen."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ["GU_CONFIG_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import deepl, einstellungen, glossar  # noqa: E402

einstellungen.DATEI = os.path.join(TMP, "config.json")
glossar.DATEI = os.path.join(TMP, "glossary.json")
glossar.SICHERUNG = os.path.join(TMP, "glossary.sicherung.json")
deepl.VERBRAUCH = os.path.join(TMP, "verbrauch.json")


def http_fehler(status):
    return urllib.error.HTTPError("https://api-free.deepl.com/v2/translate", status, "x", {}, io.BytesIO(b"{}"))


class Antwort(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def antwort(text, sprache):
    return Antwort(json.dumps({"translations": [{"detected_source_language": sprache, "text": text}]}).encode())


class DeepL(unittest.TestCase):
    def setUp(self):
        einstellungen.setze(deepl_key="geheim:fx", deepl_limit=None)
        for p in (deepl.VERBRAUCH, glossar.DATEI):
            if os.path.exists(p):
                os.remove(p)

    def fehler_bei(self, nebenwirkung):
        with mock.patch("urllib.request.urlopen", side_effect=nebenwirkung):
            with self.assertRaises(deepl.UebersetzungsFehler) as ctx:
                deepl.uebersetze("Dumnezeu este bun", "DE")
        return ctx.exception

    def test_kein_schluessel(self):
        einstellungen.setze(deepl_key="")
        self.assertIn("kein DeepL-Schlüssel", self.fehler_bei(AssertionError("darf nicht aufrufen")).meldung)

    def test_free_und_pro_adresse(self):
        self.assertEqual(deepl.adresse("abc:fx"), deepl.FREE)
        self.assertEqual(deepl.adresse("abc"), deepl.PRO)
        einstellungen.setze(deepl_key="bezahlt")
        with mock.patch("urllib.request.urlopen", side_effect=[antwort("Gott ist gut", "RO")]) as m:
            deepl.uebersetze("Dumnezeu este bun", "DE")
        self.assertTrue(m.call_args[0][0].full_url.startswith("https://api.deepl.com/v2/translate"))
        self.assertEqual(deepl.verbrauch()["tarif"], "Pro")

    def test_ungueltiger_schluessel(self):
        self.assertIn("ungültig", self.fehler_bei(http_fehler(403)).meldung)

    def test_kontingent_bei_deepl(self):
        self.assertIn("aufgebraucht", self.fehler_bei(http_fehler(456)).meldung)

    def test_kein_internet(self):
        e = self.fehler_bei(urllib.error.URLError("Name or service not known"))
        self.assertIn("Internet", e.meldung)
        self.assertEqual(e.status, 503)

    def test_anfrage_und_verbrauch(self):
        with mock.patch("urllib.request.urlopen", side_effect=[antwort("<x>Gott</x> ist gut &amp; treu", "RO")]) as m:
            r = deepl.uebersetze("Dumnezeu este bun & credincios", "DE")
        self.assertEqual((r["text"], r["erkannt"], r["ziel"]), ("Gott ist gut & treu", "RO", "DE"))
        anfrage = m.call_args[0][0]
        self.assertEqual(anfrage.get_header("Authorization"), "DeepL-Auth-Key geheim:fx")
        daten = json.loads(anfrage.data)
        self.assertEqual(daten["text"], ["<x>Gott</x> este bun &amp; credincios"])
        self.assertEqual((daten["target_lang"], daten["tag_handling"], daten["ignore_tags"]), ("DE", "xml", ["x"]))
        self.assertEqual(deepl.verbrauch()["zeichen"], len(daten["text"][0]))

    def test_richtung_dreht_sich_um(self):
        with mock.patch("urllib.request.urlopen",
                        side_effect=[antwort("Gott ist gut", "DE"), antwort("Dumnezeu este bun", "DE")]) as m:
            r = deepl.uebersetze("Gott ist gut", "DE")
        self.assertEqual(r["ziel"], "RO")
        self.assertEqual(m.call_count, 2)

    def test_eigenes_limit_schuetzt_vor_kosten(self):
        einstellungen.speichere_json(deepl.VERBRAUCH, {"dienst": "deepl", "monat": deepl._monat(),
                                                       "zeichen": deepl.STANDARD_LIMIT - 5})
        self.assertIn("Monatslimit", self.fehler_bei(AssertionError("darf nicht aufrufen")).meldung)

    def test_limit_einstellbar(self):
        einstellungen.setze(deepl_limit=2_000_000)
        self.assertEqual(deepl.verbrauch()["limit"], 2_000_000)

    def test_neuer_monat_beginnt_bei_null(self):
        einstellungen.speichere_json(deepl.VERBRAUCH, {"dienst": "deepl", "monat": "2000-01", "zeichen": 10**9})
        self.assertEqual(deepl.verbrauch()["zeichen"], 0)

    def test_namen_und_feste_begriffe(self):
        glossar.hinzufuegen({"ro": "cina Domnului nostru", "de": "das Abendmahl, das Herrenmahl"})
        glossar.hinzufuegen({"ro": "Betel", "art": "name"})
        text, feste = deepl.markiere("Azi avem cina domnului nostru la Betel.", "ro")
        # Längster Begriff gewinnt, erste Variante zählt, Artikel fällt weg; Namen bleiben wie sie sind
        self.assertEqual(text, "Azi avem <x>Abendmahl</x> la <x>Betel</x>.")
        self.assertEqual([f["quelle"] for f in feste], ["cina domnului nostru", "Betel"])

    def test_nur_ganze_woerter_und_ohne_diakritika(self):
        glossar.hinzufuegen({"ro": "har", "de": "Gnade"})
        text, feste = deepl.markiere("Harul și hărnicia. Prin HAR!", "ro")
        self.assertEqual(text, "Harul și hărnicia. Prin <x>Gnade</x>!")
        self.assertEqual(len(feste), 1)

    def test_pruefe_zugang(self):
        with mock.patch("urllib.request.urlopen", side_effect=[Antwort(b'{"character_count": 1}')]) as m:
            self.assertIsNone(deepl.pruefe_zugang("k:fx"))
        self.assertTrue(m.call_args[0][0].full_url.endswith("/v2/usage"))
        with mock.patch("urllib.request.urlopen", side_effect=http_fehler(403)):
            self.assertIn("ungültig", deepl.pruefe_zugang("k:fx"))


class AdminPin(unittest.TestCase):
    def test_pin(self):
        self.assertFalse(einstellungen.pruefe_pin("1234"))
        einstellungen.setze_pin("1234")
        self.assertTrue(einstellungen.pin_gesetzt())
        self.assertTrue(einstellungen.pruefe_pin("1234"))
        self.assertFalse(einstellungen.pruefe_pin("1235"))
        with open(einstellungen.DATEI) as f:
            self.assertNotIn("1234", f.read())


if __name__ == "__main__":
    unittest.main()
