# Développement

*[Retour au README](../README.md)*

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
pytest && ruff check . && ruff format --check .
```

Si `pytest` échoue sur `habluetooth`, pip a pris une version trop
récente pour Home Assistant. Reprendre celle qu'il fixe :

```sh
pip install -c "$(find .venv -name package_constraints.txt)" habluetooth
```

| Fichier | Rôle |
|---|---|
| `engine.py` | Les règles, sans rien importer de Home Assistant |
| `api.py` | Les appels à Atmo Data, Open-Meteo et geo.api.gouv.fr |
| `coordinator.py` | Lit les deux sources, garde 36 h la dernière réponse d'une source en panne |
| `announcer.py` | Le message du soir, l'alerte d'aggravation, les réponses |
| `journal.py` | Les symptômes et les niveaux déjà annoncés, dans `.storage` |

## Sonder les vrais services

Les tests utilisent des réponses inventées sur le format documenté.
`scripts/probe.py` interroge les vrais services et rejoue une saison :

```sh
read -r ATMO_USERNAME; read -rs ATMO_PASSWORD; export ATMO_USERNAME ATMO_PASSWORD
python3 scripts/probe.py <code INSEE> <latitude> <longitude> --since 2026-03-01 --raw
```

## Versions

Conventional Commits et release-please, comme Tempo Planner. Créer le secret
`RELEASE_PLEASE_TOKEN` pour que les pull requests de version lancent leurs
vérifications.
