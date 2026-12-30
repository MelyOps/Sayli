"""L'alerte de dérive (T64) : logs inventés, et un faux gh. Aucun appel à GitHub."""

import json
import subprocess
from types import SimpleNamespace

import pytest

from sayli.surveillance import alerte

STABLE = {"etiquette": "info", "longueur": "4-8", "regle": False}
DERIVE = {"etiquette": "question", "longueur": "4-8", "regle": True}


@pytest.fixture
def gh(monkeypatch):
    """Note les commandes gh. `gh.ouvertes` : les issues que GitHub renverrait."""
    faux = SimpleNamespace(appels=[], ouvertes=[], erreur=None)

    def run(commande, **options):
        assert "shell" not in options
        faux.appels.append(commande)
        if faux.erreur:
            raise faux.erreur
        lister = commande[1:3] == ["issue", "list"]
        return SimpleNamespace(stdout=json.dumps(faux.ouvertes) if lister else "https://x/1\n")

    monkeypatch.setattr(alerte.subprocess, "run", run)
    return faux


@pytest.fixture
def lancer(tmp_path, capsys):
    def _lancer(mesure, *options, n=120, n_reference=200):
        reference = tmp_path / "reference.json"
        repartitions = {
            "etiquette": {"question": 0, "consigne": 0, "info": 1, "hors_categorie": 0},
            "longueur": {"1-3": 0, "4-8": 1, "9-15": 0, "plus de 15": 0},
            "regle": {"oui": 0, "non": 1},
        }
        reference.write_text(
            json.dumps({"n": n_reference, "repartitions": repartitions}), encoding="utf-8"
        )
        logs = tmp_path / "export.log"
        lignes = ["INFO: Zorglub a parlé depuis 192.0.2.7"] + [json.dumps(mesure)] * n
        logs.write_text("\n".join(lignes), encoding="utf-8")
        alerte.main(["--logs", str(logs), "--reference", str(reference), *options])
        return capsys.readouterr().out

    return _lancer


def test_pas_de_derive_pas_d_alerte(lancer, gh):
    assert "pas d'alerte" in lancer(STABLE, "--ouvrir")
    assert gh.appels == []


def test_seuil_strictement_depasse():
    assert alerte.en_derive({"a": 0.25, "b": 0.251, "c": 0.1}) == ["b"]


def test_sans_ouvrir_rien_n_est_envoye(lancer, gh):
    sortie = lancer(DERIVE)
    assert "Rien n'a été envoyé" in sortie
    assert "etiquette, regle" in sortie
    assert gh.appels == []


def test_ouvrir_cree_une_issue_avec_des_chiffres_seulement(lancer, gh):
    assert "Issue ouverte : https://x/1" in lancer(DERIVE, "--ouvrir")
    creation = gh.appels[-1]
    assert creation[:5] == ["gh", "issue", "create", "--repo", "MelyOps/Sayli"]
    texte = creation[creation.index("--body") + 1]
    assert "| longueur | 0,000 | stable |" in texte
    assert "Cartes en production : 120" in texte
    for interdit in ("Zorglub", "192.0.2.7", "{", "export.log"):
        assert interdit not in texte


def test_pas_de_deuxieme_alerte(lancer, gh):
    gh.ouvertes = [{"number": 7, "title": alerte.TITRE}]
    assert "#7" in lancer(DERIVE, "--ouvrir")
    assert len(gh.appels) == 1


def test_une_issue_au_titre_proche_ne_bloque_pas(lancer, gh):
    gh.ouvertes = [{"number": 7, "title": f"Documenter « {alerte.TITRE} »"}]
    assert "Issue ouverte" in lancer(DERIVE, "--ouvrir")


def test_trop_peu_de_cartes_en_production(lancer, gh):
    assert "99 cartes" in lancer(DERIVE, "--ouvrir", n=99)
    assert gh.appels == []


def test_petite_reference_signalee_mais_pas_bloquante(lancer, gh):
    assert "référence de moins de 100 cartes" in lancer(DERIVE, n_reference=97)
    assert "référence de moins" not in lancer(DERIVE, n_reference=100)


@pytest.mark.parametrize(
    ("erreur", "message"),
    [
        (FileNotFoundError(), "pas installé"),
        (subprocess.CalledProcessError(1, "gh", stderr="non connecté"), "non connecté"),
    ],
)
def test_erreur_de_gh_expliquee(lancer, gh, erreur, message):
    gh.erreur = erreur
    with pytest.raises(SystemExit, match=message):
        lancer(DERIVE, "--ouvrir")


# --- --essai : des chiffres inventés, sans logs ni référence ---


@pytest.fixture
def essayer(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)  # dossier vide : lire un fichier du dépôt échouerait

    def _essayer(*options):
        alerte.main(["--essai", *options])
        return capsys.readouterr().out

    return _essayer


def test_essai_montre_une_alerte_sans_rien_envoyer(essayer, gh):
    sortie = essayer()
    assert sortie.startswith(alerte.TITRE_ESSAI)
    assert "Ceci est un essai" in sortie
    assert "Le PSI dépasse 0,250 pour : etiquette, regle." in sortie
    assert "Rien n'a été envoyé" in sortie
    assert gh.appels == []


def test_essai_avec_ouvrir_cree_une_issue_marquee_essai(essayer, gh):
    assert "Issue ouverte" in essayer("--ouvrir")
    creation = gh.appels[-1]
    assert creation[creation.index("--title") + 1] == alerte.TITRE_ESSAI
    assert creation[creation.index("--body") + 1].startswith(alerte.MENTION_ESSAI)


def test_essai_deja_ouvert_pas_de_deuxieme(essayer, gh):
    gh.ouvertes = [{"number": 8, "title": alerte.TITRE_ESSAI}]
    assert "#8" in essayer("--ouvrir")
    assert len(gh.appels) == 1


def test_un_essai_ouvert_ne_bloque_pas_une_vraie_alerte(lancer, gh):
    gh.ouvertes = [{"number": 8, "title": alerte.TITRE_ESSAI}]
    sortie = lancer(DERIVE, "--ouvrir")
    assert "Issue ouverte" in sortie
    assert "essai" not in sortie.lower()
    creation = gh.appels[-1]
    assert creation[creation.index("--title") + 1] == alerte.TITRE


@pytest.mark.parametrize("options", [[], ["--essai", "--logs", "export.log"]])
def test_il_faut_des_logs_ou_un_essai_pas_les_deux(gh, options):
    with pytest.raises(SystemExit) as fin:
        alerte.main(options)
    assert fin.value.code == 2
    assert gh.appels == []
