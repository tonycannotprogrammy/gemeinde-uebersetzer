"""Lieder: Suche in mehreren Liederseiten und eigene, gespeicherte Lieder mit Übersetzung.

Quellen (keine hat eine offizielle Schnittstelle; abgerufen wird nur, wenn jemand sucht oder ein Lied öffnet):
  • Resurse Creștine (resursecrestine.ro) – Suche /cauta/<text>/2/<titlu|continut>, Druckansicht /tipareste-resursa/<nr>
  • Versuri Creștine (versuricrestine.ro) – Suche /cauta.php?text=…, Lied /muzica-crestina/<nr>/<name>.html
  • melodia.ro – NUR per eingefügtem Link (die Suche dort ist gegen automatische Abfragen geschützt, das respektieren
    wir; „Bei melodia.ro suchen“ öffnet sie im Browser). Viele Lieder aus der „Harfa“ (Pfingstgemeinden).
Gesucht wird in Resurse Creștine und Versuri Creștine gleichzeitig. Fällt eine Seite aus, kommen die Treffer der anderen.
Ändert eine Seite ihr Aussehen, meldet nur diese Quelle einen Fehler; die eigenen Lieder gehen immer.

Lied-Kennung (id einer Quelle): "123" = Resurse Creștine, "vc-123" = Versuri Creștine, "mel-<name>" = melodia.ro.

Eigene Lieder liegen in ~/.config/gemeinde-uebersetzer/lieder.json und sind ohne Internet verfügbar.
Gelöscht wird nie wirklich: „Löschen“ legt ein Lied in den Papierkorb (wiederherstellbar).
Zusätzlich gibt es tägliche Sicherungen (siehe sicherung.py).

Status eines Liedes: „entwurf“ (automatisch gespeichert, noch nicht geprüft) oder „geprueft“.
"""
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import einstellungen, sicherung
from .buecher import normalisiere

SEITE = "https://www.resursecrestine.ro"
DATEI = os.path.join(einstellungen.ORDNER, "lieder.json")
ZEITLIMIT = 15
KENNUNG = "Mozilla/5.0 (X11; Linux x86_64) Gemeinde-Uebersetzer"
MAX_TEXT = 20000

_sperre = threading.Lock()


class LiederFehler(Exception):
    def __init__(self, meldung, status=502):
        super().__init__(meldung)
        self.meldung = meldung
        self.status = status


# ------------------------------------------------------------ Abrufen (alle Quellen)

QUELLEN = {
    "rc": ("Resurse Creștine", SEITE),
    "vc": ("Versuri Creștine", "https://www.versuricrestine.ro"),
    "mel": ("melodia.ro", "https://melodia.ro"),
}


