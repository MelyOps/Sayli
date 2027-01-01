# Image de Sayli, durcie (T30).
# Base : python:3.11-slim (Python 3.11.18), épinglée par son digest le 23 décembre 2026.
# Dependabot (écosystème docker) propose chaque semaine le nouveau digest.

# Étape 1, l'atelier : installe les dépendances dans /opt/venv.
FROM python:3.11-slim@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d AS build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Environnement sans pip ni setuptools : c'est le pip de la base qui installe dedans.
RUN python -m venv --without-pip /opt/venv

COPY requirements.txt /tmp/requirements.txt
RUN pip --python /opt/venv/bin/python install --no-cache-dir -r /tmp/requirements.txt

# Modèle Whisper small converti pour faster-whisper (Systran/faster-whisper-small, licence
# MIT, T43), téléchargé au build pour que la démo n'ait pas à le chercher au premier appel.
# Révision figée (commit Hugging Face du 23 novembre 2023), et empreinte SHA-256 de
# model.bin vérifiée : un fichier modifié fait échouer le build.
ARG WHISPER_REVISION=536b0662742c02347bc0e980a01041f333bce120
ARG WHISPER_MODEL_SHA256=3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671
RUN /opt/venv/bin/python -c "from faster_whisper import download_model; download_model('small', output_dir='/opt/modeles/whisper-small', revision='${WHISPER_REVISION}')" \
    && echo "${WHISPER_MODEL_SHA256}  /opt/modeles/whisper-small/model.bin" | sha256sum -c - \
    && rm -rf /opt/modeles/whisper-small/.cache \
    && chmod -R u=rwX,go=rX /opt/modeles

# Étape 2, la vitrine : seulement /opt/venv et le code, sans les outils de build.
FROM python:3.11-slim@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    SAYLI_WHISPER=/opt/modeles/whisper-small \
    HF_HUB_OFFLINE=1

# Paquets système à jour, puis utilisateur sans droits (uid 10001) propriétaire de /app.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 sayli \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin sayli \
    && mkdir /app \
    && chown sayli:sayli /app

WORKDIR /app

COPY --from=build /opt/venv /opt/venv
# Modèle Whisper : propriété de root, lisible mais pas modifiable par l'utilisateur sayli.
COPY --from=build /opt/modeles/whisper-small /opt/modeles/whisper-small
# Le code appartient à root : l'utilisateur sayli peut le lire, pas le modifier.
COPY pyproject.toml ./
COPY src/ src/

# pip, setuptools et wheel ne servent pas à l'exécution : on les retire (failles Python
# du scan du 23 décembre 2026). Python de la base, car celui du venv n'a pas de pip.
RUN /usr/local/bin/python -m pip uninstall -y pip setuptools wheel

USER sayli

# --no-access-log (T61) : pas d'adresse IP dans les journaux, à côté des mesures de dérive.
CMD ["uvicorn", "sayli.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
