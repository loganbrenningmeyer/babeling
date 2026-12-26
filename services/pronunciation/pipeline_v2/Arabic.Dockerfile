# Same model, libraries and worker as the pinned V1 SILMA image. Only the policy changes.
ARG BASE
FROM ${BASE}
COPY arabic_policy.py /opt/babeling/arabic_policy.py
