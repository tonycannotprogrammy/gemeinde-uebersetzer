#!/usr/bin/env bash
# Gemeinde-Übersetzer – Installation (als normaler Benutzer, OHNE sudo)
#
#   bash install.sh            Erstinstallation (fragt nach Sprachmodell-Server, DeepL-Schlüssel, Autostart)
#   bash install.sh --update   Nur Programm erneuern (Glossar und Einstellungen bleiben)
#
set -euo pipefail

NAME="gemeinde-uebersetzer"
PORT=8765
QUELLE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ZIEL="$HOME/.local/share/$NAME"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/$NAME"
DIENST="$HOME/.config/systemd/user/$NAME.service"
AUTOSTART="$HOME/.config/autostart/$NAME.desktop"
MENUE="$HOME/.local/share/applications/$NAME.desktop"
UPDATE=0
[ "${1:-}" = "--update" ] && UPDATE=1

gruen() { printf '\033[1;32m%s\033[0m\n' "$*"; }
rot()   { printf '\033[1;31m%s\033[0m\n' "$*" >&2; }
schritt() { printf '\n\033[1m▸ %s\033[0m\n' "$*"; }

if [ "$(id -u)" -eq 0 ]; then
  rot "Bitte NICHT mit sudo oder als root starten, sondern als Benutzer, der den Übersetzer benutzt."
  exit 1
fi
if ! command -v python3 >/dev/null; then
  rot "python3 fehlt. Auf Fedora ist es normalerweise vorinstalliert:  sudo dnf install python3"
  exit 1
fi
if [ ! -f "$QUELLE/server.py" ] || [ ! -f "$QUELLE/data/bibel/de.json" ]; then
  rot "Programmdateien nicht gefunden. Bitte install.sh aus dem entpackten Programmordner starten."
  exit 1
fi

if [ $UPDATE -eq 1 ]; then
  echo "Gemeinde-Übersetzer wird aktualisiert …"
else
  echo "Gemeinde-Übersetzer wird installiert …"
fi

# ------------------------------------------------------------ Sicherung (bei Update)
if [ -f "$CONFIG/glossary.json" ]; then
  schritt "Glossar sichern"
  mkdir -p "$CONFIG/sicherungen"
  cp "$CONFIG/glossary.json" "$CONFIG/sicherungen/glossary-$(date +%Y-%m-%d-%H%M).json"
  echo "Sicherung liegt in $CONFIG/sicherungen/"
fi

# ------------------------------------------------------------ Programm kopieren
schritt "Programm kopieren nach $ZIEL"
systemctl --user stop "$NAME.service" 2>/dev/null || true
if [ "$QUELLE" != "$ZIEL" ]; then
  rm -rf "$ZIEL.neu"
  mkdir -p "$ZIEL.neu"
  cp -r "$QUELLE/server.py" "$QUELLE/backend" "$QUELLE/web" "$QUELLE/data" "$ZIEL.neu/"
  for f in starten.sh install.sh update.sh uninstall.sh README.md; do
    [ -f "$QUELLE/$f" ] && cp "$QUELLE/$f" "$ZIEL.neu/"
  done
  find "$ZIEL.neu" -name __pycache__ -type d -prune -exec rm -rf {} +
  rm -rf "$ZIEL"
  mv "$ZIEL.neu" "$ZIEL"
