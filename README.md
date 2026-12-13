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

## Web interface (new)
```
python3 -m frigowaste.serve            # http://127.0.0.1:8765/ , data in frigowaste.db
python3 -m frigowaste.serve --host 0.0.0.0 --token SECRET   # reachable from a phone; token required
```
Tabs: dashboard (live cut status, expected remaining time, risk of a new cut in 1/3/6/12 h, start-hour chart), backup plan (editable loads and generator, instant recompute), cold room (paste CSV or hand notes, chart, plan), journal, sensor. No dependency beyond Python 3 stdlib.

## It learns on its own
- **Detection with no typing.** (1) Self-watch: the server writes a heartbeat every minute; if it restarts after a silence over 3 min without a clean shutdown, the gap is recorded as a cut (source `auto-gap`). Works on a machine with no battery (Raspberry Pi, desktop). (2) A phone left charging opens `/phone.html` and reports mains lost / back using the Battery API (Android Chrome); events carry their real timestamp and are queued if the server is itself down. (3) Any sensor can POST `{"ok": false}` / `{"ok": true}` to `/api/mains`. Cuts under 20 s are ignored. On Linux, (1) also reads the boot time: if the operating system did not reboot, only the server stopped (crash, manual restart) and no cut is recorded. A real power loss reboots the machine. A manual reboot still looks like a cut; delete it from the Journal tab (the source column shows `auto-gap`).
- **Prior, with sources** (`frigowaste/prior.py`, `data/SOURCES.md`): 3.5 cuts per month (World Bank Enterprise Survey 2023) and per-cut durations derived from ANARE-CI SAIDI/SAIFI 2015 quoted by JICA (0.92 h normal, 3.08 h exceptional). Exponential shape is an assumption. There is no CIE or ANARE open dataset of individual cuts; I searched and did not find one.
- **Learning** (`frigowaste/learn.py`): the belief about one cut's duration blends the prior and the shop's own cuts, weighted by similarity to the current context: start hour (circular, 2 h) and whether the cut follows another within 6 h. Data weight = n_eff / (n_eff + 15), so with few similar cuts the prior dominates, and the dashboard shows that weight. Rate of cuts and hourly risk are learned the same way.
- **Plan uses it.** Remaining-time scenarios come from that belief given elapsed time; the planner then does the expected-value subset choice, tank budget over cuts expected before the next refill, and re-plans as the cut lasts.
- **Model check on the shop's own history** (`learn.check`): each past cut is forecast using only the cuts before it (walk-forward, no leakage) and scored with CRPS against three models: prior only, own history, own history + hour + clustering. From 30 cuts, `n0` and the hour width are tuned the same way. The context model is adopted only if it beats the plain history by more than 5%, otherwise it is dropped. The dashboard shows the three scores. Below 10 cuts nothing is tested and the sourced prior carries the forecast. Whether hour-of-day and clustering effects exist on the Ivorian grid is still unknown: this test answers it per shop, once there is data. On the synthetic example log, which has no hour effect by construction, the test drops the context (checked).
- **Importing real data**: Journal tab, or `POST /api/import` with `start,end` rows (all-or-nothing). A utility's or a neighbour's outage log can be loaded the same way.
- Appliance values: the Backup tab has a measure helper (meter watts x duty cycle, or two kWh readings over a period) that gives the average kW to enter. Nothing here is measured yet: `data/SOURCES.md` lists typical orders of magnitude only, and `loss_per_h` has to come from the shop's own stock value.
- The example log `data/coupures_exemple_SYNTHETIQUE.csv` is synthetic.

```
python3 -m frigowaste.outages data/coupures_exemple_SYNTHETIQUE.csv   # old CLI still works
```

## Test without real data: simulated worlds and a simulated sensor
No real outage log was found (the one open Nigerian CSV looked synthetic and was rejected, see `00-recherche/donnees/ng/VERDICT.txt`). So the learning is validated on worlds where we plant the truth (`simworld.py`, `python3 -m frigowaste.validate --seeds 8 --base 50000`, results in `data/validation.json`). Each cell: fit on n cuts, forecast the next 30 out of sample, mean CRPS in hours (lower is better); eight seeds per cell.

