"""Benutzer für Handys & andere Geräte: Anmelden per QR-Code, verwaltet vom Admin am Übersetzer-Laptop.

Ablauf:
  1. Admin (Laptop + Admin-PIN) legt einen Benutzer an, z. B. „Maria“, und lässt einen QR-Code zeigen.
  2. Der QR-Code enthält eine Einladung, die 15 Minuten gilt und nur EINMAL funktioniert.
  3. Maria scannt ihn mit dem Handy → das Handy bekommt einen eigenen, dauerhaften Zugang (Cookie).
  4. Der Admin kann einzelne Geräte abmelden, Rechte ändern oder den Benutzer ganz löschen.

Gespeichert werden nur Prüfsummen (SHA-256) der Zugänge, nie die Zugänge selbst – wer die Datei liest,
kann sich damit nicht anmelden. Rechte: „uebersetzen“ (nachschlagen + übersetzen) oder zusätzlich
„bearbeiten“ (Glossar und Lieder ändern). Einstellungen und Benutzer verwaltet nur der Admin am Laptop.
"""
import hashlib
import json
import os
import secrets
import threading
import time
import uuid

from . import einstellungen, sicherung

DATEI = os.path.join(einstellungen.ORDNER, "benutzer.json")
EINLADUNG_GUELTIG = 15 * 60          # Sekunden
ZULETZT_SCHREIBEN = 10 * 60          # „zuletzt benutzt“ höchstens alle 10 Minuten speichern
MAX_GERAETE = 10

_sperre = threading.Lock()


class BenutzerFehler(ValueError):
    pass


def _pruef(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _lies():
    try:
        with open(DATEI, encoding="utf-8") as f:
            daten = json.load(f)
        return daten.get("benutzer", []) if isinstance(daten, dict) else []
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        raise BenutzerFehler("Die Benutzerdatei ist beschädigt.") from None


def _schreibe(liste):
    sicherung.vor_dem_schreiben(DATEI, "benutzer")
    einstellungen.speichere_json(DATEI, {"version": 1, "benutzer": liste})
    sicherung.nach_dem_schreiben(DATEI)


def _oeffentlich(b):
    """Für die Anzeige beim Admin – ohne Prüfsummen."""
    return {"id": b["id"], "name": b["name"], "darf_bearbeiten": bool(b.get("darf_bearbeiten")),
            "erstellt": b.get("erstellt"), "zuletzt": max([g.get("zuletzt", 0) for g in b.get("geraete", [])] or [0]),
            "geraete": [{"id": g["id"], "info": g.get("info", ""), "erstellt": g.get("erstellt"),
                         "zuletzt": g.get("zuletzt"), "adresse": g.get("adresse", "")}
                        for g in b.get("geraete", [])]}


def _name(roh):
    name = " ".join(str(roh or "").split())[:60]
    if not name:
        raise BenutzerFehler("Bitte einen Namen eingeben.")
    return name


def alle():
    with _sperre:
        return [_oeffentlich(b) for b in _lies()]


def anlegen(name, darf_bearbeiten=False):
    name = _name(name)
    with _sperre:
        liste = _lies()
        if any(b["name"].lower() == name.lower() for b in liste):
            raise BenutzerFehler(f"„{name}“ gibt es schon.")
        b = {"id": uuid.uuid4().hex[:10], "name": name, "darf_bearbeiten": bool(darf_bearbeiten),
             "erstellt": int(time.time()), "geraete": []}
        liste.append(b)
        _schreibe(liste)
    return _oeffentlich(b)


def _finde(liste, bid):
    for b in liste:
        if b["id"] == bid:
            return b
    raise BenutzerFehler("Diesen Benutzer gibt es nicht (mehr).")


def aendern(bid, name=None, darf_bearbeiten=None):
    with _sperre:
        liste = _lies()
        b = _finde(liste, bid)
        if name is not None:
            b["name"] = _name(name)
        if darf_bearbeiten is not None:
            b["darf_bearbeiten"] = bool(darf_bearbeiten)
        _schreibe(liste)
        return _oeffentlich(b)


def loeschen(bid):
    with _sperre:
        liste = _lies()
        _finde(liste, bid)
        _schreibe([b for b in liste if b["id"] != bid])


def geraet_abmelden(bid, gid=None):
    """Ein Gerät (gid) oder alle Geräte eines Benutzers abmelden."""
    with _sperre:
        liste = _lies()
        b = _finde(liste, bid)
        b["geraete"] = [g for g in b.get("geraete", []) if gid and g["id"] != gid]
        _schreibe(liste)


def einladen(bid):
    """Neue Einladung (gilt 15 Minuten, einmal) → der Code für den QR-Code. Alte Einladungen verfallen."""
    code = secrets.token_urlsafe(18)
    with _sperre:
        liste = _lies()
        b = _finde(liste, bid)
        b["einladung"] = {"pruef": _pruef(code), "bis": int(time.time()) + EINLADUNG_GUELTIG}
        _schreibe(liste)
    return code


def einloesen(code, info="", adresse=""):
    """Einladung → dauerhafter Zugang für dieses Gerät (Text fürs Cookie), sonst None."""
    if not code or len(code) > 100:
        return None
    p = _pruef(code)
    with _sperre:
        liste = _lies()
        for b in liste:
            e = b.get("einladung") or {}
            if secrets.compare_digest(e.get("pruef", ""), p) and e.get("bis", 0) >= time.time():
                b.pop("einladung", None)                      # nur einmal benutzbar
                zugang = secrets.token_urlsafe(32)
                jetzt = int(time.time())
                b.setdefault("geraete", []).append({"id": uuid.uuid4().hex[:8], "pruef": _pruef(zugang),
                                                    "info": str(info)[:80], "erstellt": jetzt, "zuletzt": jetzt,
                                                    "adresse": str(adresse)[:80]})
                b["geraete"] = b["geraete"][-MAX_GERAETE:]
                _schreibe(liste)
                return zugang
    return None




def pruefe(zugang):
    """Cookie-Text → {id, name, darf_bearbeiten, geraet} oder None."""
    if not zugang or len(zugang) > 100:
        return None
    p = _pruef(zugang)
    with _sperre:
        try:
            liste = _lies()
        except BenutzerFehler:
            return None
        for b in liste:
            for g in b.get("geraete", []):
                if secrets.compare_digest(g.get("pruef", ""), p):
                    jetzt = int(time.time())
                    if jetzt - g.get("zuletzt", 0) > ZULETZT_SCHREIBEN:
                        g["zuletzt"] = jetzt
                        einstellungen.speichere_json(DATEI, {"version": 1, "benutzer": liste})
                    return {"id": b["id"], "name": b["name"], "darf_bearbeiten": bool(b.get("darf_bearbeiten")),
                            "geraet": g["id"]}
    return None


def abmelden(zugang):
    """Das eigene Gerät abmelden (Knopf „Abmelden“ auf dem Handy)."""
    p = _pruef(zugang or "")
    with _sperre:
        liste = _lies()
        for b in liste:
            vorher = len(b.get("geraete", []))
            b["geraete"] = [g for g in b.get("geraete", []) if g.get("pruef") != p]
            if len(b["geraete"]) != vorher:
                _schreibe(liste)
                return
