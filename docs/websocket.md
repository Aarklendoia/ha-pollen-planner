# Commande WebSocket

*[Retour au README](../README.md)*

La carte s'appuie sur une commande WebSocket, en lecture seule et ouverte à tous
les utilisateurs, utilisable aussi ailleurs.

`pollen_planner/subscribe`, avec `entry_id` en option (sinon la première
entrée) : un instantané tout de suite, puis à chaque nouvelle lecture des
sources, à chaque symptôme noté et après un rechargement de l'intégration.

| Clé | Contenu |
|---|---|
| `entry_id`, `title`, `commune` | L'entrée |
| `loaded` | `false` pendant un rechargement : l'instantané ne contient alors rien d'autre |
| `threshold` | Le seuil d'alerte (1 à 6) |
| `pollens` | Les pollens suivis : `grass`, `birch`, `alder`, `olive`, `ragweed`, `mugwort` |
| `days` | Aujourd'hui, demain, après-demain : `date`, `level` (1 à 6, le plus haut des pollens suivis), `grains` (grains/m³), `source` (`atmo_france` ou `open_meteo`), `pollen` (celui qui fixe le niveau) et `levels` (le niveau de chaque pollen suivi), à `null` quand le jour n'est pas connu |
| `hours` | Le pollen heure par heure d'aujourd'hui et de demain (Open-Meteo) : `[heure ISO, grains/m³]`, le plus chargé des pollens suivis en équivalent graminées (rapporté au seuil du niveau 4 de chacun) |
| `airing` | La meilleure heure pour aérer dans les 24 heures, ou `null` |
| `read` | Quand chaque source a répondu pour la dernière fois |
| `symptoms_today`, `max_symptoms` | Les symptômes du jour (`null` s'ils ne sont pas notés) et leur maximum |
| `journal` | Tous les jours notés : `date`, `score`, le pollen de ce jour-là (`level`, `grains`, `source`, `pollen`) et le niveau de chacun des six pollens connus ce jour-là (`pollens`), suivis ou non |
| `symptoms_entity` | L'entité `number` à régler pour noter les symptômes (`number.set_value`) |

Le journal ne quitte pas Home Assistant : la commande ne le donne qu'aux
utilisateurs connectés.
