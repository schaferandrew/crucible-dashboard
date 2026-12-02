FROM node:22-bookworm@sha256:7c400d78797d8cbe3f6bb21d2227b86af4cd24b0014cc9f62ff989cc16de988e

RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-yaml python3-pytest python3-prompt-toolkit ruby \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /crucible
COPY pyproject.toml README.md ./
COPY crucible/ crucible/
COPY tasks/ tasks/
COPY repos/ repos/
COPY fixtures/ fixtures/
COPY graders/ graders/
COPY registry/ registry/

ENV PYTHONDONTWRITEBYTECODE=1 CRUCIBLE_CACHE=/grader-cache HOME=/tmp
RUN --mount=type=secret,id=network_ca \
    if [ -f /run/secrets/network_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/network_ca; fi; \
    python3 -m crucible.submission_evidence warm-graders && rm -rf /tmp/.npm && chmod -R a+rX /crucible /grader-cache


USER 65534:65534
ENTRYPOINT ["python3", "-m", "crucible.submission_evidence", "/evidence-input"]
