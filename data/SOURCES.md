# Sources des chiffres (consultees le 2026-12-13)
- Banque mondiale, Enterprise Survey Cote d'Ivoire 2023 (fiche pays, telechargee dans 00-recherche/donnees/es_civ.pdf): 3,5 coupures dans un mois typique, 80,3 % des entreprises touchees. La duree par coupure n'est pas dans la fiche.
- Rapport JICA, diagnostic du secteur de l'energie en Cote d'Ivoire (00-recherche/donnees/jica.pdf), tableau 2.14, chiffres ANARE-CI de 2015: hors evenement exceptionnel SAIDI 30 h 21 min, SAIFI 33; evenements exceptionnels 27 h 45 min, 9 coupures. Le rapport precise que la methode de calcul n'est pas confirmee comme equivalente aux normes internationales.
- Un article de presse de 2026 cite une duree moyenne passee de 47 h (2011) a 18 h (fin 2025) sans preciser l'indicateur: non utilise.
- Banque mondiale WDI EG.ELC.LOSS.ZS (pertes reseau): data/pertes_reseau.csv.
## Hypotheses non sourcees
- Chaque classe de coupure suit une loi exponentielle (les moyennes sont sourcees, la forme non).
- Le poids des donnees du commerce face au prior (N0 = 15 coupures), la largeur horaire (2 h) et le seuil de grappe (6 h) sont des choix de conception, pas des mesures.
- Puissances typiques d'appareils (frigo 75-150 W, congelateur coffre 45-85 W moyen, ventilateur 24-100 W, LED 9-10 W, routeur 5-20 W): ordres de grandeur de sources grand public (EngineeringToolbox, Wholesale Solar, Consumer NZ). A mesurer avec une prise-wattmetre.

## Real outage datasets found (2026-12-13)
- nLine GridWatch Accra (Ghana): 1,300+ plug sensors in homes and small shops, July 2018 to July 2023, 2-minute readings with power state, CC BY-NC 4.0, https://nline.io/public-data. Used: 1 March to 30 April 2022 (see README). Access needs a web form that returns an API key (obtained; key kept outside the repository). Outages are derived from the readings, not provided as labelled events. Closest match to a Ivorian shop.
- nLine MetaFridge (Kenya): 270 vaccine refrigerators in health facilities, 2017 to 2025, 10-second power readings, same form, Parquet files. Contains the real power-on/off history of refrigerators.
- Eskom load-shedding history (South Africa), Hugging Face beyarkay/south-africa-loadshedding, CC BY-NC-SA 4.0: SCHEDULED cuts, not observed, July 2022 to May 2025; the card says it was written by an AI and not fully checked. Not the right kind of cut for the model (planned, not random).
- EAGLE-I (United States): county-level customers-out every 15 min, 2014 to 2025, figshare 24237376, files of 0.6 to 1.4 GB. Counts customers per county, not individual cut durations; storm-driven. Weak fit.
- Rejected as synthetic: mosesdata2 Nigeria CSV (see 00-recherche/donnees/ng/VERDICT.txt).

## Prior used by default
25% Ivorian (ANARE/JICA 2015 durations) + 75% Accra (nLine GridWatch, 200 quantiles in `frigowaste/prior_accra.py`, attribution nLine, CC BY-NC 4.0). The 75% is a hedge chosen on held-out Accra districts; it cannot be validated for Cote d'Ivoire. See README, prior check.
