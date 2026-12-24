# Build ONLY from the allowlisted byte-preserving context, never the repo root.
FROM python:3.12.16-slim-bookworm@sha256:139b4d7d7a59d354cc889099e972f4b3e1652b71ee03209024e74c76660d8ac7
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 \
    PYTHONPATH=/app/PokeTCGSim/src PLAY_BACKEND=firestore-gcs
WORKDIR /app
COPY PokeTCGSim/infra/cloud-run/requirements-linux-amd64.lock /tmp/requirements.lock
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r /tmp/requirements.lock
COPY . /app/
RUN python PokeTCGSim/infra/cloud-run/preflight.py
USER 65532:65532
EXPOSE 8080
CMD ["python", "-m", "poketcgsim.server"]
