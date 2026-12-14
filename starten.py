#!/usr/bin/env python3
"""Gemeinde-Übersetzer starten – für Windows und Mac (unter Linux macht das install.sh + starten.sh).

    Doppelklick auf  Windows-starten.bat  bzw.  Mac-starten.command  – oder:
    python3 starten.py                 Server starten (unsichtbar) und die App als Vollbild öffnen
    python3 starten.py --fenster       als normales Fenster statt Vollbild
    python3 starten.py --autostart an  beim Anmelden automatisch starten (aus: --autostart aus)
    python3 starten.py --stopp         Server beenden

Die App öffnet sich in Edge oder Chrome im Vollbild ohne Browserleiste (eigenes Profil), sonst in Firefox,
sonst im Standard-Browser. Schließen: Alt+F4 (Windows) bzw. ⌘Q (Mac).
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from backend import einstellungen  # noqa: E402

PORT = int(os.environ.get("GU_PORT") or einstellungen.lade().get("port") or 8765)
ADRESSE = f"http://127.0.0.1:{PORT}"
WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"


def laeuft():
    try:
        with urllib.request.urlopen(ADRESSE + "/api/buecher", timeout=1.5) as a:
            return a.status == 200
    except OSError:
        return False


def server_starten():
    """Server im Hintergrund starten (ohne Fenster) und warten, bis er antwortet."""
    if laeuft():
        return True
    os.makedirs(einstellungen.ORDNER, exist_ok=True)
    protokoll = open(os.path.join(einstellungen.ORDNER, "server.log"), "ab")
    python = sys.executable
    optionen = {"stdin": subprocess.DEVNULL, "stdout": protokoll, "stderr": protokoll, "cwd": HIER}
    if WINDOWS:
        fensterlos = os.path.join(os.path.dirname(python), "pythonw.exe")
        python = fensterlos if os.path.exists(fensterlos) else python
        optionen["creationflags"] = 0x00000008 | 0x08000000   # DETACHED_PROCESS | CREATE_NO_WINDOW
    else:
        optionen["start_new_session"] = True
    subprocess.Popen([python, os.path.join(HIER, "server.py")], **optionen)
    for _ in range(60):
        if laeuft():
            return True
        time.sleep(0.5)
    return False


def _finde(kandidaten):
    for k in kandidaten:
        if k and (os.path.isfile(k) or shutil.which(k)):
            return shutil.which(k) or k
    return None


def browser_befehl(vollbild=True):
    """Befehl, der die App ohne Browserleiste öffnet – oder None (dann Standard-Browser)."""
    url = ADRESSE + "/?app"
    profil = os.path.join(einstellungen.ORDNER, "app-profil")
    if WINDOWS:
        pf = [os.environ.get(v, "") for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
        chromium = _finde([os.path.join(p, *t) for p in pf if p for t in (
            ("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe"))])
    elif MAC:
        chromium = _finde(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                           "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"])
    else:
        chromium = _finde(["chromium", "chromium-browser", "google-chrome", "microsoft-edge"])
    if chromium:
        # Eigenes Profil: eigenes Fenster, kein Willkommen, Mikrofon (für „Live“) ohne Nachfrage nur hier
        art = ["--kiosk", url] if vollbild else ["--app=" + url, "--start-maximized"]
        return [chromium, "--user-data-dir=" + profil, "--no-first-run", "--no-default-browser-check",
                "--use-fake-ui-for-media-stream", *art]
    firefox = _finde([os.path.join(os.environ.get("PROGRAMFILES", ""), "Mozilla Firefox", "firefox.exe"),
                      "/Applications/Firefox.app/Contents/MacOS/firefox", "firefox"])
    if firefox:
        os.makedirs(profil + "-firefox", exist_ok=True)
        with open(os.path.join(profil + "-firefox", "user.js"), "w") as f:
            f.write('user_pref("browser.shell.checkDefaultBrowser", false);\n'
                    'user_pref("browser.aboutwelcome.enabled", false);\n'
                    'user_pref("media.navigator.permission.disabled", true);\n')
        return [firefox, *(["--kiosk"] if vollbild else []), "--no-remote", "--profile", profil + "-firefox", url]
    return None


def app_oeffnen(vollbild=True):
    befehl = browser_befehl(vollbild)
    if befehl:
        optionen = {"creationflags": 0x00000008} if WINDOWS else {"start_new_session": True}
        subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         **optionen)
    else:
        import webbrowser
        webbrowser.open(ADRESSE + "/?app")


# ------------------------------------------------------------ Autostart

def _autostart_windows(an):
    ordner = os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
    datei = os.path.join(ordner, "Gemeinde-Uebersetzer.bat")
    if an:
        pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        with open(datei, "w", encoding="utf-8") as f:
            f.write(f'@echo off\r\nstart "" "{pythonw if os.path.exists(pythonw) else sys.executable}" '
                    f'"{os.path.join(HIER, "starten.py")}"\r\n')
    elif os.path.exists(datei):
        os.remove(datei)
    return datei


def _autostart_mac(an):
    datei = os.path.expanduser("~/Library/LaunchAgents/org.gemeinde-uebersetzer.plist")
    if an:
        os.makedirs(os.path.dirname(datei), exist_ok=True)
        import plistlib
        with open(datei, "wb") as f:
            plistlib.dump({"Label": "org.gemeinde-uebersetzer", "RunAtLoad": True,
                           "ProgramArguments": [sys.executable, os.path.join(HIER, "starten.py")]}, f)
    elif os.path.exists(datei):
        os.remove(datei)
    return datei


def main():
    args = sys.argv[1:]
    if "--stopp" in args:
        try:
            urllib.request.urlopen(urllib.request.Request(ADRESSE + "/api/beenden", data=b"{}",
                                                          headers={"Content-Type": "application/json"}), timeout=2)
        except OSError:
            pass
        for _ in range(10):
            if not laeuft():
                break
            time.sleep(0.3)
        print("Server beendet." if not laeuft() else "Server läuft noch.")
        return
    if "--autostart" in args:
        an = (args[args.index("--autostart") + 1:] or ["an"])[0].lower() not in ("aus", "off", "nein")
        if WINDOWS:
            datei = _autostart_windows(an)
        elif MAC:
            datei = _autostart_mac(an)
        else:
            print("Unter Linux bitte  bash install.sh  benutzen – das richtet den Autostart ein.")
            return
        print(("Autostart eingeschaltet: " if an else "Autostart ausgeschaltet: ") + datei)
        return
    if not server_starten():
        print("Der Server startet nicht. Fehlerdetails: " + os.path.join(einstellungen.ORDNER, "server.log"))
        sys.exit(1)
    if "--kein-browser" in args:
        print("Server läuft: " + ADRESSE + "   Browser-Befehl: " + json.dumps(browser_befehl("--fenster" not in args)))
        return
    app_oeffnen(vollbild="--fenster" not in args and not os.environ.get("GU_FENSTER"))


if __name__ == "__main__":
    main()
