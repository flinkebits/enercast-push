#!/bin/sh
# Letzter Sonntag (Europe/Berlin): 15-Minuten-Großhandelspreise von SMARD.de als JSON.
# Ausgabe: data/grosshandelspreis-15min-<JJJJ-MM-TT>.json, wird danach auf stdout ausgegeben.
set -eu
cd "$(dirname "$0")"
SONNTAG=$(TZ=Europe/Berlin date -d "last sunday" +%Y-%m-%d)
OUT="data/grosshandelspreis-15min-${SONNTAG}.json"
python3 smard_preise.py --start "$SONNTAG" --end "$SONNTAG" --format json --out "$OUT"
cat "$OUT"
