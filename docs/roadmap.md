# Feuille de route

## Avant la saison (mars 2027)

- [ ] Demander un compte Atmo Data
- [ ] Lancer `scripts/probe.py` : la commune remonte-t-elle ? Que valent les deux sources hors saison (0, vide, absent) ?
- [ ] Rejouer la saison 2026 et choisir le seuil (3 ou 4). Atmo Data ne garde qu'environ un an, à faire sans tarder
- [ ] Remplacer les seuils provisoires de `GRASS_THRESHOLDS` par le tableau d'Atmo France (figure 5 de la note méthodologique)
- [ ] Passer éventuellement à l'API v2 d'Atmo Data (la v0.1 utilise l'ancienne route, `/api/data/122`)
- [ ] Icône dans `custom_components/pollen_planner/brand/`

## v0.2, pendant la saison

- [ ] Corriger le risque par la météo (vent, pluie, temps sec)
- [ ] Conseils : aération, linge, jardin
- [ ] Les six pollens d'Atmo

## v0.3

- [ ] Blueprints : décaler la tondeuse, aspirer après l'aération, fenêtre ouverte au mauvais moment

## Après l'été

- [ ] Seuil personnel, appris du journal des symptômes
