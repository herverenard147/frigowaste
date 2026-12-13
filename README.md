# FrigoWaste

Tracks how much a cold room has warmed above safe limits and tells a shop which lots to sell, move or discard, before the food is lost.

## The waste problem and how it is measured (Theme track: Rethinking Waste)
In small shops and markets, a power cut or a failing compressor warms a cold room for hours and nobody knows which lots are still good, so the whole stock is thrown away or sold unsafe. FrigoWaste turns a temperature log into a per-product "excursion budget" (degree-hours above the product's safe maximum). Success is measured as kilograms of stock moved from "lost" to "sold or transferred in time": the report prints the kilograms in WARN state, the ones that can still be saved if someone acts now. A pilot would compare discarded kilograms per month with and without the alerts. That pilot has not been run.

## What it does
- Reads a temperature CSV (`timestamp,temp_c`) and a product file (`data/products.json`: safe maximum, budget, kg, price per kg).
- Per product: degree-hours used, state OK / WARN / LOSS, kilograms and FCFA at risk, and minutes left before loss if the current warming trend continues.
- Ranks products by state then by value at risk, so the most valuable lot to save comes first.
- Treats a silent sensor (gap over 60 minutes) as a warning and bills the gap at the worse edge reading.
- Rejects malformed CSV rows (with the line number) and invalid product files.
- `--json` for other programs.

## Run
```
python3 -m frigowaste.simulate data/outage.csv   # 3-hour outage sample
python3 -m frigowaste data/outage.csv
python3 -m frigowaste data/outage.csv --json
python3 -m unittest discover -s tests -t . -v    # 15 tests
```
Python 3.12, standard library only. Exit code 1 when a product is in LOSS state, 2 on input error.

## Limits
- Safe temperatures, budgets and prices in `data/products.json` are placeholders, not food-safety advice. A real deployment must take them from the shop's HACCP plan.
- The sample data is simulated, not measured. No sensor has been connected.
- The model sums time above a threshold; it does not model bacterial growth. The "minutes to loss" estimate is a straight-line extrapolation of the last 6 readings and is unreliable if the trend changes.

## License
MIT
