"""Übersetzen über DeepL (Ersatz, wenn kein Sprachmodell-Server erreichbar ist). Fehlermeldungen auf Deutsch.

Beide Schlüsselarten gehen:
  • DeepL API Free – Schlüssel endet auf „:fx“ → api-free.deepl.com (500.000 Zeichen/Monat, kostet nie etwas)
  • DeepL API Pro  – alle anderen Schlüssel   → api.deepl.com (wird pro Zeichen abgerechnet!)

Schutz gegen Kosten: Das Programm zählt selbst mit und hört bei „deepl_limit“ Zeichen im Monat von sich aus
auf (Standard 500.000 – so viel wie der Free-Tarif). Bei Pro kann man das Limit in den Einstellungen anheben.

Glossar: Begriffe, die genau so im Text stehen, und Namen werden als <x>Vorgabe</x> geschickt; DeepL lässt
alles in <x> unverändert (tag_handling=xml, ignore_tags=x). So bleibt „Betel“ „Betel“.
"""
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from xml.sax.saxutils import escape, unescape

from . import einstellungen, glossar

FREE = "https://api-free.deepl.com"
PRO = "https://api.deepl.com"
ZEITLIMIT = 20  # Sekunden
MAX_ZEICHEN = 20000
STANDARD_LIMIT = 500_000  # Zeichen pro Kalendermonat (= DeepL API Free)
SPRACHEN = {"DE", "RO"}
VERBRAUCH = os.path.join(einstellungen.ORDNER, "verbrauch.json")

_sperre = threading.Lock()


class UebersetzungsFehler(Exception):
    def __init__(self, meldung, status=502):
        super().__init__(meldung)
        self.meldung = meldung
        self.status = status


def ist_free(schluessel):
    return schluessel.endswith(":fx")


def adresse(schluessel):
    return FREE if ist_free(schluessel) else PRO


def limit():
    try:
        return max(0, int(einstellungen.lade().get("deepl_limit") or STANDARD_LIMIT))
    except (TypeError, ValueError):
        return STANDARD_LIMIT


# ------------------------------------------------------------ Verbrauch (lokal gezählt)


def _monat():
    return time.strftime("%Y-%m", time.gmtime())


