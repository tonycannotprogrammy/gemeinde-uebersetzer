#!/bin/bash
# Gemeinde-Übersetzer auf dem Mac starten (Doppelklick). Beim ersten Mal: Rechtsklick → „Öffnen“.
cd "$(dirname "$0")" || exit 1
if ! /usr/bin/env python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" 2>/dev/null; then
  osascript -e 'display alert "Python fehlt" message "Bitte Python 3 von python.org installieren und dann nochmal starten."'
  open "https://www.python.org/downloads/"
  exit 1
fi
python3 starten.py "$@"
