# SMARD-Preise (Großhandelspreis Day-Ahead, 15 Minuten)

Offizielle Day-Ahead-Großhandelspreise der [SMARD](https://www.smard.de)-Plattform der
Bundesnetzagentur (Marktgebiet Deutschland/Luxemburg, in EUR/MWh) als CSV oder JSON.
Die JSON-Schnittstelle von SMARD ist offen und braucht **keinen API-Key / kein Token**.
Lizenz der Daten: **CC BY 4.0** (Bundesnetzagentur) — bei Nutzung Quelle angeben.

## Abruf

Zwei offene Endpunkte unter `https://www.smard.de/app/chart_data`:

- Index der Wochenblöcke:
  `https://www.smard.de/app/chart_data/4169/DE-LU/index_quarterhour.json`
  liefert `{"timestamps": [...]}` — Start-Timestamps (ms UTC) der Wochenblöcke.
- Zeitreihe eines Blocks:
  `https://www.smard.de/app/chart_data/4169/DE-LU/4169_DE-LU_quarterhour_{timestamp}.json`
  liefert `{"series": [[ms, wert], ...]}`; noch nicht veröffentlichte Werte sind `null`.

Filter `4169` = Marktpreis Deutschland/Luxemburg, Auflösung `quarterhour`.
Jeder Block umfasst eine Woche (672 Viertelstunden ab Montag 0 Uhr UTC).

Hinweis: seit dem **01.10.2025** sind es echte Viertelstundenpreise; davor steht in
dieser Reihe der jeweilige Stundenpreis viermal hintereinander.

## Nutzung

```bash
cd SMARD-Preise
python3 smard_preise.py                                       # vor 6 Tagen bis heute, CSV
python3 smard_preise.py --start 2026-01-01 --end 2026-01-31   # eigener Zeitraum
python3 smard_preise.py --format json                         # JSON statt CSV
python3 smard_preise.py --region DE --out data/preise.csv     # andere Region/Datei
./run_smard_sonntag.sh                                        # letzter Sonntag als JSON
```

- `--start` / `--end`: Datum `JJJJ-MM-TT` in Europe/Berlin, das Ende ist einschließlich.
  Standard: vor 6 Tagen bis heute.
- `--region`: z. B. `DE-LU` (Standard, Marktgebiet) oder `DE`.
- `--format`: `csv` (Standard) oder `json`.
- `--out`: Ausgabedatei, Standard `data/grosshandelspreis-15min.csv` bzw. `.json`
  (Ordner `data/` liegt in `.gitignore`).

`run_smard_sonntag.sh` rechnet den letzten Sonntag in Europe/Berlin aus
(`TZ=Europe/Berlin date -d "last sunday"`) und ruft `smard_preise.py` für genau
diesen Tag mit `--format json` auf; die Datei
`data/grosshandelspreis-15min-<JJJJ-MM-TT>.json` wird anschließend auf stdout
ausgegeben.

Die Ausgabedatei wird bei jedem Lauf neu geschrieben, eine Zeile bzw. ein Objekt
pro Viertelstunde (Intervallbeginn), Zeiten in Europe/Berlin:

```csv
Start,Ende,Preis_EUR_MWh
2026-08-24 02:00:00,2026-08-24 02:15:00,200.29
2026-08-24 02:15:00,2026-08-24 02:30:00,199.08
```

Mit `--format json` dasselbe als JSON-Array, Preis als Zahl:

```json
[
  {"Start": "2026-08-24 02:00:00", "Ende": "2026-08-24 02:15:00", "Preis_EUR_MWh": 200.29},
  {"Start": "2026-08-24 02:15:00", "Ende": "2026-08-24 02:30:00", "Preis_EUR_MWh": 199.08}
]
```

## Komponenten

| Datei | Rolle |
|-------|-------|
| `smard_preise.py` | Abruf der 15-Minuten-Preise von SMARD, Ausgabe als CSV oder JSON |
| `run_smard_sonntag.sh` | Aufruf für den letzten Sonntag (Europe/Berlin) mit JSON-Ausgabe |
| `test_smard_preise.py` | Unit-Tests ohne Netzwerk (injizierter Fake-Fetcher) |

## Tests

```bash
python3 -m unittest
```
