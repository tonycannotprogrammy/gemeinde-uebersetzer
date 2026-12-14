"""Daten sicher aufbewahren: Glossar, Lieder und Benutzer.

Drei Schutzschichten (wie es Apps machen – man soll seine Daten nicht aus Versehen verlieren können):

1. Sofort speichern, sicher schreiben: Jede Änderung landet direkt auf der Festplatte, erst in einer
   Hilfsdatei, dann umbenannt (einstellungen.speichere_json) – auch ein Stromausfall hinterlässt nie eine halbe Datei.
2. Tagesstände: Vor dem ersten Schreiben eines Tages wird der bisherige Stand aufgehoben
   (<ordner>/sicherungen/<name>-JJJJ-MM-TT.json, die letzten MAX_TAGE Tage).
3. Spiegel an einem ZWEITEN Ort (~/.local/share/gemeinde-uebersetzer-sicherung/): nach jedem Speichern der
   aktuelle Stand, dazu ebenfalls die Tagesstände. Wird der Datenordner gelöscht oder beschädigt, holt sich das
   Programm beim nächsten Start alles von selbst zurück (wiederherstellen_falls_noetig).

Gegen einen kaputten Laptop hilft trotzdem nur eine Kopie woanders: ☰ Menü → „Alles sichern“ (USB-Stick).
"""
import glob
import json
import os
import shutil
import sys
import time

from . import einstellungen

MAX_TAGE = 60


def ordner():
    return os.path.join(einstellungen.ORDNER, "sicherungen")


def spiegel():
    """Zweiter Ort für Sicherungen – bewusst NICHT im Datenordner."""
    if os.environ.get("GU_CONFIG_DIR"):   # Tests / eigene Installationen: daneben, nie im echten Benutzerordner
        return os.environ["GU_CONFIG_DIR"].rstrip("/\\") + "-spiegel"
    linux = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
                         "gemeinde-uebersetzer-sicherung")
    if sys.platform.startswith("linux") or os.path.isdir(linux):
        return linux
    if sys.platform == "win32":
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Gemeinde-Uebersetzer-Sicherung")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Gemeinde-Uebersetzer-Sicherung")
    return linux


def _kopiere(quelle, ziel):
    os.makedirs(os.path.dirname(ziel), mode=0o700, exist_ok=True)
    tmp = ziel + ".tmp"
    shutil.copy2(quelle, tmp)
    os.chmod(tmp, 0o600)
    os.replace(tmp, ziel)


def _aufraeumen(verzeichnis, name):
    alte = sorted(glob.glob(os.path.join(verzeichnis, f"{name}-????-??-??.json")))
    for datei in alte[:-MAX_TAGE]:
        os.remove(datei)


def vor_dem_schreiben(pfad, name):
    """Tagesstand von pfad sichern (falls heute noch nicht geschehen) – im Datenordner und im Spiegel.
    Fehler hier stoppen nie das Speichern."""
    try:
        if not os.path.exists(pfad) or os.path.getsize(pfad) == 0:
            return
        heute = f"{name}-{time.strftime('%Y-%m-%d')}.json"
        for verzeichnis in (ordner(), os.path.join(spiegel(), "tage")):
            ziel = os.path.join(verzeichnis, heute)
            if not os.path.exists(ziel):
                _kopiere(pfad, ziel)
                _aufraeumen(verzeichnis, name)
    except OSError:
        pass


def nach_dem_schreiben(pfad):
    """Aktuellen Stand in den Spiegel kopieren (laufend, nach jeder Änderung)."""
    try:
        if os.path.exists(pfad):
            _kopiere(pfad, os.path.join(spiegel(), "aktuell", os.path.basename(pfad)))
    except OSError:
        pass


def _lesbar(pfad):
    try:
        with open(pfad, encoding="utf-8") as f:
            json.load(f)
        return os.path.getsize(pfad) > 0
    except (OSError, ValueError):
        return False


