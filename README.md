# Détection de fraude bancaire

Projet Python 3.12 : un pipeline Kedro, un XGBClassifier CPU et une API FastAPI. Déployé sur Azure Container Apps.

## Installation et entraînement

Avec Python 3.12, depuis la racine du projet :

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e . --no-deps
kedro run
```

`kedro run` télécharge les données si nécessaire, entraîne le modèle et enregistre les résultats dans `artifacts/`. Les paramètres d'entraînement sont dans `conf/base/parameters.yml`.

Pour lancer les tests :

```bash
pytest -q
```

### Lancer l'API

```bash
python -m fraud_detection.serve
```

L'API est disponible sur `http://localhost:8000`, avec sa documentation interactive sur [/docs](http://localhost:8000/docs).

Dans un autre terminal :

```bash
curl http://localhost:8000/health
curl http://localhost:8000/model/info
curl -X POST http://localhost:8000/predict \
  -H 'Content-Type: application/json' \
  --data-binary @artifacts/example_transaction.json
```

Une transaction contient les variables numériques `V1` à `V28` et `Amount`. La réponse fournit `fraud_score` (score non calibré), `is_fraud` et `model_version`.

Configuration facultative par variables d'environnement :

| Variable | Valeur par défaut | Rôle |
| --- | --- | --- |
| `MODEL_DIR` | `artifacts` | Dossier du modèle |
| `PORT` | `8000` | Port de l'API |
| `MODEL_N_JOBS` | `2` | Nombre de threads d'inférence |

### En cas d'erreur

- **`libgomp.so.1` introuvable** sous Debian/Ubuntu : installer la bibliothèque requise par XGBoost avec `sudo apt-get update && sudo apt-get install -y libgomp1`.
- **Modèle introuvable au lancement de l'API** : exécuter `kedro run` ou définir `MODEL_DIR` vers le dossier contenant `model.ubj` et `metadata.json`.
- **Réponse HTTP 422** : vérifier les champs de la requête dans `/docs` ou utiliser le fichier d'exemple généré par le pipeline.

## Docker

Entraîner le modèle avant la construction :

```bash
docker build -t fraud-api:local .
docker run --rm --name fraud-api -p 8000:8000 fraud-api:local
```

Port alternatif :

```bash
docker run --rm -e PORT=8080 -p 8080:8080 fraud-api:local
```

L'image contient uniquement ce qui est nécessaire pour lancer l'API avec le modèle entraîné, sans le pipeline d'entraînement, l'optimisation ni les données.

## Déploiement Azure

Les fichiers Bicep du déploiement se trouvent dans [infra/](infra/). Le fichier `main.bicep` assemble les modules de `infra/modules/`, et `dev.bicepparam` contient les paramètres de l'environnement de développement.

## Données

Le jeu **Credit Card Fraud Detection** de l'Université libre de Bruxelles est disponible sur [Kaggle](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud). Le projet utilise la [version OpenML 1597](https://www.openml.org/d/1597), téléchargée automatiquement par le pipeline.

| Élément | Valeur |
| --- | --- |
| Transactions | 284 807 |
| Fraudes | 492 (0,17 %) |
| Variables | `V1` à `V28` et `Amount` — 29 au total |
| Cible | `Class` : 0 = non-fraude, 1 = fraude |

La préparation convertit les colonnes en valeurs numériques et vérifie leur validité : aucune valeur manquante ou infinie, montant positif ou nul, cible binaire. Aucune imputation ni suppression de lignes n'est appliquée.

## Choix ML

| Paramètre | Choix |
| --- | --- |
| Modèle | `XGBClassifier`, CPU, `tree_method="hist"` |
| Split stratifié | 70 % entraînement, 15 % validation, 15 % test |
| Seed | 42 |
| Normalisation | Aucune |
| Déséquilibre | `scale_pos_weight` = non-fraudes / fraudes, calculé sur le train |
| Optimisation | Optuna, maximisation de l'Average Precision sur la validation |
| Budget Optuna | 10 essais maximum, timeout de 300 s par défaut |
| Early stopping | Oui : métrique `aucpr` sur la validation, patience de 30 tours, maximum de 600 arbres |
| Seuil de classification | 0,5 |

Le modèle final est réentraîné sur le train seul, avec les hyperparamètres et le nombre d'arbres retenus.

L'entraînement et l'API ont été exécutés sous Python 3.12 dans deux conteneurs distincts. Le Python 3.11 de l'hôte n'a pas servi à l'entraînement.

## Résultats

10 essais Optuna réalisés ; meilleure Average Precision de validation : **0,829357**.

Hyperparamètres retenus (`artifacts/metadata.json`) :

```json
{
  "tree_method": "hist",
  "device": "cpu",
  "random_state": 42,
  "n_jobs": 2,
  "scale_pos_weight": 578.546511627907,
  "objective": "binary:logistic",
  "eval_metric": "aucpr",
  "max_depth": 5,
  "learning_rate": 0.17244932349602243,
  "min_child_weight": 1.7964325184672756,
  "subsample": 0.7587948587257435,
  "colsample_bytree": 0.7135681866731614,
  "reg_lambda": 2.1150972021685583,
  "n_estimators": 201
}
```

| Métrique test | Valeur |
| --- | ---: |
| Average Precision | 0.844697 |
| ROC-AUC | 0.967589 |
| Precision | 0.869565 |
| Recall | 0.810811 |
| F1-score | 0.839161 |

Matrice de confusion sur le jeu de test, au seuil de 0,5 :

| Classe réelle \ Prédiction | Non-fraude | Fraude |
| --- | ---: | ---: |
| Non-fraude | 42 639 | 9 |
| Fraude | 14 | 60 |

Résultats complets dans `artifacts/metrics.json`.
