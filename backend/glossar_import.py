"""Glossar einspielen aus vielen Formaten – mit Vorschau, bevor etwas übernommen wird.

Unterstützt (alles ohne Zusatzpakete):
  • Excel (.xlsx), LibreOffice/OpenOffice (.ods)  – erste Tabelle
  • CSV / TSV (Trennzeichen , ; Tab | werden erkannt)
  • Word (.docx) – Tabellen und Zeilen wie „Dumnezeu = Gott“
  • Text (.txt) oder eingefügter Text – eine Zeile pro Begriff: „rumänisch = deutsch“
    (auch → -> – - ; | Tab als Trenner). Eine Zeile mit nur einem Wort = ein Name (wird nicht übersetzt).
  • Sicherungsdateien des Programms (.json) und einfache JSON-Listen [{"ro": …, "de": …}]

Spalten: Mit Kopfzeile werden sie erkannt (Rumänisch/Română/RO, Deutsch/Germană/DE, Notiz, Bibelstelle,
Art/Typ). Ohne Kopfzeile: 1. Spalte Rumänisch, 2. Deutsch, 3. Notiz – sind die ersten beiden offensichtlich
vertauscht (deutsch zuerst), werden sie getauscht.
"""
import base64
import csv
import io
import json
import re
import zipfile
from xml.etree import ElementTree

from . import glossar, uebersetzen
from .buecher import normalisiere

MAX_ZEILEN = 5000
MAX_BYTES = 10 * 1024 * 1024

KOPF = {
    "ro": {"ro", "rumanisch", "rumaenisch", "romana", "romaneste", "romanian", "rumanien", "rum"},
    "de": {"de", "deutsch", "germana", "germaneste", "german", "dt"},
    "notiz": {"notiz", "notizen", "bemerkung", "anmerkung", "kommentar", "nota", "note", "notes", "comment", "info"},
    "bibelstelle": {"bibelstelle", "stelle", "vers", "verse", "referinta", "verset", "bibel"},
    "art": {"art", "typ", "type", "tip", "name"},
}
NAME_WERTE = {"name", "nume", "person", "persoana", "ja", "da", "x", "yes", "1", "👤", "n"}
TRENNER = ["\t", " = ", "=", " → ", "→", " -> ", "->", " => ", " – ", " — ", " - ", ";", " | ", "|"]


class ImportFehler(ValueError):
    pass


# ------------------------------------------------------------ Tabellen aus Dateien lesen

def _text_dekodieren(roh):
    for kodierung in ("utf-8-sig", "cp1250", "latin-1"):   # cp1250: ältere rumänische Windows-Dateien
        try:
            return roh.decode(kodierung)
        except UnicodeDecodeError:
            continue
    return roh.decode("utf-8", errors="replace")


def _xml(zip_datei, name):
    try:
        return ElementTree.fromstring(zip_datei.read(name))
    except KeyError:
        return None


def _xlsx(roh):
    z = zipfile.ZipFile(io.BytesIO(roh))
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    geteilt = []
    sst = _xml(z, "xl/sharedStrings.xml")
    if sst is not None:
        for si in sst.findall("m:si", ns):
            geteilt.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))
    blatt = next((n for n in sorted(z.namelist()) if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), None)
    if not blatt:
        raise ImportFehler("In dieser Excel-Datei ist keine Tabelle.")
    zeilen = []
    for row in ElementTree.fromstring(z.read(blatt)).iter(f"{{{ns['m']}}}row"):
        zellen = {}
        for c in row.findall("m:c", ns):
            spalte = re.match(r"[A-Z]+", c.get("r", "A"))
            nr = 0
            for b in spalte.group():
                nr = nr * 26 + ord(b) - 64
            v = c.find("m:v", ns)
            if c.get("t") == "s" and v is not None:
                wert = geteilt[int(v.text)]
            elif c.get("t") == "inlineStr":
                wert = "".join(t.text or "" for t in c.iter(f"{{{ns['m']}}}t"))
            else:
                wert = v.text if v is not None else ""
            zellen[nr - 1] = wert or ""
        if zellen:
            zeilen.append([zellen.get(i, "") for i in range(max(zellen) + 1)])
    return zeilen


