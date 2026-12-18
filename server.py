#!/usr/bin/env python3
"""Gemeinde-Übersetzer – lokaler Server.

Start:  python3 server.py          → http://127.0.0.1:8765
Nur Python-Standardbibliothek.

Am Laptop selbst (127.0.0.1) darf man alles (Einstellungen zusätzlich mit Admin-PIN). Andere Geräte im Netz
(Handys, Tablets) brauchen eine Anmeldung per QR-Code (siehe backend/benutzer.py) und dürfen dann nachschlagen
und übersetzen – mit dem Recht „bearbeiten“ auch Glossar und Lieder ändern. Ohne Anmeldung sehen sie nur
die Seite „Bitte anmelden“. Ganz abschalten: "netzwerk_aus": true in config.json.
"""
import http.cookies
import json
import ipaddress
import mimetypes
import os
import socket
import shutil
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import threading

from backend import (benutzer, bibel, bibelsuche, deepl, einstellungen, glossar, glossar_import, hoeren, lieder,
                     lokal, qr, sicherung, uebersetzen)

PORT = int(os.environ.get("GU_PORT") or einstellungen.lade().get("port") or 8765)
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
MAX_BODY = 16 * 1024 * 1024   # Glossar-Import: 10-MB-Datei als Base64
LOKAL = ("127.0.0.1", "::1", "::ffff:127.0.0.1")
COOKIE = "gu_zugang"
# Was angemeldete Geräte im Netz dürfen (alles andere nur am Laptop selbst):
NETZ_POST = ("/api/translate", "/api/wort", "/api/bibel/zitate", "/api/abmelden")
NETZ_GET_VERBOTEN = ("/api/einstellungen", "/api/sicherung", "/api/benutzer", "/api/papierkorb",
                     "/api/lieder/papierkorb")


def netz_frei():
    return not einstellungen.lade().get("netzwerk_aus")


def eigene_adresse():
    """IP-Adresse dieses Laptops im (Gemeinde-)Netz, z. B. 192.168.1.20 – oder None.
    Mit der Umgebungsvariable GU_ADRESSE lässt sie sich fest vorgeben."""
    if os.environ.get("GU_ADRESSE"):
        return os.environ["GU_ADRESSE"]
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))   # schickt nichts, wählt nur die passende Netzwerkkarte
            ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def ist_ip(text):
    try:
        ipaddress.ip_address(text)
        return True
    except ValueError:
        return False


