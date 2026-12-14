"""Wer übersetzt? Erst das eigene Sprachmodell (Gemeinde-PC / Laptop), sonst DeepL – falls eingerichtet.

Liefert Ereignisse an schreibe(dict), damit die Oberfläche den Text schon beim Entstehen zeigt:
  {"start": {...}}  {"stueck": "..."}  {"nachbessern": [...]}  {"fertig": {...}}  {"fehler": "..."}
"""
import time

from . import bibelsuche, deepl, einstellungen, glossar, lokal

MAX_ZEICHEN = 20000


def erkenne_sprache(text):
    """"ro" / "de" / None – anhand des Wortschatzes der beiden Bibeln."""
    woerter = bibelsuche.woerter_von(text)[:300]
    if not woerter:
        return None
    ro, de = bibelsuche.wortschatz("ro"), bibelsuche.wortschatz("de")
    punkte_ro = sum(1 for w in woerter if w in ro and w not in de)
    punkte_de = sum(1 for w in woerter if w in de and w not in ro)
    if punkte_ro == punkte_de:
        return None
    return "ro" if punkte_ro > punkte_de else "de"


def _begriffe_aus(eintraege):
    return [{"id": e["id"], "ro": e["ro"], "de": e["de"], "notiz": e.get("notiz", ""), "art": e.get("art", "")}
            for e in eintraege]


def uebersetze(text, ziel, von_hand, schreibe):
    text = (text or "").strip()
    ziel = (ziel or "DE").lower()
    if not text:
        return schreibe({"fehler": "Bitte zuerst einen Text eingeben."})
    if len(text) > MAX_ZEICHEN:
        return schreibe({"fehler": f"Der Text ist zu lang (höchstens {MAX_ZEICHEN:,} Zeichen).".replace(",", ".")})
    if ziel not in ("ro", "de"):
        ziel = "de"
    erkannt = erkenne_sprache(text)
    if not von_hand and erkannt:
        ziel = "de" if erkannt == "ro" else "ro"
    quelle = "ro" if ziel == "de" else "de"

    hinweis = None
    if lokal.eingerichtet():
        try:
            beginn = time.monotonic()
            r = lokal.uebersetze(
                text, quelle, ziel,
                stueck=lambda t: schreibe({"stueck": t}),
                melde=lambda d: schreibe(dict(d, quelle=quelle, ziel=ziel) if "modell" in d else d),
            )
            return schreibe({"fertig": {
                "text": r["text"], "quelle": quelle, "ziel": ziel,
                "motor": "Sprachmodell " + r["modell"] + " · "
                         + f"{time.monotonic() - beginn:.1f}".replace(".", ",") + " s",
                "begriffe": _begriffe_aus(r["begriffe"]),
                "fehlend": [e["id"] for e in r["fehlend"]],
            }})
        except lokal.LokalFehler as e:
            if not einstellungen.deepl_schluessel() or e.status != 503:
                return schreibe({"fehler": e.meldung})
            hinweis = e.meldung + " – deshalb wurde mit DeepL übersetzt."
    try:
        schreibe({"modell": "DeepL", "quelle": quelle, "ziel": ziel})
        r = deepl.uebersetze(text, ziel.upper())
    except deepl.UebersetzungsFehler as e:
        if not lokal.eingerichtet() and not einstellungen.deepl_schluessel():
            return schreibe({"fehler": "Es ist noch kein Übersetzer eingerichtet. Bitte unter ⚙ Einstellungen "
                                       "den Sprachmodell-Server (oder einen DeepL-Schlüssel) eintragen."})
        return schreibe({"fehler": e.meldung})
    ziel = r["ziel"].lower()
    quelle = "ro" if ziel == "de" else "de"
    begriffe = glossar.begriffe_im_text(text, quelle)
    pflicht = glossar.pflicht_begriffe(text, quelle)
    schreibe({"fertig": {
        "text": r["text"], "quelle": quelle, "ziel": ziel, "motor": "DeepL " + deepl.verbrauch()["tarif"],
        "begriffe": _begriffe_aus(begriffe + [e for e in pflicht if e not in begriffe]),
        "fehlend": [e["id"] for e in glossar.fehlende_begriffe(r["text"], pflicht, ziel)],
        "hinweis": hinweis,
    }})