def _ods(roh):
    z = zipfile.ZipFile(io.BytesIO(roh))
    wurzel = _xml(z, "content.xml")
    if wurzel is None:
        raise ImportFehler("Diese LibreOffice-Datei lässt sich nicht lesen.")
    T = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
    X = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
    tabelle = next(wurzel.iter(f"{{{T}}}table"), None)
    if tabelle is None:
        return []
    zeilen = []
    for row in tabelle.iter(f"{{{T}}}table-row"):
        zeile = []
        for c in row.findall(f"{{{T}}}table-cell"):
            text = "\n".join("".join(p.itertext()) for p in c.findall(f"{{{X}}}p"))
            wiederholt = min(int(c.get(f"{{{T}}}number-columns-repeated", "1")), 20)
            zeile += [text] * wiederholt
        while zeile and not zeile[-1].strip():
            zeile.pop()
        if zeile:
            zeilen.append(zeile)
    return zeilen


def _docx(roh):
    """Word: Tabellenzeilen als Spalten, übrige Absätze als Textzeilen."""
    z = zipfile.ZipFile(io.BytesIO(roh))
    wurzel = _xml(z, "word/document.xml")
    if wurzel is None:
        raise ImportFehler("Diese Word-Datei lässt sich nicht lesen.")
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    text = lambda e: "".join(t.text or "" for t in e.iter(f"{{{W}}}t"))  # noqa: E731
    zeilen, in_tabelle = [], set()
    for tbl in wurzel.iter(f"{{{W}}}tbl"):
        for tr in tbl.iter(f"{{{W}}}tr"):
            zeilen.append([text(tc) for tc in tr.findall(f"{{{W}}}tc")])
        in_tabelle.update(id(p) for p in tbl.iter(f"{{{W}}}p"))
    for p in wurzel.iter(f"{{{W}}}p"):
        if id(p) not in in_tabelle and text(p).strip():
            zeilen.append(_zeile_teilen(text(p)))
    return zeilen


def _zeile_teilen(zeile):
    """„Dumnezeu = Gott“ → ["Dumnezeu", "Gott"]; Aufzählungszeichen und Nummern vorne fallen weg."""
    zeile = re.sub(r"^\s*(?:[-•*·▪]|\d+[.)])\s+", "", zeile).strip()
    for t in TRENNER:
        if t in zeile:
            return [teil.strip() for teil in zeile.split(t)]
    return [zeile]


def _csv_oder_text(text):
    zeilen_roh = [z for z in text.splitlines() if z.strip()]
    if not zeilen_roh:
        return []
    probe = "\n".join(zeilen_roh[:30])
    try:
        dialekt = csv.Sniffer().sniff(probe, delimiters=",;\t|")
        # Nur echte Tabellen: das Trennzeichen kommt in fast allen Zeilen gleich oft vor
        anzahl = [z.count(dialekt.delimiter) for z in zeilen_roh[:30]]
        if dialekt.delimiter != "," or (min(anzahl) >= 1 and max(anzahl) == min(anzahl)):
            return [z for z in csv.reader(zeilen_roh, dialekt)]
    except csv.Error:
        pass
    return [_zeile_teilen(z) for z in zeilen_roh]


def _json(text):
    try:
        daten = json.loads(text)
    except ValueError:
        raise ImportFehler("Diese JSON-Datei ist beschädigt.") from None
    if isinstance(daten, dict):
        daten = daten.get("eintraege") or daten.get("glossar") or []
    if not isinstance(daten, list):
        raise ImportFehler("In dieser JSON-Datei ist kein Glossar.")
    aus = []
    for e in daten:
        if isinstance(e, dict):
            norm = {_spalte(k) or k: v for k, v in e.items()}
            aus.append({f: str(norm.get(f) or "") for f in ("ro", "de", "notiz", "bibelstelle", "art")})
    return aus


def _spalte(kopf):
    k = re.sub(r"[^a-z0-9👤]", "", normalisiere(str(kopf)))
    return next((feld for feld, namen in KOPF.items() if k in namen), None)


# ------------------------------------------------------------ Tabellen → Einträge