class Handler(BaseHTTPRequestHandler):
    server_version = "GemeindeUebersetzer"

    # ------------------------------------------------------------ Hilfen
    def log_message(self, fmt, *args):  # nur Fehler ins Journal schreiben
        if args and str(args[1] if len(args) > 1 else "").startswith(("4", "5")):
            sys.stderr.write("%s %s\n" % (self.command, fmt % args))

    def sende_json(self, daten, status=200, kopf=None):
        body = json.dumps(daten, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        for k, v in (kopf or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def sende_strom(self, erzeuge):
        """Antwort Zeile für Zeile (NDJSON), damit der Text beim Entstehen sichtbar wird."""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def schreibe(d):
            try:
                self.wfile.write(json.dumps(d, ensure_ascii=False).encode("utf-8") + b"\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass  # Seite wurde geschlossen oder neu übersetzt

        try:
            erzeuge(schreibe)
        except Exception as e:  # nie mit halber Antwort hängen bleiben
            sys.stderr.write(f"Übersetzen fehlgeschlagen: {e!r}\n")
            schreibe({"fehler": "Unerwarteter Fehler beim Übersetzen. Bitte nochmal versuchen."})

    def fehler(self, meldung, status=400):
        self.sende_json({"fehler": meldung}, status)

    def vom_laptop(self):
        return self.client_address[0] in LOKAL

    def erlaubt(self):
        """Schutz: Nur Anfragen von der eigenen Seite (nicht von fremden Webseiten im Browser).

        Im Netz freigegeben gilt als Adresse nur eine IP (http://192.168.…:8765) oder <rechnername>.local –
        nie ein beliebiger Name. Das verhindert, dass eine fremde Webseite über einen eigenen Namen, der auf
        diesen Laptop zeigt („DNS-Rebinding“), an die Daten kommt."""
        host = urlparse("//" + (self.headers.get("Host") or "")).hostname or ""
        if host in ("127.0.0.1", "localhost", "::1"):
            ok = self.vom_laptop()
        else:
            ok = netz_frei() and (ist_ip(host) or host == socket.gethostname().lower() + ".local")
        if not ok:
            return False
        herkunft = self.headers.get("Origin")
        if herkunft and urlparse(herkunft).hostname != host:
            return False
        return True

    def zugang(self):
        """Text des Anmelde-Cookies (oder "")."""
        try:
            c = http.cookies.SimpleCookie(self.headers.get("Cookie") or "")
            return c[COOKIE].value if COOKIE in c else ""
        except http.cookies.CookieError:
            return ""

    def angemeldet(self):
        """Angemeldeter Benutzer dieses Geräts (Handy) oder None. Einmal pro Anfrage nachsehen."""
        if not hasattr(self, "_benutzer"):
            self._benutzer = benutzer.pruefe(self.zugang())
        return self._benutzer

    def verweigert(self, pfad, methode):
        """None = erlaubt, sonst (status, meldung). Am Laptop ist alles erlaubt."""
        if self.vom_laptop() or not pfad.startswith("/api/"):
            return None
        b = self.angemeldet()
        if not b:
            return 401, "Bitte zuerst am Übersetzer-Laptop per QR-Code anmelden (☰ Menü → 👥 Benutzer & Handys)."
        if methode == "GET":
            return (403, "Das geht nur am Übersetzer-Laptop selbst.") if pfad.startswith(NETZ_GET_VERBOTEN) else None
        if methode == "POST" and pfad in NETZ_POST:
            return None
        if b["darf_bearbeiten"]:
            if methode == "POST" and (pfad in ("/api/glossary", "/api/lieder")
                                      or (pfad.startswith(("/api/lieder/", "/api/glossary/"))
                                          and pfad.endswith("/wiederherstellen"))):
                return None
            if methode in ("PUT", "DELETE") and pfad.startswith(("/api/glossary/", "/api/lieder/")):
                return None
        return 403, ("Das geht nur am Übersetzer-Laptop selbst." if b["darf_bearbeiten"] else
                     "Ändern darfst du hier nicht – nur nachschlagen und übersetzen. (Der Admin kann dir das Recht "
                     "„bearbeiten“ geben.)")

    def pruefe_zugriff(self, methode):
        nein = self.verweigert(urlparse(self.path).path, methode)
        if nein:
            self.sende_json({"fehler": nein[1], "anmelden": nein[0] == 401}, nein[0])
            return False
        return True

    def lies_json(self):
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            raise ValueError("Content-Type muss application/json sein.")
        laenge = int(self.headers.get("Content-Length") or 0)
        if laenge > MAX_BODY:
            raise ValueError("Anfrage zu groß.")
        daten = json.loads(self.rfile.read(laenge).decode("utf-8") or "{}")
        if not isinstance(daten, dict):
            raise ValueError("Ungültige Anfrage.")
        return daten

    # ------------------------------------------------------------ GET
    def do_GET(self):
        if not self.erlaubt():
            return self.fehler("Nicht erlaubt.", 403)
        url = urlparse(self.path)
        if url.path == "/anmelden":
            return self.anmelden(parse_qs(url.query).get("t", [""])[0])
        if not self.pruefe_zugriff("GET"):
            return
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/api/bibel":
                if "stelle" in q:
                    return self.sende_json(bibel.nachschlagen(q["stelle"]))
                return self.sende_json(bibel.nachschlagen(buch=int(q["buch"]), kap=int(q["kapitel"])))
            if url.path == "/api/bibel/suche":
                return self.sende_json(bibelsuche.suche(q.get("q", "")[:500]))
            if url.path == "/api/buecher":
                return self.sende_json(bibel.buecherliste())
            if url.path == "/api/status":
                return self.sende_json(self.status())
            if url.path == "/api/usage":
                return self.sende_json(dict(deepl.verbrauch(), deepl=bool(einstellungen.deepl_schluessel()),
                                        lokal=lokal.server_liste()))
            if url.path == "/api/einstellungen":
                # Der Schlüssel selbst verlässt den Server nie.
                return self.sende_json({
                    "schluessel_gesetzt": bool(einstellungen.deepl_schluessel()),
                    "deepl": deepl.verbrauch(),
                    "llm_server": einstellungen.lade().get("llm_server", ""),
                    "whisper_server": einstellungen.lade().get("whisper_server", ""),
                    "rechner_namen": einstellungen.lade().get("rechner_namen") or {},
                    "pin_gesetzt": einstellungen.pin_gesetzt(),
                })
            if url.path == "/api/glossary":
                return self.sende_json(glossar.alle())
            if url.path == "/api/lieder":
                return self.sende_json(lieder.suche_lokal(q.get("q", "")))
            if url.path in ("/api/papierkorb", "/api/lieder/papierkorb"):
                return self.sende_json({
                    "lieder": sorted(lieder.alle(papierkorb=True), key=lambda l: -l.get("geloescht", 0)),
                    "glossar": glossar.papierkorb()})
            if url.path == "/api/sicherung":
                return self.sende_json({"usb": [s["name"] for s in sicherung.usb_sticks()],
                                        "letzte": sicherung.letzte_aussensicherung(),
                                        "lieder": len(lieder.alle()), "glossar": len(glossar.alle())})
            if url.path == "/api/sicherung/export":
                inhalt = sicherung_inhalt()
                einstellungen.setze(letzte_aussensicherung=int(time.time()))
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition",
                                 f'attachment; filename="gemeinde-uebersetzer-sicherung-{time.strftime("%Y-%m-%d")}.json"')
                self.send_header("Content-Length", str(len(inhalt)))
                self.end_headers()
                return self.wfile.write(inhalt)
            if url.path == "/api/lieder/online":
                return self.sende_json(lieder.suche_online(q.get("q", ""), q.get("art", "titlu"), q.get("quelle", "rc")))
            if url.path == "/api/lieder/link":
                lid = lieder.id_aus_link(q.get("url", ""))
                if not lid:
                    return self.fehler("Diesen Link kenne ich nicht. Es gehen Links von resursecrestine.ro, "
                                       "versuricrestine.ro und melodia.ro.")
                return self.sende_json(lieder.hole_online(lid))
            if url.path.startswith("/api/lieder/online/"):
                return self.sende_json(lieder.hole_online(url.path.rsplit("/", 1)[1]))
            if url.path.startswith("/api/"):
                return self.fehler("Unbekannte Adresse.", 404)
            return self.statische_datei(url.path)
        except lieder.LiederFehler as e:
            return self.fehler(e.meldung, e.status)
        except glossar.GlossarFehler as e:
            return self.fehler(str(e), 400)
        except bibel.StellenFehler as e:
            return self.fehler(str(e), 400)
        except (KeyError, ValueError):
            return self.fehler("Ungültige Anfrage.", 400)

    def statische_datei(self, pfad):
        if pfad in ("", "/"):
            pfad = "/index.html"
        if pfad == "/index.html" and not self.vom_laptop() and not self.angemeldet():
            pfad = "/anmelden.html"   # Handy ohne Anmeldung: nur der Hinweis „QR-Code scannen“
        voll = os.path.realpath(os.path.join(WEB, pfad.lstrip("/")))
        if not voll.startswith(os.path.realpath(WEB) + os.sep) or not os.path.isfile(voll):
            return self.fehler("Nicht gefunden.", 404)
        typ = mimetypes.guess_type(voll)[0] or "application/octet-stream"
        if typ.startswith("text/") or typ in ("application/javascript", "application/json"):
            typ += "; charset=utf-8"
        with open(voll, "rb") as f:
            inhalt = f.read()
        self.send_response(200)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(inhalt)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(inhalt)

    # ------------------------------------------------------------ POST
    def do_POST(self):
        if not self.erlaubt():
            return self.fehler("Nicht erlaubt.", 403)
        if not self.pruefe_zugriff("POST"):
            return
        if urlparse(self.path).path == "/api/hoeren":
            return self.hoeren()
        try:
            daten = self.lies_json()
            if self.path == "/api/translate":
                return self.sende_strom(lambda schreibe: uebersetzen.uebersetze(
                    daten.get("text"), daten.get("ziel"), bool(daten.get("von_hand")), schreibe))
            if self.path == "/api/wort":
                return self.sende_json(self.wort(daten))
            if self.path == "/api/lieder":
                return self.sende_json(lieder.speichern(daten))
            if self.path.startswith("/api/glossary/") and self.path.endswith("/wiederherstellen"):
                return self.sende_json(glossar.wiederherstellen(self.path.split("/")[3]))
            if self.path == "/api/sicherung/usb":
                try:
                    return self.sende_json({"datei": sicherung.auf_usb(str(daten.get("stick") or ""), sicherung_inhalt())})
                except OSError as e:
                    return self.fehler(f"Konnte nicht auf den USB-Stick schreiben: {e.strerror or e}")
            if self.path.startswith("/api/lieder/") and self.path.endswith("/wiederherstellen"):
                return self.sende_json(lieder.wiederherstellen(self.path.split("/")[3]))
            if self.path == "/api/sicherung/import":
                if daten.get("art") != "gemeinde-uebersetzer-sicherung":
                    # auch ein reines Glossar-Backup annehmen
                    return self.sende_json({"glossar": glossar.importieren(daten), "lieder": 0})
                return self.sende_json({"glossar": glossar.importieren({"eintraege": daten.get("glossar") or []}),
                                        "lieder": lieder.importieren(daten.get("lieder") or [])})
            if self.path == "/api/bibel/zitate":
                return self.sende_json(bibelsuche.erkenne_zitate(str(daten.get("text") or "")[:20000]))
            if self.path == "/api/beenden":   # starten.py --stopp (nur am Laptop, siehe verweigert())
                self.sende_json({"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if self.path == "/api/abmelden":
                benutzer.abmelden(self.zugang())
                return self.sende_json({"ok": True}, kopf={"Set-Cookie": f"{COOKIE}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax"})
            if self.path == "/api/benutzer":
                return self.sende_json(self.benutzer_verwalten(daten))
            if self.path == "/api/oeffnen":
                return self.sende_json(self.oeffnen(str(daten.get("url") or "")))
            if self.path == "/api/einstellungen/entsperren":
                self.pin_pruefen(daten)
                return self.sende_json({"ok": True})
            if self.path == "/api/einstellungen":
                return self.einstellungen_speichern(daten)
            if self.path == "/api/glossary":
                return self.sende_json(glossar.hinzufuegen(daten), 201)
            if self.path == "/api/glossary/vorschau":   # Datei/Text lesen, noch nichts übernehmen
                try:
                    return self.sende_json(glossar_import.vorschau(str(daten.get("name") or ""), daten.get("text"),
                                                                   daten.get("base64")))
                except glossar_import.ImportFehler as e:
                    return self.fehler(str(e))
            if self.path == "/api/glossary/import":     # die in der Vorschau ausgewählten Einträge
                return self.sende_json(glossar.importieren(daten))
            return self.fehler("Unbekannte Adresse.", 404)
        except deepl.UebersetzungsFehler as e:
            return self.fehler(e.meldung, e.status)
        except lieder.LiederFehler as e:
            return self.fehler(e.meldung, e.status)
        except benutzer.BenutzerFehler as e:
            return self.fehler(str(e))
        except PermissionError as e:
            return self.fehler(str(e), 403)
        except (ValueError, UnicodeDecodeError) as e:  # GlossarFehler ist auch ein ValueError
            return self.fehler(str(e) or "Ungültige Anfrage.")

    def wort(self, daten):
        """Ein Wort unter der Maus: Bedeutung im Satz (Sprachmodell, sonst DeepL)."""
        wort = str(daten.get("wort") or "").strip()[:60]
        satz = str(daten.get("satz") or "").strip()[:400] or wort
        quelle = "de" if daten.get("sprache") == "de" else "ro"
        ziel = "ro" if quelle == "de" else "de"
        if not wort:
            raise ValueError("Kein Wort.")
        if lokal.eingerichtet():
            try:
                return dict(lokal.wort(wort, satz, quelle, ziel), quelle=quelle)
            except lokal.LokalFehler as e:
                if e.status != 503 or not einstellungen.deepl_schluessel():
                    return {"uebersetzung": None, "fehler": e.meldung, "quelle": quelle}
        if einstellungen.deepl_schluessel():
            try:
                r = deepl.uebersetze(wort, ziel.upper())
                return {"uebersetzung": r["text"], "grundform": None, "modell": "DeepL", "quelle": quelle}
            except deepl.UebersetzungsFehler as e:
                return {"uebersetzung": None, "fehler": e.meldung, "quelle": quelle}
        return {"uebersetzung": None, "fehler": "Kein Übersetzer eingerichtet.", "quelle": quelle}

    def anmelden(self, code):
        """QR-Code gescannt: Einladung einlösen → dauerhaftes Cookie fürs Handy → zur App."""
        zugang = benutzer.einloesen(code, info=(self.headers.get("User-Agent") or "")[:80],
                                    adresse=self.headers.get("Host") or "")
        self.send_response(303)
        if zugang:
            self.send_header("Set-Cookie", f"{COOKIE}={zugang}; Max-Age={2 * 365 * 86400}; Path=/; HttpOnly; SameSite=Lax")
            self.send_header("Location", "/")
        else:
            self.send_header("Location", "/anmelden.html?abgelaufen")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def benutzer_verwalten(self, daten):
        """Nur am Laptop, mit Admin-PIN: Benutzer anlegen, QR-Code zeigen, Rechte ändern, abmelden, löschen."""
        self.pin_pruefen(daten)
        aktion, bid = daten.get("aktion"), str(daten.get("id") or "")
        if aktion == "anlegen":
            bid = benutzer.anlegen(daten.get("name"), daten.get("darf_bearbeiten"))["id"]
            aktion = "einladen"
        if aktion == "einladen":
            ip = eigene_adresse()
            if not ip:
                raise benutzer.BenutzerFehler("Der Laptop ist mit keinem Netzwerk verbunden – erst ins WLAN, dann "
                                              "den QR-Code zeigen.")
            if not netz_frei():
                raise benutzer.BenutzerFehler("Der Zugang übers Netz ist abgeschaltet (netzwerk_aus in config.json).")
            url = f"http://{ip}:{PORT}/anmelden?t={benutzer.einladen(bid)}"
            return {"id": bid, "url": url, "svg": qr.svg(url), "minuten": benutzer.EINLADUNG_GUELTIG // 60,
                    "benutzer": benutzer.alle(), "adresse": f"{ip}:{PORT}"}
        if aktion == "aendern":
            benutzer.aendern(bid, daten.get("name"), daten.get("darf_bearbeiten"))
        elif aktion == "abmelden":
            benutzer.geraet_abmelden(bid, str(daten.get("geraet") or "") or None)
        elif aktion == "loeschen":
            benutzer.loeschen(bid)
        elif aktion != "liste":
            raise ValueError("Unbekannte Aktion.")
        ip = eigene_adresse()
        return {"benutzer": benutzer.alle(), "adresse": f"{ip}:{PORT}" if ip else ""}

    def oeffnen(self, url):
        """Im App-Fenster (Vollbild ohne Browserleiste) fremde Seiten im normalen Browser öffnen."""
        teile = urlparse(url)
        if teile.scheme not in ("http", "https") or not teile.netloc or len(url) > 2000 \
                or any(z.isspace() or ord(z) < 32 for z in url):
            raise ValueError("Diese Adresse kann ich nicht öffnen.")
        if sys.platform == "win32":
            os.startfile(url)   # Standard-Browser von Windows
            return {"ok": True}
        programm = shutil.which("xdg-open") or shutil.which("open")
        if not programm:
            raise ValueError("Kein Programm zum Öffnen von Webseiten gefunden.")
        subprocess.Popen([programm, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True}

    def hoeren(self):
        """Ein Audio-Stück (WAV im Body) → erkannter Text."""
        try:
            if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "audio/wav":
                raise hoeren.HoerFehler("Content-Type muss audio/wav sein.", 400)
            laenge = int(self.headers.get("Content-Length") or 0)
            if laenge > hoeren.MAX_AUDIO:
                raise hoeren.HoerFehler("Das Audio-Stück ist zu lang.", 400)
            q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
            return self.sende_json(hoeren.erkenne(self.rfile.read(laenge), q.get("sprache", "auto")))
        except hoeren.HoerFehler as e:
            return self.fehler(e.meldung, e.status)

    def status(self):
        """Wer würde jetzt übersetzen? Für die Anzeige oben rechts."""
        aktiv = None
        if lokal.eingerichtet():
            try:
                adresse, modell = lokal.waehle_server()
                aktiv = {"art": "lokal", "modell": modell, "name": einstellungen.rechner_name(adresse)}
            except lokal.LokalFehler:
                pass
        if aktiv is None and einstellungen.deepl_schluessel():
            aktiv = {"art": "deepl", "name": "DeepL", "modell": deepl.verbrauch()["tarif"]}
        hoeren_status = hoeren_name = None
        if hoeren.eingerichtet():
            try:
                hoeren_name = einstellungen.rechner_name(hoeren.waehle_server())
                hoeren_status = "bereit"
            except hoeren.HoerFehler:
                hoeren_status = "nicht erreichbar"
        b = None if self.vom_laptop() else self.angemeldet()
        return {"aktiv": aktiv, "lokal_eingerichtet": lokal.eingerichtet(), "verbrauch": deepl.verbrauch(),
                "hoeren": hoeren_status, "hoeren_name": hoeren_name, "fern": not self.vom_laptop(),
                "nur_lesen": not self.vom_laptop() and not (b and b["darf_bearbeiten"]),
                "benutzer": b and b["name"]}

    # ------------------------------------------------------------ Einstellungen (Admin-PIN)
    def pin_pruefen(self, daten):
        if not einstellungen.pin_gesetzt():
            raise PermissionError("Es ist noch kein Admin-PIN festgelegt.")
        if not einstellungen.pruefe_pin(str(daten.get("pin") or "")):
            time.sleep(1.5)  # bremst Durchprobieren
            raise PermissionError("Falscher PIN.")

    def einstellungen_speichern(self, daten):
        neuer_pin = str(daten.get("neuer_pin") or "")
        if einstellungen.pin_gesetzt():
            self.pin_pruefen(daten)
        elif not neuer_pin:
            raise PermissionError("Bitte zuerst einen Admin-PIN festlegen.")
        if neuer_pin and not 4 <= len(neuer_pin) <= 64:
            return self.fehler("Der PIN muss mindestens 4 Zeichen haben.")
        schluessel = "".join(str(daten.get("deepl_key") or "").split())
        if schluessel:  # erst prüfen, dann alles zusammen speichern
            problem = deepl.pruefe_zugang(schluessel)
            if problem:
                return self.fehler(problem)
        limit = None
        if str(daten.get("deepl_limit") or "").strip():
            try:
                limit = int(str(daten["deepl_limit"]).replace(".", "").replace(" ", ""))
            except ValueError:
                return self.fehler("Das DeepL-Monatslimit muss eine Zahl sein (z. B. 500000).")
            if not 0 <= limit <= 100_000_000:
                return self.fehler("Das DeepL-Monatslimit sieht falsch aus.")
        if "llm_server" in daten:
            zeilen = [z.strip() for z in str(daten.get("llm_server") or "").splitlines() if z.strip()]
            for z in zeilen:
                t = z.split()
                if len(t) != 2 or not t[0].startswith(("http://", "https://")):
                    return self.fehler(f"Diese Zeile verstehe ich nicht: „{z}“. Format: http://ADRESSE:11434 MODELL")
            for z in zeilen:   # Tippfehler im Modellnamen gleich hier melden, nicht erst im Gottesdienst
                adresse, modell = z.split()
                vorhanden = lokal.fehlendes_modell(adresse.rstrip("/"), modell)
                if vorhanden is not None:
                    return self.fehler(f"Das Modell „{modell}“ gibt es auf {adresse} nicht. Dort installiert: "
                                       f"{', '.join(vorhanden) or 'keins'}. Einen Namen für die Anzeige bitte "
                                       "unten bei „Anzeigename“ eintragen, nicht hinter das Modell.")
            einstellungen.setze(llm_server="\n".join(zeilen))
        if "whisper_server" in daten:
            zeilen = [z.strip().rstrip("/") for z in str(daten.get("whisper_server") or "").splitlines() if z.strip()]
            for z in zeilen:
                if not z.startswith(("http://", "https://")) or " " in z:
                    return self.fehler(f"Diese Zeile verstehe ich nicht: „{z}“. Format: http://ADRESSE:8080")
            einstellungen.setze(whisper_server="\n".join(zeilen))
        if "rechner_namen" in daten:
            roh = daten.get("rechner_namen") or {}
            if not isinstance(roh, dict):
                return self.fehler("Die Anzeigenamen sind ungültig.")
            einstellungen.setze(rechner_namen={str(h).strip().lower()[:100]: " ".join(str(n).split())[:30]
                                               for h, n in roh.items() if str(h).strip() and str(n).strip()})
        if neuer_pin:
            einstellungen.setze_pin(neuer_pin)
        if schluessel:
            einstellungen.setze(deepl_key=schluessel)
        if daten.get("deepl_entfernen") is True:
            einstellungen.setze(deepl_key="")
        if limit is not None:
            einstellungen.setze(deepl_limit=limit)
        return self.sende_json({"ok": True})

    # ------------------------------------------------------------ PUT / DELETE (Glossar)
    def _eintrag_id(self):
        if not self.path.startswith("/api/glossary/"):
            return None
        eid = self.path[len("/api/glossary/"):]
        return eid if eid.isalnum() else None

    def do_PUT(self):
        if not self.erlaubt():
            return self.fehler("Nicht erlaubt.", 403)
        if not self.pruefe_zugriff("PUT"):
            return
        eid = self._eintrag_id()
        if not eid:
            return self.fehler("Unbekannte Adresse.", 404)
        try:
            return self.sende_json(glossar.aendern(eid, self.lies_json()))
        except (ValueError, UnicodeDecodeError) as e:
            return self.fehler(str(e) or "Ungültige Anfrage.")

    def do_DELETE(self):
        if not self.erlaubt():
            return self.fehler("Nicht erlaubt.", 403)
        if not self.pruefe_zugriff("DELETE"):
            return
        if self.path.startswith("/api/papierkorb/"):   # endgültig löschen (nur am Laptop)
            teile = self.path.split("/")
            try:
                if len(teile) == 5 and teile[3] == "lieder":
                    lieder.endgueltig_loeschen(teile[4])
                elif len(teile) == 5 and teile[3] == "glossar":
                    glossar.endgueltig_loeschen(teile[4])
                else:
                    return self.fehler("Unbekannte Adresse.", 404)
                return self.sende_json({"ok": True})
            except lieder.LiederFehler as e:
                return self.fehler(e.meldung, e.status)
            except glossar.GlossarFehler as e:
                return self.fehler(str(e))
        if self.path.startswith("/api/lieder/"):
            try:
                lieder.loeschen(self.path.rsplit("/", 1)[1])
                return self.sende_json({"ok": True})
            except lieder.LiederFehler as e:
                return self.fehler(e.meldung, e.status)
        eid = self._eintrag_id()
        if not eid:
            return self.fehler("Unbekannte Adresse.", 404)
        try:
            glossar.loeschen(eid)
            return self.sende_json({"ok": True})
        except glossar.GlossarFehler as e:
            return self.fehler(str(e))


def sicherung_inhalt():
    """Glossar + alle Lieder (inkl. Papierkorb) als eine Datei – für USB-Stick oder Download."""
    return json.dumps({"art": "gemeinde-uebersetzer-sicherung", "version": 1,
                       "exportiert": time.strftime("%Y-%m-%d %H:%M"),
                       "glossar": glossar.alle(), "lieder": lieder.exportieren()},
                      ensure_ascii=False, indent=2).encode("utf-8")


def main():
    # Datenordner gelöscht oder kaputt? Dann vor allem anderen aus den Sicherungen zurückholen
    # (sonst würde das Glossar still durch das leere Start-Glossar ersetzt).
    for pfad, namen in ((glossar.DATEI, ("glossar", "glossary")), (lieder.DATEI, ("lieder",)),
                        (benutzer.DATEI, ("benutzer",))):
        sicherung.wiederherstellen_falls_noetig(pfad, namen)
    for pfad in (glossar.DATEI, lieder.DATEI, benutzer.DATEI):
        sicherung.nach_dem_schreiben(pfad)   # Spiegel auf den aktuellen Stand bringen
    try:
        bibel.bibel("ro"), bibel.bibel("de")  # vorab laden, damit die erste Suche schnell ist
    except OSError as e:
        sys.exit(f"Bibeldaten fehlen: {e}")
    threading.Thread(target=bibelsuche.vorbereiten, daemon=True).start()  # Suchindex im Hintergrund
    host = "0.0.0.0" if netz_frei() else "127.0.0.1"
    ThreadingHTTPServer.allow_reuse_address = True
    for versuch in range(20):   # nach einem Selbst-Neustart kann der Port kurz noch belegt sein
        try:
            server = ThreadingHTTPServer((host, PORT), Handler)
            break
        except OSError as e:
            if versuch == 19:
                sys.exit(f"Port {PORT} ist belegt oder nicht verfügbar ({e}). Läuft der Übersetzer schon?")
            time.sleep(0.5)
    print(f"Gemeinde-Übersetzer läuft auf http://127.0.0.1:{PORT}  (Beenden mit Strg+C)", flush=True)
    if host != "127.0.0.1":
        print(f"Handys im Netz (nur mit QR-Code-Anmeldung): http://{eigene_adresse() or '<IP dieses Laptops>'}:{PORT}",
              flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
