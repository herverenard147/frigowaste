# Sources des chiffres (consultees le 2026-12-13)
- Banque mondiale, Enterprise Survey Cote d'Ivoire 2023 (fiche pays, telechargee dans 00-recherche/donnees/es_civ.pdf): 3,5 coupures dans un mois typique, 80,3 % des entreprises touchees. La duree par coupure n'est pas dans la fiche.
- Rapport JICA, diagnostic du secteur de l'energie en Cote d'Ivoire (00-recherche/donnees/jica.pdf), tableau 2.14, chiffres ANARE-CI de 2015: hors evenement exceptionnel SAIDI 30 h 21 min, SAIFI 33; evenements exceptionnels 27 h 45 min, 9 coupures. Le rapport precise que la methode de calcul n'est pas confirmee comme equivalente aux normes internationales.
- Un article de presse de 2026 cite une duree moyenne passee de 47 h (2011) a 18 h (fin 2025) sans preciser l'indicateur: non utilise.
- Banque mondiale WDI EG.ELC.LOSS.ZS (pertes reseau): data/pertes_reseau.csv.
## Hypotheses non sourcees
- Chaque classe de coupure suit une loi exponentielle (les moyennes sont sourcees, la forme non).
- Le poids des donnees du commerce face au prior (N0 = 15 coupures), la largeur horaire (2 h) et le seuil de grappe (6 h) sont des choix de conception, pas des mesures.
- Puissances typiques d'appareils (frigo 75-150 W, congelateur coffre 45-85 W moyen, ventilateur 24-100 W, LED 9-10 W, routeur 5-20 W): ordres de grandeur de sources grand public (EngineeringToolbox, Wholesale Solar, Consumer NZ). A mesurer avec une prise-wattmetre.