| world, n | context adopted | default prior only | own history | model's choice |
|---|---|---|---|---|
| no effect, 30 / 60 / 120 | 25% / 0% / 0% | 0.94 / 1.02 / 1.08 | 0.82 / 0.90 / 0.97 | 0.82 / 0.90 / 0.97 |
| evening cuts last 6 h, 30 / 60 / 120 | 100% | 1.61 / 1.38 / 1.51 | 1.48 / 1.28 / 1.40 | 0.62 / 0.49 / 0.52 |
| cut after a recent cut lasts 4x, 30 / 60 / 120 | 88% / 100% / 100% | 1.25 / 1.02 / 1.06 | 1.18 / 0.96 / 0.97 | 1.05 / 0.83 / 0.82 |
| durations drawn from the Ivorian-only prior, 60 | 0% | 0.82 | 0.77 | 0.77 |

Reading: a planted effect is found from 30 cuts and cuts the error by 2 to 3 times (hour) or 10 to 20% (clustering); with no effect the context is rarely adopted and costs under 1%. Limits: below 30 cuts the context is never tried (with 15 cuts it would have helped in the planted worlds: 0.83 vs 1.41), small samples are noisy, and all effect sizes are ours, so this shows the method works, not that Ivorian cuts have these effects. A first run with a 2% margin adopted the absent effect in 12 to 38% of no-effect worlds at 30 to 120 cuts (seeds 0); the margin was raised to 5% and re-measured on fresh seeds (base 50000) as reported above. These numbers were re-run after the default prior changed (see the prior check below).

Sensor in simulation (`firmware/`): the mains-sensing logic (debounce, real start time of the cut, 49-day counter wrap, bounded queue) is plain C++ compiled and tested on the PC (`g++ -Werror`), run against scripted signals, and its serial output is replayed into the database (`python3 -m frigowaste.replay serial.log --start ISO`); `tests/test_replay.py` checks the whole loop (rattling edge, blip ignored, cut during boot). The sensor also compiled and ran in the real Wokwi simulator (ESP32): a 28 s cut was detected and replayed into the database (`firmware/wokwi_serial_capture.log`, `tests/test_replay.py`); the Wokwi CLI scenario file was not run.

