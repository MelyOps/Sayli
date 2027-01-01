"""L'API de Sayli : un texte ou un audio devient des cartes avec leurs boutons.

Lancer en local : uvicorn sayli.api.app:app --reload, puis ouvrir http://127.0.0.1:8000.

Sayli ne répond jamais à la place de la personne : chaque carte vient avec des boutons,
et c'est la personne qui choisit. Le texte d'une carte est celui de la transcription,
tel quel : les heures, les dates et les doses ne sont jamais réécrites.

Rien de ce que dit la personne n'est écrit dans les logs : ni l'audio, ni le texte.
Pour surveiller la dérive, chaque carte laisse une ligne avec trois mesures seulement :
l'étiquette prédite, une tranche de longueur, et si la règle « ? » a décidé.
"""

import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.formparsers import MultiPartParser

from sayli.api.voix import FREQUENCE, AudioIllisible, Whisper
from sayli.modele import hybride
from sayli.modele.export import FICHIER_MODELE, EmpreinteInvalide, charger, sha256
from sayli.produit import garder as stockage
from sayli.produit.boutons import boutons
from sayli.produit.decoupage import Segment, compter_mots, decouper, paragraphes
from sayli.produit.garder import ETIQUETTES
from sayli.produit.type_affiche import type_affiche
from sayli.surveillance.journal import activer, journaliser

journal = logging.getLogger(__name__)

STATIQUE = Path(__file__).parent / "static"
TAILLE_MAX = 10 * 1024 * 1024  # 10 Mo
DUREE_MAX = 120  # secondes
LONGUEUR_MAX_TEXTE = 5000  # caractères envoyés à /analyser

# Starlette écrit un envoi sur le disque dès qu'il dépasse ce seuil (1 Mo par défaut). Juste
# au-dessus de la limite acceptée, tout audio accepté reste en mémoire (T61). C'est un attribut
# de classe : ni FastAPI ni Starlette n'ont de paramètre pour le régler.
MultiPartParser.spool_max_size = TAILLE_MAX + 1

Etiquette = Literal["question", "consigne", "info", "hors_categorie"]
Classeur = Callable[[list[str]], list[str]]


def regle_provisoire_point_d_interrogation(textes: list[str]) -> list[str]:
    """RÈGLE PROVISOIRE : la référence R0, qui ne sert que si SAYLI_MODELE n'est pas défini.

    Un « ? » final -> question, sinon info. Elle ne reconnaît ni les consignes,
    ni les questions sans « ? ».
    """
    return hybride.classer(textes, hybride.RegleR0())


class EtatClassifieur(BaseModel):
    """Ce que /sante dit du classifieur : jamais le chemin du dossier, jamais un secret."""

    classifieur: Literal["modele", "regle_provisoire"]
    empreinte: str | None = None  # 12 premiers caractères du SHA-256 du modèle chargé


class Sante(EtatClassifieur):
    statut: Literal["ok"] = "ok"
    whisper_modele: str  # nom (« small ») ou chemin du modèle Whisper
    whisper_dossier: str | None  # dossier de téléchargement, None = cache Hugging Face


def classeur_depuis_environnement() -> tuple[Classeur, EtatClassifieur]:
    """Règle « ? » d'abord, puis le modèle exporté si SAYLI_MODELE est défini ; et l'état.

    Si SAYLI_MODELE n'est pas défini : la règle provisoire (R0).

    Fail closed : si SAYLI_MODELE est défini et que le modèle manque ou a été modifié,
    l'exception remonte et l'API refuse de démarrer. Mieux vaut pas d'API qu'une API qui
    classe avec un modèle inconnu. Le SHA-256 est vérifié avant le chargement : un
    fichier modifié n'est jamais ouvert.
    """
    dossier = os.environ.get("SAYLI_MODELE")
    if dossier is None:
        journal.warning(
            "SAYLI_MODELE non défini : règle provisoire utilisée à la place du modèle "
            "entraîné. Les consignes ne sont pas reconnues."
        )
        etat = EtatClassifieur(classifieur="regle_provisoire")
        return regle_provisoire_point_d_interrogation, etat
    try:
        modele = charger(Path(dossier))
    except FileNotFoundError:
        journal.critical("DÉMARRAGE REFUSÉ : SAYLI_MODELE est défini mais le modèle est absent.")
        raise
    except EmpreinteInvalide:
        journal.critical(
            "DÉMARRAGE REFUSÉ : empreinte du modèle invalide. Le fichier n'a pas été ouvert."
        )
        raise
    empreinte = sha256(Path(dossier) / FICHIER_MODELE)[:12]
    etat = EtatClassifieur(classifieur="modele", empreinte=empreinte)
    return lambda textes: hybride.classer(textes, modele), etat


def sans_chemin_de_donnees(chemin: str | None) -> str | None:
    """Masque un chemin qui passe par un dossier « data » : /sante ne doit pas le montrer."""
    if chemin and "data" in Path(chemin).parts:
        return "masqué"
    return chemin


class Demande(BaseModel):
    texte: str = Field(min_length=1, max_length=LONGUEUR_MAX_TEXTE)


class CarteRendue(BaseModel):
    texte: str
    etiquette: Etiquette  # celle du modèle : c'est elle que mesurent la gate et la dérive
    type_affiche: Etiquette  # celle que la page montre (produit/type_affiche.py)
    boutons: list[str]


