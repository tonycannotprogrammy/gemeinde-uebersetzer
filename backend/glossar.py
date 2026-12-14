"""Glossar speichern und ändern.

Die Datei liegt bei den Einstellungen (~/.config/gemeinde-uebersetzer/glossary.json),
damit ein Update sie nie überschreibt. Beim ersten Start wird das Start-Glossar kopiert.
Die Suche selbst passiert im Browser (sofort beim Tippen, ohne Umweg über den Server).
"""
import json
import os
import re
import shutil
import threading
import time
import uuid

from . import einstellungen, sicherung
from .buecher import normalisiere

DATEI = os.path.join(einstellungen.ORDNER, "glossary.json")
SICHERUNG = os.path.join(einstellungen.ORDNER, "glossary.sicherung.json")
START = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "glossar-start.json")
FELDER = ("ro", "de", "notiz", "bibelstelle")
MAX_LAENGE = {"ro": 300, "de": 300, "notiz": 1000, "bibelstelle": 100}

_sperre = threading.Lock()


class GlossarFehler(ValueError):
    pass


def _neue_id():
    return uuid.uuid4().hex[:10]


def _bereinige(roh):
    if not isinstance(roh, dict):
        raise GlossarFehler("Ungültiger Eintrag.")
    e = {}
    for feld in FELDER:
        wert = roh.get(feld) or ""
        if not isinstance(wert, str):
            wert = str(wert)
        wert = " ".join(wert.split()) if feld != "notiz" else wert.strip()
        if len(wert) > MAX_LAENGE[feld]:
            raise GlossarFehler(f"„{feld}“ ist zu lang.")
        if wert:
            e[feld] = wert
    if roh.get("art") == "name":
        # Name (Person, Gemeinde, Ort): wird nicht übersetzt. Deutsch leer = genau wie Rumänisch.
        e["art"] = "name"
        e.setdefault("de", e.get("ro", ""))
        e.setdefault("ro", e.get("de", ""))
        if not e["ro"]:
            raise GlossarFehler("Bitte den Namen eintragen.")
    if not e.get("ro") or not e.get("de"):
        raise GlossarFehler("Bitte Rumänisch UND Deutsch ausfüllen.")
    if roh.get("immer") is True:
        e["immer"] = True  # „Immer so übersetzen“: wird der Übersetzung fest vorgegeben
    return e


def _schluessel(e):
    return normalisiere(e["ro"]), normalisiere(e["de"])


def _lies():
    if not os.path.exists(DATEI):
        os.makedirs(einstellungen.ORDNER, exist_ok=True)
        shutil.copyfile(START, DATEI)
    with open(DATEI, encoding="utf-8") as f:
        daten = json.load(f)
    eintraege = daten.get("eintraege", []) if isinstance(daten, dict) else daten
    geaendert = False
    for e in eintraege:  # Einträge ohne ID (z. B. Start-Glossar) bekommen eine
        if "id" not in e:
            e["id"] = _neue_id()
            geaendert = True
    if geaendert:
        _schreibe(eintraege, sichern=False)
    return eintraege


def _schreibe(eintraege, sichern=True):
    if sichern and os.path.exists(DATEI):
        shutil.copyfile(DATEI, SICHERUNG)          # Stand direkt vor dieser Änderung
        sicherung.vor_dem_schreiben(DATEI, "glossar")  # Tagesstand (60 Tage)
    einstellungen.speichere_json(DATEI, {"version": 1, "eintraege": eintraege})
    sicherung.nach_dem_schreiben(DATEI)


def _alle_roh():
    with _sperre:
        try:
            return _lies()
        except (OSError, ValueError):
            raise GlossarFehler(
                "Die Glossar-Datei ist beschädigt. Eine Sicherung liegt in "
                + SICHERUNG + " – oder über „Import“ ein Backup einspielen."
            ) from None


def alle():
    """Alle Einträge – ohne die im Papierkorb."""
    return [e for e in _alle_roh() if not e.get("geloescht")]


def papierkorb():
    """Gelöschte Einträge (neueste zuerst) – lassen sich wiederherstellen."""
    return sorted((e for e in _alle_roh() if e.get("geloescht")), key=lambda e: -e["geloescht"])


def hinzufuegen(roh):
    e = _bereinige(roh)
    with _sperre:
        eintraege = _lies()
        if any(_schluessel(x) == _schluessel(e) for x in eintraege if not x.get("geloescht")):
            raise GlossarFehler("Diesen Eintrag gibt es schon.")
        e["id"] = _neue_id()
        eintraege.append(e)
        _schreibe(eintraege)
    return e