## Validation on real outages (GridWatch Accra, Ghana)
Data: nLine GridWatch Accra (CC BY-NC 4.0, https://nline.io/public-data, key obtained through nLine's form, not redistributed here). Plug-in sensors in homes and small shops report every 2 min whether mains is present. I extracted outage events per device (`gridwatch.py`) for 1 March to 30 April 2022: 34,315 clean cuts (2 min to 24 h, reliable start) on 1,134 devices. Rules and their limits are in the module docstring; a first run keyed on `site_id` (a group of about 19 devices) produced thousands of false flapping events and was thrown away.

| | Accra, real | prior (Ivorian ANARE 2015) |
|---|---|---|
| median cut | 0.73 h | about 0.85 h |
| mean cut | 2.33 h | 1.38 h |
| 90th percentile | 8.0 h | about 3.8 h |

Out-of-sample test (`analyse_real.py`, `data/real_eval.json`): 150 random devices with at least 20 cuts (mean 39). Fit on the first two thirds of a device's cuts, forecast the last third. Mean CRPS in hours, lower is better. First run, prior = Ivorian only: prior only 1.677, own history 1.445, model's choice 1.419, context always on 1.399. Re-run with the current default prior: 1.587 / 1.435 / 1.409 / 1.381. The 1.587 is optimistic: that prior was fitted on these same devices (the honest figure for a prior is the leave-one-district-out test below).

Reading: a shop's own history beats the prior by 10 to 14% on these real cuts. The context model is adopted for 5 to 7% of devices and adds about 2% over plain history (3% if always on): on this grid, hour of day and recent cuts barely help forecast duration. The hour does matter for WHEN cuts start: far fewer start between 00h and 06h (about 500 per hour) than between 10h and 21h (about 2,000), which the risk forecast uses.

### Prior check: is an Accra-shaped prior better than the Ivorian one?
My first claim was that replacing the Ivorian prior by an Accra one would help a new shop a lot. Tested with leave-one-district-out (`prior_check.py`, `data/prior_check.json`): the Accra prior is fitted on the other districts only, then forecasts the cuts of a district it never saw, 16 districts with 300+ cuts.
- Accra-shaped prior wins in 15 of 16 districts, but by little: mean CRPS 1.591 against 1.675 (5.0%; per district from -0.8% to +9.1%). With the first cuts of a new device the gap is 5% at zero cuts and 1% by 10 to 19 cuts: the shop's own data erases it quickly.
- Where it matters is the tail, which CRPS hides. The Ivorian prior's 90th percentile (3.2 h) is exceeded by 20% of held-out Accra cuts (target 10%), its 95th (4.8 h) by 16% (target 5%). The Accra prior is exceeded 9.1% above its own p90. For fuel planning this means the Ivorian prior under-estimates the chance that the tank runs dry.
- Districts differ a lot: mean cut from 1.59 h to 3.09 h across 16 districts of one city, so one country-wide figure is a weak anchor.
- Mixtures on held-out districts (CRPS, share above own p90): Ivorian 1.675 / 20.3%; 25% Accra 1.636 / 17.5%; 50% 1.608 / 14.4%; 75% 1.594 / 11.6%; Accra alone 1.591 / 9.1%.
- Decision: the default prior (`prior.DEFAULT`) is 25% Ivorian (ANARE 2015) + 75% Accra (measured 2022). The 75% is a hedge picked on Ghanaian data. Whether Ivorian cuts look like Accra's is not known and could not be tested: there is no Ivorian outage measurement available. `learn.belief(..., params={"prior": prior.IVOIRIEN})` restores the old prior.

Limits of the real-data work: Ghana not Cote d'Ivoire, two months of one season, devices at the same site share outages so devices are not independent, durations are within about 2 min, cuts over 24 h are treated as unplugged devices and dropped (the Accra prior's tail stops at 24 h), cuts that end in silence are dropped (this biases durations down).

## Grid losses (context for energy-efficiency work)
Electric transmission and distribution losses, World Bank `EG.ELC.LOSS.ZS`, % of output: Côte d'Ivoire 19.9% (2005) to 13.7% (2024); in 2024 Ghana 11.5%, Nigeria 14.2%, Senegal 16.5%, Kenya 25.8% (`data/pertes_reseau.csv`). This is utility-side loss, not a shop's own; it is context, not an input of the planner.

## Run
```
python3 -m frigowaste.simulate data/outage.csv   # 3-hour outage sample
python3 -m frigowaste data/outage.csv
python3 -m frigowaste data/outage.csv --html rapport.html
python3 -m frigowaste data/outage.csv --json
python3 -m frigowaste.manual data/notes_exemple.txt 2026-12-01 > releves.csv   # hand notes to CSV
python3 -m frigowaste.autonomy data/calibration_exemple.csv 30 2              # minutes before 5 C after a cut
python3 -m unittest discover -s tests -t . -v    # 134 tests
```
Python 3.12, standard library only. Exit code 1 when a product is in LOSS state, 2 on input error.

## Limits
- Safe temperatures, budgets and prices in `data/products.json` are placeholders, not food-safety advice. A real deployment must take them from the shop's HACCP plan.
- The sample data is simulated, not measured. The autonomy fit is only verified on data generated by the same cooling model, never on a real cold room; `data/calibration_exemple.csv` is synthetic. No sensor has been connected.
- The model sums time above a threshold; it does not model bacterial growth. The "minutes to loss" estimate is a straight-line extrapolation of the last 6 readings and is unreliable if the trend changes.

## License
MIT
