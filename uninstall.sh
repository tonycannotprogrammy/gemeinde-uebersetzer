#!/usr/bin/env bash
# Gemeinde-Übersetzer – entfernen.  Aufruf:  bash uninstall.sh
set -u
NAME="gemeinde-uebersetzer"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/$NAME"

echo "Der Gemeinde-Übersetzer wird entfernt."
systemctl --user disable --now "$NAME.service" 2>/dev/null
rm -f "$HOME/.config/systemd/user/$NAME.service"
systemctl --user daemon-reload 2>/dev/null
rm -f "$HOME/.config/autostart/$NAME.desktop" "$HOME/.local/share/applications/$NAME.desktop"
rm -rf "$HOME/.local/share/$NAME" "${XDG_DATA_HOME:-$HOME/.local/share}/$NAME-firefox" \
       "$HOME/.var/app/org.mozilla.firefox/$NAME-profil" "$HOME/snap/firefox/common/$NAME-profil"
echo "✔ Programm, Dienst, Menüeintrag, Autostart und App-Fenster-Profil sind entfernt."
echo "  (Eine automatische Anmeldung bleibt – ausschalten unter Einstellungen → Benutzer.)"

if [ -d "$CONFIG" ]; then
  echo
  echo "Glossar, Lieder und Einstellungen liegen noch in: $CONFIG"
  read -r -p "Auch diese löschen? (Das eigene Glossar ist dann weg!) [j/N] " antwort
  case "${antwort,,}" in
    j|ja) rm -rf "$CONFIG" "${XDG_DATA_HOME:-$HOME/.local/share}/$NAME-sicherung"
          echo "✔ Glossar, Lieder, Einstellungen und ihre Sicherungen gelöscht." ;;
    *) echo "Glossar und Einstellungen bleiben erhalten." ;;
  esac
fi