class CarteAGarder(BaseModel):
    texte: str = Field(min_length=1, max_length=LONGUEUR_MAX_TEXTE)
    etiquette: Etiquette


class CarteGardee(CarteAGarder):
    id: str
    date: str


def creer_app(
    whisper: Whisper | None = None,
    classer: Classeur | None = None,
    garder_actif: bool | None = None,
) -> FastAPI:
    """Fabrique l'application. Les tests passent un faux Whisper et un faux classeur.

    Garder n'est actif que si SAYLI_GARDER donne le chemin du fichier : sur un PC, la
    personne choisit où ses cartes sont gardées ; dans le cloud, rien n'est gardé.
    """
    activer()
    application = FastAPI(title="Sayli", version="0.1.0")
    application.state.whisper = whisper or Whisper()
    if classer is not None:  # classeur fourni par un test : pas de fichier, donc pas d'empreinte
        etat = EtatClassifieur(classifieur="modele")
    else:
        classer, etat = classeur_depuis_environnement()
    application.state.classer = classer
    application.state.etat_classifieur = etat
    if garder_actif is None:
        garder_actif = bool(os.environ.get("SAYLI_GARDER"))
    application.state.garder_actif = garder_actif

    @application.middleware("http")
    async def entetes_de_securite(request: Request, suite):
        reponse = await suite(request)
        reponse.headers.setdefault("X-Content-Type-Options", "nosniff")
        reponse.headers.setdefault("Referrer-Policy", "no-referrer")
        reponse.headers.setdefault("Cache-Control", "no-store")
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            reponse.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'",
            )
        return reponse

    def en_cartes(*blocs: list[Segment]) -> list[CarteRendue]:
        # Un signe tout seul (« » ») n'est pas une carte.
        cartes = [c for bloc in blocs for c in decouper(bloc) if compter_mots([c.texte])]
        etiquettes = application.state.classer([c.texte for c in cartes])
        # Registre (tu ou vous) : toutes les cartes réunies servent de contexte.
        contexte = " ".join(c.texte for c in cartes)
        rendues = []
        for carte, etiquette in zip(cartes, etiquettes, strict=True):
            if etiquette not in ETIQUETTES:
                raise HTTPException(500, "Le modèle a renvoyé une étiquette inconnue.")
            montre = type_affiche(etiquette, carte.texte)
            secours = etiquette if montre == "info" and etiquette != montre else None
            rendues.append(
                CarteRendue(
                    texte=carte.texte,
                    etiquette=etiquette,
                    type_affiche=montre,
                    boutons=boutons(montre, carte.texte, contexte, secours),
                )
            )
            journaliser(carte.texte, etiquette)
        return rendues

    @application.get("/sante")
    def sante() -> Sante:
        return Sante(
            **application.state.etat_classifieur.model_dump(),
            whisper_modele=sans_chemin_de_donnees(application.state.whisper.nom_modele),
            whisper_dossier=sans_chemin_de_donnees(application.state.whisper.dossier),
        )

    @application.post("/analyser")
    def analyser(demande: Demande) -> list[CarteRendue]:
        return en_cartes(*([Segment(0.0, 0.0, p)] for p in paragraphes(demande.texte)))

    @application.post("/transcrire")
    def transcrire(fichier: UploadFile = File(...)) -> list[CarteRendue]:  # noqa: B008
        # On lit un octet de plus que la limite : s'il existe, le fichier est trop gros.
        audio = fichier.file.read(TAILLE_MAX + 1)
        if len(audio) > TAILLE_MAX:
            raise HTTPException(413, "Fichier trop gros : 10 Mo au maximum.")
        if not audio:
            raise HTTPException(400, "Fichier vide.")
        try:
            echantillons = application.state.whisper.decoder(audio)
        except AudioIllisible:
            raise HTTPException(400, "Audio illisible.") from None
        finally:
            del audio
        if len(echantillons) / FREQUENCE > DUREE_MAX:
            raise HTTPException(413, "Audio trop long : 2 minutes au maximum.")
        return en_cartes(application.state.whisper.transcrire(echantillons))

    def verifier_garder() -> None:
        if not application.state.garder_actif:
            raise HTTPException(404, "Garder n'est pas activé (variable SAYLI_GARDER).")

    @application.get("/garder")
    def cartes_gardees() -> list[CarteGardee]:
        verifier_garder()
        return [CarteGardee(**c) for c in stockage.lister()]

    @application.post("/garder", status_code=201)
    def garder_carte(carte: CarteAGarder) -> dict[str, str]:
        verifier_garder()
        return {"id": stockage.garder(carte.texte, carte.etiquette)}

    @application.delete("/garder/{id_carte}", status_code=204)
    def supprimer_carte(id_carte: str) -> None:
        verifier_garder()
        if not stockage.supprimer(id_carte):
            raise HTTPException(404, "Carte introuvable.")

    @application.delete("/garder", status_code=204)
    def tout_effacer() -> None:
        verifier_garder()
        stockage.tout_effacer()

    @application.get("/", include_in_schema=False)
    def page() -> FileResponse:
        return FileResponse(STATIQUE / "index.html")

    application.mount("/static", StaticFiles(directory=STATIQUE), name="static")
    return application


app = creer_app()
