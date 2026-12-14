"""Lieder: Resurse-Creștine-Seiten auslesen (ohne Netz) und eigene Lieder speichern/suchen."""
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ["GU_CONFIG_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import lieder  # noqa: E402

lieder.DATEI = os.path.join(TMP, "lieder.json")

TREFFER = """
<div class="listingTitle">
    <a href="https://www.resursecrestine.ro/cantece/209216/cat-de-mare-esti-tu-doamne" class="listingTitleLink">Cât de mare ești Tu Doamne</a>        </div>
<div class="listingAutor clearfix"><div class="left">
  <a href="https://www.resursecrestine.ro/cantece/index-autori/autor-necunoscut" class="brownLink">
    Autor necunoscut   </a></div></div>
<div class="listingTitle">
    <a href="https://www.resursecrestine.ro/cantece/4509/doamne-cat-de-mare-esti" class="listingTitleLink">Doamne, cât de mare e&#x219;ti</a></div>
<div class="listingAutor clearfix"><div class="left">
  <a href="https://www.resursecrestine.ro/cantece/index-autori/utu-suteu" class="brownLink">Utu Şuteu</a></div></div>
"""

DRUCK = """<html><body><div id="printContent">
        <div id="title">
            Cât de mare ești Tu Doamne        </div>
        <div id="details">
            Autor: Autor necunoscut<br/>
            Album: fara album<br/>
        </div>
        1. Cât de mare ești Tu Doamne<br />
Cât de mic și ne-nsemnat sunt eu<br /><br />
R: Toate Te slăvesc în veci Stăpâne<br />
Toate merg așa cum voiești         <div class="web">Preluat de la adresa: ...</div></div></body></html>"""


def seite(inhalt):
    return mock.patch.object(lieder, "_hole", return_value=inhalt)


class Online(unittest.TestCase):
    def test_suche_liest_alle_treffer(self):
        with seite(TREFFER):
            t = lieder.suche_online("cat de mare")
        self.assertEqual([x["rc_id"] for x in t], ["209216", "4509"])
        self.assertEqual(t[1], {"qid": "4509", "rc_id": "4509", "quelle": "rc",
                                "titel": "Doamne, cât de mare ești", "autor": "Utu Şuteu"})

    def test_suche_zu_kurz(self):
        with self.assertRaises(lieder.LiederFehler):
            lieder.suche_online("a")

    def test_suche_adresse(self):
        with mock.patch.object(lieder, "_hole", return_value=TREFFER) as h:
            lieder.suche_online("ă b", "continut")
        h.assert_called_once_with("/cauta/%C4%83+b/2/continut")

    def test_seite_veraendert(self):
        with seite("<html>ganz anders</html>"):
            with self.assertRaises(lieder.LiederFehler) as ctx:
                lieder.suche_online("cat de mare")
        self.assertIn("anders", ctx.exception.meldung)

    def test_lied_lesen(self):
        with seite(DRUCK):
            l = lieder.hole_online("209216")
        self.assertEqual(l["titel"], "Cât de mare ești Tu Doamne")
        self.assertEqual(l["autor"], "Autor necunoscut")
        self.assertEqual(l["ro"], "1. Cât de mare ești Tu Doamne\nCât de mic și ne-nsemnat sunt eu\n\n"
                                  "R: Toate Te slăvesc în veci Stăpâne\nToate merg așa cum voiești")

    def test_ungueltige_nummer(self):
        with self.assertRaises(lieder.LiederFehler):
            lieder.hole_online("../etc")

    def test_kein_internet(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("x")):
            with self.assertRaises(lieder.LiederFehler) as ctx:
                lieder.hole_online("1")
        self.assertEqual(ctx.exception.status, 503)


VC_SITEMAP = """<url><loc>https://www.versuricrestine.ro/muzica-crestina/2272/cat-de-mare-esti-doamne-sergiu-si-ligia-nichescu.html</loc></url>
""" + "".join(f"<url><loc>https://www.versuricrestine.ro/muzica-crestina/{i}/lied-{i}.html</loc></url>" for i in range(200)) + """
<url><loc>https://www.versuricrestine.ro/muzica-crestina/13475/doamne-cat-de-mare-esti.html</loc></url>"""

VC_LIED = """<h1 class="song-title">Doamne Cat De Mare Esti</h1> ...
<div id="lyricsContainer" class="versuri" style="padding: 20px">
    1.Munţi înalţi, semeţi,<br />
Cu brazi plini de nămeți<br />
<br />
R: /:Doamne, cât de mare eşti!:/<br />
</div>"""

MEL_LIED = """<meta property="og:title" content="De păcat ce m-ar spăla?">
<script type="application/ld+json">{"composer": {"@type": "Person", "name": "Robert Lowry (1876)"}}</script>
<div class='lyrics-container column-view'>
<div class="verse" data-section-key="verse-1"><div class="chord">G</div>De păcat ce <div class="chord">Em</div>m-ar spăla?<br>Doar Isus!</div><div class="chorus" data-section-key="chorus-1"><div class="chord">G</div>O, fluviu minunat<br>Ce spală de păcat;</div><div class="verse" data-section-key="verse-2">Cine mă va curăți?</div>
</div>"""


class WeitereQuellen(unittest.TestCase):
    def setUp(self):
        lieder.VC_INDEX = os.path.join(TMP, "vc-index.json")
        lieder._vc_index = None
        if os.path.exists(lieder.VC_INDEX):
            os.remove(lieder.VC_INDEX)

    def test_versuri_titelsuche_ueber_verzeichnis(self):
        with mock.patch.object(lieder, "_hole", return_value=VC_SITEMAP) as h:
            t = lieder.suche_online("cât de mare", "titlu", "vc")
            lieder.suche_online("doamne", "titlu", "vc")
        h.assert_called_once_with("/sitemap.php", "vc")          # danach aus dem Zwischenspeicher
        self.assertEqual([x["qid"] for x in t], ["vc-13475-doamne-cat-de-mare-esti",
                                                 "vc-2272-cat-de-mare-esti-doamne-sergiu-si-ligia-nichescu"][::-1])

    def test_versuri_lied(self):
        with mock.patch.object(lieder, "_hole", return_value=VC_LIED) as h:
            l = lieder.hole_online("vc-13475-doamne-cat-de-mare-esti")
        h.assert_called_once_with("/muzica-crestina/13475/doamne-cat-de-mare-esti.html", "vc")
        self.assertEqual(l["quelle_id"], "vc-13475-doamne-cat-de-mare-esti")
        self.assertEqual(l["ro"], "1.Munţi înalţi, semeţi,\nCu brazi plini de nămeți\n\nR: /:Doamne, cât de mare eşti!:/")

    def test_melodia_lied_ohne_akkorde(self):
        with mock.patch.object(lieder, "_hole", return_value=MEL_LIED):
            l = lieder.hole_online(lieder.id_aus_link("https://melodia.ro/cantari/De-pacat-ce-m-ar-spala"))
        self.assertEqual((l["titel"], l["autor"]), ("De păcat ce m-ar spăla?", "Robert Lowry (1876)"))
        self.assertEqual(l["ro"], "De păcat ce m-ar spăla?\nDoar Isus!\n\nR: O, fluviu minunat\nCe spală de păcat;"
                                  "\n\nCine mă va curăți?")

    def test_links(self):
        self.assertEqual(lieder.id_aus_link("https://www.resursecrestine.ro/cantece/209216/cat-de-mare"), "209216")
        self.assertEqual(lieder.id_aus_link("https://www.versuricrestine.ro/muzica-crestina/1/ce-mare-esti.html"),
                         "vc-1-ce-mare-esti")
        self.assertIsNone(lieder.id_aus_link("https://example.com/cantari/x"))
        with self.assertRaises(lieder.LiederFehler):
            lieder.hole_online("mel-../../etc")

    def test_gleiches_lied_nicht_doppelt(self):
        if os.path.exists(lieder.DATEI):
            os.remove(lieder.DATEI)
        a = lieder.speichern({"ro": "x", "quelle_id": "vc-1-ce-mare-esti", "url": "https://www.versuricrestine.ro/a"})
        b = lieder.speichern({"ro": "y", "quelle_id": "vc-1-ce-mare-esti"})
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(len(lieder.alle()), 1)


class Eigene(unittest.TestCase):
    def setUp(self):
        if os.path.exists(lieder.DATEI):
            os.remove(lieder.DATEI)

    def test_speichern_suchen_loeschen(self):
        l = lieder.speichern({"titel": "Cât de mare ești", "ro": "Cât de mare ești Tu, Doamne", "de": "Wie groß bist Du"})
        self.assertEqual(len(lieder.alle()), 1)
        self.assertEqual(lieder.suche_lokal("cat de mare")[0]["id"], l["id"])     # ohne Diakritika
        self.assertEqual(lieder.suche_lokal("wie gross")[0]["id"], l["id"])        # auch im Deutschen
        self.assertEqual(lieder.suche_lokal("halleluja"), [])
        lieder.loeschen(l["id"])
        self.assertEqual(lieder.alle(), [])
        self.assertEqual(lieder.suche_lokal(""), [])
        # … aber nur im Papierkorb, nicht weg
        self.assertEqual([x["id"] for x in lieder.alle(papierkorb=True)], [l["id"]])
        lieder.wiederherstellen(l["id"])
        self.assertEqual([x["id"] for x in lieder.alle()], [l["id"]])
        self.assertEqual(lieder.alle(papierkorb=True), [])

    def test_status_entwurf_und_geprueft(self):
        l = lieder.speichern({"titel": "A", "ro": "x", "de": "y"})
        self.assertEqual(l["status"], "entwurf")
        l = lieder.speichern({"id": l["id"], "titel": "A", "ro": "x", "de": "y", "status": "geprueft"})
        self.assertEqual(lieder.alle()[0]["status"], "geprueft")

    def test_wieder_gespeichert_holt_aus_papierkorb(self):
        l = lieder.speichern({"titel": "A", "ro": "x", "rc_id": "77"})
        lieder.loeschen(l["id"])
        lieder.speichern({"titel": "A", "ro": "x", "rc_id": "77"})
        self.assertEqual(len(lieder.alle()), 1)

    def test_export_import(self):
        lieder.speichern({"titel": "A", "ro": "x", "de": "y", "status": "geprueft"})
        daten = lieder.exportieren()
        os.remove(lieder.DATEI)
        self.assertEqual(lieder.importieren(daten), 1)
        self.assertEqual(lieder.importieren(daten), 0)   # nicht doppelt
        self.assertEqual(lieder.alle()[0]["status"], "geprueft")

    def test_tagessicherung(self):
        from backend import sicherung
        lieder.speichern({"titel": "A", "ro": "x"})
        lieder.speichern({"titel": "B", "ro": "y"})      # zweites Schreiben → Stand davor wird gesichert
        dateien = [d["datei"] for d in sicherung.liste()]
        self.assertTrue(any(d.startswith("lieder-") for d in dateien), dateien)

    def test_aendern_mit_id(self):
        l = lieder.speichern({"titel": "A", "ro": "x"})
        lieder.speichern({"id": l["id"], "titel": "B", "ro": "x", "de": "y"})
        self.assertEqual([(x["titel"], x["de"]) for x in lieder.alle()], [("B", "y")])

    def test_gleiches_online_lied_nicht_doppelt(self):
        lieder.speichern({"titel": "A", "ro": "x", "rc_id": "209216"})
        lieder.speichern({"titel": "A", "ro": "x", "de": "korrigiert", "rc_id": "209216"})
        self.assertEqual(len(lieder.alle()), 1)
        self.assertEqual(lieder.alle()[0]["de"], "korrigiert")

    def test_titel_aus_erster_zeile(self):
        self.assertEqual(lieder.speichern({"ro": "1. Isus e Domnul\nx"})["titel"], "Isus e Domnul")

    def test_ohne_text_geht_nicht(self):
        with self.assertRaises(lieder.LiederFehler):
            lieder.speichern({"titel": "leer", "ro": "  "})


if __name__ == "__main__":
    unittest.main()