def aendern(eid, roh):
    e = _bereinige(roh)
    with _sperre:
        eintraege = _lies()
        for i, x in enumerate(eintraege):
            if x.get("id") == eid:
                e["id"] = eid
                eintraege[i] = e
                _schreibe(eintraege)
                return e
    raise GlossarFehler("Eintrag nicht gefunden (vielleicht schon gelöscht).")


def loeschen(eid):
    """In den Papierkorb (nicht endgültig)."""
    with _sperre:
        eintraege = _lies()
        for x in eintraege:
            if x.get("id") == eid and not x.get("geloescht"):
                x["geloescht"] = int(time.time())
                _schreibe(eintraege)
                return x
    raise GlossarFehler("Eintrag nicht gefunden.")


def wiederherstellen(eid):
    with _sperre:
        eintraege = _lies()
        x = next((x for x in eintraege if x.get("id") == eid and x.get("geloescht")), None)
        if not x:
            raise GlossarFehler("Dieser Eintrag ist nicht im Papierkorb.")
        if any(_schluessel(y) == _schluessel(x) for y in eintraege if y is not x and not y.get("geloescht")):
            raise GlossarFehler("Diesen Begriff gibt es inzwischen schon wieder im Glossar.")
        x.pop("geloescht")
        _schreibe(eintraege)
        return x


def endgueltig_loeschen(eid):
    """Nur aus dem Papierkorb heraus – dann ist der Eintrag weg (außer in den Sicherungen)."""
    with _sperre:
        eintraege = _lies()
        rest = [x for x in eintraege if not (x.get("id") == eid and x.get("geloescht"))]
        if len(rest) == len(eintraege):
            raise GlossarFehler("Dieser Eintrag ist nicht im Papierkorb.")
        _schreibe(rest)


def importieren(daten):
    """Ergänzt das Glossar um die Einträge aus einem Backup. Doppelte werden übersprungen."""
    roh = daten.get("eintraege") if isinstance(daten, dict) else daten
    if not isinstance(roh, list):
        raise GlossarFehler("Diese Datei ist kein Glossar-Backup.")
    neu, fehlerhaft = [], 0
    for r in roh:
        try:
            neu.append(_bereinige(r))
        except GlossarFehler:
            fehlerhaft += 1
    with _sperre:
        eintraege = _lies()
        vorhanden = {_schluessel(x) for x in eintraege if not x.get("geloescht")}
        hinzu = 0
        for e in neu:
            if _schluessel(e) not in vorhanden:
                e["id"] = _neue_id()
                eintraege.append(e)
                vorhanden.add(_schluessel(e))
                hinzu += 1
        if hinzu:
            _schreibe(eintraege)
    return {"neu": hinzu, "doppelt": len(neu) - hinzu, "fehlerhaft": fehlerhaft}


# ------------------------------------------------------------ Feste Begriffe in der Übersetzung


def _norm_mit_index(text):
    """Normalisierter Text + Position jedes Zeichens im Original."""
    n, idx = [], []
    for i, z in enumerate(text):
        for c in normalisiere(z):
            n.append(c)
            idx.append(i)
    return "".join(n), idx


def erste_variante(text):
    """„der Retter, der Heiland“ → „der Retter“ (für die feste Vorgabe zählt die erste Variante)."""
    return re.split(r"\s*[,;/]\s*", text)[0].strip() or text


def _exakte_stellen(text, quelle):
    """[(von, bis, eintrag)]: Begriffe GENAU so im Text (ganze Wörter, ohne Rücksicht auf
    Groß-/Kleinschreibung und Diakritika). Längere Begriffe zuerst, keine Überlappung."""
    try:
        eintraege = alle()
    except GlossarFehler:
        return []
    n, idx = _norm_mit_index(text)
    belegt = [False] * len(text)
    stellen = []  # (von, bis, eintrag)
    for e in sorted(eintraege, key=lambda x: -len(x[quelle])):
        begriff = normalisiere(e[quelle])
        if not begriff.strip():
            continue
        for m in re.finditer(r"(?<![\w])" + re.escape(begriff) + r"(?![\w])", n):
            von, bis = idx[m.start()], idx[m.end() - 1] + 1
            if any(belegt[von:bis]):
                continue
            for i in range(von, bis):
                belegt[i] = True
            stellen.append((von, bis, e))
    stellen.sort(key=lambda s: s[0])
    return stellen


def pflicht_begriffe(text, quelle):
    """Einträge, die GENAU so im Text stehen – nur die werden erzwungen bzw. nachgebessert."""
    gesehen, aus = set(), []
    for _, _, e in _exakte_stellen(text, quelle):
        if e["id"] not in gesehen:
            gesehen.add(e["id"])
            aus.append(e)
    return aus


