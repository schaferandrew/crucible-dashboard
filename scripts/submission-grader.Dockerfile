FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb

RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-yaml python3-pytest python3-prompt-toolkit ruby \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /crucible
ENV PYTHONDONTWRITEBYTECODE=1 CRUCIBLE_CACHE=/grader-cache HOME=/tmp
RUN --mount=type=bind,target=/source --mount=type=secret,id=network_ca \
    cp -a /source/pyproject.toml /source/README.md /source/crucible /source/tasks \
        /source/repos /source/fixtures /source/graders /source/registry . \
    && if [ -f /run/secrets/network_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/network_ca; fi \
    && python3 -m crucible.submission_evidence warm-graders \
    && rm -rf /tmp/.npm && chmod -R a+rX /crucible /grader-cache


USER 65534:65534
ENTRYPOINT ["python3", "-m", "crucible.submission_evidence", "/evidence-input"]
