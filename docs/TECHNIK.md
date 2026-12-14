# Technik – für Interessierte und Entwickler

[← zurück zur Übersicht](../README.md)

## Aufbau

- Nur **Python-3-Standardbibliothek**, Oberfläche reines HTML/CSS/JS ohne Build-Schritt. Keine Pakete zu installieren.
- Lokal starten (zum Ausprobieren, auf jedem Rechner mit Python 3): `python3 server.py` → http://127.0.0.1:8765. Eine solche Installation hat ihre **eigenen** Daten und ihren eigenen Admin-PIN.
- Tests: `python3 -m unittest discover tests`

| Datei | Aufgabe |
|---|---|
| `server.py` | HTTP-Server, Zugriffsrechte, Routen |
| `backend/uebersetzen.py` | wählt den Übersetzer: Sprachmodell, sonst DeepL. `/api/translate` antwortet als NDJSON-Strom |
| `backend/lokal.py` | Ollama-API, Glossar-Vorgaben, „Nachbessern“, Wort-Erklärung |
| `backend/deepl.py` | DeepL Free/Pro (an der Endung `:fx` erkannt), Glossar und Namen per `tag_handling=xml` + `ignore_tags=x`, eigenes Monatslimit |
| `backend/glossar.py` | Glossar, Namen (👤), Papierkorb, Begriffe im Text finden (auch gebeugt) |
| `backend/lieder.py` | eigene Lieder + Liederseiten (siehe unten) |
| `backend/hoeren.py` | whisper.cpp (`POST /inference`, WAV 16 kHz mono); nur 👤-Namen als `prompt`, `ohne_echo()` entfernt nachgeplapperte Hinweise |
| `backend/bibel.py`, `bibelsuche.py`, `buecher.py` | Bibel, Stellen erkennen, Volltextsuche (Index beim Start, ca. 2 s, ca. 140 MB RAM) |
| `backend/benutzer.py` | Handys per QR-Code: Einladung 15 min, einmalig; gespeichert werden nur SHA-256-Prüfsummen |
| `backend/qr.py` | eigener QR-Erzeuger (Byte-Modus, Stufe M, Version 1–10) |
| `backend/sicherung.py` | Tagesstände, Spiegel, Wiederherstellen beim Start, USB-Sicherung |
| `starten.sh` | Linux: Firefox im Kiosk-Modus mit eigenem Profil (`?app`); fremde Links über `/api/oeffnen` → `xdg-open` |
| `starten.py`, `Windows-starten.bat`, `Mac-starten.command` | Windows/Mac: Server ohne Fenster starten, App in Edge/Chrome (`--kiosk`, eigenes Profil) oder Firefox; `--autostart an/aus`, `--stopp` |
| `backend/glossar_import.py` | Glossar-Import mit Vorschau: xlsx, ods, docx (über `zipfile` + XML), CSV/TSV, Text, JSON |
| `install.sh`, `update.sh`, `uninstall.sh` | Installation als Benutzerdienst (systemd `--user`), Autostart, Menüeintrag |

## Zugriff und Sicherheit

- Am Laptop selbst (127.0.0.1) ist alles erlaubt; Einstellungen und Benutzer zusätzlich nur mit Admin-PIN (als PBKDF2-Hash gespeichert).
- Andere Geräte brauchen das Cookie aus der QR-Anmeldung. Rechte siehe `verweigert()` in `server.py`: lesen + übersetzen, mit „bearbeiten“ auch Glossar/Lieder. Einstellungen, Benutzer, Sicherungen, Papierkorb nur am Laptop.
- Als Adresse gilt nur eine IP oder `<rechnername>.local` (Schutz gegen DNS-Rebinding); Anfragen mit fremder `Origin` werden abgelehnt.
- Die Verbindung im WLAN ist http (unverschlüsselt) – für ein Gemeinde-WLAN mit Passwort gedacht.
- Ganz ohne Netzwerkzugang: in `config.json` `"netzwerk_aus": true`. Die Adresse für QR-Codes lässt sich mit der Umgebungsvariable `GU_ADRESSE` fest vorgeben.

## Liederseiten

Keine der Seiten hat eine offizielle Schnittstelle; abgefragt wird nur auf Klick.

- **Resurse Creștine:** Suchseite (`/cauta/<text>/2/<titlu|continut>`) und Druckansicht (`/tipareste-resursa/<nr>`).
- **Versuri Creștine:** Titelsuche über das Inhaltsverzeichnis `sitemap.php` (lokal zwischengespeichert, wöchentlich erneuert – die Suche der Seite braucht 30–50 s), Textsuche über `/cauta.php?text=`.
- **melodia.ro:** nur per eingefügtem Link (`/cantari/<name>`, Akkorde werden entfernt). Die Suche dort ist gegen automatische Abfragen geschützt – das respektieren wir.

Ändert eine Seite ihr Aussehen, muss nur ihr Auslesen angepasst werden.

## Netzwerk

`backend/__init__.py` lässt Python IPv4-Adressen zuerst probieren. In manchen Netzen ist IPv6 nur halb eingerichtet; dann hängt jede Verbindung bis zum Zeitlimit (Browser merken das, Python nicht).

## Bibeltexte

- Rumänisch: *Romanian Corrected Cornilescu Version* (RCCV) · Deutsch: *Luther 1912*
- Quelle: [github.com/seven1m/open-bibles](https://github.com/seven1m/open-bibles) (gemeinfrei). Neu erzeugen: XML-Dateien laden, dann `python3 tools/bibel_umwandeln.py <ordner>`.
- Neuere Übersetzungen (Luther 2017, Schlachter 2000 …) sind urheberrechtlich geschützt und deshalb nicht enthalten.
- Die Verszählung ist nicht überall gleich (Psalm-Überschriften, Joel, Maleachi). Das Programm gleicht das aus; bei kleinen Abweichungen (z. B. 2. Mose 8) steht die deutsche Versnummer klein vor dem Text. Psalmen mit deutschem Buchnamen (`Psalmen 51,3`) folgen der Luther-Zählung.

## Andere Sprachpaare

Rumänisch/Deutsch steckt in den Bibeldaten, den Buchnamen (`backend/buecher.py`), der Spracherkennung und den Oberflächentexten. Ein anderes Paar ist machbar, aber Arbeit – Pull Requests willkommen.

## Wo liegt was

| Was | Wo |
|---|---|
| Programm (Linux) | `~/.local/share/gemeinde-uebersetzer/` |
| Daten unter Windows / Mac | `%APPDATA%\Gemeinde-Uebersetzer` / `~/Library/Application Support/Gemeinde-Uebersetzer` |
| Daten: Glossar, Lieder, Benutzer, Einstellungen | `~/.config/gemeinde-uebersetzer/` |
| Tagesstände (60 Tage) | `~/.config/gemeinde-uebersetzer/sicherungen/` |
| Zweite Kopie (laufend + Tagesstände) | `~/.local/share/gemeinde-uebersetzer-sicherung/` |
| Firefox-Profil der App | `~/.local/share/gemeinde-uebersetzer-firefox/` |
| Server-Meldungen | `journalctl --user -u gemeinde-uebersetzer -n 50` |
