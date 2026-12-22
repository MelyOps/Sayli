"""Tests de Garder, avec des phrases inventées et un fichier dans tmp_path."""

import json
import stat
from datetime import UTC, datetime, timedelta

import pytest

from sayli.produit import garder as g

DEPART = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def horloge(tmp_path, monkeypatch):
    """Stockage dans tmp_path et une date simulée qu'on peut avancer."""
    monkeypatch.setenv("SAYLI_GARDER", str(tmp_path / "boite" / "garder.json"))
    temps = {"maintenant": DEPART}
    monkeypatch.setattr(g, "_maintenant", lambda: temps["maintenant"])
    return temps


def test_chemin_par_defaut_hors_du_depot(monkeypatch, tmp_path):
    monkeypatch.delenv("SAYLI_GARDER", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert g.chemin() == tmp_path / ".local" / "share" / "sayli" / "garder.json"


def test_ajout_et_champs_stockes(horloge):
    id_carte = g.garder("  Le colis arrive mardi.  ", "info")
    cartes = g.lister()
    assert cartes == [
        {
            "id": id_carte,
            "texte": "Le colis arrive mardi.",
            "etiquette": "info",
            "date": DEPART.isoformat(),
        }
    ]
    brut = json.loads(g.chemin().read_text(encoding="utf-8"))
    assert set(brut[0]) == {"id", "texte", "etiquette", "date"}


def test_ordre_plus_recente_dabord(horloge):
    g.garder("Arrose les plantes.", "consigne")
    horloge["maintenant"] = DEPART + timedelta(hours=1)
    g.garder("Tu viens samedi ?", "question")
    g.garder("Le train part à 8 h.", "info")  # même date : la dernière gardée passe devant
    assert [c["texte"] for c in g.lister()] == [
        "Le train part à 8 h.",
        "Tu viens samedi ?",
        "Arrose les plantes.",
    ]


def test_supprimer(horloge):
    a = g.garder("Ferme la fenêtre.", "consigne")
    b = g.garder("La réunion est annulée.", "info")
    assert g.supprimer(a) is True
    assert [c["id"] for c in g.lister()] == [b]
    assert g.supprimer(a) is False


def test_tout_effacer(horloge):
    g.garder("Ferme la fenêtre.", "consigne")
    g.tout_effacer()
    assert not g.chemin().exists()
    assert g.lister() == []
    g.tout_effacer()  # sans fichier : pas d'erreur


def test_purge_apres_sept_jours(horloge):
    g.garder("Le dentiste a appelé.", "info")
    horloge["maintenant"] = DEPART + timedelta(days=3)
    g.garder("Tu as pris ton écharpe ?", "question")
    horloge["maintenant"] = DEPART + timedelta(days=7, minutes=1)
    assert g.purger() == 1
    assert [c["texte"] for c in g.lister()] == ["Tu as pris ton écharpe ?"]
    assert g.purger() == 0


def test_lister_purge_automatiquement(horloge):
    g.garder("Le dentiste a appelé.", "info")
    horloge["maintenant"] = DEPART + timedelta(days=8)
    assert g.lister() == []
    assert json.loads(g.chemin().read_text(encoding="utf-8")) == []


def test_droits_0600(horloge):
    g.garder("Le colis arrive mardi.", "info")
    assert stat.S_IMODE(g.chemin().stat().st_mode) == 0o600
    g.garder("Ferme la fenêtre.", "consigne")
    assert stat.S_IMODE(g.chemin().stat().st_mode) == 0o600
    # Aucun fichier temporaire ne traîne après l'écriture atomique.
    assert [f.name for f in g.chemin().parent.iterdir()] == ["garder.json"]


@pytest.mark.parametrize("etiquette", ["Question", "reponse", "", "info "])
def test_etiquette_inconnue_refusee(horloge, etiquette):
    with pytest.raises(ValueError, match="Étiquette inconnue"):
        g.garder("Tu viens samedi ?", etiquette)
    assert not g.chemin().exists()


def test_texte_vide_refuse(horloge):
    with pytest.raises(ValueError, match="Texte vide"):
        g.garder("   ", "info")
