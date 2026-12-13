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
- Classifies each excursion as a door left open (under 20 minutes and under 4 degrees over) or a fault.
- Plans transfers: lots to save go to other cold rooms with free space (`data/rooms.json`), the most valuable per kg first; what does not fit is marked "sell at once".
- Writes a short French alert (WhatsApp or SMS ready) and a self-contained HTML report with a temperature chart (`--html report.html`, see `data/exemple_rapport.html`).
- `--json` for other programs.

## Real-world evidence used (and what is missing)
- Firms reporting electrical outages, World Bank Enterprise Surveys via WDI `IC.ELC.OUTG.ZS`: Côte d'Ivoire 80.3% (2023), Cameroon 93.3% (2024), Nigeria 82.5% (2025), Kenya 74.6% (2025), Ghana 73.8% (2023), Senegal 55.0% (2024). All 16 countries in `data/contexte_pays.csv`. Source: https://databank.worldbank.org/source/world-development-indicators
- Sales lost to outages for affected firms (`IC.FRM.OUTG.ZS`): Côte d'Ivoire 2.0% (2023). Many countries show 0.0, which may be a rounded or missing value, so it is not used for any claim.
- Temperature rule: WHO and PAHO material says keep perishable food below 5 C (danger zone 5 to 60 C); a WHO AFRO poster says cooked food should not stay more than 2 hours at room temperature. Sources: https://www.afro.who.int/sites/default/files/2017-06/fan_5keys_en%20%282%29.pdf and https://paho.org/sites/default/files/poster-5keys-dmsa_english.pdf. The 2-hour rule is stated for room temperature; applying it to any time above 5 C is a conservative assumption of this project.
- Global food loss: FAO SOFA 2019 estimates about 14% of food lost between harvest and retail. No source found for losses inside cold rooms in Côte d'Ivoire, and none for outage durations. The model therefore does not invent either.

## Problems addressed
| Problem (evidence) | What the code does |
|---|---|
| Most firms in the region face outages (80% in Côte d'Ivoire), so a cut is a normal event, not an exception | `frigowaste.autonomy`: from one calibration log taken during a power-off, fits a cooling constant and gives the minutes before the room passes 5 C, so a shop can decide before the cut |
| Small shops have no sensor | `frigowaste.manual`: turns hand-written notes (`12h30 6,5`) into the readings CSV; sparse notes are billed at worst case and warned about |
| Invented safety limits | Limits come from WHO/PAHO (5 C) and the WHO 2-hour rule (`max_hours_above`); remaining values are labelled placeholders |
| Fast spoilage of cooked food is not captured by degree-hours alone | A separate hard limit on cumulative hours above the safe temperature |

## Keep the right things powered during a cut (generator, battery)
`frigowaste.backup` is not limited to cold rooms. Give it the loads of a shop or workshop (kW, FCFA lost per hour when off, hours it can stay off before the loss starts) and the supply (generator kW and litres, optional battery kW and kWh, optional fuel price). It tries every subset of loads and returns the plan with the best net benefit that fits the generator capacity and the tank, for several outage lengths:
```
python3 -m frigowaste.backup data/charges.json --gen-kw 3 --fuel-l 6 --hours 2,6 --fuel-price 800
```
- A load stays off for its grace period, then is powered until the end, so the generator starts late and saves fuel. For a cold room the grace period comes from `frigowaste.autonomy`.
- Generator fuel is `L/h = 0.9 + 0.25 x kW`, the line through the two datasheet points of one genset (Mahindra Powerol 8 kWe: 2.4 L/h at 75% load, 2.9 L/h at 100%; https://www.mahindrapowerol.com/gensets/gensets-7-15kva.html). The 0.9 L/h fixed part reproduces the known penalty of running a generator at low load. The table's column header is ambiguous (7.5 kVA / 10 kVA), so replace these numbers with the datasheet of your own genset.
- Exact search over at most 16 loads; a greedy "best value per kW" rule can be beaten, and a test shows a case.
- Example result with the placeholder loads, 3 kW generator, 6 L tank: a 2-hour cut keeps the cold room, till, lights and fans on for 2.8 L; a 6-hour cut cannot keep the cold room on (it would need 6.8 L), so the plan powers only the till and phone.
- Not modelled: compressor start-up surge (capacity uses average kW), generator ramp-up time, battery depth-of-discharge, and any real measurement. The loads in `data/charges.json` are placeholders.

## Run
```
python3 -m frigowaste.simulate data/outage.csv   # 3-hour outage sample
python3 -m frigowaste data/outage.csv
python3 -m frigowaste data/outage.csv --html rapport.html
python3 -m frigowaste data/outage.csv --json
python3 -m frigowaste.manual data/notes_exemple.txt 2026-12-01 > releves.csv   # hand notes to CSV
python3 -m frigowaste.autonomy data/calibration_exemple.csv 30 2              # minutes before 5 C after a cut
python3 -m unittest discover -s tests -t . -v    # 52 tests
```
Python 3.12, standard library only. Exit code 1 when a product is in LOSS state, 2 on input error.

## Limits
- Safe temperatures, budgets and prices in `data/products.json` are placeholders, not food-safety advice. A real deployment must take them from the shop's HACCP plan.
- The sample data is simulated, not measured. The autonomy fit is only verified on data generated by the same cooling model, never on a real cold room; `data/calibration_exemple.csv` is synthetic. No sensor has been connected.
- The model sums time above a threshold; it does not model bacterial growth. The "minutes to loss" estimate is a straight-line extrapolation of the last 6 readings and is unreliable if the trend changes.

## License
MIT
