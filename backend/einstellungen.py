"""Einstellungen in ~/.config/gemeinde-uebersetzer/config.json (nie im Programmordner)."""
import hashlib
import hmac
import json
import os
import sys
import tempfile
from urllib.parse import urlparse

def _datenordner():
    """Wo die eigenen Daten liegen – dort, wo das jeweilige System es für Programme vorsieht:
    Linux ~/.config/gemeinde-uebersetzer · Windows %APPDATA%\\Gemeinde-Uebersetzer ·
    Mac ~/Library/Application Support/Gemeinde-Uebersetzer. Gibt es schon einen Ordner aus einer
    früheren Version unter ~/.config, wird der weiterbenutzt."""
    if os.environ.get("GU_CONFIG_DIR"):
        return os.environ["GU_CONFIG_DIR"]
    linux = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "gemeinde-uebersetzer")
    if sys.platform.startswith("linux") or os.path.isdir(linux):
        return linux
    if sys.platform == "win32":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Gemeinde-Uebersetzer")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Gemeinde-Uebersetzer")
    return linux


ORDNER = _datenordner()
DATEI = os.path.join(ORDNER, "config.json")


def lade():
    try:
        with open(DATEI, encoding="utf-8") as f:
            daten = json.load(f)
        return daten if isinstance(daten, dict) else {}
    except (OSError, ValueError):
        return {}


def speichere_json(pfad, daten):
    """Schreibt sicher: erst in eine Hilfsdatei, dann umbenennen (kein halbes File bei Stromausfall)."""
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(pfad), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, pfad)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def setze(**werte):
    daten = lade()
    daten.update(werte)
    speichere_json(DATEI, daten)


def rechner_name(adresse):
    """Anzeigename für einen KI-Rechner (oben rechts im Programm), je Rechner einstellbar unter ⚙ Einstellungen
    („rechner_namen“: {Rechner: Name}). Gilt für alles auf diesem Rechner (Übersetzung und Spracherkennung).
    Ohne eigenen Namen: „dieser Laptop“ bzw. „KI-PC“."""
    host = (urlparse(adresse).hostname or "").lower()
    namen = lade().get("rechner_namen")
    if isinstance(namen, dict) and str(namen.get(host) or "").strip():
        return str(namen[host]).strip()[:30]
    return "dieser Laptop" if host in ("127.0.0.1", "localhost", "::1") else "KI-PC"


def deepl_schluessel():
    """DeepL-API-Schlüssel (Free endet auf „:fx“, Pro ohne) oder ""."""
    return "".join(str(lade().get("deepl_key") or "").split())


# ------------------------------------------------------------ Admin-PIN
# Schützt die Einstellungen (Server, DeepL-Schlüssel) vor normalen Nutzern.
# Gespeichert wird nur ein Hash, nie der PIN selbst.


def _hash(pin, salz):
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salz, 200_000).hex()


def pin_gesetzt():
    return bool(lade().get("admin_pin"))


def pruefe_pin(pin):
    gespeichert = lade().get("admin_pin")
    if not gespeichert or not isinstance(pin, str):
        return False
    try:
        return hmac.compare_digest(_hash(pin, bytes.fromhex(gespeichert["salz"])), gespeichert["hash"])
    except (KeyError, ValueError, TypeError):
        return False


def setze_pin(pin):
    salz = os.urandom(16)
    setze(admin_pin={"salz": salz.hex(), "hash": _hash(pin, salz)})
