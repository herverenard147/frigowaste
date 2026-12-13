# FrigoWaste

Tracks how much a cold room has warmed above safe limits and tells a shop which lots to sell, move or discard, before the food is lost.

## The waste problem and how it is measured (Theme track: Rethinking Waste)
In small shops and markets, a power cut or a failing compressor warms a cold room for hours and nobody knows which lots are still good, so the whole stock is thrown away or sold unsafe. FrigoWaste turns a temperature log into a per-product "excursion budget" (degree-hours above the product's safe maximum). Success is measured as kilograms of stock moved from "lost" to "sold or transferred in time": the report prints the kilograms in WARN state, the ones that can still be saved if someone acts now. A pilot would compare discarded kilograms per month with and without the alerts. That pilot has not been run.

## Run
```
python3 -m frigowaste.simulate data/outage.csv   # 3-hour outage sample
python3 -m frigowaste data/outage.csv
python3 -m unittest discover -s tests -t . -v
```
Python 3.12, standard library only. Exit code is 1 when at least one product is in LOSS state.

## Limits
- Safe temperatures and budgets in `frigowaste/model.py` are placeholders, not food-safety advice. A real deployment must take them from the shop's HACCP plan.
- The sample data is simulated, not measured. No sensor has been connected.
- The model sums time above a threshold; it does not model bacterial growth.

## License
MIT
