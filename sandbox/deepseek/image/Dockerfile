# E12.2 §1: DeepSeek/OpenCode run container.
#
# Build context: this directory only (Dockerfile, requirements.txt, opencode binary).
# The opencode binary is a build artefact fetched and sha256-verified by ../build.sh.
#
# Base image is pinned by digest. To move the pin on purpose, update both this
# Dockerfile and BASE_DIGEST in ../build.sh, then rebuild.
FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# git and ca-certificates only: no other host-like tooling in the image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --no-compile -r /tmp/requirements.txt \
    && rm -f /tmp/requirements.txt

# OpenCode 2.3.0, official linux-x64 release binary, sha256-verified by build.sh.
COPY --chmod=0755 opencode /usr/local/bin/opencode

# No USER is baked in on purpose: the container is started with
# --user <host uid>:<host gid> so bind-mounted run files belong to the host user.
WORKDIR /work
CMD ["sleep", "infinity"]
