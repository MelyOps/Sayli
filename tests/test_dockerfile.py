"""Vérifie le durcissement du Dockerfile en lisant son texte (sans lancer Docker)."""

import json
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def instructions() -> list[tuple[str, str]]:
    """(INSTRUCTION, arguments), lignes continuées par « \\ » recollées, commentaires ignorés."""
    texte = (RACINE / "Dockerfile").read_text(encoding="utf-8")
    texte = re.sub(r"\\\n", " ", texte)
    resultat = []
    for ligne in texte.splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        mot, _, reste = ligne.partition(" ")
        resultat.append((mot.upper(), reste.strip()))
    return resultat


def arguments(nom: str) -> list[str]:
    return [args for mot, args in instructions() if mot == nom]


def test_chaque_from_est_epingle_par_digest():
    froms = arguments("FROM")
    assert len(froms) == 2, "build en 2 étapes attendu"
    for args in froms:
        assert re.search(r"@sha256:[0-9a-f]{64}\b", args), args


def test_derniere_instruction_user_nest_pas_root():
    users = arguments("USER")
    assert users, "aucune instruction USER"
    assert users[-1].split(":")[0] not in {"root", "0"}


def test_utilisateur_uid_10001():
    run = " ".join(arguments("RUN"))
    assert "--uid 10001" in run
    assert arguments("USER")[-1] == "sayli"


def test_aucun_copy_de_data():
    for mot, args in instructions():
        if mot in {"COPY", "ADD"}:
            sources = [a for a in args.split() if not a.startswith("--")][:-1]
            assert not any(s.lstrip("./").startswith("data") for s in sources), args


def test_pip_sans_cache():
    installs = [args for args in arguments("RUN") if "pip" in args and " install " in args]
    assert installs
    for args in installs:
        assert "--no-cache-dir" in args, args


def test_paquets_systeme_a_jour_et_listes_nettoyees():
    run = " ".join(arguments("RUN"))
    assert "apt-get upgrade -y" in run
    assert "rm -rf /var/lib/apt/lists/*" in run


def test_etape_finale_copie_seulement_venv_modele_et_code():
    texte = (RACINE / "Dockerfile").read_text(encoding="utf-8")
    finale = texte.split("\nFROM ")[-1]
    copies = re.findall(r"^COPY (.+)$", finale, flags=re.MULTILINE)
    assert copies == [
        "--from=build /opt/venv /opt/venv",
        "--from=build /opt/modeles/whisper-small /opt/modeles/whisper-small",
        "pyproject.toml ./",
        "src/ src/",
    ]


def test_pip_setuptools_wheel_retires_avant_user():
    texte = (RACINE / "Dockerfile").read_text(encoding="utf-8")
    finale = texte.split("\nFROM ")[-1]
    ligne = "RUN /usr/local/bin/python -m pip uninstall -y pip setuptools wheel"
    assert ligne in finale
    assert finale.index(ligne) < finale.index("\nUSER sayli")


def test_dockerignore_exclut_egg_info_partout():
    lignes = (RACINE / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "**/*.egg-info" in lignes


def test_cmd_lance_l_api_sur_le_port_de_terraform():
    """Le port 8000 est celui de target_port dans infra/terraform/main.tf."""
    assert arguments("CMD")[-1] == (
        '["uvicorn", "sayli.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]'
    )
    assert "target_port      = 8000" in (RACINE / "infra/terraform/main.tf").read_text()


def test_cmd_ne_journalise_pas_les_adresses_ip():
    """T61 : le journal d'accès d'uvicorn écrit l'adresse IP de chaque visite."""
    assert "--no-access-log" in json.loads(arguments("CMD")[-1])


# --- Whisper dans l'image (T43) ---


def argument_build(nom: str) -> str:
    (valeur,) = [a.split("=", 1)[1] for a in arguments("ARG") if a.startswith(f"{nom}=")]
    return valeur


def test_whisper_revision_figee_par_sha_complet():
    assert re.fullmatch(r"[0-9a-f]{40}", argument_build("WHISPER_REVISION"))
    assert re.fullmatch(r"[0-9a-f]{64}", argument_build("WHISPER_MODEL_SHA256"))
    run = " ".join(arguments("RUN"))
    assert "revision='${WHISPER_REVISION}'" in run
    assert "sha256sum -c" in run


def test_whisper_telecharge_au_build_pas_dans_l_image_finale():
    texte = (RACINE / "Dockerfile").read_text(encoding="utf-8")
    build, finale = texte.split("\nFROM ")[1:]
    assert "download_model(" in build
    assert "download_model(" not in finale


def test_whisper_hors_ligne_et_chemin_dans_l_image():
    env = " ".join(arguments("ENV"))
    assert "SAYLI_WHISPER=/opt/modeles/whisper-small" in env
    assert "HF_HUB_OFFLINE=1" in env


def test_modele_whisper_appartient_a_root_et_reste_lisible():
    texte = (RACINE / "Dockerfile").read_text(encoding="utf-8")
    finale = texte.split("\nFROM ")[-1]
    copie = re.search(r"^COPY (.*/opt/modeles/whisper-small.*)$", finale, flags=re.MULTILINE)
    assert copie and "--chown" not in copie.group(1)  # root, donc pas modifiable par sayli
    assert "chmod -R u=rwX,go=rX /opt/modeles" in " ".join(arguments("RUN"))


def test_user_sayli_avant_cmd():
    ordre = [mot for mot, _ in instructions() if mot in {"USER", "CMD"}]
    assert ordre[-2:] == ["USER", "CMD"]
    assert arguments("USER")[-1] == "sayli"
    assert "--uid 10001" in " ".join(arguments("RUN"))
