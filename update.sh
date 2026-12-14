#!/usr/bin/env bash
# Gemeinde-Übersetzer – neue Version einspielen.
# Glossar und Einstellungen (in ~/.config/gemeinde-uebersetzer/) bleiben erhalten;
# das Glossar wird vorher zusätzlich gesichert.
#
# Aufruf aus dem Ordner der NEUEN Version:   bash update.sh
exec bash "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/install.sh" --update