def _hole(pfad, quelle="rc"):
    name, basis = QUELLEN[quelle]
    zeitlimit = 50 if quelle == "vc" else ZEITLIMIT   # Versuri Creștine sucht langsam
    req = urllib.request.Request(basis + pfad, headers={"User-Agent": KENNUNG, "Accept-Language": "ro,de;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=zeitlimit) as a:
            return a.read(3_000_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        e.close()
        if e.code == 404:
            raise LiederFehler(f"Dieses Lied gibt es bei {name} nicht (mehr).", 404) from None
        if e.code in (403, 429, 503):
            raise LiederFehler(f"{name} lässt die Abfrage gerade nicht zu (Fehler {e.code}). "
                               "Lied bitte im Browser öffnen und den Text einfügen.") from None
        raise LiederFehler(f"{name} antwortet mit Fehler {e.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LiederFehler(f"Keine Verbindung zu {name}. Ist das Internet verbunden?", 503) from None


def _text(roh):
    """HTML-Schnipsel → reiner Text."""
    roh = re.sub(r"\s*\n\s*", " ", roh)                 # Zeilenumbrüche im HTML zählen nicht …
    roh = re.sub(r"\s*<br\s*/?>\s*", "\n", roh, flags=re.I)  # … nur <br>
    roh = re.sub(r"<[^>]+>", "", roh)
    return html.unescape(roh)


def _aufraeumen(text):
    zeilen = [z.strip() for z in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(zeilen)).strip()


def _titel_autor(roh):
    """Versuri Creștine schreibt oft „Titel - Sänger“ in den Titel."""
    teile = re.split(r"\s+-\s+", roh, maxsplit=1)
    return (teile[0].strip(), teile[1].strip()) if len(teile) == 2 else (roh.strip(), "")


# ---- Resurse Creștine

_TREFFER = re.compile(
    r'<a href="https://www\.resursecrestine\.ro/cantece/(\d+)/[^"]*" class="listingTitleLink">(.*?)</a>', re.S)
_AUTOR = re.compile(r'class="brownLink">\s*(.*?)\s*</a>', re.S)


def _suche_rc(text, art):
    seite = _hole(f"/cauta/{urllib.parse.quote_plus(text)}/2/{art}")
    treffer, gesehen = [], set()
    funde = list(_TREFFER.finditer(seite))
    for i, m in enumerate(funde):
        rc_id = m.group(1)
        if rc_id in gesehen:
            continue
        gesehen.add(rc_id)
        bis = funde[i + 1].start() if i + 1 < len(funde) else m.end() + 3000
        autor = _AUTOR.search(seite, m.end(), bis)
        treffer.append({"qid": rc_id, "rc_id": rc_id, "quelle": "rc", "titel": _text(m.group(2)).strip(),
                        "autor": _text(autor.group(1)).strip() if autor else ""})
    if not treffer and "listingTitleLink" not in seite and "Nu am găsit" not in seite and "rezultat" not in seite:
        # Weder Treffer noch „nichts gefunden“ – vermutlich hat sich die Seite verändert.
        raise LiederFehler("Die Suchseite von Resurse Creștine sieht anders aus als erwartet.")
    return treffer


def _hole_rc(rc_id):
    seite = _hole(f"/tipareste-resursa/{rc_id}")
    titel = re.search(r'<div id="title">(.*?)</div>', seite, re.S)
    details = re.search(r'<div id="details">(.*?)</div>(.*?)<div class="web">', seite, re.S)
    if not titel or not details:
        raise LiederFehler("Das Lied ließ sich nicht lesen (Seite sieht anders aus als erwartet).")
    autor = re.search(r"Autor:\s*(.*?)<br", details.group(1))
    return {"rc_id": rc_id, "titel": _text(titel.group(1)).strip(),
            "autor": _text(autor.group(1)).strip() if autor else "",
            "ro": _aufraeumen(_text(details.group(2))), "url": f"{SEITE}/cantece/{rc_id}"}


# ---- Versuri Creștine

_VC_TREFFER = re.compile(r'<a href="(?:https://www\.versuricrestine\.ro/)?muzica-crestina/(\d+)/([\w-]+)\.html"'
                         r'[^>]*>\s*([^<]+?)\s*</a>')


# Titelsuche über das Inhaltsverzeichnis (sitemap.php, ~12.000 Lieder, 3 MB) – lokal zwischengespeichert,
# einmal pro Woche erneuert. Die Suche der Seite selbst braucht oft 30–50 s; so geht die Titelsuche sofort.
VC_INDEX = os.path.join(einstellungen.ORDNER, "versuricrestine-index.json")
_VC_SITEMAP = re.compile(r"versuricrestine\.ro/muzica-crestina/(\d+)/([\w-]+)\.html")
_vc_index = None


def _vc_inhalt():
    """[(nr, name)] – aus dem Zwischenspeicher, sonst (oder wenn älter als 7 Tage) neu von der Seite."""
    global _vc_index
    alt = None
    try:
        with open(VC_INDEX, encoding="utf-8") as f:
            alt = json.load(f)
    except (OSError, ValueError):
        pass
    if alt and time.time() - alt.get("stand", 0) < 7 * 86400:
        if _vc_index is None or _vc_index[0] != alt["stand"]:
            _vc_index = (alt["stand"], [tuple(x) for x in alt["lieder"]])
        return _vc_index[1]
    try:
        seite = _hole("/sitemap.php", "vc")
        lieder = sorted({(m.group(1), m.group(2)) for m in _VC_SITEMAP.finditer(seite)}, key=lambda x: int(x[0]))
        if len(lieder) < 100:
            raise LiederFehler("Das Inhaltsverzeichnis von Versuri Creștine sieht anders aus als erwartet.")
        einstellungen.speichere_json(VC_INDEX, {"stand": int(time.time()), "lieder": lieder})
        _vc_index = (int(time.time()), lieder)
        return lieder
    except LiederFehler:
        if alt:  # offline oder Seite verändert: lieber das alte Verzeichnis nehmen
            return [tuple(x) for x in alt["lieder"]]
        raise


def _titel_aus_name(name):
    t = name.replace("-", " ").strip()
    return t[:1].upper() + t[1:]


def _titelsuche_vc(text):
    woerter = re.findall(r"\w+", normalisiere(text))
    phrase = "-".join(woerter)
    funde = []
    for nr, name in _vc_inhalt():
        teile = name.split("-")
        if all(any(t.startswith(w) for t in teile) for w in woerter):
            funde.append((0 if name.startswith(phrase) else 1 if phrase in name else 2, len(name), nr, name))
    funde.sort()
    return [{"qid": f"vc-{nr}-{name}", "quelle": "vc", "titel": _titel_aus_name(name), "autor": ""}
            for *_, nr, name in funde[:25]]


def _suche_vc(text, art):
    if art == "titlu":
        return _titelsuche_vc(text)
    seite = _hole("/cauta.php?" + urllib.parse.urlencode({"text": text}), "vc")
    treffer, gesehen = [], set()
    for m in _VC_TREFFER.finditer(seite):
        nr = m.group(1)
        if nr in gesehen:
            continue
        gesehen.add(nr)
        titel, autor = _titel_autor(html.unescape(m.group(3)))
        treffer.append({"qid": f"vc-{nr}-{m.group(2)}", "quelle": "vc", "titel": titel, "autor": autor})
        if len(treffer) >= 20:
            break
    if not treffer and "cauta" not in seite:
        raise LiederFehler("Die Suchseite von Versuri Creștine sieht anders aus als erwartet.")
    return treffer


def _hole_vc(nr, name):
    seite = _hole(f"/muzica-crestina/{nr}/{name}.html", "vc")
    titel = re.search(r'<h1 class="song-title">(.*?)</h1>', seite, re.S)
    text = re.search(r'<div id="lyricsContainer"[^>]*>(.*?)</div>', seite, re.S)
    if not titel or not text:
        raise LiederFehler("Das Lied ließ sich nicht lesen (Seite von Versuri Creștine sieht anders aus als erwartet).")
    t, autor = _titel_autor(_text(titel.group(1)))
    return {"quelle_id": f"vc-{nr}-{name}", "titel": t, "autor": autor, "ro": _aufraeumen(_text(text.group(1))),
            "url": f"https://www.versuricrestine.ro/muzica-crestina/{nr}/{name}.html"}


# ---- melodia.ro (nur per Link)

def _hole_mel(name):
    seite = _hole(f"/cantari/{urllib.parse.quote(name)}", "mel")
    if "Just a moment" in seite[:3000] or "Încă un click" in seite:
        raise LiederFehler("melodia.ro lässt die Abfrage gerade nicht zu. Lied bitte im Browser öffnen und "
                           "den Text einfügen (＋ Eigenes Lied).")
    titel = re.search(r'<meta property="og:title" content="([^"]*)"', seite)
    start = seite.find("lyrics-container")
    if not titel or start < 0:
        raise LiederFehler("Das Lied ließ sich nicht lesen (Seite von melodia.ro sieht anders aus als erwartet).")
    bereich = re.sub(r'<div class="chord">[^<]*</div>', "", seite[start:start + 200_000])
    strophen = []
    for m in re.finditer(r'<div class="(\w+)" data-section-key="[^"]*">(.*?)</div>', bereich, re.S):
        t = _aufraeumen(_text(m.group(2)))
        if t:
            strophen.append(("R: " if m.group(1) == "chorus" else "") + t)
    autor = None
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', seite, re.S):
        try:
            daten = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(daten, dict) and isinstance(daten.get("composer"), dict):
            autor = str(daten["composer"].get("name") or "")
            break
    if not strophen:
        raise LiederFehler("Bei diesem Lied steht kein Text.", 404)
    return {"quelle_id": f"mel-{name}", "titel": html.unescape(titel.group(1)).strip(),
            "autor": html.unescape(autor).strip() if autor else "",
            "ro": "\n\n".join(strophen), "url": f"https://melodia.ro/cantari/{name}"}


# ---- gemeinsam

def suche_online(text, art="titlu", quelle="rc"):
    """Suche in einer Quelle ("rc" oder "vc") → [{qid, quelle, titel, autor}] (qid: Kennung für hole_online).
    Die Oberfläche fragt beide Quellen getrennt ab: Versuri Creștine ist oft langsam (bis ~45 s),
    so stehen die Treffer von Resurse Creștine schon da."""
    text = " ".join(str(text or "").split())[:100]
    if len(text) < 2:
        raise LiederFehler("Bitte mindestens 2 Buchstaben eingeben.", 400)
    art = art if art in ("titlu", "continut") else "titlu"
    return (_suche_vc if quelle == "vc" else _suche_rc)(text, art)


def hole_online(lid):
    """Lied aus einer Quelle holen. lid: "123" (Resurse Creștine), "vc-123-name", "mel-name".
    → {titel, autor, ro, url, rc_id oder quelle_id}"""
    lid = str(lid)
    if lid.isdigit():
        lied = _hole_rc(lid)
    elif m := re.fullmatch(r"vc-(\d+)-([\w-]{1,200})", lid):
        lied = _hole_vc(m.group(1), m.group(2))
    elif m := re.fullmatch(r"mel-([\w-]{1,200})", lid):
        lied = _hole_mel(m.group(1))
    else:
        raise LiederFehler("Ungültige Liednummer.", 400)
    if not lied["ro"]:
        raise LiederFehler("Bei diesem Lied steht kein Text.", 404)
    lied["ro"] = lied["ro"][:MAX_TEXT]
    return lied


def id_aus_link(url):
    """Eingefügter Link einer Liederseite → Lied-Kennung, sonst None."""
    url = str(url or "").strip()
    if m := re.match(r"https?://(?:www\.)?resursecrestine\.ro/(?:cantece|tipareste-resursa)/(\d+)", url):
        return m.group(1)
    if m := re.match(r"https?://(?:www\.)?versuricrestine\.ro/muzica-crestina/(\d+)/([\w-]+)\.html", url):
        return f"vc-{m.group(1)}-{m.group(2)}"
    if m := re.match(r"https?://(?:www\.)?melodia\.ro/cantari/([\w-]+)", url):
        return f"mel-{m.group(1)}"
    return None


# ------------------------------------------------------------ Eigene Lieder


def _lies():
    try:
        with open(DATEI, encoding="utf-8") as f:
            daten = json.load(f)
        return daten.get("lieder", []) if isinstance(daten, dict) else []
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        raise LiederFehler("Die Liederdatei ist beschädigt.", 500) from None


def _schreibe(lieder):
    sicherung.vor_dem_schreiben(DATEI, "lieder")
    einstellungen.speichere_json(DATEI, {"version": 1, "lieder": lieder})
    sicherung.nach_dem_schreiben(DATEI)


def alle(papierkorb=False):
    """Lieder (ohne Papierkorb) – oder mit papierkorb=True nur die gelöschten."""
    with _sperre:
        return [l for l in _lies() if bool(l.get("geloescht")) == papierkorb]


def speichern(roh):
    """Neu anlegen oder (mit id) ändern. Pflicht: titel und ro."""
    if not isinstance(roh, dict):
        raise LiederFehler("Ungültige Anfrage.", 400)
    lied = {
        "titel": " ".join(str(roh.get("titel") or "").split())[:200],
        "autor": " ".join(str(roh.get("autor") or "").split())[:200],
        "ro": str(roh.get("ro") or "").strip()[:MAX_TEXT],
        "de": str(roh.get("de") or "").strip()[:MAX_TEXT],
        "rc_id": str(roh.get("rc_id") or "") if str(roh.get("rc_id") or "").isdigit() else "",
        "quelle_id": str(roh.get("quelle_id") or "")[:250] if re.fullmatch(r"(vc|mel)-[\w-]+", str(roh.get("quelle_id") or "")) else "",
        "url": str(roh.get("url") or "")[:500] if str(roh.get("url") or "").startswith("https://") else "",
        "notiz": str(roh.get("notiz") or "").strip()[:1000],
        "status": "geprueft" if roh.get("status") == "geprueft" else "entwurf",
    }
    if not lied["ro"]:
        raise LiederFehler("Das Lied hat keinen Text.", 400)
    if not lied["titel"]:
        lied["titel"] = lied["ro"].splitlines()[0][:80].lstrip("0123456789. ")
    with _sperre:
        lieder = _lies()
        lid = str(roh.get("id") or "")
        alt = next((l for l in lieder if l["id"] == lid), None) if lid else None
        if not alt and lied["rc_id"]:  # dasselbe Lied von Resurse Creștine nicht doppelt
            alt = next((l for l in lieder if l.get("rc_id") == lied["rc_id"]), None)
        if not alt and lied["quelle_id"]:  # … und von den anderen Seiten auch nicht
            alt = next((l for l in lieder if l.get("quelle_id") == lied["quelle_id"]), None)
        if alt:
            alt.update(lied, geaendert=int(time.time()))
            alt.pop("geloescht", None)  # wieder geöffnet und gespeichert → zurück aus dem Papierkorb
            lied = alt
        else:
            lied.update(id=uuid.uuid4().hex[:12], geaendert=int(time.time()))
            lieder.append(lied)
        _schreibe(lieder)
    return lied


def _setze_geloescht(lid, wert):
    with _sperre:
        lieder = _lies()
        lied = next((l for l in lieder if l["id"] == lid), None)
        if not lied:
            raise LiederFehler("Dieses Lied gibt es nicht.", 404)
        if wert:
            lied["geloescht"] = wert
        else:
            lied.pop("geloescht", None)
        _schreibe(lieder)
        return lied


def loeschen(lid):
    """In den Papierkorb (nicht endgültig)."""
    return _setze_geloescht(lid, int(time.time()))


def wiederherstellen(lid):
    return _setze_geloescht(lid, None)


def endgueltig_loeschen(lid):
    """Nur aus dem Papierkorb heraus – dann ist das Lied weg (außer in den Sicherungen)."""
    with _sperre:
        lieder = _lies()
        rest = [l for l in lieder if not (l["id"] == lid and l.get("geloescht"))]
        if len(rest) == len(lieder):
            raise LiederFehler("Dieses Lied ist nicht im Papierkorb.", 404)
        _schreibe(rest)


def exportieren():
    return _lies()


def importieren(liste):
    """Lieder aus einer Sicherung ergänzen. Vorhandene (gleiche id oder gleiches Resurse-Lied) bleiben."""
    if not isinstance(liste, list):
        raise LiederFehler("In dieser Datei sind keine Lieder.", 400)
    with _sperre:
        lieder = _lies()
        ids = {l["id"] for l in lieder}
        rc = {l.get("rc_id") for l in lieder if l.get("rc_id")}
        hinzu = 0
        for roh in liste:
            if not isinstance(roh, dict) or not str(roh.get("ro") or "").strip():
                continue
            lid = str(roh.get("id") or "")
            if lid in ids or (roh.get("rc_id") and roh.get("rc_id") in rc):
                continue
            neu = {k: roh.get(k, "") for k in ("titel", "autor", "ro", "de", "rc_id", "quelle_id", "url", "notiz")}
            neu = {k: str(v)[:MAX_TEXT] for k, v in neu.items()}
            neu.update(id=lid if lid.isalnum() else uuid.uuid4().hex[:12],
                       status="geprueft" if roh.get("status") == "geprueft" else "entwurf",
                       geaendert=int(roh.get("geaendert") or time.time()))
            lieder.append(neu)
            ids.add(neu["id"])
            hinzu += 1
        if hinzu:
            _schreibe(lieder)
    return hinzu


def suche_lokal(text):
    """Eigene Lieder nach Titel und Text (beide Sprachen), ohne Rücksicht auf Diakritika."""
    woerter = re.findall(r"\w+", normalisiere(str(text or "")))
    lieder = alle()
    if not woerter:
        return sorted(lieder, key=lambda l: -l.get("geaendert", 0))
    aus = []
    for l in lieder:
        titel = normalisiere(l["titel"])
        inhalt = normalisiere(l["ro"] + "\n" + l.get("de", ""))
        if all(w in titel or w in inhalt for w in woerter):
            aus.append((0 if all(w in titel for w in woerter) else 1, -l.get("geaendert", 0), l))
    return [l for *_, l in sorted(aus, key=lambda t: t[:2])]
