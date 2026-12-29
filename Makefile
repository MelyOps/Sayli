# Raccourcis du projet. `make` seul affiche l'aide.
# Chaque commande s'arrête à la première erreur.

SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := aide

PYTHON ?= python
# Dossier de sortie de la démo : fixe (override), pour que `make demo` ne vide jamais
# un autre dossier, même si on lui passe DEMO=... en ligne de commande.
override DEMO := demo_sortie
override EXEMPLES := exemples
SUIVI := sqlite:///$(DEMO)/mlflow.db

.PHONY: aide installer test e2e qualite lancer demo

aide: ## Afficher cette aide
	@grep -E '^[a-z0-9_-]+:.*## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*## "}; {printf "  make %-10s %s\n", $$1, $$2}'

installer: ## Installer les dépendances et le paquet sayli (dans le venv actif)
	$(PYTHON) -m pip install -r requirements.txt -r requirements-dev.txt
	$(PYTHON) -m pip install -e .
	pre-commit install

test: ## Lancer les tests (sans les tests e2e du navigateur)
	$(PYTHON) -m pytest -q --ignore=tests/e2e

e2e: ## Lancer les tests e2e (Playwright et Chromium)
	$(PYTHON) -m pytest -q tests/e2e

qualite: ## Vérifier le style (ruff) et lancer pre-commit
	ruff check .
	ruff format --check .
	pre-commit run --all-files

lancer: ## Lancer l'API en local sur http://127.0.0.1:8000
	PYTHONPATH=src $(PYTHON) -m uvicorn sayli.api.app:app --reload

demo: ## Entraîner le modèle « démo » sur les phrases inventées de exemples/
	rm -rf -- $(DEMO)
	mkdir -p $(DEMO)
	PYTHONPATH=src PREFECT_HOME=$(DEMO)/prefect $(PYTHON) -m sayli.modele.entrainer \
		--jeu champion \
		--miam $(EXEMPLES)/miam \
		--consignes $(EXEMPLES)/consignes.csv \
		--dailydialog $(EXEMPLES)/dailydialog.csv \
		--phrases $(EXEMPLES)/dev_phrases.csv \
		--suivi $(SUIVI) \
		--artefacts $(DEMO)/mlruns \
		--export $(DEMO)/modeles
	PYTHONPATH=src PREFECT_HOME=$(DEMO)/prefect $(PYTHON) -m sayli.pipeline \
		--miam $(EXEMPLES)/miam \
		--consignes $(EXEMPLES)/consignes.csv \
		--dailydialog $(EXEMPLES)/dailydialog.csv \
		--consensus $(EXEMPLES)/dev_etiquettes.csv \
		--phrases $(EXEMPLES)/dev_phrases.csv \
		--champion $(DEMO)/modeles/champion \
		--modeles $(DEMO)/modeles \
		--gagnant $(DEMO)/gagnant \
		--resultats $(DEMO)/resultats \
		--suivi $(SUIVI) \
		--artefacts $(DEMO)/mlruns
	@echo "Démo réussie. Modèle « démo », phrases inventées : ces scores ne sont pas ceux de Sayli."