def _aus_zeilen(zeilen, zeilen_ohne_trenner=False):
    """zeilen_ohne_trenner: Text/Word – eine Zeile mit nur einem Wort ist dort ein Name."""
    zeilen = [[str(z).strip() for z in zeile] for zeile in zeilen if any(str(z).strip() for z in zeile)]
    if not zeilen:
        return []
    kopf = [_spalte(z) for z in zeilen[0]]
    if "ro" in kopf or "de" in kopf:
        zuordnung = {feld: kopf.index(feld) for feld in KOPF if feld in kopf}
        zeilen = zeilen[1:]
    else:
        zuordnung = {"ro": 0, "de": 1, "notiz": 2}
        # Deutsch zuerst? Dann tauschen.
        sp = lambda i: " ".join(z[i] for z in zeilen[:200] if len(z) > i)  # noqa: E731
        if uebersetzen.erkenne_sprache(sp(0)) == "de" and uebersetzen.erkenne_sprache(sp(1)) == "ro":
            zuordnung = {"ro": 1, "de": 0, "notiz": 2}
    aus = []
    for z in zeilen[:MAX_ZEILEN]:
        while not zeilen_ohne_trenner and len(z) > 1 and not z[-1]:   # leere Zellen am Tabellenende
            z = z[:-1]
        if len(z) == 1 and not zeilen_ohne_trenner:
            z = z + [""]                  # in Tabellen ist eine leere Deutsch-Spalte unvollständig, kein Name
        hole = lambda f: z[zuordnung[f]] if f in zuordnung and zuordnung[f] < len(z) else ""  # noqa: E731
        e = {f: hole(f) for f in ("ro", "de", "notiz", "bibelstelle", "art")}
        if len(z) == 1 and not e["de"]:   # Zeile ohne Trenner, nur ein Wert → ein Name
            e["ro"] = e["ro"] or next(x for x in z if x)
            e["art"] = "name"
        aus.append(e)
    return aus


def vorschau(dateiname="", text=None, base64_inhalt=None):
    """Liest eine Datei bzw. eingefügten Text → {"format", "eintraege": [{…, "status"}], "zaehler"}.
    Status: "neu", "vorhanden" (gibt es schon), "doppelt" (zweimal in der Datei), "fehlerhaft"."""
    name = (dateiname or "").lower()
    if base64_inhalt:
        try:
            roh = base64.b64decode(base64_inhalt, validate=True)
        except ValueError:
            raise ImportFehler("Die Datei kam nicht vollständig an.") from None
    else:
        roh = (text or "").encode("utf-8")
    if len(roh) > MAX_BYTES:
        raise ImportFehler("Die Datei ist zu groß (höchstens 10 MB).")
    try:
        if name.endswith(".xlsx") or (roh[:2] == b"PK" and b"xl/" in roh[:4000]):
            fmt, eintraege = "Excel", _aus_zeilen(_xlsx(roh))
        elif name.endswith(".ods"):
            fmt, eintraege = "LibreOffice", _aus_zeilen(_ods(roh))
        elif name.endswith(".docx") or (roh[:2] == b"PK" and b"word/" in roh[:4000]):
            fmt, eintraege = "Word", _aus_zeilen(_docx(roh), zeilen_ohne_trenner=True)
        elif roh[:2] == b"PK":
            raise ImportFehler("Dieses Format kenne ich nicht. Bitte als Excel, CSV oder Text speichern.")
        else:
            inhalt = _text_dekodieren(roh)
            if name.endswith(".json") or inhalt.lstrip()[:1] in ("{", "["):
                fmt, eintraege = "Sicherung (JSON)", _json(inhalt)
            else:
                fmt = "CSV/Tabelle" if name.endswith((".csv", ".tsv")) else "Text"
                tabelle = _csv_oder_text(inhalt)
                eintraege = _aus_zeilen(tabelle, zeilen_ohne_trenner=True)
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, IndexError):
        raise ImportFehler("Die Datei lässt sich nicht lesen (beschädigt oder falsches Format).") from None

    vorhanden = {(normalisiere(e["ro"]), normalisiere(e["de"])) for e in glossar.alle()}
    gesehen, zaehler = set(), {"neu": 0, "vorhanden": 0, "doppelt": 0, "fehlerhaft": 0}
    for e in eintraege:
        e["art"] = "name" if normalisiere(str(e.get("art") or "")).strip() in NAME_WERTE else ""
        if e["art"] == "name" and not e["de"]:
            e["de"] = e["ro"]
        try:
            glossar._bereinige(e)
            schl = (normalisiere(" ".join(e["ro"].split())), normalisiere(" ".join(e["de"].split())))
            e["status"] = "vorhanden" if schl in vorhanden else "doppelt" if schl in gesehen else "neu"
            gesehen.add(schl)
        except glossar.GlossarFehler as f:
            e["status"], e["grund"] = "fehlerhaft", str(f)
        zaehler[e["status"]] += 1
    return {"format": fmt, "eintraege": eintraege, "zaehler": zaehler}
