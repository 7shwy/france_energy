# Électricité en France en direct

Carte interactive de la production et de la consommation d'électricité en France : intensité carbone par région, échanges, centrales, villes, et état réel de chacun des 57 réacteurs nucléaires.

- La page (`index.html`) charge elle-même les données éCO2mix de RTE via ODRÉ et l'API Géo.
- Le relais (`scripts/relais_rte.py`, lancé toutes les heures par GitHub Actions) télécharge la « Production réalisée par groupe » publiée par RTE et l'écrit dans `data/reacteurs.json`, que la carte lit pour animer les atomes.
- Le même workflow publie le site sur GitHub Pages.
