"""Glossar-Import: Text, CSV mit/ohne Kopfzeile, vertauschte Spalten, Namen, Status, Excel/Word (selbst gebaut)."""
import base64
import io
import os
import sys
import tempfile
import unittest
import zipfile

TMP = tempfile.mkdtemp()
os.environ["GU_CONFIG_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend import einstellungen, glossar, glossar_import  # noqa: E402


def pfade():
    os.environ["GU_CONFIG_DIR"] = TMP
    einstellungen.ORDNER = TMP
    glossar.DATEI = os.path.join(TMP, "glossary.json")
    glossar.SICHERUNG = os.path.join(TMP, "glossary.sicherung.json")


def kurz(r):
    return [(e["ro"], e["de"], e["art"], e["status"]) for e in r["eintraege"]]


class Import(unittest.TestCase):
    def setUp(self):
        pfade()

    def test_text_mit_trennern_und_namen(self):
        r = glossar_import.vorschau(text="• Dumnezeu = Gott\n2. candelabrul → der Leuchter\nAndrei Popescu\nkaputt =\n"
                                         "candelabrul -> der Leuchter")
        self.assertEqual(kurz(r), [("Dumnezeu", "Gott", "", "vorhanden"), ("candelabrul", "der Leuchter", "", "neu"),
                                   ("Andrei Popescu", "Andrei Popescu", "name", "neu"), ("kaputt", "", "", "fehlerhaft"),
                                   ("candelabrul", "der Leuchter", "", "doppelt")])

    def test_csv_mit_kopfzeile(self):
        r = glossar_import.vorschau("g.csv", text="Deutsch;Română;Notiz;Typ\nGott;Dumnezeu;;\nBetel;Betel;Gemeinde;Name\n")
        self.assertEqual(kurz(r), [("Dumnezeu", "Gott", "", "vorhanden"), ("Betel", "Betel", "name", "neu")])
        self.assertEqual(r["eintraege"][1]["notiz"], "Gemeinde")

    def test_ohne_kopfzeile_deutsch_zuerst_wird_getauscht(self):
        r = glossar_import.vorschau("g.tsv", text="die Gnade\tharul\nder Glaube\tcredința\nder Herr ist gut\tDomnul este bun\n")
        self.assertEqual([(e["ro"], e["de"]) for e in r["eintraege"]][0], ("harul", "die Gnade"))

    def test_excel_und_word(self):
        xlsx = io.BytesIO()
        with zipfile.ZipFile(xlsx, "w") as z:
            z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                       '<si><t>Romana</t></si><si><t>Deutsch</t></si><si><t>pocăință</t></si><si><t>die Buße</t></si></sst>')
            z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                       '<sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                       '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>3</v></c></row></sheetData></worksheet>')
        r = glossar_import.vorschau("g.xlsx", base64_inhalt=base64.b64encode(xlsx.getvalue()).decode())
        self.assertEqual((r["format"], kurz(r)), ("Excel", [("pocăință", "die Buße", "", "neu")]))
        docx = io.BytesIO()
        with zipfile.ZipFile(docx, "w") as z:
            z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                       '<w:body><w:p><w:r><w:t>har = Gnade</w:t></w:r></w:p><w:p><w:r><w:t>Maranata</w:t></w:r></w:p>'
                       '</w:body></w:document>')
        r = glossar_import.vorschau("g.docx", base64_inhalt=base64.b64encode(docx.getvalue()).decode())
        self.assertEqual(kurz(r), [("har", "Gnade", "", "neu"), ("Maranata", "Maranata", "name", "neu")])

    def test_unbekanntes_und_kaputtes(self):
        with self.assertRaises(glossar_import.ImportFehler):
            glossar_import.vorschau("x.zip", base64_inhalt=base64.b64encode(b"PK\x03\x04kaputt").decode())
        with self.assertRaises(glossar_import.ImportFehler):
            glossar_import.vorschau("x.json", text="{kaputt")


if __name__ == "__main__":
    unittest.main()
