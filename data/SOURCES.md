# Sources of the figures (consulted 2026-12-13)
- World Bank, Enterprise Survey Cote d'Ivoire 2023 (country sheet, downloaded to 00-recherche/donnees/es_civ.pdf): 3.5 outages in a typical month, 80.3 % of firms affected. The duration per outage is not in the sheet.
- JICA report, diagnosis of the energy sector in Cote d'Ivoire (00-recherche/donnees/jica.pdf), table 2.14, ANARE-CI figures for 2015: excluding exceptional events SAIDI 30 h 21 min, SAIFI 33; exceptional events 27 h 45 min, 9 outages. The report states that the calculation method is not confirmed as equivalent to international standards.
- A 2026 press article quotes a mean duration falling from 47 h (2011) to 18 h (end 2025) without naming the indicator: not used.
- World Bank WDI EG.ELC.LOSS.ZS (grid losses): data/grid_losses.csv.
## Unsourced assumptions
- Each outage class follows an exponential distribution (the means are sourced, the shape is not).
- The weight of the shop's own data against the prior (N0 = 15 outages), the hourly width (2 h) and the cluster threshold (6 h) are design choices, not measurements.
- Typical appliance power (fridge 75-150 W, chest freezer 45-85 W average, fan 24-100 W, LED 9-10 W, router 5-20 W): orders of magnitude from consumer sources (EngineeringToolbox, Wholesale Solar, Consumer NZ). To be measured with a plug-in power meter.

## Real outage datasets found (2026-12-13)
- nLine GridWatch Accra (Ghana): 1,300+ plug sensors in homes and small shops, July 2018 to July 2023, 2-minute readings with power state, CC BY-NC 4.0, https://nline.io/public-data. Used: 1 March to 30 April 2022 (see README). Access needs a web form that returns an API key (obtained; key kept outside the repository). Outages are derived from the readings, not provided as labelled events. Closest match to a Ivorian shop.
- nLine MetaFridge (Kenya): 270 vaccine refrigerators in health facilities, 2017 to 2025, 10-second power readings, same form, Parquet files. Contains the real power-on/off history of refrigerators.
- Eskom load-shedding history (South Africa), Hugging Face beyarkay/south-africa-loadshedding, CC BY-NC-SA 4.0: SCHEDULED cuts, not observed, July 2022 to May 2025; the card says it was written by an AI and not fully checked. Not the right kind of cut for the model (planned, not random).
- EAGLE-I (United States): county-level customers-out every 15 min, 2014 to 2025, figshare 24237376, files of 0.6 to 1.4 GB. Counts customers per county, not individual cut durations; storm-driven. Weak fit.
- Rejected as synthetic: mosesdata2 Nigeria CSV (see 00-recherche/donnees/ng/VERDICT.txt).

## Prior used by default
25% Ivorian (ANARE/JICA 2015 durations) + 75% Accra (nLine GridWatch, 200 quantiles in `frigowaste/prior_accra.py`, attribution nLine, CC BY-NC 4.0). The 75% is a hedge chosen on held-out Accra districts; it cannot be validated for Cote d'Ivoire. See README, prior check.