def wiederherstellen_falls_noetig(pfad, namen):
    """Fehlt pfad oder ist kaputt: neuesten lesbaren Stand aus Spiegel/Tagesständen zurückholen.
    namen: Dateinamen-Anfänge der Tagesstände, z. B. ("glossar", "glossary"). Gibt die Quelle zurück oder None."""
    if os.path.exists(pfad) and _lesbar(pfad):
        return None
    kandidaten = [os.path.join(spiegel(), "aktuell", os.path.basename(pfad))]
    tage = []
    for verzeichnis in (ordner(), os.path.join(spiegel(), "tage")):
        for name in namen:
            tage += glob.glob(os.path.join(verzeichnis, f"{name}-*.json"))
    kandidaten += sorted(tage, key=lambda d: os.path.getmtime(d), reverse=True)
    for quelle in kandidaten:
        if os.path.exists(quelle) and _lesbar(quelle):
            if os.path.exists(pfad):  # kaputte Datei nicht wegwerfen, sondern beiseitelegen
                os.replace(pfad, pfad + f".kaputt-{time.strftime('%Y%m%d-%H%M%S')}")
            _kopiere(quelle, pfad)
            sys.stderr.write(f"Wiederhergestellt: {pfad} aus {quelle}\n")
            return quelle
    return None


def liste():
    """[{datei, groesse, zeit}] – neueste zuerst (für die Anzeige)."""
    aus = []
    for datei in glob.glob(os.path.join(ordner(), "*.json")):
        st = os.stat(datei)
        aus.append({"datei": os.path.basename(datei), "groesse": st.st_size, "zeit": int(st.st_mtime)})
    return sorted(aus, key=lambda d: -d["zeit"])


# ------------------------------------------------------------ Kopie AUSSERHALB des Laptops (USB-Stick)
# Alles oben liegt auf derselben Festplatte. Gegen einen kaputten, gestohlenen oder neu aufgesetzten Laptop
# hilft nur eine Kopie woanders – deshalb: ein Klick schreibt direkt auf einen eingesteckten USB-Stick.

USB_ORDNER = "Gemeinde-Uebersetzer-Sicherung"


def usb_sticks():
    """Eingesteckte, beschreibbare Wechseldatenträger → [{"name", "pfad"}]."""
    if sys.platform == "win32":
        return _usb_windows()
    if sys.platform == "darwin":   # Mac: alle Laufwerke unter /Volumes außer der Systemplatte (ein Verweis auf /)
        aus = []
        for name in sorted(os.listdir("/Volumes")) if os.path.isdir("/Volumes") else []:
            pfad = os.path.join("/Volumes", name)
            if not os.path.islink(pfad) and os.path.ismount(pfad) and os.access(pfad, os.W_OK):
                aus.append({"name": name, "pfad": pfad})
        return aus
    benutzer = os.environ.get("USER") or os.path.basename(os.path.expanduser("~"))
    aus = []
    for basis in (f"/run/media/{benutzer}", f"/media/{benutzer}"):
        try:
            namen = sorted(os.listdir(basis))
        except OSError:
            continue
        for name in namen:
            pfad = os.path.join(basis, name)
            if os.path.ismount(pfad) and os.access(pfad, os.W_OK):
                aus.append({"name": name, "pfad": pfad})
    return aus


def _usb_windows():
    import ctypes
    import string
    aus = []
    maske = ctypes.windll.kernel32.GetLogicalDrives()
    for i, b in enumerate(string.ascii_uppercase):
        wurzel = f"{b}:\\"
        if maske >> i & 1 and ctypes.windll.kernel32.GetDriveTypeW(wurzel) == 2:   # 2 = Wechseldatenträger
            name = ctypes.create_unicode_buffer(261)
            ctypes.windll.kernel32.GetVolumeInformationW(wurzel, name, 261, None, None, None, None, 0)
            aus.append({"name": f"{name.value or 'USB-Stick'} ({b}:)", "pfad": wurzel})
    return aus


def auf_usb(name, inhalt):
    """inhalt (bytes) auf den Stick „name“ schreiben. Gibt den Dateipfad zurück."""
    stick = next((s for s in usb_sticks() if s["name"] == name), None)
    if not stick:
        raise OSError("Der USB-Stick ist nicht (mehr) eingesteckt.")
    ziel_ordner = os.path.join(stick["pfad"], USB_ORDNER)
    os.makedirs(ziel_ordner, exist_ok=True)
    ziel = os.path.join(ziel_ordner, f"gemeinde-uebersetzer-sicherung-{time.strftime('%Y-%m-%d-%H%M')}.json")
    with open(ziel + ".tmp", "wb") as f:
        f.write(inhalt)
        f.flush()
        os.fsync(f.fileno())   # wirklich auf den Stick, bevor jemand ihn abzieht
    os.replace(ziel + ".tmp", ziel)
    einstellungen.setze(letzte_aussensicherung=int(time.time()))
    return ziel


def letzte_aussensicherung():
    return int(einstellungen.lade().get("letzte_aussensicherung") or 0)