def ist_name(e):
    return e.get("art") == "name"


def namen():
    """Alle Namen-Einträge (Personen, Gemeinden, Orte) – fürs Sprachmodell und die Spracherkennung."""
    try:
        return [e for e in alle() if ist_name(e)]
    except GlossarFehler:
        return []


def vorgabe(e, ziel):
    """Was in der Übersetzung fest stehen soll: erste Variante, ohne Klammern; bei Begriffen ohne Artikel
    (sonst stört er den Satzbau), bei Namen genau so wie eingetragen."""
    v = re.sub(r"\s*\([^)]*\)", "", erste_variante(e[ziel])).replace("<", "").replace(">", "").strip()
    if ist_name(e):
        return v or e[ziel]
    return re.sub(r"^(der|die|das|den|dem|des|ein|eine) ", "", v, flags=re.I) or v


def feste_stellen(text, quelle):
    """[(von, bis, eintrag, vorgabe)] für Begriffe und Namen, die GENAU so im Text stehen."""
    ziel = "de" if quelle == "ro" else "ro"
    return [(von, bis, e, vorgabe(e, ziel)) for von, bis, e in _exakte_stellen(text, quelle)]


# ------------------------------------------------------------ Begriffe finden (auch gebeugt)
# Gleiche Regeln wie in der Oberfläche (app.js): „Duhului Sfânt“ passt zu „Duhul Sfânt“.

_ARTIKEL = re.compile(r"^(der|die|das|den|dem|des|ein|eine|a se|a|sich) ")
_WORT = re.compile(r"\w+")


def _stamm(w):
    return w if len(w) <= 4 else w[: max(4, len(w) - 2)]


def _wort_passt(text_wort, begriff_wort):
    if len(begriff_wort) < 4:
        return text_wort == begriff_wort
    if len(begriff_wort) == 4:  # Gott → Gottes, Herr → Herrn
        return text_wort.startswith(begriff_wort) and len(text_wort) <= 6
    return text_wort.startswith(_stamm(begriff_wort)) and len(text_wort) <= len(begriff_wort) + 5


def muster(feld):
    """„der Retter, der Heiland“ → [["retter"], ["heiland"]]; Klammern zählen nicht."""
    feld = re.sub(r"\([^)]*\)", " ", feld)
    aus = []
    for v in re.split(r"\s*[,;/]\s*", feld):
        woerter = _WORT.findall(_ARTIKEL.sub("", normalisiere(v).strip()))
        if woerter:
            aus.append(woerter)
    return aus


def _kommt_vor(text_woerter, varianten):
    for v in varianten:
        for i in range(len(text_woerter) - len(v) + 1):
            if all(_wort_passt(text_woerter[i + k], bw) for k, bw in enumerate(v)):
                return True
    return False


def begriffe_im_text(text, sprache):
    """Alle Glossar-Einträge, deren Begriff (Sprache „sprache“) im Text vorkommt."""
    try:
        eintraege = alle()
    except GlossarFehler:
        return []
    woerter = _WORT.findall(normalisiere(text))
    treffer = [e for e in eintraege if _kommt_vor(woerter, muster(e[sprache]))]
    # „Domnul“ steckt in „Cina Domnului“: den kürzeren nur behalten, wenn er auch außerhalb vorkommt.
    return [e for e in treffer if not _nur_in_laengerem(e, treffer, woerter, sprache)]


def _ohne(woerter, varianten):
    """Text-Wörter ohne die Stellen, an denen einer der Begriffe steht."""
    rest = list(woerter)
    for v in varianten:
        i = 0
        while i <= len(rest) - len(v):
            if all(_wort_passt(rest[i + k], bw) for k, bw in enumerate(v)):
                del rest[i:i + len(v)]
            else:
                i += 1
    return rest


def _nur_in_laengerem(e, treffer, woerter, sprache):
    eigene = muster(e[sprache])
    for f in treffer:
        if f is e or len(f[sprache]) <= len(e[sprache]):
            continue
        f_muster = muster(f[sprache])
        if _kommt_vor([w for v in f_muster for w in v], eigene) and not _kommt_vor(_ohne(woerter, f_muster), eigene):
            return True
    return False


def fehlende_begriffe(uebersetzung, begriffe, ziel):
    """Welche Begriffe tauchen in der Übersetzung NICHT in der Glossar-Fassung auf?"""
    woerter = _WORT.findall(normalisiere(uebersetzung))
    return [e for e in begriffe if not _kommt_vor(woerter, muster(e[ziel]))]