def _lies_verbrauch():
    try:
        with open(VERBRAUCH, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("monat") == _monat() and d.get("dienst") == "deepl":
            return int(d.get("zeichen", 0))
    except (OSError, ValueError, TypeError):
        pass
    return 0


def _zaehle(n):
    with _sperre:
        einstellungen.speichere_json(VERBRAUCH, {"dienst": "deepl", "monat": _monat(),
                                                 "zeichen": _lies_verbrauch() + n})


def verbrauch():
    schluessel = einstellungen.deepl_schluessel()
    return {"zeichen": _lies_verbrauch(), "limit": limit(), "monat": _monat(),
            "tarif": ("Free" if ist_free(schluessel) else "Pro") if schluessel else None}


# ------------------------------------------------------------ Anfrage


def _meldung(status):
    if status == 456:
        return ("Das Monatskontingent bei DeepL ist aufgebraucht. Ab dem nächsten Abrechnungsmonat geht es wieder. "
                "Bibel und Glossar funktionieren weiter.")
    if status in (401, 403):
        return ("Der DeepL-Schlüssel ist ungültig. Bitte die verantwortliche Person bitten, ihn unter "
                "„⚙ Einstellungen“ zu prüfen.")
    if status == 429:
        return "Zu viele Anfragen an DeepL hintereinander. Bitte ein paar Sekunden warten."
    if status in (413, 414):
        return "Der Text ist zu lang für eine Übersetzung. Bitte in kleineren Stücken übersetzen."
    if status >= 500:
        return "DeepL ist gerade gestört. Bitte später nochmal versuchen."
    return f"DeepL hat die Anfrage abgelehnt (Fehler {status})."


def _anfrage(schluessel, pfad, daten=None):
    kopf = {"Authorization": "DeepL-Auth-Key " + schluessel, "User-Agent": "gemeinde-uebersetzer/3.0"}
    body = None
    if daten is not None:
        kopf["Content-Type"] = "application/json"
        body = json.dumps(daten).encode("utf-8")
    req = urllib.request.Request(adresse(schluessel) + pfad, data=body, headers=kopf)
    try:
        with urllib.request.urlopen(req, timeout=ZEITLIMIT) as antwort:
            return json.loads(antwort.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        e.close()
        raise UebersetzungsFehler(_meldung(e.code)) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError):
        raise UebersetzungsFehler(
            "Keine Verbindung zu DeepL. Ist das Internet verbunden? "
            "Bibel und Glossar funktionieren auch ohne Internet.", 503) from None
    except ValueError:
        raise UebersetzungsFehler("DeepL hat eine unverständliche Antwort geschickt. Bitte nochmal versuchen.") from None


def _sende(markiert, ziel, schluessel):
    """markiert = XML-sicherer Text mit <x>…</x>. Gibt (übersetzung, erkannte_sprache) zurück."""
    if _lies_verbrauch() + len(markiert) > limit():
        raise UebersetzungsFehler(
            f"Das Monatslimit von {limit():,} Zeichen für DeepL ist erreicht – das Programm übersetzt diesen Monat "
            "nicht mehr mit DeepL, damit keine Kosten entstehen. Bibel und Glossar funktionieren weiter."
            .replace(",", "."), 429)
    daten = _anfrage(schluessel, "/v2/translate", {
        "text": [markiert],
        "target_lang": ziel,
        "tag_handling": "xml",
        "ignore_tags": ["x"],
        "split_sentences": "1",        # Zeilenumbrüche (Liedzeilen) bleiben erhalten
        "preserve_formatting": True,
        "formality": "prefer_less",    # Gemeinde-Stil: „du/ihr“ statt „Sie“
    })
    _zaehle(len(markiert))
    try:
        t = daten["translations"][0]
        text = unescape(re.sub(r"</?x>", "", t["text"]))
        return text, str(t.get("detected_source_language") or "").upper()
    except (KeyError, IndexError, TypeError):
        raise UebersetzungsFehler("DeepL hat eine unverständliche Antwort geschickt. Bitte nochmal versuchen.") from None


def markiere(text, quelle):
    """Text XML-sicher machen; Glossar-Begriffe und Namen als <x>Vorgabe</x> fest vorgeben."""
    teile, pos, begriffe, gesehen = [], 0, [], set()
    for von, bis, e, vorgabe in glossar.feste_stellen(text, quelle):
        teile.append(escape(text[pos:von]))
        teile.append("<x>" + escape(vorgabe) + "</x>")
        pos = bis
        if e["id"] not in gesehen:
            gesehen.add(e["id"])
            begriffe.append({"id": e["id"], "quelle": text[von:bis], "ziel": vorgabe})
    teile.append(escape(text[pos:]))
    return "".join(teile), begriffe


def _zugang():
    schluessel = einstellungen.deepl_schluessel()
    if not schluessel:
        raise UebersetzungsFehler(
            "Es ist noch kein DeepL-Schlüssel eingetragen (oben rechts unter „⚙ Einstellungen“, mit Admin-PIN).", 400)
    return schluessel


def uebersetze(text, ziel):
    """Übersetzt text nach ziel ("DE"/"RO"). Die Ausgangssprache erkennt DeepL selbst.
    Ist der Text schon in der Zielsprache, wird automatisch in die andere Richtung übersetzt."""
    text = (text or "").strip()
    ziel = (ziel or "").upper()
    if ziel not in SPRACHEN:
        raise UebersetzungsFehler("Zielsprache muss Deutsch oder Rumänisch sein.", 400)
    if not text:
        raise UebersetzungsFehler("Bitte zuerst einen Text eingeben.", 400)
    if len(text) > MAX_ZEICHEN:
        raise UebersetzungsFehler(f"Der Text ist zu lang (höchstens {MAX_ZEICHEN:,} Zeichen).".replace(",", "."), 400)
    schluessel = _zugang()

    def los(z):
        markiert, feste = markiere(text, "ro" if z == "DE" else "de")
        ergebnis, erkannt = _sende(markiert, z, schluessel)
        return ergebnis, erkannt, feste

    ergebnis, erkannt, feste = los(ziel)
    if erkannt == ziel:
        ziel = "RO" if ziel == "DE" else "DE"
        ergebnis, erkannt, feste = los(ziel)
    return {"text": ergebnis, "erkannt": erkannt, "ziel": ziel, "feste_begriffe": feste}


def pruefe_zugang(schluessel):
    """Testet den Schlüssel über /v2/usage (verbraucht keine Zeichen). Gibt Fehlermeldung oder None zurück."""
    try:
        _anfrage(schluessel, "/v2/usage")
        return None
    except UebersetzungsFehler as e:
        if e.status == 503:
            return None  # offline: trotzdem speichern, später prüfen
        return e.meldung
