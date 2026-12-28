"""Règles de sécurité des workflows GitHub Actions (lecture des fichiers YAML)."""

import re
from pathlib import Path

import pytest
import yaml

RACINE = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((RACINE / ".github" / "workflows").glob("*.y*ml"))
SHA_COMPLET = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")


def charger(chemin: Path) -> dict:
    return yaml.safe_load(chemin.read_text(encoding="utf-8"))


def declencheurs(workflow: dict) -> dict:
    # PyYAML (YAML 1.1) lit la clé « on » comme le booléen True.
    return workflow.get("on", workflow.get(True)) or {}


def actions(workflow: dict) -> list[str]:
    trouvees = []
    for job in workflow["jobs"].values():
        if "uses" in job:  # workflow réutilisable
            trouvees.append(job["uses"])
        trouvees += [etape["uses"] for etape in job.get("steps", []) if "uses" in etape]
    return trouvees


def test_il_y_a_des_workflows():
    noms = {w.name for w in WORKFLOWS}
    assert {"ci.yml", "image.yml"} <= noms


@pytest.mark.parametrize("chemin", WORKFLOWS, ids=lambda c: c.name)
def test_actions_epinglees_par_sha_complet(chemin):
    for action in actions(charger(chemin)):
        if action.startswith("./"):
            continue  # action locale, versionnée avec le dépôt
        assert SHA_COMPLET.match(action), f"{chemin.name} : {action} n'est pas épinglée par SHA"


@pytest.mark.parametrize("chemin", WORKFLOWS, ids=lambda c: c.name)
def test_version_en_commentaire(chemin):
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if re.search(r"uses: [^.\s][^@\s]*@[0-9a-f]{40}", ligne):
            assert re.search(r"# v\d+", ligne), (
                f"{chemin.name} : version manquante : {ligne.strip()}"
            )


def test_image_pas_de_packages_write_sur_pull_request():
    workflow = charger(RACINE / ".github" / "workflows" / "image.yml")
    assert workflow["permissions"] == {"contents": "read"}
    for nom, job in workflow["jobs"].items():
        if job.get("permissions", {}).get("packages") == "write":
            condition = job.get("if", "")
            assert "github.event_name != 'pull_request'" in condition, nom


def test_image_scan_avant_push():
    jobs = charger(RACINE / ".github" / "workflows" / "image.yml")["jobs"]
    scan = jobs["build-scan"]
    assert "packages" not in scan["permissions"]
    etapes = [e.get("uses", "").split("@")[0] for e in scan["steps"]]
    build = etapes.index("docker/build-push-action")
    assert etapes.index("aquasecurity/trivy-action") > build
    options = scan["steps"][build]["with"]
    assert options["load"] is True and options["push"] is False
    assert "docker/login-action" not in etapes
    # La publication attend le scan, et c'est le seul job qui pousse.
    assert jobs["publier"]["needs"] == "build-scan"
    pousse = [n for n, j in jobs.items() for e in j["steps"] if e.get("with", {}).get("push")]
    assert pousse == ["publier"]


def test_image_scan_bloque_sur_critical_corrigeable():
    scan = charger(RACINE / ".github" / "workflows" / "image.yml")["jobs"]["build-scan"]
    trivy = [e["with"] for e in scan["steps"] if e.get("uses", "").startswith("aquasecurity/")]
    bloquant = trivy[0]
    assert bloquant["severity"] == "CRITICAL"
    assert bloquant["ignore-unfixed"] is True
    assert bloquant["exit-code"] == "1"
    assert bloquant["version"] == "v0.70.0"  # binaire Trivy fixé, jamais « latest »
    assert trivy[1]["exit-code"] == "0"


def test_nom_image_en_minuscules():
    texte = (RACINE / ".github" / "workflows" / "image.yml").read_text(encoding="utf-8")
    assert charger(RACINE / ".github" / "workflows" / "image.yml")["env"]["IMAGE"] == (
        "ghcr.io/melyops/sayli"
    )
    for chemin in WORKFLOWS:
        for nom in re.findall(r"ghcr\.io/[\w./-]+", chemin.read_text(encoding="utf-8")):
            assert nom == nom.lower(), f"{chemin.name} : {nom}"
    assert "ghcr.io/melyops/sayli" in texte


def test_image_declencheurs():
    on = declencheurs(charger(RACINE / ".github" / "workflows" / "image.yml"))
    assert set(on) == {"pull_request", "push", "workflow_dispatch"}
    assert on["push"]["tags"] == ["v*"]
    attendus = {
        "Dockerfile",
        "src/**",
        "requirements.txt",
        ".dockerignore",
        ".github/workflows/image.yml",
    }
    assert set(on["pull_request"]["paths"]) == attendus
    assert set(on["push"]["paths"]) == attendus


INJECTION = re.compile(r"\$\{\{\s*(inputs\.|github\.event\.)")


@pytest.mark.parametrize("chemin", WORKFLOWS, ids=lambda c: c.name)
def test_aucune_entree_dans_un_run(chemin):
    # Une entrée ou un champ d'événement écrit dans run: est collé tel quel dans le
    # script shell (injection) : il doit passer par env:, puis "$VAR".
    for job in charger(chemin)["jobs"].values():
        for etape in job.get("steps", []):
            script = etape.get("run", "")
            assert not INJECTION.search(script), (
                f"{chemin.name} : {etape.get('name', '?')} utilise ${{{{ }}}} dans run:"
            )


def test_detecte_une_injection():
    assert INJECTION.search('echo "${{ inputs.raison }}"')
    assert INJECTION.search("echo ${{github.event.issue.title}}")
    assert not INJECTION.search('printf "%s\\n" "$RAISON"')


def test_deploy_raison_par_env():
    deploy = charger(RACINE / ".github" / "workflows" / "deploy.yml")
    entrees = declencheurs(deploy)["workflow_dispatch"]["inputs"]
    assert entrees["raison"]["required"] is False
    job = deploy["jobs"]["deploy"]
    assert job["env"]["RAISON"] == "${{ inputs.raison }}"
    scripts = "\n".join(etape.get("run", "") for etape in job["steps"])
    assert '"$RAISON"' in scripts or '"${RAISON:0:300}"' in scripts
    assert '>> "$GITHUB_STEP_SUMMARY"' in scripts


def test_un_seul_workflow_de_deploiement():
    # Le rollback réutilise deploy.yml : aucun autre workflow ne lance az containerapp update.
    qui_deploient = [
        w.name for w in WORKFLOWS if "az containerapp update" in w.read_text(encoding="utf-8")
    ]
    assert qui_deploient == ["deploy.yml"]


def test_runbook_rollback_charge_par_notre_fonction():
    # Le modèle est chargé par charger() (SHA-256 vérifié avant joblib.load), jamais
    # par joblib.load directement, avec les alertes de version rendues bloquantes.
    texte = (RACINE / "docs" / "runbook_rollback.md").read_text(encoding="utf-8")
    assert "from sayli.modele.export import charger" in texte
    assert "warnings.simplefilter('error', InconsistentVersionWarning)" in texte
    assert "joblib.load(" not in texte


def test_ci_job_a11y():
    jobs = charger(RACINE / ".github" / "workflows" / "ci.yml")["jobs"]
    a11y = jobs["a11y"]
    assert a11y["permissions"] == {"contents": "read"}
    assert "continue-on-error" not in a11y  # une violation doit faire échouer le job
    scripts = [etape["run"] for etape in a11y["steps"] if "run" in etape]
    assert scripts.index("playwright install --with-deps chromium") < scripts.index(
        "pytest -q tests/e2e"
    )
