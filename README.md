# Pollen Planner

Une intégration Home Assistant pour les **pollens** : elle prévoit le risque de
demain, prévient à temps, propose une heure pour aérer, et note les symptômes pour
apprendre, plus tard, votre propre seuil.

Elle suit les pollens que vous choisissez parmi les six de l'indice d'Atmo France :
graminées (par défaut), bouleau, aulne, olivier, ambroisie et armoise. Le niveau
d'un jour est le plus haut d'entre eux.

> **Elle ne pilote rien.** Elle donne des capteurs et des messages ; à vos
> automatisations de décaler la tondeuse ou de lancer l'aspirateur.
>
> Ce n'est pas un dispositif médical : elle ne conseille aucun traitement.

*[English summary below](#english).*

## D'où viennent les données

| Source | Rôle | Compte |
|---|---|---|
| [Atmo France](https://www.atmo-france.org/) (Atmo Data) | La référence : un niveau de 1 à 6 par commune, jusqu'à J+2 | [Gratuit, sur demande](https://admindata.atmo-france.org/inscription-api) |
| [Open-Meteo](https://open-meteo.com/en/docs/air-quality-api) (Copernicus CAMS) | L'heure pour aérer, et les jours qu'Atmo ne donne pas | Aucun |

Sans compte Atmo Data, tout vient d'Open-Meteo. Le niveau est alors **estimé** à
partir des grains/m³ : seul le seuil du niveau 4 des graminées (50 grains/m³) vient
d'Atmo France, les autres sont provisoires.

Un capteur **inconnu** veut dire « pas de données », jamais « pas de pollen ».

## Installation

Dans HACS : ⋮ → *Dépôts personnalisés* →
`https://github.com/Aarklendoia/ha-pollen-planner`, catégorie *Intégration*. Après
un redémarrage, ajoutez l'intégration **Pollen Planner**. Une entrée correspond à
une personne : pour une autre, ajoutez-en une deuxième.

Le compte Atmo Data peut être ajouté après coup : ⋮ → *Reconfigurer*.

## Entités

| Entité | Valeur |
|---|---|
| Niveau aujourd'hui, demain, après-demain | de 1 à 6, le plus haut des pollens suivis, avec les grains/m³ et la source en attributs ; avec plusieurs pollens, aussi celui qui fixe le niveau (`pollen`) et le niveau de chacun (`level_grass`, `level_birch`…) |
| Risque demain | oui si le niveau de demain atteint votre seuil |
| Meilleure heure pour aérer | l'heure la moins chargée des prochaines 24 h, entre 7 h et 22 h, tous pollens suivis confondus |
| Symptômes du jour | de 0 à 5, à noter ; inconnu tant que rien n'est noté |
| Source, Dernières données | diagnostic |

## Carte

La [carte Pollen Planner](https://github.com/Aarklendoia/ha-pollen-planner-card)
montre les trois jours, la courbe heure par heure avec l'heure pour aérer, la
saisie des symptômes et la saison : les symptômes moyens selon le niveau, à côté
de votre seuil. Elle s'installe à part, dans HACS (catégorie *Tableau de bord*).

## Messages

- **Le soir** (20 h par défaut) : le risque de demain s'il atteint le seuil, et,
  les jours où le niveau est d'au moins 2, une question sur les symptômes avec
  six boutons de réponse. Appui long sur la notification pour les voir sur iPhone.
- **En journée** : seulement si le risque du jour dépasse ce qui était annoncé.

## Vie privée

Les symptômes restent dans le stockage local de Home Assistant (`.storage`) et
dans son historique. Ils ne sont envoyés à aucune des deux sources, qui ne
reçoivent que le lieu ; la notification passe, elle, par le service de l'application
Companion. Supprimer l'entrée supprime son journal.

## Attribution

Source des données : Atmo France/AASQA, sous licence ODbL. Prévisions CAMS
ENSEMBLE (Copernicus Atmosphere Monitoring Service), via Open-Meteo, gratuit pour un
usage non commercial.

## English

Pollen Planner forecasts the risk of the pollens you choose among Atmo France's six
(grass by default, birch, alder, olive, ragweed, mugwort) from Atmo France (France, free
account) and Open-Meteo/CAMS (Europe, no account). It warns you the evening before,
and again only if the day gets worse, suggests the best hour to air, and keeps a
local journal of your symptoms (0 to 5). It controls nothing. A
[card](https://github.com/Aarklendoia/ha-pollen-planner-card) shows it all. Without an Atmo Data
account the levels are estimated from provisional thresholds.

[Développement](docs/development.md) · [WebSocket](docs/websocket.md) · [Feuille de route](docs/roadmap.md) · Licence MIT