fi
chmod +x "$ZIEL"/*.sh

# ------------------------------------------------------------ Sprachmodell-Server
mkdir -p "$CONFIG"
chmod 700 "$CONFIG"
if [ $UPDATE -eq 0 ]; then
  schritt "Eigenes Sprachmodell (Gemeinde-PC mit Ollama)"
  VORHANDEN_LLM="$(python3 -c 'import json,sys
try: print(json.load(open(sys.argv[1])).get("llm_server","").replace(chr(10)," | "))
except Exception: print("")' "$CONFIG/config.json")"
  if [ -n "$VORHANDEN_LLM" ]; then
    echo "Schon eingetragen: $VORHANDEN_LLM  (ändern im Programm unter „⚙ Einstellungen“)"
  else
    echo "Format: Adresse und Modell, z. B.   http://192.168.1.50:11434 translategemma:12b"
    echo "Leer lassen = später im Programm eintragen (oder nur DeepL benutzen)."
    read -r -p "Sprachmodell-Server: " llm || llm=""
    llm="$(echo "$llm" | xargs)"
    if [ -n "$llm" ]; then
      if python3 - "$CONFIG/config.json" "$llm" <<'PY'
import json, os, sys
pfad, zeile = sys.argv[1], sys.argv[2]
teile = zeile.split()
if len(teile) != 2 or not teile[0].startswith(("http://", "https://")):
    sys.exit(1)
try:
    daten = json.load(open(pfad))
except Exception:
    daten = {}
daten["llm_server"] = teile[0].rstrip("/") + " " + teile[1]
with open(pfad, "w") as f:
    json.dump(daten, f, indent=2)
os.chmod(pfad, 0o600)
PY
      then
        gruen "Sprachmodell-Server gespeichert."
      else
        rot "Das Format stimmt nicht – bitte später im Programm unter „⚙ Einstellungen“ eintragen."
      fi
    fi
  fi
fi

# ------------------------------------------------------------ Admin-PIN (gleich bei der Installation)
if ! python3 -c "import sys; sys.path.insert(0, sys.argv[1]); from backend import einstellungen; sys.exit(0 if einstellungen.pin_gesetzt() else 1)" "$ZIEL" 2>/dev/null; then
  schritt "Admin-PIN festlegen"
  echo "Mit dem Admin-PIN werden Einstellungen geändert und Handys/Benutzer verwaltet (QR-Code)."
  echo "Mindestens 4 Zeichen. Gut merken – oder aufschreiben und sicher aufbewahren."
  while true; do
    read -r -s -p "Neuer Admin-PIN: " pin1 || pin1=""; echo
    [ -z "$pin1" ] && { echo "Übersprungen – dann beim ersten Öffnen der Einstellungen festlegen (nur hier am Laptop möglich)."; break; }
    read -r -s -p "PIN wiederholen: " pin2 || pin2=""; echo
    if [ "${#pin1}" -lt 4 ]; then rot "Mindestens 4 Zeichen, bitte nochmal."; continue; fi
    if [ "$pin1" != "$pin2" ]; then rot "Die beiden stimmen nicht überein, bitte nochmal."; continue; fi
    printf '%s' "$pin1" | python3 -c "import sys; sys.path.insert(0, sys.argv[1]); from backend import einstellungen; einstellungen.setze_pin(sys.stdin.read())" "$ZIEL"
    gruen "Admin-PIN gespeichert."
    break
  done
  unset pin1 pin2
fi

# ------------------------------------------------------------ DeepL-Schlüssel (Ersatz)
if [ $UPDATE -eq 0 ]; then
  schritt "DeepL als Ersatz, wenn der Gemeinde-PC aus ist (optional)"
  VORHANDEN="$(python3 -c 'import json,sys
try: print(json.load(open(sys.argv[1])).get("deepl_key",""))
except Exception: print("")' "$CONFIG/config.json")"
  NEU=""
  if [ -n "$VORHANDEN" ]; then
    echo "Es ist schon ein DeepL-Schlüssel gespeichert (endet auf …${VORHANDEN: -4})."
    read -r -p "Behalten? [J/n] " antwort || antwort=""
    case "${antwort,,}" in n|nein) NEU="frage" ;; esac
  else
    NEU="frage"
  fi
  if [ "$NEU" = "frage" ]; then
    echo "Den Schlüssel gibt es auf deepl.com → Konto → „API-Schlüssel“ (siehe README)."
    echo "Free-Schlüssel enden auf „:fx“ (kostenlos). Pro-Schlüssel gehen auch, kosten aber pro Zeichen."
    echo "Einfach einfügen (Strg+Umschalt+V) und Enter drücken. Leer lassen = später im Programm eintragen."
    read -r -p "DeepL-Schlüssel: " schluessel || schluessel=""
    schluessel="$(echo "$schluessel" | tr -d '[:space:]')"
    if [ -n "$schluessel" ]; then
      python3 - "$CONFIG/config.json" "$schluessel" <<'PY2'
import json, os, sys
pfad, key = sys.argv[1], sys.argv[2]
try:
    daten = json.load(open(pfad))
except Exception:
    daten = {}
daten["deepl_key"] = key
with open(pfad, "w") as f:
    json.dump(daten, f, indent=2)
os.chmod(pfad, 0o600)
PY2
      gruen "DeepL-Schlüssel gespeichert. (Geprüft wird er beim ersten Übersetzen.)"
      case "$schluessel" in
        *:fx) ;;
        *) echo "Hinweis: Das ist ein Pro-Schlüssel. Das Programm hört bei 500.000 Zeichen im Monat von selbst auf"
           echo "(ändern unter „⚙ Einstellungen“). Zusätzlich kann man bei DeepL ein Kostenlimit setzen." ;;
      esac
    else
      echo "Kein Schlüssel eingegeben – kann später im Programm unter „⚙ Einstellungen“ eingetragen werden."
    fi
  fi
fi

# ------------------------------------------------------------ Dienst (startet den Server beim Anmelden)
schritt "Hintergrunddienst einrichten"
mkdir -p "$(dirname "$DIENST")"
cat > "$DIENST" <<EOF
[Unit]
Description=Gemeinde-Übersetzer (lokaler Server auf 127.0.0.1:$PORT)

[Service]
Type=simple
WorkingDirectory=$ZIEL
ExecStart=/usr/bin/env python3 $ZIEL/server.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now "$NAME.service"

# ------------------------------------------------------------ Menüeintrag und Autostart
schritt "Menüeintrag und Autostart anlegen"
mkdir -p "$(dirname "$MENUE")" "$(dirname "$AUTOSTART")"
cat > "$MENUE" <<EOF
[Desktop Entry]
Type=Application
Name=Gemeinde-Übersetzer
Name[ro]=Traducător Biserică
Comment=Übersetzen, Bibel und Glossar Rumänisch–Deutsch (Schließen: Alt+F4)
Exec=$ZIEL/starten.sh
Icon=$ZIEL/web/icon.svg
Terminal=false
Categories=Office;Education;
EOF
cp "$MENUE" "$AUTOSTART"
echo "X-GNOME-Autostart-Delay=3" >> "$AUTOSTART"
update-desktop-database "$(dirname "$MENUE")" 2>/dev/null || true

# ------------------------------------------------------------ Direkt in den Übersetzer starten (nur Erstinstallation)
if [ $UPDATE -eq 0 ]; then
  schritt "Direkt in den Übersetzer starten (optional)"
  if command -v gsettings >/dev/null; then
    read -r -p "Bildschirm nie automatisch sperren oder abschalten (z. B. während der Predigt)? [J/n] " antwort || antwort=""
    case "${antwort,,}" in
      n|nein) ;;
      *) gsettings set org.gnome.desktop.session idle-delay 0 2>/dev/null || true
         gsettings set org.gnome.desktop.screensaver lock-enabled false 2>/dev/null || true
         gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type 'nothing' 2>/dev/null || true
         gruen "Bildschirm bleibt an." ;;
    esac
  fi
  GDM_DATEI=""
  for d in /etc/gdm/custom.conf /etc/gdm3/custom.conf; do [ -f "$d" ] && GDM_DATEI="$d" && break; done   # Fedora / Ubuntu
  if [ -n "$GDM_DATEI" ]; then
    echo "Automatisch anmelden: Nach dem Einschalten startet der Laptop ohne Passwort direkt in den Übersetzer."
    echo "(Dafür wird einmal das Administrator-Passwort gebraucht. Später ändern: Einstellungen → Benutzer.)"
    read -r -p "Automatisch als „$USER“ anmelden? [j/N] " antwort || antwort=""
    case "${antwort,,}" in
      j|ja)
        if sudo python3 - "$USER" "$GDM_DATEI" <<'PY3'
import configparser, os, shutil, sys
pfad = sys.argv[2]
if not os.path.exists(pfad + ".vor-uebersetzer"):
    shutil.copy2(pfad, pfad + ".vor-uebersetzer")   # Original aufheben
c = configparser.ConfigParser(strict=False, interpolation=None)
c.optionxform = str
c.read(pfad)
if not c.has_section("daemon"):
    c.add_section("daemon")
c.set("daemon", "AutomaticLoginEnable", "True")
c.set("daemon", "AutomaticLogin", sys.argv[1])
with open(pfad, "w") as f:
    c.write(f)
PY3
        then gruen "Automatische Anmeldung ist eingeschaltet."
        else rot "Hat nicht geklappt – geht auch von Hand: Einstellungen → Benutzer → Automatische Anmeldung."
        fi ;;
      *) echo "Nicht geändert. (Geht später auch über: Einstellungen → Benutzer → Automatische Anmeldung.)" ;;
    esac
  fi
fi

# ------------------------------------------------------------ Prüfen
schritt "Prüfen, ob der Server läuft"
for _ in $(seq 1 20); do
  if python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$PORT/api/buecher', timeout=1)" 2>/dev/null; then
    gruen "✔ Fertig! Der Gemeinde-Übersetzer läuft."
    echo "  • Er startet ab jetzt automatisch nach dem Anmelden – als Vollbild-App ohne Browserleiste."
    echo "    Schließen: Alt+F4 · zu anderen Programmen: Alt+Tab · wieder öffnen: im Menü „Gemeinde-Übersetzer“."
    echo "  • Im Menü heißt er „Gemeinde-Übersetzer“."
    echo "  • Adresse im Browser: http://127.0.0.1:$PORT"
    echo "  • Sprachmodell-, Spracherkennungs-Server, DeepL-Schlüssel und Admin-PIN: im Programm unter ☰ Menü → „⚙ Einstellungen“."
    [ $UPDATE -eq 0 ] && "$ZIEL/starten.sh" >/dev/null 2>&1 &
    exit 0
  fi
  sleep 0.5
done
rot "Der Server antwortet nicht. Fehlerdetails mit:  journalctl --user -u $NAME -n 30"
exit 1
