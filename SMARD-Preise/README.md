# SMARD-Preise (Großhandelspreis Day-Ahead, 15 Minuten)

Offizielle Day-Ahead-Großhandelspreise der [SMARD](https://www.smard.de)-Plattform der
Bundesnetzagentur (Marktgebiet Deutschland/Luxemburg, in EUR/MWh) als CSV.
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
python3 smard_preise.py                                        # vor 6 Tagen bis heute
python3 smard_preise.py --start 2026-01-01 --end 2026-01-31    # eigener Zeitraum
python3 smard_preise.py --region DE --out data/preise.csv      # andere Region/Datei
```

- `--start` / `--end`: Datum `JJJJ-MM-TT` in Europe/Berlin, das Ende ist einschließlich.
  Standard: vor 6 Tagen bis heute.
- `--region`: z. B. `DE-LU` (Standard, Marktgebiet) oder `DE`.
- `--out`: Ausgabedatei, Standard `data/grosshandelspreis-15min.csv`
  (Ordner `data/` liegt in `.gitignore`).

Die CSV wird bei jedem Lauf neu geschrieben, eine Zeile pro Viertelstunde
(Intervallbeginn), Zeiten in Europe/Berlin:

```csv
Start,Ende,Preis_EUR_MWh
2026-08-24 02:00:00,2026-08-24 02:15:00,200.29
2026-08-24 02:15:00,2026-08-24 02:30:00,199.08
```

## Komponenten

| Datei | Rolle |
|-------|-------|
| `smard_preise.py` | Abruf der 15-Minuten-Preise von SMARD und Schreiben der CSV |
| `test_smard_preise.py` | Unit-Tests ohne Netzwerk (injizierter Fake-Fetcher) |

## Tests

```bash
python3 -m unittest
```
