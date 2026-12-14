#!/usr/bin/env bash
# Startet (falls nötig) den Server und öffnet den Gemeinde-Übersetzer als App:
# Vollbild OHNE Browserleiste (Firefox-Kiosk-Modus mit eigenem Profil) – oben kann nichts aufklappen.
# Schließen: Alt+F4. Andere Programme: Alt+Tab.
#
#   ./starten.sh               → als App (Vollbild)
#   GU_FENSTER=1 ./starten.sh  → als normales Firefox-Fenster (zum Einrichten/Testen)
ADRESSE="http://127.0.0.1:${GU_PORT:-8765}"
PROFIL="${XDG_DATA_HOME:-$HOME/.local/share}/gemeinde-uebersetzer-firefox"

systemctl --user start gemeinde-uebersetzer.service 2>/dev/null

# Bis zu 15 Sekunden warten, bis der Server antwortet (nach dem Hochfahren)
for _ in $(seq 1 30); do
  python3 -c "import urllib.request; urllib.request.urlopen('$ADRESSE/api/buecher', timeout=1)" 2>/dev/null && break
  sleep 0.5
done

# Eigenes Firefox-Profil nur für den Übersetzer: kein Willkommens-Bildschirm, keine Nachfragen.
# Das Mikrofon (für „Live“) darf ohne Nachfrage benutzt werden – in diesem Profil läuft nur der Übersetzer,
# fremde Seiten öffnen im normalen Browser.
profil_anlegen() {
  mkdir -p "$1"
  cat > "$1/user.js" <<'EOF'
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("startup.homepage_welcome_url", "");
user_pref("startup.homepage_welcome_url.additional", "");
user_pref("datareporting.policy.dataSubmissionPolicyBypassNotification", true);
user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.tabs.warnOnClose", false);
user_pref("browser.warnOnQuit", false);
user_pref("browser.translations.automaticallyPopup", false);
user_pref("browser.translations.enable", false);
user_pref("signon.rememberSignons", false);
user_pref("browser.download.useDownloadDir", true);
user_pref("browser.download.always_ask_before_handling_new_types", false);
user_pref("media.navigator.permission.disabled", true);
user_pref("full-screen-api.warning.timeout", 0);
EOF
}

if [ -n "${GU_FENSTER:-}" ]; then ART=(); else ART=(--kiosk); fi
URL="$ADRESSE/?app"

if command -v firefox >/dev/null; then
  # Ubuntu: Firefox als „Snap“ darf nicht in versteckte Ordner schreiben → Profil in seinem eigenen Bereich
  if command -v snap >/dev/null && snap list firefox >/dev/null 2>&1; then
    PROFIL="$HOME/snap/firefox/common/gemeinde-uebersetzer-profil"
  fi
  # Läuft der Übersetzer schon? Dann nicht ein zweites Mal starten (Firefox würde meckern).
  pgrep -u "$(id -u)" -f -- "--profile $PROFIL" >/dev/null && exit 0
  profil_anlegen "$PROFIL"
  exec firefox "${ART[@]}" --no-remote --profile "$PROFIL" "$URL"
elif flatpak info org.mozilla.firefox >/dev/null 2>&1; then
  PROFIL="$HOME/.var/app/org.mozilla.firefox/gemeinde-uebersetzer-profil"   # dort darf Flatpak-Firefox schreiben
  pgrep -u "$(id -u)" -f -- "--profile $PROFIL" >/dev/null && exit 0
  profil_anlegen "$PROFIL"
  exec flatpak run org.mozilla.firefox "${ART[@]}" --no-remote --profile "$PROFIL" "$URL"
else
  exec xdg-open "$URL"
fi
